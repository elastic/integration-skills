#!/usr/bin/env bash
# collector.sh - install and verify the Elastic OpenTelemetry collectors (kube-stack helm chart)
# exactly like Kibana's "Kubernetes - OpenTelemetry" onboarding flow does.
#
# Usage:
#   collector.sh status                     release, pods and collectors in the collector namespace
#   collector.sh install [--dry-run]        namespace + secret + helm upgrade --install (idempotent)
#   collector.sh wait [--timeout SEC]       pods Ready -> logs healthy -> data arriving in Elasticsearch
#   collector.sh uninstall [--delete-namespace] [--include-adopted] --yes
#
# Reads from .env: ELASTIC_OTLP_ENDPOINT, ELASTIC_OTLP_API_KEY, STACK_VERSION or EDOT_VALUES_URL,
# KUBE_STACK_CHART_VERSION, optional ONBOARDING_ID, KUBE_CONTEXT. The API key goes into a Kubernetes
# secret through a temporary mode-600 file, never through the command line.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

CMD="${1:-}"; [ $# -gt 0 ] && shift
TIMEOUT=300; DEL_NS=0; ADOPTED=0; YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --timeout) TIMEOUT="${2:-300}"; shift 2 ;;
    --delete-namespace) DEL_NS=1; shift ;;
    --include-adopted) ADOPTED=1; shift ;;
    --yes) YES=1; shift ;;
    --cluster) shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

load_env
NS="$COLLECTOR_NAMESPACE"
REL="$COLLECTOR_RELEASE"
SECRET="elastic-secret-otel"
CHART_REPO_URL="https://open-telemetry.github.io/opentelemetry-helm-charts"

values_url() {
  if [ -n "${EDOT_VALUES_URL:-}" ]; then printf '%s' "$EDOT_VALUES_URL"; return; fi
  [ -n "${STACK_VERSION:-}" ] || die "set STACK_VERSION or EDOT_VALUES_URL in $ENV_FILE (parse_onboarding.py fills them)"
  printf 'https://raw.githubusercontent.com/elastic/elastic-agent/refs/tags/v%s/deploy/helm/edot-collector/kube-stack/managed_otlp/values.yaml' "$STACK_VERSION"
}

# pods whose name contains $1: prints "total ready"
pod_counts() {
  kctl -n "$NS" get pods --no-headers 2>/dev/null | awk -v pat="$1" '
    index($1, pat) { t++; split($2, r, "/"); if ($3 == "Running" && r[1] == r[2] && r[2] > 0) ok++ }
    END { printf "%d %d\n", t + 0, ok + 0 }'
}

case "$CMD" in
  status)
    require_context; need helm
    step "Collector release in namespace $NS (context $KUBE_CONTEXT)"
    hctl status "$REL" -n "$NS" 2>&1 | sed -n '1,8p' | sed 's/^/  /' || true
    kctl -n "$NS" get pods 2>&1 | sed 's/^/  /'
    ;;

  install)
    require_context; need helm
    require_vars ELASTIC_OTLP_ENDPOINT ELASTIC_OTLP_API_KEY
    URL="$(values_url)"
    step "1/4 Namespace $NS"
    existed_ns=0; kctl get namespace "$NS" >/dev/null 2>&1 && existed_ns=1
    if [ "$existed_ns" = 1 ]; then ok "namespace already exists"; else
      run kctl create namespace "$NS"
      state_add namespace "$(ckey "$NS")" "created"
    fi

    step "2/4 Secret $SECRET (endpoint + API key, written through a private temp file)"
    if [ "$DRY_RUN" = 1 ]; then
      note "[dry-run] kubectl create secret generic $SECRET --from-env-file=<temp> | kubectl apply  (endpoint=$ELASTIC_OTLP_ENDPOINT, api key masked)"
    else
      tmp="$(mktemp)"; chmod 600 "$tmp"; trap 'rm -f "$tmp"' EXIT
      printf 'elastic_otlp_endpoint=%s\nelastic_api_key=%s\n' "$ELASTIC_OTLP_ENDPOINT" "$ELASTIC_OTLP_API_KEY" > "$tmp"
      kctl -n "$NS" create secret generic "$SECRET" --from-env-file="$tmp" --dry-run=client -o yaml | kctl apply -f - | redact | sed 's/^/  /'
      rm -f "$tmp"; trap - EXIT
      state_add secret "$(ckey "$SECRET")" "$NS"
    fi

    step "3/4 Helm repository"
    run helm repo add open-telemetry "$CHART_REPO_URL" --force-update
    run helm repo update open-telemetry

    step "4/4 helm upgrade --install $REL (chart opentelemetry-kube-stack $KUBE_STACK_CHART_VERSION)"
    note "values file: $URL"
    adopted=0; hctl status "$REL" -n "$NS" >/dev/null 2>&1 && adopted=1
    [ "$adopted" = 1 ] && warn "release '$REL' already exists in $NS: this upgrades it in place"
    args=(upgrade --install "$REL" open-telemetry/opentelemetry-kube-stack --namespace "$NS"
          --values "$URL" --version "$KUBE_STACK_CHART_VERSION")
    args+=(--set "clusterName=$CLUSTER_NAME")
    note "k8s.cluster.name will be '$CLUSTER_NAME' (chart value clusterName)"
    if [ -n "${ONBOARDING_ID:-}" ]; then
      args+=(--set 'collectors.daemon.config.processors.resource\/onboarding_id.attributes[0].action=upsert'
             --set 'collectors.daemon.config.processors.resource\/onboarding_id.attributes[0].key=onboarding.id'
             --set "collectors.daemon.config.processors.resource\\/onboarding_id.attributes[0].value=$ONBOARDING_ID"
             --set 'collectors.daemon.config.service.pipelines.logs\/node.processors[9]=resource/onboarding_id'
             --set 'collectors.daemon.config.service.pipelines.metrics\/node\/otel.processors[9]=resource/onboarding_id')
    fi
    run helm --kube-context "$KUBE_CONTEXT" "${args[@]}"
    if [ "$DRY_RUN" != 1 ]; then
      if [ "$adopted" = 0 ]; then
        state_add helm-release "$(ckey "$REL")" "$NS|created"
      elif ! state_has helm-release "$(ckey "$REL")"; then
        state_add helm-release "$(ckey "$REL")" "$NS|adopted"   # it existed before this skill: do not remove it on cleanup
      fi                                                # (a release this skill created keeps its 'created' entry)
      ok "installed. Next: collector.sh wait"
    fi
    ;;

  wait)
    require_context
    start="$(date +%s)"
    step "1/3 Waiting for the operator and the three collectors to be Running and Ready (up to ${TIMEOUT}s)"
    while :; do
      op="$(pod_counts operator)"; dm="$(pod_counts daemon-collector)"; cs="$(pod_counts cluster-stats-collector)"; gw="$(pod_counts gateway-collector)"
      printf '  [%3ss] operator %s/%s ready | daemon %s/%s | cluster-stats %s/%s | gateway %s/%s\n' "$(( $(date +%s) - start ))" \
        "${op#* }" "${op% *}" "${dm#* }" "${dm% *}" "${cs#* }" "${cs% *}" "${gw#* }" "${gw% *}"
      all_ok=1
      for c in "$op" "$dm" "$cs" "$gw"; do
        t="${c% *}"; r="${c#* }"
        { [ "$t" -gt 0 ] && [ "$t" = "$r" ]; } || all_ok=0
      done
      [ "$all_ok" = 1 ] && break
      [ $(( $(date +%s) - start )) -ge "$TIMEOUT" ] && {
        err "pods are not all Ready after ${TIMEOUT}s. Current state:"
        kctl -n "$NS" get pods 2>&1 | sed 's/^/    /'
        die "see references/troubleshooting.md (collector pods not ready)"
      }
      sleep 5
    done
    ok "all collector pods are Ready"

    step "2/3 Reading the collector logs (last 2 minutes)"
    problems=0
    for pod in $(kctl -n "$NS" get pods -l app.kubernetes.io/component=opentelemetry-collector -o name 2>/dev/null); do
      logs="$(kctl -n "$NS" logs "$pod" --all-containers --since=2m 2>&1 || true)"
      # resource detectors (openshift, gcp, ...) probe for platforms that are absent on kind and log errors that are not problems
      logs="$(printf '%s\n' "$logs" | grep -viE 'detector' || true)"
      ready_marker=no; printf '%s\n' "$logs" | grep -q 'Everything is ready' && ready_marker=yes
      auth="$(printf '%s\n' "$logs" | grep -Eic '\b40[13]\b|unauthori[sz]ed|forbidden|invalid api key|permission ?denied' || true)"
      net="$(printf '%s\n' "$logs" | grep -Eic 'connection refused|no such host|i/o timeout|context deadline exceeded|x509|tls:|certificate' || true)"
      exp="$(printf '%s\n' "$logs" | grep -Eic 'exporting failed|sending queue is full|dropping data|rpc error' || true)"
      printf '  %-62s started:%-3s auth-errors:%s network-errors:%s export-failures:%s\n' "${pod#pod/}" "$ready_marker" "$auth" "$net" "$exp"
      if [ "$auth" -gt 0 ] || [ "$net" -gt 0 ] || [ "$exp" -gt 0 ]; then
        problems=1
        printf '%s\n' "$logs" | grep -Ei '\b40[13]\b|unauthori[sz]ed|forbidden|invalid api key|connection refused|no such host|i/o timeout|deadline exceeded|x509|exporting failed|dropping data|rpc error' \
          | tail -2 | cut -c1-240 | redact | sed 's/^/        sample: /'
      fi
    done
    if [ "$problems" = 1 ]; then
      warn "some collectors report errors in the last 2 minutes."
      warn "401/403 = wrong or under-privileged OTLP API key; refused/no such host/x509 = wrong ELASTIC_OTLP_ENDPOINT or no network. See references/troubleshooting.md."
    else
      ok "no auth, network or export errors in the last 2 minutes"
    fi

    step "3/3 Waiting for data to arrive in Elasticsearch"
    left=$(( TIMEOUT - ($(date +%s) - start) )); [ "$left" -lt 120 ] && left=120
    python3 -I "$SCRIPTS_DIR/elastic_api.py" data --since 10m --cluster "$CLUSTER_NAME" --wait "$left"
    ;;

  uninstall)
    require_context; need helm
    [ "$YES" = 1 ] || die "pass --yes once the user has confirmed removing the collector"
    if ! state_has helm-release "$(ckey "$REL")" && [ "$ADOPTED" != 1 ]; then
      die "release '$REL' is not recorded as created by this skill; pass --include-adopted only if the user explicitly wants it removed"
    fi
    if [ -f "$STATE_FILE" ] && grep -qF "helm-release|$(ckey "$REL")|$NS|adopted" "$STATE_FILE" && [ "$ADOPTED" != 1 ]; then
      die "release '$REL' existed before this skill touched it (adopted); pass --include-adopted to remove it anyway"
    fi
    step "Removing the collector release"
    run hctl uninstall "$REL" -n "$NS"
    state_remove helm-release "$(ckey "$REL")"
    if state_has secret "$(ckey "$SECRET")"; then run kctl -n "$NS" delete secret "$SECRET" --ignore-not-found; state_remove secret "$(ckey "$SECRET")"; fi
    if [ "$DEL_NS" = 1 ] && state_has namespace "$(ckey "$NS")"; then run kctl delete namespace "$NS" --wait=false; state_remove namespace "$(ckey "$NS")"; fi
    ;;

  ""|-h|--help) sed -n '2,15p' "$0" ;;
  *) die "unknown command: $CMD (use status, install, wait or uninstall)" ;;
esac
