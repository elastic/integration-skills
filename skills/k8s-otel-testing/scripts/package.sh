#!/usr/bin/env bash
# package.sh - install a patched version of a content package (default: kubernetes_otel) on Elastic Cloud
# as a renamed, test-tagged copy, so it never collides with the registry package.
#
# Usage:
#   package.sh prepare   [--src DIR]             make the renamed copy in .k8s-otel-test/package-copy
#   package.sh install   [--src DIR] [--dry-run] prepare + elastic-package build + install (replaces an earlier copy)
#   package.sh check     [--src DIR] [--since 1h] [--dashboard TEXT]   run every panel query on live data (no install needed)
#   package.sh status                            Fleet status of the copy and the dashboards it installed
#   package.sh uninstall --yes                   remove the copy (never the registry package)
#
# --src defaults to $INTEGRATIONS_REPO/packages/$PACKAGE_NAME. The copy is named <package>_<tag>
# (for example kubernetes_otel_k8s_otel_test). Needs KIBANA_URL and ELASTIC_API_KEY (ELASTICSEARCH_URL is
# derived from KIBANA_URL when empty) and an elastic-package new enough for the package.
set -euo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

CMD="${1:-}"; [ $# -gt 0 ] && shift
SRC=""; YES=0; CHECK=()
while [ $# -gt 0 ]; do
  case "$1" in
    --src) SRC="${2:-}"; shift 2 ;;
    --since|--dashboard) CHECK+=("$1" "${2:-}"); shift 2 ;;
    --yes) YES=1; shift ;;
    --cluster) shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

load_env
TAG_US="$(slug "$TEST_TAG" | tr '-' '_')"
NEW_NAME="${PACKAGE_NAME}_${TAG_US}"
WORK="$STATE_DIR/package-copy"
API=(python3 -I "$SCRIPTS_DIR/elastic_api.py")

if [ -z "$SRC" ]; then
  [ -n "${INTEGRATIONS_REPO:-}" ] || die "set INTEGRATIONS_REPO in $ENV_FILE (path to a checkout of elastic/integrations) or pass --src DIR"
  SRC="$INTEGRATIONS_REPO/packages/$PACKAGE_NAME"
fi

prepare() {
  [ -f "$SRC/manifest.yml" ] || die "no package at $SRC"
  state_init
  step "Making a renamed copy of $(basename "$SRC") as $NEW_NAME"
  note "source: $SRC"
  out="$(python3 -I "$SCRIPTS_DIR/package_copy.py" --src "$SRC" --tag "$TEST_TAG" --out "$WORK")"
  PKG_DIR="$(printf '%s\n' "$out" | sed -n 's/^dir=//p')"
  PKG_VERSION="$(printf '%s\n' "$out" | sed -n 's/^version=//p')"
  [ -d "$PKG_DIR" ] || die "package_copy.py did not produce a package directory"
  ok "copy ready: $PKG_DIR (version $PKG_VERSION)"
  kb="$(grep -E '^  *version:' "$SRC/manifest.yml" | head -1 | tr -d ' "' | sed 's/version://' || true)"
  [ -n "$kb" ] && note "this package declares Kibana $kb: the target stack must be at least that version"
}

# run elastic-package, keep the full log in a file, show only what matters
ep() { # args... ; sets EP_LOG
  EP_LOG="$STATE_DIR/elastic-package.log"
  set +e
  ( cd "$PKG_DIR" && "$@" ) >"$EP_LOG" 2>&1
  EP_RC=$?
  set -e
}

old_version_hint() {
  if grep -Eq 'is not allowed in folder|must be one of the following|unknown (field|asset)' "$EP_LOG"; then
    err "elastic-package does not understand this package's assets, so it is probably too old: $(elastic-package version 2>/dev/null | head -1)"
    note "install a current one:  go install github.com/elastic/elastic-package@latest   (needs Go; make sure \$(go env GOPATH)/bin is first on PATH)"
    note "see references/troubleshooting.md, 'elastic-package build fails'"
  fi
}

case "$CMD" in
  prepare)
    prepare
    ;;

  install)
    need elastic-package; need git
    require_vars KIBANA_URL ELASTIC_API_KEY
    ES_URL="${ELASTICSEARCH_URL:-$(printf '%s' "$KIBANA_URL" | sed 's/\.kb\./.es./')}"
    prepare

    step "Building the copy with elastic-package ($(elastic-package version 2>/dev/null | head -1 | cut -c1-40))"
    ep elastic-package build
    if [ "$EP_RC" -ne 0 ]; then
      redact < "$EP_LOG" | grep -v DEBUG | tail -15 | sed 's/^/    /'
      old_version_hint
      die "elastic-package build failed (full log: $EP_LOG)"
    fi
    ok "build passed"; grep -E 'Skipped errors|SVR[0-9]+' "$EP_LOG" | head -2 | cut -c1-200 | sed 's/^/    /' || true

    if [ "$DRY_RUN" = 1 ]; then note "[dry-run] would uninstall an earlier copy and run: elastic-package install -v  (KIBANA=$KIBANA_URL)"; exit 0; fi

    if "${API[@]}" package-status "$NEW_NAME" >/dev/null 2>&1; then
      step "An earlier copy of $NEW_NAME is installed: removing it first (Fleet cannot reinstall the same version over itself)"
      "${API[@]}" package-uninstall "$NEW_NAME"
    fi

    step "Installing $NEW_NAME $PKG_VERSION into Kibana ($KIBANA_URL)"
    attempt=1
    while :; do
      export ELASTIC_PACKAGE_KIBANA_HOST="$KIBANA_URL" ELASTIC_PACKAGE_ELASTICSEARCH_HOST="$ES_URL" ELASTIC_PACKAGE_ELASTICSEARCH_API_KEY="$ELASTIC_API_KEY"
      ep elastic-package install -v
      if [ "$EP_RC" -eq 0 ]; then break; fi
      # serverless sometimes answers a transient 401 on writes: retry a few times
      if grep -q 'status code = 401' "$EP_LOG" && [ "$attempt" -lt 5 ]; then
        warn "transient 401 from Kibana (attempt $attempt/5), retrying"; attempt=$((attempt + 1)); sleep 3; continue
      fi
      redact < "$EP_LOG" | grep -v DEBUG | tail -8 | cut -c1-300 | sed 's/^/    /'
      if grep -q 'already exists in the package registry' "$EP_LOG"; then err "the package name still collides with the registry: is TEST_TAG empty?"; fi
      die "elastic-package install failed (full log: $EP_LOG)"
    done
    state_add package "$NEW_NAME" "$PKG_VERSION"
    ok "installed"
    "${API[@]}" package-status "$NEW_NAME"
    say ""
    "${API[@]}" dashboards "$NEW_NAME" || true
    ;;

  check)
    [ -f "$SRC/manifest.yml" ] || die "no package at $SRC (set INTEGRATIONS_REPO or pass --src DIR)"
    require_vars KIBANA_URL ELASTIC_API_KEY
    step "Running every dashboard panel's ES|QL query against live data (source: $SRC)"
    "${API[@]}" dashboard-check --src "$SRC" ${CHECK[@]+"${CHECK[@]}"}
    ;;

  status)
    require_vars KIBANA_URL ELASTIC_API_KEY
    step "Package $NEW_NAME"
    "${API[@]}" package-status "$NEW_NAME" || true
    "${API[@]}" dashboards "$NEW_NAME" || true
    ;;

  uninstall)
    require_vars KIBANA_URL ELASTIC_API_KEY
    [ "$YES" = 1 ] || die "pass --yes once the user has confirmed removing $NEW_NAME"
    step "Uninstalling $NEW_NAME"
    "${API[@]}" package-uninstall "$NEW_NAME"
    state_remove package "$NEW_NAME"
    ;;

  ""|-h|--help) sed -n '2,14p' "$0" ;;
  *) die "unknown command: $CMD (use prepare, install, status or uninstall)" ;;
esac
