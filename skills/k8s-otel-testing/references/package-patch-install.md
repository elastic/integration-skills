# Installing a patched package on Elastic Cloud

**Why a copy.** Fleet (hosted and serverless) refuses to upload a package whose name already exists in the registry, and `kubernetes_otel` is in the registry. So `scripts/package.sh` builds a renamed copy: package `kubernetes_otel_<tag>`, dashboard ids prefixed with the new name, titles tagged `[<tag> Kubernetes OTel] ...`. It installs next to the real package, does not change it, and can be removed alone. Copies are built in a throwaway git repo under `.k8s-otel-test/package-copy` (elastic-package needs a repo root and LICENSE).

**Steps**
1. Check out the patch in `INTEGRATIONS_REPO` (for example `gh pr checkout <n>`). Ask before switching branches in the user's checkout.
2. `scripts/package.sh install`: prepare the copy, `elastic-package build`, uninstall an earlier copy, `elastic-package install`, retry on sporadic 401s (serverless), then print status and dashboard links.
3. Re-run after every change; it replaces the previous copy.
4. Needs a recent `elastic-package` (v0.128.0 or newer for kubernetes_otel 3.x) and a stack at least at the package's `conditions.kibana.version`. If the build complains about unknown asset types, update: `go install github.com/elastic/elastic-package@latest`.

**Data and the copy.** The copy's dashboards read `metrics-*otel*` data streams, which exist because the collectors ship to Elastic. The registry package may also auto-install when data arrives (`discovery.datasets`); that is expected and independent.

**Not verifiable by API.** The dashboards REST API hides legacy visualizations (Vega panels), so `dashboards` may show warnings for them; open the dashboard in Kibana to check. Serverless disables saved-object GET.

`scripts/package.sh status` and `uninstall --yes` complete the lifecycle; the uninstall refuses names that are not test-tagged copies.
