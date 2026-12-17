# Add Data Stream — Workflow

This reference covers the end-to-end workflow for adding one or more data streams to an **existing** Elastic integration package. Read this fully before starting.

## Dispatch convention (read once, applies to every subagent step below)

All specialised work in this workflow is delegated to the platform's **generic / general-purpose subagent** (Cursor: `generalPurpose` Task agent; Claude Code: `general-purpose` Task agent; or the equivalent on other platforms). Do **not** invoke a named specialised subagent.

Every subagent task prompt must:

1. **Begin with an instruction to read the subagent's operating manual.** Point the subagent at the relevant `*-subagent-guidance.md` file **by path** and tell it to read that file (plus the skill SKILL.md it points at in its "First steps" section) end-to-end **before doing any other work**. **Do NOT read the guidance file yourself or paste/embed its content into the task prompt** — that doubles the context cost. The subagent must load the manual itself in its own fresh context. The guidance file contains the skill-load sequence, workflow, scope boundaries, and reporting contract.
2. **Provide all context** the subagent needs (it cannot see your conversation): package path, data stream path, sample data, API docs / payloads, research brief, authoritative requirement files, requirements, existing package state (especially package-level vars in the root `manifest.yml`), API credentials when supplied.

**CRITICAL: Only run ONE subagent at a time.** Process data streams sequentially — never launch multiple builder subagents (CEL, data-collection setup, pipeline, system test) in parallel. Complete all work for one data stream before starting the next.

### Builder / reviewer manuals (pass these by path, do not embed)

| Subagent guidance file | When to use | What the subagent handles |
|----------|-------------|-----------------|
| `cel-programs/references/builder-subagent-guidance.md` | CEL data streams | Mock API (docker-compose + `elastic/stream` config + system test config), incremental mito-validated CEL program, `cel.yml.hbs` template, data stream manifest vars, initial `fields/fields.yml`. Includes the mock-first workflow, mock completeness gate, and phased build ladder. |
| `integration-testing/references/builder-setup-subagent-guidance.md` | Non-CEL data streams (tcp, udp, http_endpoint, logfile, filestream, kafka, gcp-pubsub) | Docker Compose service, sample logs, agent stream template, system test config, manifest var cleanup. |
| `ingest-pipelines/references/builder-subagent-guidance.md` | Each data stream's pipeline | Ingest pipeline, field definitions, pipeline test fixtures, ECS categorization. |
| `integration-testing/references/builder-system-test-subagent-guidance.md` | After pipeline work, for each testable data stream (CEL, tcp, udp, http_endpoint, logfile, filestream, kafka, gcp-pubsub) | Runs `elastic-package build` + `elastic-package test system --data-streams <stream> --generate`, reports pass/fail and whether `sample_event.json` was produced. |
| `generate-documentation/SKILL.md` (the skill itself is the manual; it has no separate guidance file) | After all new streams are built, before validation | Updates the package README at `_dev/build/docs/README.md` for the new stream(s) in `modify` mode, validates it with the bundled script and a review against `references/validation.md`, reports remaining placeholders and open questions. |
| `review-integration/references/reviewer-subagent-guidance.md` | After all streams are built (optional) | Read-only quality review: classifies files by domain via the `review-integration` skill, runs check/lint/format validation, inspects manifest/fields/pipeline/CEL/docs/changelog, returns severity-ranked domain-tagged findings. |

## Phase 0: Verify prerequisites

Before making any changes, verify required tools are present. Run the Preconditions blocks in `references/scaffold-commands.md` **verbatim** — do not improvise alternate checks or install paths. That file is the single source of truth for the `elastic-package` probe and the CEL tool Check / Install / re-Check sequence.

`elastic-package` is always required. If any CEL data streams are being added, also run the CEL Check (and Install + re-Check if anything is missing). Do not skip this: missing tools produce silent degraded output rather than early failures.

## Phase 1: Parse context and verify package

1. Extract from the user message: target package, stream name(s), stream type, input type(s), and any constraints.
2. Read any `@`-mentioned files. Fetch any documentation or API URLs provided inline.
3. Verify the target package exists at `packages/<package_name>/` and read its root `manifest.yml` to understand existing structure (existing data streams, policy template inputs, shared vars).
4. If package name is ambiguous or missing, ask before proceeding.
5. Default stream type to `logs` unless explicitly specified as `metrics`.
6. For each planned data stream, classify it as an **event stream** or an **entity stream** using `entity-mappings/references/entity-datastream-classification.md`. Record the decision and the represented `entity.type`. This changes the Step 2 dispatch (entity reference paths passed or not), the stream name convention (`members` / `users` / `devices` etc.), and the required ECS pin.

## Phase 2: Scaffold the data stream

For each requested stream:

1. Verify you are inside the package directory:

```bash
cd packages/<package_name>
```

2. Verify `_dev/build/build.yml` exists with a current ECS reference. If missing, create it as described in `references/scaffold-commands.md` (post-scaffold step 1) or the `ecs-field-mappings` skill.

3. Run the data-stream scaffold:

```bash
elastic-package create data-stream --name <stream_name> --type <logs|metrics> --inputs <input_types>
```

**Important:** every file produced by `elastic-package create data-stream` is placeholder scaffolding only. For `cel` inputs this is mandatory: generated CEL/template/manifest content is never production-ready and must be replaced with real implementation logic. For non-CEL inputs, generated manifests/templates may include useful defaults but still must be treated as placeholders and implemented against the actual source requirements.

4. Update `data_stream/<stream>/manifest.yml`: set correct title and description, review vars.
5. For CEL inputs: strip the verbose generic scaffold vars (the subagent will configure the template properly), and ensure only vars referenced by `cel.yml.hbs` remain.
6. Wire package-level config if needed: add new package-level vars (shared auth, URL) to root `manifest.yml` under `policy_templates[].inputs[]`.
   - If the new stream adds a `cel` or `httpjson` input to a policy template that does not enable agentless, enable it in the same change: add `deployment_modes.agentless` with `release: beta` and the owner-team metadata, and add the Elastic Managed README subsections. Keep the package's `format_version` and `conditions.kibana.version`; `release` does not need a bump. Existing inputs in that template whose type is on Fleet's `AGENTLESS_DISABLED_INPUTS` list (`aws-s3`, `gcs`, `azure-blob-storage`, `tcp`, ...) need no change. Follow `package-spec` -> `references/manifest-rules.md` -> **Agentless (Elastic Managed) deployment for API inputs**, and give enabling agentless its own `enhancement` changelog entry.

7. Validate the scaffold:

```bash
elastic-package check
```

Treat both package-level and data stream `manifest.yml` files as placeholders after scaffold generation.

## Phase 3: Delegate specialized work per data stream

**CRITICAL: Process one data stream at a time. Complete all steps for one stream before starting the next.**

### Step 1: Data collection setup (input-type dependent)

#### CEL inputs

Dispatch a subagent per the **Dispatch convention** above, pointing it at `cel-programs/references/builder-subagent-guidance.md` as its operating manual.

The task prompt must include (in addition to the read-the-manual directive):

1. Package and data stream paths.
2. API endpoint details (URL, auth method, pagination pattern, response structure).
3. Sample data or research brief findings.
4. Existing package-level vars in the root `manifest.yml` (so the subagent reuses shared auth/URL vars rather than redefining them at the stream level).
5. At least one representative API request and response payload (sanitized).
6. Links to authoritative requirement files.
7. **API credentials** (if the user provided tokens, API keys, OAuth client ID/secret): pass these so the subagent can also test against the real API. Mock-first development remains the primary path.
8. Path to the research results folder (if any) — the subagent will look for a `test-api.py` script there to validate the mock against documented API behaviour.
9. Any stream-specific constraints.

The subagent will: set up the system test mock first (docker-compose + `elastic/stream` config + `test-default-config.yml`), start the mock locally, run any research `test-api.py` against it, verify the mock completeness gate (2+ pages + terminal page + round-2 cursor resume + regression guard), then develop and validate the CEL program with mito incrementally (skeleton → error handling → events → pagination → cursor). Only after mito passes does it write `cel.yml.hbs`, run `celfmt -s -agent`, configure manifest vars, and define initial field mappings.

**The CEL program builder does NOT**: create pipeline test fixtures, touch the ingest pipeline or `fields/ecs.yml`, modify `sample_event.json`, run system tests, or implement document deduplication logic.

Wait for the subagent to complete before proceeding to Step 2.

#### TCP, UDP, HTTP endpoint, logfile, Kafka, Pub/Sub inputs

Dispatch a subagent per the **Dispatch convention** above, pointing it at `integration-testing/references/builder-setup-subagent-guidance.md` as its operating manual.

The task prompt must include (in addition to the read-the-manual directive):

1. Package and data stream paths.
2. Input type(s) for the data stream.
3. Sample log data or event payloads.
4. Existing package-level vars in the root `manifest.yml` (so the subagent reuses shared config rather than re-defining shared auth/URL vars at the stream level).
5. Log format details (JSON, syslog, CEF, key-value, etc.).
6. Any stream-specific constraints (ports, auth, TLS requirements).

The subagent will: set up `_dev/deploy/docker/docker-compose.yml`, create sample log files, configure the agent stream template, write system test configs, and clean up scaffold manifest vars. It examines 2-3 existing integrations of the same input type in the official repo for patterns.

**The setup subagent does NOT**: build ingest pipelines, run system tests (that's a separate system-test invocation in Step 3), or handle CEL programs.

Wait for the subagent to complete before proceeding to Step 2.

#### Cloud storage inputs (aws-s3, gcs, azure-blob-storage, azure-eventhub)

Skip the data collection setup step. The scaffold provides a usable agent stream template — review and trim vars to match the integration's needs. System tests will be skipped for this data stream (see Step 3). Proceed directly to Step 2.

### Step 2: Ingest pipeline

Dispatch a subagent per the **Dispatch convention** above, pointing it at `ingest-pipelines/references/builder-subagent-guidance.md` as its operating manual.

The task prompt must include (in addition to the read-the-manual directive):

1. Package and data stream paths.
2. **For CEL streams**: tell it the data structure is already known from the CEL builder output and the system test mock data it produced. Point it to the mock API response files so it understands the data format. Pass the package's `conditions.kibana.version` and whether it enables agentless, so the builder can decide whether `remove_agentless_tags` is needed (`ingest-pipelines` -> "Opening processors for API inputs"). Do the same for `httpjson` streams. If sibling CEL pipelines already carry it, keep the new pipeline consistent with them.
3. **For non-CEL streams**: provide sample log data and log format details (JSON, syslog, CEF, key-value, etc.). Tell it the input type, so it knows whether the API-input opening processors apply (`terminate` for `cel` only, `remove_agentless_tags` for `cel` and `httpjson` only).
4. Representative request/response payloads or raw-event fixtures.
5. Links to authoritative requirement files.
6. Expected ECS categorization if known.
7. **If this is an entity data stream** (classified in Phase 1 using `entity-mappings/references/entity-datastream-classification.md`): say so explicitly, pass the paths `entity-mappings/references/entity-field-catalog.md` and `entity-mappings/references/entity-pipeline-patterns.md`, and tell the subagent to set `ecs.version: 9.5.0` and `dependencies.ecs.reference: "git@v9.5.0"` in `_dev/build/build.yml`. Pass **paths only** — do not embed file contents.

The subagent will: design and implement the ingest pipeline, define field mappings, create pipeline test fixtures, run `elastic-package test pipeline --generate`, and verify the generated expected output.

**The pipeline builder does NOT**: run system tests or modify `sample_event.json`.

Wait for the pipeline builder to complete before proceeding to Step 3.

### Step 3: System test (input-type dependent)

Running full system tests in the orchestrator thread burns context. **Do not execute `elastic-package test system` yourself.**

#### CEL, TCP, UDP, HTTP endpoint, logfile, Kafka, Pub/Sub inputs

Ensure `data_stream/<stream>/_dev/test/system/test-*-config.yml` includes **`wait_for_data_timeout: 1m`** before running. The system-test subagent will add it if missing.

Dispatch a subagent per the **Dispatch convention** above, pointing it at `integration-testing/references/builder-system-test-subagent-guidance.md` as its operating manual, to run the system test.

The task prompt must include (in addition to the read-the-manual directive):

1. Clarify this is a **system test run** (not a data-collection setup invocation).
2. Absolute package path, data stream name, input type.
3. Confirmation that the Elastic stack is up.
4. Instruction to `cd packages/<package_name>/`, run `elastic-package build`, then **`elastic-package test system --data-streams <stream> --generate`**. The `--generate` flag is required — it produces `sample_event.json` from the first indexed document.
5. Ask for a concise report: pass/fail per test config, error excerpts, whether `sample_event.json` was generated, and any issues classified by domain (pipeline / CEL / mock API / docker-compose / sample logs) that need orchestrator intervention.

If the system test fails, fix straightforward issues yourself or re-dispatch a subagent (per the **Dispatch convention**) based on the domain-classified report:

- **Pipeline / fields / pipeline-test issues** → point the subagent at `ingest-pipelines/references/builder-subagent-guidance.md`
- **CEL program or mock API issues** → point the subagent at `cel-programs/references/builder-subagent-guidance.md`
- **Docker-compose / sample log / template / non-CEL test config issues** → point the subagent at `integration-testing/references/builder-setup-subagent-guidance.md`

**Never create `sample_event.json` manually.**

Wait for this subagent to finish before moving to the next data stream.

#### Cloud storage inputs (aws-s3, gcs, azure-blob-storage, azure-eventhub)

**Skip system tests.** These inputs require cloud infrastructure that cannot be reliably emulated in Docker. See `integration-testing` skill → `references/system-testing-cloud-skip.md`.

- Focus on pipeline tests for coverage.
- `sample_event.json` must be created through alternative means (construct from pipeline test expected output, or run a temporary local stack session with real cloud credentials).
- Note in the final report: "System tests skipped for `<stream>` — no docker-based mock available for `<input>` inputs."

### Repeat for each data stream

Move to the next data stream and repeat Steps 1–3. Do not start a new data stream until the current one is complete.

## Phase 4: Update documentation

After all new data streams are complete (including system tests), update the package README so it covers them.

Dispatch a subagent per the **Dispatch convention** above, pointing it at `generate-documentation/SKILL.md` as its operating manual. This skill has no `*-subagent-guidance.md` file; the subagent reads the SKILL.md and the references it lists.

The task prompt must include (in addition to the read-the-manual directive):

1. Absolute package path.
2. Mode: `modify`, with the modification request spelled out: document the new data stream(s) `<stream names>` (data collected, prerequisites, setup steps, Kibana configuration, validation, and the Reference entry with `{{ fields }}` and, where `sample_event.json` exists, `{{ event }}`), and leave the rest of the README unchanged.
3. The existing README is the base and the vendor knowledge source for everything already documented.
4. **Path to the research brief** for the new stream(s), if the user provided one. Pass the **path only** — do not embed its content. If there is none, paste any vendor documentation URLs or setup notes the user supplied.
5. Any new stream whose system test was skipped (so a missing `sample_event.json` is expected, not an error).
6. Ask for a concise report: the sections changed, the validator summary line, script and review findings left open, open questions, and the number and location of `INFORMATION NOT AVAILABLE` placeholders. The subagent cannot ask the user, so relay its open questions to the user yourself.

**The documentation subagent does NOT**: run `elastic-package build`, research the vendor, or change any file other than `_dev/build/docs/README.md`.

After it completes, render the README yourself so `docs/README.md` matches the template before validation:

```bash
elastic-package build
```

## Phase 5: Validate and report

After all data streams are complete (including system tests) and the README is updated:

1. Run the full check sequence from the package directory:

```bash
elastic-package format
elastic-package lint
elastic-package check
```

2. Fix any minor issues (manifest wiring, formatting). For significant pipeline errors, re-dispatch a subagent (per the **Dispatch convention**) pointing it at `ingest-pipelines/references/builder-subagent-guidance.md` with the specific issues to fix. For CEL errors, re-dispatch pointing the subagent at `cel-programs/references/builder-subagent-guidance.md`.

3. Optionally dispatch a subagent (per the **Dispatch convention**) pointing it at `review-integration/references/reviewer-subagent-guidance.md` for a quality check of the new stream(s). The task prompt must additionally pass: (a) which tests have already passed (so the reviewer does not re-run them); (b) explicit request to verify manifest/template parity (no unused vars in package-level or data stream `manifest.yml` not consumed by `*.yml.hbs`); (c) any focus areas specific to the newly added stream(s).

4. If the reviewer reports CEL-related issues:
   - **Formatting-only issues** (indentation, style): run `celfmt -s` yourself:
     ```bash
     cd packages/<package_name>/data_stream/<stream>/agent/stream
     celfmt -s -agent -i cel.yml.hbs -ocel.yml.hbs
     ```
   - **Logic issues** (error handling, cursor management, pagination): re-dispatch a subagent (per the **Dispatch convention**) pointing it at `cel-programs/references/builder-subagent-guidance.md` with the specific issues to fix.

5. Report back with:
   - Files created and modified (with paths)
   - Input type and pipeline/CEL architecture chosen
   - How the stream fits into the existing package structure
   - Decisions made and rationale
   - System test results per data stream
   - Documentation status (README sections changed, validator result, any `INFORMATION NOT AVAILABLE` placeholders left and where)
   - TODO items requiring user input
   - Next steps

## Data anonymization

**All data committed to the repository must be fully anonymized.** No real production data, customer data, or identifiable information may appear in any committed file — including sample events, test fixtures, mock API responses, documentation examples, configuration defaults, and manifest placeholder values.

Replace every identifying value with a synthetic example value of the same format before committing. This applies to all fixtures, mock responses, sample events, documentation, and default manifest values (use `https://api.example.com`, not real URLs).

Ensure subagents receive this instruction: all fixture data, mock API responses, and sample events they produce must use anonymized values. Refer to the `anonymize-logs` skill for the full anonymization policy and placeholder conventions.

## Guardrails

- Always use `elastic-package create data-stream` for scaffolding. Never fabricate stream directories manually.
- Treat all scaffold output as placeholders only. A passing scaffold validation does not mean the data stream implementation is complete.
- Treat package-level and data stream `manifest.yml` as placeholders until aligned with implemented templates and requirements.
- **`format_version`, `conditions.kibana.version`, and ECS reference — match existing package versions, do not bump unconditionally:**
  - **New package:** always use `format_version: "3.6.5"`, `conditions.kibana.version: "^9.4.0"` (see `package-spec`), and `_dev/build/build.yml` ECS reference `git@v9.3.0`.
  - **Adding to an existing shipped package:** match the package's current `format_version`, `conditions.kibana.version`, and `_dev/build/build.yml` ECS reference. Only bump if the new stream requires a feature or field unavailable in the current versions (check `package-spec/references/format-version-features.md`). Bumping unconditionally inflates the diff beyond the feature being added. If you do bump, call it out explicitly in the changelog entry. See the `package-spec` skill for the minimum-version principle.
  - **Agentless `release`:** not a justifying feature. It validates on any `format_version` and Kibana reads it only from 9.5.0, so enabling agentless needs no `format_version` or Kibana bump (see `package-spec` -> `references/manifest-rules.md`).
  - **Any bump to `format_version` 3.6.x on an existing package** also needs `conditions.kibana.version` raised to `^9.4.0` or later. Fleet only installs packages up to its built-in spec maximum (3.4 on Kibana 8.19 and 9.1, 3.5 on 9.2 and 9.3, 3.6 from 9.4), so a 3.6.x package is not offered to older Kibana even if the constraint admits it. Bump only when a feature needs it, and call out both changes in the changelog.
  - **Federated Identity / `provider_permissions`:** this is a justifying feature. Use `format_version` >= `"3.6.4"`, `conditions.kibana.version: "^9.6.0"` and `conditions.agent.version: "^9.4.0"` (see `input-configurations` -> `references/federated-identity-aws.md`). Call the bump out in the changelog.
  - These settings belong only in the root manifest, not in data stream manifests.
- For CEL streams, remove all unused manifest vars (package-level and data stream-level). If a var is not used in `cel.yml.hbs`, remove it.
- Run from inside the target package directory (`packages/<name>/`).
- Run `elastic-package build` before any system test whenever package files changed.
- Verify the package exists before attempting scaffold.
- Do not duplicate package-level vars that already exist in root `manifest.yml`.
- Do not create or modify `sample_event.json` manually. It is only generated by `elastic-package test system`.
- Do not create `*-expected.json` manually. It is only generated by `elastic-package test pipeline --generate`.
- **Do not update the package README in the orchestrator thread** — delegate per the **Dispatch convention** pointing the subagent at `generate-documentation/SKILL.md` (Phase 4). Do not load the `generate-documentation` references into your own context.
- For CEL inputs, strip unused scaffold vars.
- Choose `--inputs` based on the product's data delivery method. Allowed values: `aws-cloudwatch`, `aws-s3`, `azure-blob-storage`, `azure-eventhub`, `cel`, `entity-analytics`, `etw`, `filestream`, `gcp-pubsub`, `gcs`, `http_endpoint`, `journald`, `netflow`, `redis`, `tcp`, `udp`, `winlog`.
- Do not load domain-specific skills (CEL, pipelines, ECS, field mappings, entity-mappings) into your own context. Delegate to the subagents that already have that knowledge.
- **Entity data streams**: set `event.kind: asset`, never `event`. The `entity.*` leaf fields (`entity.attributes.*`, `entity.lifecycle.*`, `entity.relationships.*`) require `git@v9.5.0` in `_dev/build/build.yml` with a matching `ecs.version: 9.5.0` in the pipeline; at `git@v9.3.0` they are undefined. Never apply entity fields to event log or CDR findings streams.
- **Threat intelligence packages must be named `ti_<vendor>`** so that `kibana_system` already has the privileges their ILM policies and transforms need; any other name requires an Elasticsearch role change and backports.
- **Threat intelligence indicator data streams** (`ti_*` packages, pipeline sets `event.kind: enrichment` and `threat.indicator.*`): each one must be read by a latest transform in `elasticsearch/transform/`, with `labels.is_ioc_transform_source` on the source data stream and the destination. The transform is what expires indicators, and Elastic's built-in indicator match rules rely on the label to skip the raw data stream and match only the transform destination. The source data stream also needs short retention for both deployment types: an ILM policy in `elasticsearch/ilm/` referenced by `ilm_policy` in its manifest (self-managed and Elastic Cloud Hosted), and `lifecycle.yml` (Serverless). Follow `review-integration/references/ti-transform-requirements.md`; a `ti_*` package without a transform is incomplete.
- **Never include `data_stream.dataset` in `cel.yml.hbs` or as a manifest var for integration packages** (`type: integration`). The framework routes documents automatically.
