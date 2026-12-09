#!/usr/bin/env python3
"""elastic_api.py - small Kibana / Fleet / Elasticsearch helper for the k8s-otel-testing skill.

Python 3.8+, standard library only. Reads KIBANA_URL, ELASTICSEARCH_URL, ELASTIC_API_KEY from the
environment or from the .env file (K8S_OTEL_ENV_FILE, default ./.env). The API key is never printed.

Commands
  ping                         check Kibana + Elasticsearch endpoints and the API key, show versions
  version                      print the Kibana version number
  data [--since 10m] [--wait S]   are the collectors' metrics arriving? (kubeletstats + k8scluster receivers)
  pods --namespace NS          latest phase / restarts of the pods in a namespace (from the collected data)
  esql "<query>" [--json]      run an ES|QL query and print the result
  package-status NAME          Fleet status of a package
  package-uninstall NAME [VERSION] [--force]   uninstall a package (only test-tagged copies unless --force)
  dashboard-check --src DIR    run every dashboard panel's ES|QL query against live data; report empty/failing panels
  dashboards NAME              list the dashboards a package installed, with Kibana links
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


# ---------------------------------------------------------------- config
def load_env_file(path):
    vals = {}
    if not os.path.isfile(path):
        return vals
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            if line.startswith("export "):
                line = line[len("export "):]
            k, v = line.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            vals[k.strip()] = v
    return vals


class Cfg:
    def __init__(self):
        file_vals = load_env_file(os.environ.get("K8S_OTEL_ENV_FILE", ".env"))

        def get(name, default=""):
            return os.environ.get(name) or file_vals.get(name) or default

        self.kibana = get("KIBANA_URL").rstrip("/")
        self.es = get("ELASTICSEARCH_URL").rstrip("/")
        self.key = get("ELASTIC_API_KEY")
        self.tag = get("TEST_TAG", "k8s-otel-test")
        self.derived_es = False
        if not self.es and ".kb." in self.kibana:
            self.es = self.kibana.replace(".kb.", ".es.", 1)
            self.derived_es = True


def mask(text, cfg):
    if cfg.key and len(cfg.key) >= 8:
        text = text.replace(cfg.key, "****")
    return re.sub(r"(ApiKey )[A-Za-z0-9+/=_-]{8,}", r"\1****", text)


def die(msg, code=1):
    print("  ✗ " + msg, file=sys.stderr)
    sys.exit(code)


# ---------------------------------------------------------------- http
class HttpError(Exception):
    def __init__(self, status, body):
        super().__init__("HTTP %s" % status)
        self.status = status
        self.body = body


def http(cfg, method, url, body=None, kibana=False, timeout=60, retries_401=5):
    headers = {"Authorization": "ApiKey " + cfg.key, "Content-Type": "application/json"}
    if kibana:
        headers["kbn-xsrf"] = "true"
        headers["elastic-api-version"] = "2023-10-31"
    data = None if body is None else json.dumps(body).encode()
    last = None
    for attempt in range(retries_401 + 1):
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                try:
                    return json.loads(raw) if raw.strip() else {}
                except ValueError:
                    return {"_raw": raw}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "replace")
            last = HttpError(e.code, mask(raw, cfg)[:600])
            # Serverless write calls sometimes answer 401 for a valid key: retry before giving up.
            if e.code == 401 and attempt < retries_401:
                time.sleep(3)
                continue
            raise last
        except urllib.error.URLError as e:
            die("cannot reach %s: %s" % (url.split("/", 3)[2], e.reason))
    raise last


def need(cfg, kibana=False, es=False):
    missing = []
    if not cfg.key:
        missing.append("ELASTIC_API_KEY")
    if kibana and not cfg.kibana:
        missing.append("KIBANA_URL")
    if es and not cfg.es:
        missing.append("ELASTICSEARCH_URL (or KIBANA_URL to derive it)")
    if missing:
        die("missing in .env: " + ", ".join(missing) + "  (see references/env-file.md)")


def friendly(e, what):
    if e.status == 401:
        return "%s: 401, the API key was rejected (wrong key, expired, or for another deployment)" % what
    if e.status == 403:
        return "%s: 403, the API key is valid but lacks the privileges for this call" % what
    if e.status == 404:
        return "%s: 404, wrong URL? %s" % (what, e.body[:120])
    return "%s: HTTP %s %s" % (what, e.status, e.body[:200])


# ---------------------------------------------------------------- ES|QL
def esql(cfg, query, timeout=90, params=None):
    body = {"query": query}
    if params:
        body["params"] = params
    return http(cfg, "POST", cfg.es + "/_query?format=json", body, timeout=timeout)


def rows(result):
    cols = [c["name"] for c in result.get("columns", [])]
    return cols, result.get("values", [])


def print_table(cols, vals):
    if not cols:
        print("  (no columns)")
        return
    cells = [[("" if v is None else str(v)) for v in r] for r in vals]
    widths = [max([len(c)] + [len(r[i]) for r in cells]) for i, c in enumerate(cols)]
    print("  " + "  ".join(c.ljust(widths[i]) for i, c in enumerate(cols)))
    print("  " + "  ".join("-" * w for w in widths))
    for r in cells:
        print("  " + "  ".join(r[i].ljust(widths[i]) for i in range(len(cols))))
    if not cells:
        print("  (no rows)")


# ---------------------------------------------------------------- commands
def cmd_ping(cfg, args):
    need(cfg, kibana=True, es=True)
    ok = True
    try:
        st = http(cfg, "GET", cfg.kibana + "/api/status", kibana=True)
        ver = (st.get("version") or {}).get("number", "?")
        flavor = (st.get("version") or {}).get("build_flavor") or st.get("build_flavor")
        print("  ✓ Kibana %s reachable%s" % (ver, " (build flavor: %s)" % flavor if flavor else ""))
    except HttpError as e:
        ok = False
        print("  ✗ " + friendly(e, "Kibana /api/status"), file=sys.stderr)
    if cfg.derived_es:
        print("  · ELASTICSEARCH_URL not set: using %s (derived from KIBANA_URL)" % cfg.es)
    try:
        who = http(cfg, "GET", cfg.es + "/_security/_authenticate")
        print("  ✓ Elasticsearch API reachable, authenticated as %s (%s)" % (who.get("username", "?"), who.get("authentication_type", "?")))
    except HttpError as e:
        ok = False
        if e.status == 404 and "404 page not found" in e.body:
            print("  ✗ this looks like the OTLP ingest proxy, not the Elasticsearch API. Use the '.es.' address of the deployment for ELASTICSEARCH_URL.", file=sys.stderr)
        else:
            print("  ✗ " + friendly(e, "Elasticsearch /_security/_authenticate"), file=sys.stderr)
    return 0 if ok else 1


def cmd_version(cfg, args):
    need(cfg, kibana=True)
    st = http(cfg, "GET", cfg.kibana + "/api/status", kibana=True)
    print((st.get("version") or {}).get("number", "unknown"))
    return 0


DATASETS = [
    ("kubeletstats receiver", "metrics-kubeletstatsreceiver.otel-*",
     "nodes = COUNT_DISTINCT(k8s.node.name), pods = COUNT_DISTINCT(k8s.pod.name)"),
    ("k8scluster receiver", "metrics-k8sclusterreceiver.otel-*",
     "namespaces = COUNT_DISTINCT(k8s.namespace.name), pods = COUNT_DISTINCT(k8s.pod.name)"),
]


NAME_RE = r"[A-Za-z0-9]([-A-Za-z0-9_.]*[A-Za-z0-9])?"


def cluster_filter(cluster):
    if not cluster:
        return ""
    if not re.fullmatch(NAME_RE, cluster):
        die("--cluster must be a plain cluster name")
    return ' AND k8s.cluster.name == "%s"' % cluster


def dataset_stats(cfg, index, extra, since, cluster=None):
    q = ('SET unmapped_fields = "nullify"; FROM %s | WHERE @timestamp > NOW() - %s%s '
         '| STATS docs = COUNT(*), latest = MAX(@timestamp), %s' % (index, since, cluster_filter(cluster), extra))
    try:
        cols, vals = rows(esql(cfg, q))
    except HttpError as e:
        if e.status == 400 and ("Unknown index" in e.body or "index_not_found" in e.body):
            return None  # nothing indexed yet
        raise
    if not vals:
        return None
    rec = dict(zip(cols, vals[0]))
    return rec if rec.get("docs") else None


def parse_window(text):
    m = re.fullmatch(r"(\d+)\s*([smh])", text.strip())
    if not m:
        die("--since must look like 90s, 10m or 2h")
    unit = {"s": "seconds", "m": "minutes", "h": "hours"}[m.group(2)]
    return "%s %s" % (m.group(1), unit)


def cmd_data(cfg, args):
    need(cfg, es=True)
    since = parse_window(args.since)
    start = time.time()
    while True:
        try:
            res = [dataset_stats(cfg, idx, extra, since, args.cluster) for _, idx, extra in DATASETS]
        except HttpError as e:
            die(friendly(e, "Elasticsearch query"))
        elapsed = int(time.time() - start)
        line = " | ".join("%s: %s" % (name.split()[0], ("%d docs" % r["docs"]) if r else "no data yet")
                          for (name, _, _), r in zip(DATASETS, res))
        print("  [%3ds] %s" % (elapsed, line), flush=True)
        if all(res):
            break
        if elapsed >= args.wait:
            print("", file=sys.stderr)
            die("no data from: %s within %ds. Check collector logs and the OTLP endpoint/key "
                "(references/troubleshooting.md, 'No data in Elasticsearch')." %
                (", ".join(n for (n, _, _), r in zip(DATASETS, res) if not r), args.wait), code=2)
        time.sleep(10)
    print()
    cols = ["source", "docs", "latest sample", "entities"]
    out = []
    for (name, _, _), r in zip(DATASETS, res):
        ents = ", ".join("%s %s" % (r[k], k) for k in r if k not in ("docs", "latest"))
        out.append([name, r["docs"], r["latest"], ents])
    print_table(cols, out)
    try:
        c, v = rows(esql(cfg, 'SET unmapped_fields = "nullify"; FROM metrics-k8sclusterreceiver.otel-* '
                              '| WHERE @timestamp > NOW() - %s | STATS docs = COUNT(*) BY k8s.cluster.name' % since))
        names = [str(x[1]) for x in v]
        print("\n  cluster name(s) in the data: %s" % (", ".join(names) if names else "(none)"))
        if any(n in ("None", "unknown_k8s_cluster") for n in names):
            print("  · 'unknown_k8s_cluster' / none means the collector did not set k8s.cluster.name; dashboards group by it (references/troubleshooting.md).")
    except HttpError:
        pass
    return 0


PHASES = {1: "Pending", 2: "Running", 3: "Succeeded", 4: "Failed", 5: "Unknown"}


def cmd_pods(cfg, args):
    need(cfg, es=True)
    ns = args.namespace
    if not re.fullmatch(r"[a-z0-9]([-a-z0-9]*[a-z0-9])?", ns):
        die("namespace must be a valid Kubernetes name")
    q = ('SET unmapped_fields = "nullify"; FROM metrics-k8sclusterreceiver.otel-* '
         '| WHERE @timestamp > NOW() - 15 minutes AND k8s.namespace.name == "%s" AND k8s.pod.name IS NOT NULL%s '
         '| STATS phase = LAST(k8s.pod.phase, @timestamp) WHERE k8s.pod.phase IS NOT NULL, restarts = MAX(k8s.container.restarts), last_seen = MAX(@timestamp) '
         'BY k8s.pod.name | WHERE phase IS NOT NULL | SORT k8s.pod.name | LIMIT 200' % (ns, cluster_filter(args.cluster)))
    try:
        cols, vals = rows(esql(cfg, q))
    except HttpError as e:
        die(friendly(e, "Elasticsearch query"))
    table = []
    for r in vals:
        rec = dict(zip(cols, r))
        ph = rec.get("phase")
        label = PHASES.get(int(ph), str(ph)) if ph is not None else "(no phase yet)"
        table.append([rec.get("k8s.pod.name"), label, rec.get("restarts") if rec.get("restarts") is not None else "", rec.get("last_seen")])
    print_table(["pod", "phase (from data)", "restarts", "last seen"], table)
    return 0


# ---------------------------------------------------------------- dashboard-check
def panel_queries(path):
    """[(panel label, ES|QL)] for one dashboard JSON file (works on the package source, no install needed)."""
    d = json.load(open(path, encoding="utf-8"))
    attrs = d.get("attributes", {})
    panels = attrs.get("panelsJSON", [])
    if isinstance(panels, str):
        panels = json.loads(panels)
    out = []

    def walk(o, found):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "esql" and isinstance(v, str):
                    found.append(v)
                else:
                    walk(v, found)
        elif isinstance(o, list):
            for v in o:
                walk(v, found)

    for p in panels:
        found = []
        walk(p, found)
        if not found:
            continue
        cfg = p.get("embeddableConfig", {}) or {}
        label = (cfg.get("title") or (cfg.get("attributes") or {}).get("title")
                 or (cfg.get("description") or "")[:50] or str(p.get("panelIndex")))
        for q in dict.fromkeys(found):
            out.append((label, q))
    return attrs.get("title", os.path.basename(path)), out


def cmd_dashboard_check(cfg, args):
    import concurrent.futures
    import datetime
    import glob
    need(cfg, es=True)
    files = sorted(glob.glob(os.path.join(args.src, "kibana", "dashboard", "*.json")))
    if not files:
        die("no dashboards under %s/kibana/dashboard" % args.src)
    since = parse_window(args.since).split()
    delta = datetime.timedelta(**{since[1]: int(since[0])})
    now = datetime.datetime.now(datetime.timezone.utc)
    params = [{"_tstart": (now - delta).strftime("%Y-%m-%dT%H:%M:%S.000Z")}, {"_tend": now.strftime("%Y-%m-%dT%H:%M:%S.000Z")}]

    def run(item):
        title, label, q = item
        try:
            res = esql(cfg, q, params=params)
        except HttpError as e:
            m = re.search(r'"reason"\s*:\s*"([^"]{0,220})', e.body or "")
            return ("error", (m.group(1) if m else "HTTP %s" % e.status).replace("\\n", " "))
        cols, vals = rows(res)
        if not vals or all(v is None for r in vals for v in r):
            return ("empty", "no rows" if not vals else "all values are null")
        return ("ok", "%d row(s)" % len(vals))

    work = []
    for f in files:
        title, qs = panel_queries(f)
        if args.dashboard and args.dashboard.lower() not in title.lower():
            continue
        work += [(title, label, q) for label, q in qs]
    if not work:
        die("no panel queries matched")
    print("  running %d panel queries against the last %s ..." % (len(work), args.since), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(run, work))
    by = {}
    for (title, label, q), (status, why) in zip(work, results):
        by.setdefault(title, []).append((label, status, why))
    errors = 0
    print()
    for title, items in by.items():
        c = {"ok": 0, "empty": 0, "error": 0}
        for _, st, _ in items:
            c[st] += 1
        mark = "✗" if c["error"] else ("!" if c["empty"] else "✓")
        print("  %s %-52s ok %-3d empty %-3d errors %d" % (mark, title[:52], c["ok"], c["empty"], c["error"]))
        for label, st, why in items:
            if st != "ok":
                print("      %-5s %s: %s" % (st, label[:55], why[:150]))
        errors += c["error"]
    tot = {k: sum(1 for r in results if r[0] == k) for k in ("ok", "empty", "error")}
    print("\n  total: %d ok, %d empty, %d error" % (tot["ok"], tot["empty"], tot["error"]))
    print("  · 'empty' means the query ran but returned nothing for the last %s: expected for panels that need a scenario you have not created "
          "(for example restarts, Pending pods, jobs); 'error' means the query itself is invalid on this stack." % args.since)
    return 1 if errors else 0


def cmd_esql(cfg, args):
    need(cfg, es=True)
    try:
        res = esql(cfg, args.query)
    except HttpError as e:
        die(friendly(e, "ES|QL") + "\n" + e.body)
    if args.json:
        print(json.dumps(res, indent=2))
    else:
        print_table(*rows(res))
    return 0


def package_info(cfg, name):
    try:
        return http(cfg, "GET", "%s/api/fleet/epm/packages/%s" % (cfg.kibana, name), kibana=True).get("item", {})
    except HttpError as e:
        if e.status == 404:
            return None
        die(friendly(e, "Fleet package lookup"))


def cmd_package_status(cfg, args):
    need(cfg, kibana=True)
    item = package_info(cfg, args.name)
    if item is None:
        print("  %s: not found in Fleet" % args.name)
        return 1
    info = item.get("installationInfo") or {}
    print("  %s: %s, version %s, source %s" % (args.name, item.get("status", "?"), info.get("version") or item.get("version", "?"), info.get("install_source", "-")))
    return 0 if item.get("status") == "installed" else 1


def cmd_package_uninstall(cfg, args):
    need(cfg, kibana=True)
    slug = re.sub(r"[^a-z0-9]+", "_", cfg.tag.lower()).strip("_")
    if not args.force and not args.name.endswith("_" + slug):
        die("refusing to uninstall '%s': it does not end with the test tag '_%s'. This command only removes copies made by the skill "
            "(use --force only if the user explicitly asks)." % (args.name, slug))
    item = package_info(cfg, args.name)
    if item is None or item.get("status") != "installed":
        print("  %s is not installed, nothing to do" % args.name)
        return 0
    version = args.version or (item.get("installationInfo") or {}).get("version") or item.get("version")
    try:
        http(cfg, "DELETE", "%s/api/fleet/epm/packages/%s/%s" % (cfg.kibana, args.name, version), kibana=True, timeout=180)
    except HttpError as e:
        die(friendly(e, "Fleet uninstall"))
    print("  ✓ uninstalled %s %s" % (args.name, version))
    return 0


def cmd_dashboards(cfg, args):
    need(cfg, kibana=True)
    item = package_info(cfg, args.name)
    if item is None:
        die("%s is not installed" % args.name)
    assets = (item.get("installationInfo") or {}).get("installed_kibana") or []
    ids = [a["id"] for a in assets if a.get("type") == "dashboard"]
    if not ids:
        print("  no dashboards listed for %s (is it installed?)" % args.name)
        return 1
    rows_out = []
    for i in ids:
        try:
            d = http(cfg, "GET", "%s/api/dashboards/%s" % (cfg.kibana, i), kibana=True)
            title = (d.get("data") or d).get("title", i)
        except HttpError:
            title = i
        rows_out.append([title, "%s/app/dashboards#/view/%s" % (cfg.kibana, i)])
    rows_out.sort()
    print_table(["dashboard", "link"], rows_out)
    print("\n  list view: %s/app/dashboards#/list?s=%s" % (cfg.kibana, urllib.parse.quote(cfg.tag)))
    return 0


# ---------------------------------------------------------------- main
def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ping").set_defaults(fn=cmd_ping)
    sub.add_parser("version").set_defaults(fn=cmd_version)
    d = sub.add_parser("data")
    d.add_argument("--since", default="10m")
    d.add_argument("--cluster", help="only count data with this k8s.cluster.name")
    d.add_argument("--wait", type=int, default=0, help="keep polling for up to this many seconds")
    d.set_defaults(fn=cmd_data)
    po = sub.add_parser("pods")
    po.add_argument("--namespace", required=True)
    po.add_argument("--cluster", help="only this k8s.cluster.name")
    po.set_defaults(fn=cmd_pods)
    dc = sub.add_parser("dashboard-check")
    dc.add_argument("--src", required=True, help="package directory (reads kibana/dashboard/*.json)")
    dc.add_argument("--since", default="1h", help="time range used for ?_tstart/?_tend (default 1h)")
    dc.add_argument("--dashboard", help="only dashboards whose title contains this text")
    dc.set_defaults(fn=cmd_dashboard_check)

    e = sub.add_parser("esql")
    e.add_argument("query")
    e.add_argument("--json", action="store_true")
    e.set_defaults(fn=cmd_esql)
    ps = sub.add_parser("package-status")
    ps.add_argument("name")
    ps.set_defaults(fn=cmd_package_status)
    pu = sub.add_parser("package-uninstall")
    pu.add_argument("name")
    pu.add_argument("version", nargs="?")
    pu.add_argument("--force", action="store_true")
    pu.set_defaults(fn=cmd_package_uninstall)
    da = sub.add_parser("dashboards")
    da.add_argument("name")
    da.set_defaults(fn=cmd_dashboards)
    args = p.parse_args()
    cfg = Cfg()
    sys.exit(args.fn(cfg, args))


if __name__ == "__main__":
    main()
