# Exploring the dashboards

Open the link from `package.sh status`, or Kibana > Dashboards and search for your tag. If you did not install a copy, search "Kubernetes OTel". Set the time range to the last 15 minutes to 1 hour (defaults: Nodes 15m, Pods 24h). The cluster name is usually `unknown_k8s_cluster` unless the collectors set one.

| Dashboard | What to look at | Fed by |
|-----------|----------------|--------|
| Overview / At a glance | totals, health summary | everything |
| Nodes, Node Detail | per-node CPU and memory; click through to detail | kind nodes |
| Pods, Pod Detail | pod states (Pending, CrashLoopBackOff, Succeeded), usage vs limits, restarts | basic workloads |
| Namespaces, Namespace Detail | `<tag>-workloads` vs system namespaces | basic/full |
| Workloads, Deployment Detail | Deployments, StatefulSets, DaemonSets, Jobs, CronJobs | full workloads |
| Cluster Detail | cluster-level totals | everything |

Checklist: panels render and reflect each pod's state; tooltips show names and values; clicks go to the detail dashboard with the right filter; "Discover" links open with the right query; empty states read sensibly (try a 5 minute range before data arrives).

**Automated check (no browser needed).** `scripts/package.sh check [--since 1h] [--dashboard Nodes]` runs the ES|QL query of every dashboard panel against live data and reports, per dashboard, how many panels returned data, came back empty, or failed. A failure means the query is invalid on this stack; "empty" usually means the scenario that feeds the panel is not running (for example restarts need `crash-loop` or `crashing-app`). With `full scenarios` applied, all panels of kubernetes_otel return data. It reads the package source, so it works before or without an install, and it cannot see panels that are not ES|QL.

**Several clusters.** With two clusters reporting different names, use the cluster filter on the dashboards and check that each cluster's nodes, pods and namespaces appear only under their own name.

Anything that looks wrong: note the dashboard, time range and the `scenario` of the pod involved, then see `troubleshooting.md`.
