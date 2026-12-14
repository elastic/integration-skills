# Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `localhost:8080 refused` from kubectl/helm | no current kube context | use the scripts (they pin `KUBE_CONTEXT`); `kind.sh status` |
| Script refuses: context not kind-* | safety guard | pick a kind cluster; do not use `ALLOW_NON_KIND` casually |
| Collector pods Pending / ImagePullBackOff | Docker out of memory, or no network | raise Docker memory to 6 GB+, check connectivity |
| Logs show 401/403 | wrong or expired OTLP key | regenerate from the onboarding flow, re-run `parse_onboarding.py`, `collector.sh install` |
| Logs show x509, no such host, connection refused | wrong endpoint, or proxy/VPN | check `ELASTIC_OTLP_ENDPOINT`; it is the `.ingest.` address |
| Pods Ready but no data after 5 min | key lacks privileges, or time skew | check collector logs for export errors; `elastic_api.py data --since 30m` |
| `ping` fails with 404 on Elasticsearch | `ELASTICSEARCH_URL` points at the `.ingest.` proxy | use the `.es.` host |
| 401 during package install on serverless | sporadic | `package.sh` retries 5 times; re-run |
| "package already exists in the registry" | not using the renamed copy | use `package.sh install`; check `TEST_TAG` is not empty |
| `elastic-package build` fails on unknown asset types | elastic-package too old | `go install github.com/elastic/elastic-package@latest`; ensure `$(go env GOPATH)/bin` is first on PATH |
| Cluster shows as `unknown_k8s_cluster` | chart value `clusterName` not set | set `CLUSTER_NAME` in `.env` and re-run `collector.sh install` (a re-install upgrades in place) |
| Collector errors in the first minute (network, export) | gateway not ready yet | transient; re-run `collector.sh wait`: it only reads the last 2 minutes |
| `package.sh check` reports `error` | the panel query is invalid on this stack (version, field names) | open that panel's query in Discover with ES\|QL to see the message |
| Dashboard empty | time range, or data stream names differ | widen range; `elastic_api.py data` |
| Pod panel shows a Vega error | known, unexplained in some setups | note stack version and browser, report it |
| ES|QL errors | syntax: `STATS name = expr` (no AS), `SET unmapped_fields = "nullify";` first | fix the query |
