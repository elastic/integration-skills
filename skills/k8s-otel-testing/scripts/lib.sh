#!/usr/bin/env bash
# Shared helpers for the k8s-otel-testing scripts. Source this file, do not run it.
#
# Conventions:
#   * works on macOS bash 3.2 and Linux bash (no associative arrays, no GNU-only flags, no `sed -i`)
#   * secrets are never printed: every echoed command and every log line goes through `redact`
#   * every kubectl/helm call is pinned to $KUBE_CONTEXT, and only kind-* contexts are accepted
#     (a kubeconfig often also holds cloud clusters; we must never touch those by accident)

SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(cd "$SCRIPTS_DIR/.." && pwd)"
ASSETS_DIR="$SKILL_DIR/assets"

ENV_FILE="${K8S_OTEL_ENV_FILE:-.env}"
STATE_DIR="${K8S_OTEL_STATE_DIR:-.k8s-otel-test}"
STATE_FILE="$STATE_DIR/state"
DRY_RUN="${DRY_RUN:-0}"

# ---------------------------------------------------------------- output
if [ -t 1 ]; then
  _B=$'\033[1m'; _G=$'\033[32m'; _Y=$'\033[33m'; _R=$'\033[31m'; _D=$'\033[2m'; _N=$'\033[0m'
else
  _B=""; _G=""; _Y=""; _R=""; _D=""; _N=""
fi

say()  { printf '%s\n' "$*"; }
step() { printf '\n%s==>%s %s%s%s\n' "$_B" "$_N" "$_B" "$*" "$_N"; }
ok()   { printf '  %s✓%s %s\n' "$_G" "$_N" "$*"; }
warn() { printf '  %s!%s %s\n' "$_Y" "$_N" "$*" >&2; }
err()  { printf '  %s✗%s %s\n' "$_R" "$_N" "$*" >&2; }
die()  { err "$*"; exit 1; }
note() { printf '  %s%s%s\n' "$_D" "$*" "$_N"; }

# ---------------------------------------------------------------- secrets
# Build the list of secret values currently loaded, newline separated.
_secret_values() {
  local v
  for v in "${ELASTIC_API_KEY:-}" "${ELASTIC_OTLP_API_KEY:-}"; do
    [ "${#v}" -ge 8 ] && printf '%s\n' "$v"
  done
  return 0
}

# redact: stdin -> stdout with secrets masked (known values + generic api-key shapes).
redact() {
  local secrets
  secrets="$(_secret_values)"
  K8S_OTEL_SECRETS="$secrets" awk '
    BEGIN { n = split(ENVIRON["K8S_OTEL_SECRETS"], s, "\n") }
    {
      line = $0
      for (i = 1; i <= n; i++) {
        if (length(s[i]) < 8) continue
        while ((p = index(line, s[i])) > 0) line = substr(line, 1, p - 1) "****" substr(line, p + length(s[i]))
      }
      print line
    }' | sed -E \
      -e 's/(ApiKey )[A-Za-z0-9+\/=_-]{8,}/\1****/g' \
      -e 's/([Aa][Pp][Ii][_-]?[Kk][Ee][Yy][=:] *)[^ "'"'"']+/\1****/g'
}

# run: print the command (redacted) then execute it. Honors DRY_RUN=1.
run() {
  local shown
  shown="$(printf '%q ' "$@" | redact)"
  printf '  %s$ %s%s\n' "$_D" "$shown" "$_N"
  [ "$DRY_RUN" = "1" ] && return 0
  "$@"
}

# ---------------------------------------------------------------- environment
file_mode() {
  stat -f '%Lp' "$1" 2>/dev/null || stat -c '%a' "$1" 2>/dev/null || echo "?"
}

# --cluster NAME (any script): work on kind cluster NAME instead of the one in .env. Because this file is sourced,
# it can see the calling script's arguments.
CLUSTER_OVERRIDE=""
_prev=""
for _a in "$@"; do
  [ "$_prev" = "--cluster" ] && CLUSTER_OVERRIDE="$_a"
  _prev="$_a"
done
unset _prev _a

load_env() {
  if [ -f "$ENV_FILE" ]; then
    local mode
    mode="$(file_mode "$ENV_FILE")"
    case "$mode" in 600|400|?) ;; *) warn "$ENV_FILE has mode $mode; run: chmod 600 $ENV_FILE" ;; esac
    set -a
    # shellcheck disable=SC1090
    . "$ENV_FILE"
    set +a
  fi
  : "${TEST_TAG:=k8s-otel-test}"
  : "${PACKAGE_NAME:=kubernetes_otel}"
  : "${KUBE_STACK_CHART_VERSION:=0.16.0}"
  : "${COLLECTOR_NAMESPACE:=opentelemetry-operator-system}"
  : "${COLLECTOR_RELEASE:=opentelemetry-kube-stack}"
  if [ -n "$CLUSTER_OVERRIDE" ]; then
    KIND_CLUSTER_NAME="$CLUSTER_OVERRIDE"; KUBE_CONTEXT="kind-$CLUSTER_OVERRIDE"; CLUSTER_NAME="$CLUSTER_OVERRIDE"
  fi
  # k8s.cluster.name reported by the collectors. Defaults to the kind cluster's name instead of 'unknown_k8s_cluster'.
  : "${KIND_CLUSTER_NAME:=k8s-otel-test}"
  : "${CLUSTER_NAME:=$KIND_CLUSTER_NAME}"
  TAG_SLUG="$(slug "$TEST_TAG")"
  WORKLOADS_NAMESPACE="${WORKLOADS_NAMESPACE:-${TAG_SLUG}-workloads}"
  export KIND_CLUSTER_NAME CLUSTER_NAME KUBE_CONTEXT TEST_TAG PACKAGE_NAME KUBE_STACK_CHART_VERSION COLLECTOR_NAMESPACE COLLECTOR_RELEASE TAG_SLUG WORKLOADS_NAMESPACE
}

require_vars() {
  local missing="" v
  for v in "$@"; do
    eval "[ -n \"\${$v:-}\" ]" || missing="$missing $v"
  done
  [ -z "$missing" ] || die "missing in $ENV_FILE:$missing  (see references/env-file.md)"
}

# env_set KEY VALUE: update or append KEY=VALUE in the env file (mode 600). Value never echoed.
env_set() {
  local key="$1" val="$2" tmp
  [ -f "$ENV_FILE" ] || { : > "$ENV_FILE"; chmod 600 "$ENV_FILE"; }
  tmp="$(mktemp)"
  K8S_OTEL_V="$val" awk -v k="$key" 'BEGIN{d=0} index($0, k "=")==1 {print k "=" ENVIRON["K8S_OTEL_V"]; d=1; next} {print} END{if(!d) print k "=" ENVIRON["K8S_OTEL_V"]}' "$ENV_FILE" > "$tmp"
  cat "$tmp" > "$ENV_FILE"; rm -f "$tmp"; chmod 600 "$ENV_FILE"
}

# env_is_ignored: true when the env file is ignored by git, or we are not in a git repo.
env_is_ignored() {
  git rev-parse --is-inside-work-tree >/dev/null 2>&1 || return 0
  git check-ignore -q "$ENV_FILE" 2>/dev/null
}

# slug: lower-case DNS-safe label
slug() {
  printf '%s' "$1" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//'
}

# ---------------------------------------------------------------- tools and cluster safety
need() {
  command -v "$1" >/dev/null 2>&1 || die "'$1' is not installed. Run scripts/preflight.sh for install hints."
}

# require_context: KUBE_CONTEXT must exist and be a kind context.
require_context() {
  need kubectl
  [ -n "${KUBE_CONTEXT:-}" ] || {
    err "KUBE_CONTEXT is not set. Available kind contexts:"
    kubectl config get-contexts -o name 2>/dev/null | grep '^kind-' | sed 's/^/      /' >&2 || true
    die "Set KUBE_CONTEXT in $ENV_FILE (scripts never use the kubeconfig's current context)."
  }
  kubectl config get-contexts -o name 2>/dev/null | grep -qx -- "$KUBE_CONTEXT" || die "kube context '$KUBE_CONTEXT' not found"
  case "$KUBE_CONTEXT" in
    kind-*) ;;
    *) [ "${ALLOW_NON_KIND:-0}" = "1" ] || die "refusing to use context '$KUBE_CONTEXT': it is not a kind cluster. (ALLOW_NON_KIND=1 overrides; do that only on purpose.)" ;;
  esac
}

kctl() { kubectl --context "$KUBE_CONTEXT" "$@"; }
hctl() { helm --kube-context "$KUBE_CONTEXT" "$@"; }

# ckey NAME: state key scoped to the current cluster ("<context>/<name>"), so several clusters can coexist
ckey() { printf '%s/%s' "${KUBE_CONTEXT:-}" "$1"; }

# ---------------------------------------------------------------- state (what the skill created)
# Lines: type|name|detail|timestamp   (types: kind-cluster, helm-release, secret, namespace, workloads, package)
state_init() {
  mkdir -p "$STATE_DIR"
  [ -f "$STATE_DIR/.gitignore" ] || printf '*\n' > "$STATE_DIR/.gitignore"
}

state_add() {
  [ "$DRY_RUN" = "1" ] && return 0
  state_init
  # replace an identical type|name entry
  state_remove "$1" "$2"
  printf '%s|%s|%s|%s\n' "$1" "$2" "${3:-}" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$STATE_FILE"
}

state_remove() {
  [ -f "$STATE_FILE" ] || return 0
  local tmp
  tmp="$(mktemp)"
  awk -F'|' -v t="$1" -v n="$2" '!($1==t && $2==n)' "$STATE_FILE" > "$tmp"
  cat "$tmp" > "$STATE_FILE"; rm -f "$tmp"
}

state_has() {
  [ -f "$STATE_FILE" ] && awk -F'|' -v t="$1" -v n="$2" '$1==t && $2==n {f=1} END{exit !f}' "$STATE_FILE"
}

# common flag parsing helper: sets DRY_RUN=1 when --dry-run is present among the args
parse_common_flags() {
  local a
  for a in "$@"; do
    case "$a" in --dry-run) DRY_RUN=1 ;; esac
  done
  export DRY_RUN
}
