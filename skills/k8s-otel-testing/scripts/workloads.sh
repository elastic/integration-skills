#!/usr/bin/env bash
# workloads.sh - create artificial workloads ("dummy pods") so the dashboards have something to show.
#
# Usage:
#   workloads.sh apply [basic] [full] [scenarios] [--dry-run]  create the workloads in namespace <tag>-workloads
#   workloads.sh status [--wait SEC]              what is running and what each pod is meant to demonstrate
#   workloads.sh delete --yes                     delete the namespace (and everything in it)
#
# Profiles:
#   basic  pod states: Running (hot CPU, warm memory, idle with limits), CrashLoopBackOff, Pending, Succeeded Job
#   full   adds Deployment/Service with generated traffic, StatefulSet + PVC, DaemonSet, CronJob, failing Job, HPA
#   scenarios  adds unhealthy pods (OOMKilled, ImagePullBackOff, not Ready, Init failing, config error, a crashing Deployment) and namespaces team-a / team-b
#
# Options: --cluster NAME works on that kind cluster (see lib.sh)
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

CMD="${1:-}"; [ $# -gt 0 ] && shift
PROFILE="basic"; EXTRAS=""; WAIT=0; YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    basic) shift ;;
    full|scenarios) EXTRAS="$EXTRAS $1"; PROFILE="$PROFILE+$1"; shift ;;
    --wait) WAIT="${2:-120}"; shift 2 ;;
    --yes) YES=1; shift ;;
    --cluster) shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

load_env
NS="$WORKLOADS_NAMESPACE"
LABEL_MANAGED="app.kubernetes.io/managed-by=k8s-otel-testing-skill"

state_profile() { awk -F'|' -v k="$(ckey "$NS")" '$1=="workloads" && $2==k {print $3}' "$STATE_FILE" 2>/dev/null; }

render() { # dir... -> one multi-document YAML stream with placeholders filled in
  local d f
  for d in "$@"; do
    for f in "$ASSETS_DIR/workloads/$d"/*.yaml; do
      cat "$f"; printf '\n---\n'
    done
  done | sed -e "s/__NAMESPACE__/$NS/g" -e "s/__TAG__/$TAG_SLUG/g"
}

case "$CMD" in
  apply)
    require_context
    dirs="basic$EXTRAS"
    step "Creating the '$PROFILE' workloads in namespace $NS (context $KUBE_CONTEXT)"
    note "images used: busybox:1.36$(case "$EXTRAS" in *full*) echo ', nginx:1.27-alpine';; esac) (pulled from Docker Hub by the cluster)"
    case "$EXTRAS" in *scenarios*) note "scenarios adds pods that are meant to be unhealthy (OOMKilled, ImagePullBackOff, not Ready, Init failing, config error, a crashing Deployment) and two extra namespaces (team a, team b)";; esac
    if [ "$DRY_RUN" = 1 ]; then
      render $dirs | grep -E '^(kind|  name):' | paste - - | sed 's/^/  [dry-run] /'
    else
      kctl create namespace "$NS" --dry-run=client -o yaml | kctl apply -f - | sed 's/^/  /'
      kctl label namespace "$NS" "$LABEL_MANAGED" "k8s-otel-testing/tag=$TAG_SLUG" --overwrite | sed 's/^/  /'
      # shellcheck disable=SC2086
      render $dirs | kctl apply -f - | sed 's/^/  /'
      state_add workloads "$(ckey "$NS")" "$PROFILE"
      ok "applied. Pods need a minute to start; check with: workloads.sh status --wait 120"
    fi
    ;;

  status)
    require_context
    step "Workloads in namespace $NS"
    if ! kctl get namespace "$NS" >/dev/null 2>&1; then die "namespace $NS does not exist (run: workloads.sh apply)"; fi
    start="$(date +%s)"
    while :; do
      out="$(kctl -n "$NS" get pods --no-headers 2>/dev/null || true)"
      unsettled="$(printf '%s\n' "$out" | awk 'NF && $1 !~ /^(pending-unschedulable|image-pull-backoff|init-failing|config-error)/ && ($3=="ContainerCreating" || $3 ~ /^Init/ || $3=="PodInitializing" || $3=="Pending") {n++} END{print n+0}')"
      pullerr="$(printf '%s\n' "$out" | awk 'NF && $1 !~ /^image-pull-backoff/ && ($3=="ErrImagePull" || $3=="ImagePullBackOff") {n++} END{print n+0}')"
      [ "$WAIT" -gt 0 ] && printf '  [%3ss] %s pod(s) still starting\n' "$(( $(date +%s) - start ))" "$unsettled"
      [ "$WAIT" -eq 0 ] && break
      [ "$unsettled" -eq 0 ] && break
      [ "$pullerr" -gt 0 ] && { warn "$pullerr pod(s) cannot pull their image (no internet or a Docker Hub rate limit?)"; break; }
      [ $(( $(date +%s) - start )) -ge "$WAIT" ] && { warn "still starting after ${WAIT}s"; break; }
      sleep 5
    done
    kctl -n "$NS" get pods -L scenario 2>&1 | sed 's/^/  /'
    others="$(kctl get namespace -l "$LABEL_MANAGED,k8s-otel-testing/tag=$TAG_SLUG" -o name 2>/dev/null | sed 's#namespace/##' | grep -vx -- "$NS" || true)"
    for o in $others; do say ""; note "namespace $o"; kctl -n "$o" get pods 2>&1 | sed 's/^/  /'; done
    say ""
    note "What each scenario should look like:"
    note "  cpu-hot            Running, CPU near its 50m limit      -> high CPU vs limit"
    note "  memory-warm        Running, memory below its 64Mi limit -> moderate memory vs limit"
    note "  idle-with-limits   Running, almost idle                 -> low usage, healthy"
    note "  crash-loop         CrashLoopBackOff, restarts climbing  -> restart count climbs"
    note "  pending            Pending (asks for 500 CPUs)          -> phase Pending"
    note "  succeeded          Completed                            -> phase Succeeded"
    case "$(state_profile)" in *scenarios*)
    note "  oom-killed         restarts climb, reason OOMKilled     -> memory at the limit, restarts"
    note "  image-pull-backoff never starts (bad image)             -> Pending / waiting"
    note "  unready            Running but READY 0/1                -> running, not ready"
    note "  init-failing       Init:CrashLoopBackOff                -> main container never starts"
    note "  config-error      CreateContainerConfigError            -> waiting, config error"
    note "  crashing-app       Deployment, 2 pods crash-looping     -> restarts by deployment, unavailable replicas"
    note "  team-a / team-b    1 and 4 replicas in own namespaces   -> namespace comparison" ;; esac
    ;;

  delete)
    require_context
    [ "$YES" = 1 ] || die "pass --yes once the user has confirmed deleting namespace $NS"
    state_has workloads "$(ckey "$NS")" || die "namespace $NS was not created by this skill (no entry in $STATE_FILE); refusing to delete it"
    step "Deleting namespace $NS"
    run kctl delete namespace "$NS" --wait=true
    # extra namespaces created by the 'scenarios' profile (only ones carrying this skill's labels and tag)
    run kctl delete namespace -l "$LABEL_MANAGED,k8s-otel-testing/tag=$TAG_SLUG" --wait=true
    state_remove workloads "$(ckey "$NS")"
    ;;

  ""|-h|--help) sed -n '2,12p' "$0" ;;
  *) die "unknown command: $CMD (use apply, status or delete)" ;;
esac
