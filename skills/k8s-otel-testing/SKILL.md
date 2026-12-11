---
name: k8s-otel-testing
description: "Use when someone wants to try the Kubernetes OpenTelemetry (kubernetes_otel) integration end to end: spin up a local kind cluster, install the Elastic OTel collectors the way Kibana's onboarding flow does, generate artificial workloads (crashing, pending, busy pods), install a patched version of the package on Elastic Cloud (hosted or serverless) as a test-tagged copy, and explore the dashboards. Guided and conversational, for engineers and designers."
license: Apache-2.0
metadata:
  author: elastic
  version: "1.0"
---

# k8s-otel-testing

Guides a person through testing the `kubernetes_otel` integration with real data from a throwaway local cluster. The agent does the technical work and explains it; the person decides.

## When to use
- "I want to see the Kubernetes OTel dashboards with data."
- "I changed a dashboard in a PR: how do I test it on Elastic Cloud?"
- A designer wants realistic and broken pods (CrashLoopBackOff, Pending, hot CPU) to look at.

## When not to use
- Pipeline, system or script tests of an integration (`integration-testing`, `elastic-package-cli`).
- Windows hosts (scripts are bash and Python 3, tested on macOS and Linux).
- Production clusters. The scripts refuse any kube context that is not `kind-*`.

## Conversation contract (follow it every time)
1. **Narrate.** Before each phase say in two or three plain sentences what happens and why. Show the command being run (scripts print it with secrets masked), explain the result, say what comes next. Keep a visible checklist of the phases.
2. **Ask before** installing any tool, creating or deleting a cluster, installing or upgrading the collector, applying workloads, uploading a package, deleting anything. One question at a time, with a recommended default. Use the question tool if you have one, plain text otherwise.
3. **Secrets stay local.** Never ask the user to paste a key or the onboarding command into the chat. They fill `.env` (or save the command to a git-ignored file for `parse_onboarding.py`). You only report variable *names*, never values. Never print `.env`.
4. **Everything created is tagged and recorded** in `.k8s-otel-test/state`, so cleanup is exact. Never touch the registry-installed `kubernetes_otel`, never delete anything not in the state file, never clean up unasked.
5. **Always pin the kube context** (`KUBE_CONTEXT`); the user's kubeconfig may contain real clusters. The scripts do it for you: run the scripts, do not run bare `kubectl`/`helm`.
6. **Report honestly.** If a check fails, show the relevant (redacted) output and consult `references/troubleshooting.md`; do not claim success.

Scripts live in `scripts/` (run from the directory that holds `.env`; each has `--help`, state-changing ones have `--dry-run`).

## Phases
| # | Phase | What happens | Reference |
|---|-------|--------------|-----------|
| 0 | Orientation | Explain the plan; the user picks the whole path or a part (cluster + data / patch install / explore) | this file |
| 1 | Preflight + config | `scripts/preflight.sh`; offer install commands for missing tools; set up `.env`; `elastic_api.py ping` proves endpoints and key | `references/env-file.md` |
| 2 | Local cluster | Reuse a kind cluster or `scripts/kind.sh up` | `references/local-cluster.md` |
| 3 | Collector | `scripts/collector.sh install`, then `wait` (pods Ready, logs healthy, data arriving) | `references/collector.md` |
| 4 | Dummy workloads | `scripts/workloads.sh apply basic` (add `full` and/or `scenarios`), `status --wait` | `references/workloads.md` |
| 5 | Patch install | `scripts/package.sh install` puts a renamed, tagged copy of the package on Elastic Cloud | `references/package-patch-install.md` |
| 6 | Explore + verify | Open the dashboards, follow the checklist, and run `scripts/package.sh check` to prove every panel returns data | `references/explore-dashboards.md` |
| 7 | Cleanup | `scripts/cleanup.sh plan`, ask, then `apply --yes` | `references/cleanup.md` |

Phases 2-4 can be repeated for several clusters with `--cluster NAME` (for example two clusters with different `k8s.cluster.name`). Phases 2-4 need Docker, kind, kubectl, helm. Phase 5 needs `elastic-package` and a checkout of elastic/integrations. Phase 6 needs only a browser. Skip what the user does not need.

## Phase notes
- **Phase 1.** Run `scripts/preflight.sh`. For each missing tool offer the printed install command and wait for a yes. Then set up `.env` **with the user doing the typing in a separate tab** (see below). Finish with `python3 scripts/elastic_api.py ping`.
- **Guided `.env` setup (always in another tab).** Secrets must never pass through the chat, so the user fills the file themselves while you guide:
  1. Create it yourself: copy `assets/env.example` to `.env`, `chmod 600 .env`, confirm it is git-ignored (`git check-ignore .env`, else add it to `.git/info/exclude`).
  2. Tell the user, in plain words: "Open a second terminal tab or your editor (for example `code .env`, `open -e .env` or `nano .env`) in this directory, and keep this chat open. I will not see what you type."
  3. Go through the variables **one at a time**, in the order of `references/env-file.md`: say what it is, which Elastic Cloud or Kibana page to open in the browser to find it, and the exact line to write (`NAME=value`, no quotes, no spaces). For the OTLP endpoint and key, offer the shortcut: paste the whole onboarding command into a new file `onboarding.txt` in that tab, then you run `parse_onboarding.py onboarding.txt --delete-source`.
  4. Ask the user to say "done" when saved. Then check without reading values: `scripts/preflight.sh` lists which variable *names* are set or unset. If something is unset, name it and repeat the step for it.
  5. Run `elastic_api.py ping`. On failure explain the likely cause (wrong host, `.ingest.` instead of `.es.`, key lacking privileges) and send the user back to the other tab to fix that one line.
- **Phase 3.** The collector install mirrors Kibana's onboarding command (namespace `opentelemetry-operator-system`, secret `elastic-secret-otel`, chart `opentelemetry-kube-stack`). If a release already exists, ask: upgrade, keep, or skip. `collector.sh wait` is the gate: do not move on until it reports data arriving or you have explained the failure.
- **Phase 5.** Explain first why a copy is needed (Fleet refuses uploads whose name exists in the registry). The copy is named `<package>_<tag>`; dashboards are titled with the tag so they are easy to find.
- **Phase 6.** Give the user the dashboard links from `package.sh status`, tell them which workload feeds which panel, and offer to run queries (`elastic_api.py esql`) on request. Run `package.sh check` first: it reports which panels return data, so you can say up front what the user should expect to see (an "empty" panel usually means a scenario is not running).
