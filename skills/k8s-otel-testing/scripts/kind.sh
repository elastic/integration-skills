#!/usr/bin/env bash
# kind.sh - manage the local kind cluster used for testing.
#
# Usage:
#   kind.sh status                         show clusters and whether KUBE_CONTEXT is reachable
#   kind.sh up   [--name N] [--single] [--dry-run]   create the cluster (does nothing if it already exists); --single = one node (lighter, for a second cluster)
#   kind.sh down [--name N] [--yes]        delete the cluster, ONLY if this skill created it
#
# The cluster is created from assets/kind-config.yaml (1 control plane + 2 workers). Creating a cluster
# makes kind switch your kubectl "current context"; this script switches it back, and all other scripts
# use KUBE_CONTEXT explicitly anyway.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

CMD="${1:-}"; [ $# -gt 0 ] && shift
NAME=""; YES=0; SINGLE=0
while [ $# -gt 0 ]; do
  case "$1" in
    --name) NAME="${2:-}"; shift 2 ;;
    --cluster) shift 2 ;;
    --single) SINGLE=1; shift ;;
    --yes) YES=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

load_env
NAME="${NAME:-$KIND_CLUSTER_NAME}"
CONTEXT="kind-$NAME"

case "$CMD" in
  status)
    need kind
    step "kind clusters"
    kind get clusters 2>/dev/null | sed 's/^/  /' || true
    if [ -n "${KUBE_CONTEXT:-}" ]; then
      require_context
      if kctl get nodes >/dev/null 2>&1; then
        ok "context $KUBE_CONTEXT is reachable"
        kctl get nodes 2>&1 | sed 's/^/    /'
      else
        warn "context $KUBE_CONTEXT exists but the cluster does not answer (is Docker running?)"
      fi
    else
      warn "KUBE_CONTEXT is not set in $ENV_FILE"
    fi
    ;;

  up)
    need docker; need kind; need kubectl
    docker info >/dev/null 2>&1 || die "docker is not running"
    if kind get clusters 2>/dev/null | grep -qx -- "$NAME"; then
      ok "kind cluster '$NAME' already exists; reusing it (not recorded as created by this skill)"
    else
      step "Creating kind cluster '$NAME' (1 control plane + 2 workers); this takes 1-2 minutes"
      prev="$(kubectl config current-context 2>/dev/null || true)"
      run kind create cluster --name "$NAME" --config "$ASSETS_DIR/$([ "$SINGLE" = 1 ] && echo kind-config-single.yaml || echo kind-config.yaml)" --wait 180s
      [ "$DRY_RUN" = "1" ] || state_add kind-cluster "$NAME" "created"
      if [ -n "$prev" ] && [ "$DRY_RUN" != "1" ]; then
        kubectl config use-context "$prev" >/dev/null 2>&1 && note "kubectl current context restored to '$prev'"
      fi
    fi
    if [ "$DRY_RUN" != "1" ]; then
      if [ -z "$CLUSTER_OVERRIDE" ] && [ "${KUBE_CONTEXT:-}" != "$CONTEXT" ]; then
        env_set KUBE_CONTEXT "$CONTEXT"; env_set KIND_CLUSTER_NAME "$NAME"
        ok "$ENV_FILE now has KUBE_CONTEXT=$CONTEXT"
        KUBE_CONTEXT="$CONTEXT"
      fi
      kubectl --context "$CONTEXT" get nodes 2>&1 | sed 's/^/    /'
    fi
    ;;

  down)
    need kind
    state_has kind-cluster "$NAME" || die "kind cluster '$NAME' was not created by this skill (no entry in $STATE_FILE); refusing to delete it."
    [ "$YES" = "1" ] || die "pass --yes once the user has confirmed deleting kind cluster '$NAME'"
    step "Deleting kind cluster '$NAME'"
    run kind delete cluster --name "$NAME"
    state_remove kind-cluster "$NAME"
    ;;

  ""|-h|--help) sed -n '2,12p' "$0" ;;
  *) die "unknown command: $CMD (use status, up or down)" ;;
esac
