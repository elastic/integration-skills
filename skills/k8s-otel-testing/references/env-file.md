# The `.env` file

**Fill it in a different tab.** Keep the chat open and edit `.env` in a second terminal tab or editor (`code .env`, `open -e .env`, `nano .env`). The agent guides you variable by variable, but never sees the values; it only checks which names are set. Write lines as `NAME=value`, no quotes or spaces around `=`.

Copy `assets/env.example` to `.env` in the directory you run the scripts from, `chmod 600 .env`, and fill it in. `.env` must be git-ignored (`git check-ignore .env`; if not, add it to `.git/info/exclude`). The agent never prints it.

| Variable | Needed for | Where to get it |
|----------|-----------|-----------------|
| `KIBANA_URL` | package install, API checks | Elastic Cloud console, deployment or project, "Kibana" endpoint (`https://<id>.kb.<region>.<provider>.elastic-cloud.com`) |
| `ELASTICSEARCH_URL` | data checks, elastic-package | The Elasticsearch API endpoint (`.es.` host). Leave empty to derive it from `KIBANA_URL`. The `.ingest.` address is the OTLP intake, **not** the Elasticsearch API |
| `ELASTIC_API_KEY` | Kibana + ES APIs | Kibana > Stack Management > API keys, with privileges to install packages and read `metrics-*` |
| `ELASTIC_OTLP_ENDPOINT`, `ELASTIC_OTLP_API_KEY` | collector | The onboarding flow (Kibana > Add data > Kubernetes - OpenTelemetry). Easiest: save the whole command into `onboarding.txt` (git-ignored) and run `python3 scripts/parse_onboarding.py onboarding.txt --delete-source`; it fills these, plus `STACK_VERSION`, `KUBE_STACK_CHART_VERSION`, `EDOT_VALUES_URL`, `ONBOARDING_ID` |
| `STACK_VERSION` | collector | Picks the `values.yaml` tag, for example `9.5.7` |
| `KUBE_STACK_CHART_VERSION` | collector | Default `0.16.0`, as in the onboarding command |
| `KIND_CLUSTER_NAME`, `KUBE_CONTEXT` | cluster | Defaults `k8s-otel-test` and `kind-k8s-otel-test` |
| `CLUSTER_NAME` | collector | The `k8s.cluster.name` the dashboards show. Empty = the kind cluster name |
| `TEST_TAG` | everything | Tag on every created resource and the package copy name. Default `k8s-otel-test`. Pick a personal one (for example `NEW` or your handle) when several people share a project |
| `INTEGRATIONS_REPO` | package install | Path to a checkout of elastic/integrations (the patch to test is checked out there) |
| `PACKAGE_NAME` | package install | Default `kubernetes_otel` |

If a key was ever pasted somewhere shared, rotate it in Kibana.
