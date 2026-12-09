# Collector (onboarding flow)

Kibana's "Kubernetes - OpenTelemetry" onboarding page gives a command that: creates namespace `opentelemetry-operator-system`, creates secret `elastic-secret-otel` (`elastic_otlp_endpoint`, `elastic_api_key`), adds the `open-telemetry` helm repo and runs `helm upgrade --install opentelemetry-kube-stack open-telemetry/opentelemetry-kube-stack --version <chart> --values <values.yaml for the stack version>`, optionally with onboarding-id `--set` lines. `scripts/collector.sh install` does exactly that from `.env`, with the key passed through a temporary mode-600 file.

Explain what gets deployed: an operator, a **daemon** collector on every node (kubelet stats, logs), a **cluster-stats** collector (Kubernetes object state) and a **gateway** collector that sends to Elastic.

Verify with `scripts/collector.sh wait`:
1. pods Ready in all four groups;
2. last 2 minutes of logs scanned for the ready marker and for errors, translated to plain language (401/403 = wrong or expired key, x509 or no such host = wrong endpoint or no internet from Docker, export failures);
3. `elastic_api.py data --wait` polls Elasticsearch until `metrics-kubeletstatsreceiver.otel-*` and `metrics-k8sclusterreceiver.otel-*` have fresh documents, then reports counts. Allow 2-5 minutes.

**Cluster name.** The chart's `clusterName` value sets `k8s.cluster.name`; without it everything is labelled `unknown_k8s_cluster`. The script passes `--set clusterName=$CLUSTER_NAME` (default: the kind cluster's name), and `wait` only counts data from that cluster.

Existing release: ask upgrade / keep / skip. A release that existed before the skill is recorded as `adopted` and is never removed by cleanup.
