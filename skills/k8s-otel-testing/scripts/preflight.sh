#!/usr/bin/env bash
# preflight.sh - report what is installed and what is running. NEVER installs or changes anything.
#
# Usage: preflight.sh [--for cluster|package|all]
#
# Output is one line per check, easy to read for people and for the agent:
#   ok       <tool>  <version>
#   missing  <tool>  <how to install>
# followed by kube contexts, kind clusters and a summary line "missing_required=N".
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

FOR="all"
while [ $# -gt 0 ]; do
  case "$1" in
    --for) FOR="${2:-all}"; shift 2 ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

load_env
OS="$(uname -s)"
MISSING=0

hint() { # tool -> install hint for this OS
  case "$OS:$1" in
    Darwin:docker)  echo "install Docker Desktop (https://docs.docker.com/desktop/) or: brew install --cask docker" ;;
    Darwin:kind)    echo "brew install kind" ;;
    Darwin:kubectl) echo "brew install kubectl" ;;
    Darwin:helm)    echo "brew install helm" ;;
    Darwin:go)      echo "brew install go" ;;
    Darwin:git)     echo "xcode-select --install" ;;
    Linux:docker)   echo "https://docs.docker.com/engine/install/" ;;
    Linux:kind)     echo "https://kind.sigs.k8s.io/docs/user/quick-start/#installation" ;;
    Linux:kubectl)  echo "https://kubernetes.io/docs/tasks/tools/" ;;
    Linux:helm)     echo "https://helm.sh/docs/intro/install/" ;;
    Linux:go)       echo "https://go.dev/dl/" ;;
    *:elastic-package) echo "go install github.com/elastic/elastic-package@latest   (needs Go; \$(go env GOPATH)/bin must be on PATH)" ;;
    *:python3)      echo "install Python 3.8+ (https://www.python.org/downloads/)" ;;
    *)              echo "see the tool's install docs" ;;
  esac
}

check() { # tool required(yes|no) version-command...
  local tool="$1" required="$2"; shift 2
  if command -v "$tool" >/dev/null 2>&1; then
    local ver
    ver="$("$@" 2>/dev/null | head -1 | tr -s ' ' | cut -c1-70 || true)"
    printf 'ok       %-16s %s\n' "$tool" "$ver"
  else
    printf 'missing  %-16s %s%s\n' "$tool" "$(hint "$tool")" "$([ "$required" = yes ] && echo '' || echo '   (optional)')"
    [ "$required" = yes ] && MISSING=$((MISSING + 1))
  fi
}

step "Tools ($OS)"
check python3 yes python3 --version
check curl    yes curl --version
check git     yes git --version
if [ "$FOR" = "cluster" ] || [ "$FOR" = "all" ]; then
  check docker  yes docker --version
  check kind    yes kind version
  check kubectl yes kubectl version --client
  check helm    yes helm version --short
fi
if [ "$FOR" = "package" ] || [ "$FOR" = "all" ]; then
  check go              no  go version
  check elastic-package yes elastic-package version
  if command -v elastic-package >/dev/null 2>&1; then
    note "elastic-package must understand the package's asset types. v0.128.0 or newer was needed for kubernetes_otel 3.x;"
    note "an older one fails 'build' with 'not allowed in folder' / 'must be one of the following' errors (see references/troubleshooting.md)."
  fi
fi

if [ "$FOR" = "cluster" ] || [ "$FOR" = "all" ]; then
  step "Docker"
  if command -v docker >/dev/null 2>&1; then
    if docker info >/dev/null 2>&1; then
      mem="$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)"
      cpus="$(docker info --format '{{.NCPU}}' 2>/dev/null || echo 0)"
      gb=$(( mem / 1024 / 1024 / 1024 ))
      ok "docker is running (${cpus} CPUs, about ${gb} GB for containers)"
      [ "$gb" -lt 6 ] && warn "less than 6 GB: a 3-node kind cluster plus the collectors may be tight; consider a 1-node cluster or more memory in Docker settings"
    else
      err "docker is installed but not running (start Docker Desktop / the docker service)"
      MISSING=$((MISSING + 1))
    fi
  fi

  step "kind clusters and kube contexts"
  if command -v kind >/dev/null 2>&1; then
    clusters="$(kind get clusters 2>/dev/null || true)"
    if [ -n "$clusters" ]; then printf '%s\n' "$clusters" | sed 's/^/  kind cluster: /'; else say "  no kind clusters found"; fi
  fi
  if command -v kubectl >/dev/null 2>&1; then
    all="$(kubectl config get-contexts -o name 2>/dev/null || true)"
    kinds="$(printf '%s\n' "$all" | grep '^kind-' || true)"
    others="$(printf '%s\n' "$all" | grep -v '^kind-' | grep -c . || true)"
    [ -n "$kinds" ] && printf '%s\n' "$kinds" | sed 's/^/  usable context: /'
    [ "${others:-0}" -gt 0 ] && warn "$others non-kind context(s) in your kubeconfig (cloud clusters?). These scripts will never use them."
    note "current kubectl context: $(kubectl config current-context 2>/dev/null || echo '<none>')  (scripts ignore it and use KUBE_CONTEXT=${KUBE_CONTEXT:-<unset>})"
  fi
fi

step "Configuration (names only, values are never shown)"
if [ -f "$ENV_FILE" ]; then
  ok "$ENV_FILE exists (mode $(file_mode "$ENV_FILE"))"
  env_is_ignored && ok "$ENV_FILE is ignored by git (or this is not a git repo)" || warn "$ENV_FILE is NOT git-ignored: run  echo '$ENV_FILE' >> .git/info/exclude"
  for v in KIBANA_URL ELASTICSEARCH_URL ELASTIC_API_KEY ELASTIC_OTLP_ENDPOINT ELASTIC_OTLP_API_KEY STACK_VERSION KUBE_CONTEXT INTEGRATIONS_REPO; do
    eval "val=\${$v:-}"
    if [ -n "$val" ]; then printf '  set      %s\n' "$v"; else printf '  unset    %s\n' "$v"; fi
  done
else
  warn "$ENV_FILE not found. Copy $ASSETS_DIR/env.example to $ENV_FILE and fill it in (references/env-file.md)."
fi

printf '\nmissing_required=%s\n' "$MISSING"
