#!/usr/bin/env bash
# cleanup.sh - remove exactly what this skill created, nothing else.
#
# Usage:
#   cleanup.sh plan                         list what the skill created (from .k8s-otel-test/state)
#   cleanup.sh apply --yes [--only GROUP]   remove it. GROUP = workloads | package | collector | cluster
#
# Order: workloads -> package copy -> collector -> kind cluster. Items that existed before the skill
# ran ("adopted") and anything not recorded in the state file are never touched. Ask the user before
# running 'apply'.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

CMD="${1:-}"; [ $# -gt 0 ] && shift
YES=0; ONLY=""
while [ $# -gt 0 ]; do
  case "$1" in
    --yes) YES=1; shift ;;
    --only) ONLY="${2:-}"; shift 2 ;;
    --cluster) shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done
case "$ONLY" in ""|workloads|package|collector|cluster) ;; *) die "--only must be workloads, package, collector or cluster" ;; esac

load_env
[ -f "$STATE_FILE" ] || { say "Nothing recorded in $STATE_FILE: the skill has not created anything here."; exit 0; }

want() { [ -z "$ONLY" ] || [ "$ONLY" = "$1" ]; }
S="$SCRIPTS_DIR"

plan() {
  step "What the skill created (from $STATE_FILE)"
  while IFS='|' read -r t n d ts; do
    [ -n "$t" ] || continue
    case "$t" in
      workloads)    say "  • workloads     namespace ${n#*/} on ${n%%/*} (profile $d)" ;;
      package)      say "  • package       $n $d (renamed test copy, the registry package is not touched)" ;;
      helm-release) case "$d" in *adopted) say "  • collector     release ${n#*/} on ${n%%/*} existed before: will be KEPT" ;;
                                 *) say "  • collector     helm release ${n#*/} in ${d%%|*} on ${n%%/*}" ;; esac ;;
      secret)       say "  • secret        ${n#*/} in namespace $d on ${n%%/*}" ;;
      namespace)    say "  • namespace     ${n#*/} on ${n%%/*} (created by the skill)" ;;
      kind-cluster) say "  • kind cluster  $n" ;;
      *)            say "  • $t $n $d" ;;
    esac
  done < "$STATE_FILE"
}

# clusters (kind names) that have anything recorded
clusters() {
  awk -F'|' '$1=="kind-cluster" {print $2} $1=="workloads"||$1=="helm-release"||$1=="secret"||$1=="namespace" {split($2,a,"/"); sub(/^kind-/,"",a[1]); print a[1]}' "$STATE_FILE" | sort -u
}
has_on() { # type cluster
  awk -F'|' -v t="$1" -v k="kind-$2/" '$1==t && index($2,k)==1 {f=1} END{exit !f}' "$STATE_FILE"
}

case "$CMD" in
  plan) plan ;;
  apply)
    [ "$YES" = 1 ] || die "pass --yes once the user has confirmed (run 'cleanup.sh plan' first and show it)"
    plan
    CL="$(clusters)"
    if [ "$DRY_RUN" = 1 ]; then
      step "[dry-run] would run, in this order (nothing is executed)"
      for c in $CL; do
        want workloads && has_on workloads "$c" && note "workloads.sh delete --yes --cluster $c"
      done
      want package && grep -q '^package|' "$STATE_FILE" && note "package.sh uninstall --yes"
      for c in $CL; do
        want collector && has_on helm-release "$c" && note "collector.sh uninstall --delete-namespace --yes --cluster $c"
      done
      for c in $CL; do
        want cluster && grep -q "^kind-cluster|$c|" "$STATE_FILE" && note "kind.sh down --yes --name $c"
      done
      exit 0
    fi
    for c in $CL; do
      if want workloads && has_on workloads "$c"; then
        step "Removing dummy workloads on $c"; "$S/workloads.sh" delete --yes --cluster "$c" || warn "workloads removal failed on $c"
      fi
    done
    if want package && grep -q '^package|' "$STATE_FILE"; then
      step "Removing the test package copy"; "$S/package.sh" uninstall --yes || warn "package removal failed"
    fi
    for c in $CL; do
      if want collector && has_on helm-release "$c"; then
        step "Removing the collector on $c"; "$S/collector.sh" uninstall --delete-namespace --yes --cluster "$c" || warn "collector removal failed on $c"
      fi
    done
    for c in $CL; do
      if want cluster && grep -q "^kind-cluster|$c|" "$STATE_FILE"; then
        step "Removing the kind cluster $c"; "$S/kind.sh" down --yes --name "$c" || warn "cluster removal failed for $c"
      fi
    done
    ok "cleanup finished"
    note "If the onboarding API key was ever shared (chat, ticket, screenshot), rotate it in Kibana > Stack Management > API keys."
    ;;
  ""|-h|--help) sed -n '2,11p' "$0" ;;
  *) die "unknown command: $CMD (use plan or apply)" ;;
esac
