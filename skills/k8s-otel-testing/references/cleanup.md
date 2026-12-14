# Cleanup

Never unasked. When the user is done:
1. `scripts/cleanup.sh plan`: lists exactly what the skill created (from `.k8s-otel-test/state`). Show it.
2. Ask per group: workloads, package copy (and its dashboards), collector (release, secret, namespace), kind cluster (only if the skill created it).
3. `scripts/cleanup.sh apply --yes --dry-run` prints the steps without running anything (do this first). `scripts/cleanup.sh apply --yes` for everything, or `--only workloads|package|collector|cluster`.

Never removed: clusters, releases or namespaces that existed before (recorded `adopted` or not recorded), the registry `kubernetes_otel`, the user's `.env`. Data already sent to Elasticsearch stays until its retention expires.

Finally remind the user to rotate the onboarding and API keys if they were ever shared, and to delete `onboarding.txt` if it still exists.
