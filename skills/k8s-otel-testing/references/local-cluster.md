# Local cluster (kind)

Why kind: a Kubernetes cluster inside Docker, disposable, no cloud cost. Give Docker at least 6 GB of memory; the default cluster is 1 control plane + 2 workers (`assets/kind-config.yaml`).

1. `scripts/preflight.sh` lists tools, kube contexts and kind clusters. Contexts that are not `kind-*` are flagged: they may be real clusters and are never used.
2. Existing kind cluster? Ask whether to reuse it. Reusing is fine, nothing is recorded for cleanup, so it will not be deleted. Set `KUBE_CONTEXT` (`kind-<name>`) in `.env`.
3. Otherwise ask "Create a kind cluster named `<name>`?" then `scripts/kind.sh up`. It writes `KUBE_CONTEXT`, restores your previous current context, and records the cluster as created by the skill.
4. Missing tools: offer `brew install kind kubectl helm` on macOS, or the official install docs on Linux. Docker Desktop (or another runtime) must be running.

**Several clusters.** Every script accepts `--cluster NAME` (kind cluster name; context is `kind-NAME`) and leaves `.env` alone, so you can run two clusters side by side: `kind.sh up --cluster core-us`, `kind.sh up --cluster edge-eu --single` (one node, lighter), then `collector.sh install --cluster core-us`, and so on. Each collector reports its own `k8s.cluster.name` (the cluster name by default), which makes the cluster filter and cluster dashboards meaningful. State is kept per cluster, and `cleanup.sh` handles each one.

`ALLOW_NON_KIND=1` overrides the kind-only guard. Do not suggest it unless the user explicitly insists and understands the cluster will receive workloads.
