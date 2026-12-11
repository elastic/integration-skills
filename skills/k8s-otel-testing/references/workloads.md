# Dummy workloads

Namespace `<tag>-workloads`. All manifests carry `app.kubernetes.io/managed-by: k8s-otel-testing-skill`, a `k8s-otel-testing/tag` label and a `scenario` label.

**basic** (default, light):
| Pod | Shows | Dashboards |
|-----|-------|-----------|
| `cpu-hot` | CPU near its 50m limit | Nodes, Pods |
| `memory-warm` | memory close to its 64Mi limit | Nodes, Pods |
| `idle-with-limits` | healthy, quiet pod with limits | Pods |
| `crash-loop` | CrashLoopBackOff, rising restarts | Pods, Pod Detail |
| `pending-unschedulable` | Pending (requests more CPU than any node has) | Pods |
| `job-succeeded` | Succeeded phase | Pods, Workloads |

**full** adds: `web` Deployment (3 nginx) + Service + HPA, a request generator producing traffic, a StatefulSet with PVCs, a DaemonSet, a per-minute CronJob and a failing Job, for the Workloads, Deployment Detail and Namespace dashboards.

**scenarios** (opt-in, combine with the others: `workloads.sh apply full scenarios`) adds unhealthy states and more namespaces:
| Pod | Shows |
|-----|-------|
| `oom-killed` | OOMKilled terminations, restarts climbing, memory at the limit |
| `image-pull-backoff` | never starts: bad image |
| `unready` | Running but READY 0/1 (failing readiness probe) |
| `init-failing` | Init:CrashLoopBackOff, main container never starts |
| `config-error` | CreateContainerConfigError (missing ConfigMap) |
| `crashing-app` | Deployment whose 2 pods crash-loop: restarts attributed to a Deployment |
| `team-a`, `team-b` | two extra namespaces (1 and 4 replicas) for namespace comparisons |

`scripts/workloads.sh apply basic|full|scenarios`, then `status --wait 180`. Phase and restart data need a few minutes after the pods settle. Pod-phase mapping in the data: 1 Pending, 2 Running, 3 Succeeded, 4 Failed, 5 Unknown. `python3 scripts/elastic_api.py pods --namespace <tag>-workloads` shows what was actually collected.
