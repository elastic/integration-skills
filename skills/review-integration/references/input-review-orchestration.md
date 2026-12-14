# Input review by input type

Which guidance applies to a stream template, and how deep the review goes.

## Find the input type first

A stream template's input type is `streams[].input` in its data stream
`manifest.yml`, for the stream whose `template_path` names the template
(`stream.yml.hbs` when a stream gives none). In an input package it is
`policy_templates[].input` in the root manifest. The file name usually agrees
(`aws-s3.yml.hbs`) and is not the authority. A `*.yml.hbs.link` file is the
template it links to.

Review a template with the guidance of its own input type. A CEL checklist
says nothing true about an `aws-s3` template, and applying one produces
findings about fields the input does not have.

## Guidance by input type

A host may have put the files of the changed templates' input types in your
prompt. For any other row, open the file when a change needs it.

| Input (`streams[].input`) | Guide | Review checklist and references | Review depth |
|-----------|---------------------|----------------------|-------------|
| `cel` | `cel-programs/SKILL.md` | `checklists/cel-review-checklist.md`, `references/cel-validator-procedure.md`, and the version references: `version-check-procedure.md`, `config-options-by-version.md`, `extensions-per-version.md`, `beats-mito-version-matrix.md` | Deep: the program's logic, version compatibility, API conformance |
| `httpjson` | `input-configurations/references/httpjson-guide.md` | `checklists/httpjson-review-checklist.md`; API conformance when the vendor's documentation is available | Medium: validation rules, pagination, cursor persistence |
| `entity-analytics` | `references/entity-analytics-provider-matrix.md` (provider sync, marker and deletion semantics; legacy and minimal-state paths) | `checklists/entity-analytics-review-checklist.md` | Medium: a configuration-only input; no program to review |
| `aws-s3` | `input-configurations/references/aws-s3-guide.md` | The guide's "Validation rules" and "Review checklist" | Standard |
| `aws-cloudwatch` | `input-configurations/references/aws-cloudwatch-guide.md` | The same two sections; the input facts in `domains/input/rubric.md` | Standard |
| `http_endpoint` | `input-configurations/references/http-endpoint-guide.md` | The same two sections | Standard |
| `websocket` | `input-configurations/references/websocket-guide.md` | The same two sections | Standard (look for a CEL program inside) |
| `tcp`, `udp` | `input-configurations/references/tcp-udp-guide.md` | The same two sections | Standard |
| `filestream`, `logfile` | `input-configurations/references/filestream-logfile-guide.md` | The same two sections | Standard |
| `gcs`, `azure-blob-storage`, `azure-eventhub`, `gcp-pubsub`, `journald`, `winlog` | The guide of that name in `input-configurations/references/` | The same two sections | Standard |
| Any other input | None in these skills | `input-configurations/references/common-input-patterns.md` and the input's own documentation | Say in the review that no input-specific guidance was available |

## CEL-capable types

WebSocket and HTTP Endpoint inputs can contain embedded CEL programs (detected by `program:` key in the YAML). When one is present, the CEL checklist, the validator procedure and the version references apply to that program as well.

## Common patterns (always)

`input-configurations/references/common-input-patterns.md` applies to every input type. Check: tags, forwarded/disable_host coupling, processors passthrough, no hardcoded values.

## Federated Identity (when detected)

When `review-integration` Federated Identity detection fires, `input-configurations/references/federated-identity-aws.md` applies regardless of input type (including CEL); open it if your prompt does not have it. Check: `iac_template_url` uses `cloudformation-federated-identity-aws-<version>.yml` with no `param_ElasticResourceId` (not the GuardDuty-only CFT); `identity_federation` vars are `[role_arn, supports_identity_federation]` (no `external_id`); `use_cloud_connectors` only on federation-eligible inputs — nested under `auth.aws:` for `cel` / `httpjson`, top-level for `aws-cloudwatch` / `aws/metrics`; `aws-s3` is pinned with `deployment_modes: ["default"]`.

Coverage, not sampling: enumerate every stream template under every agentless-enabled policy template. Each federation-eligible one (`cel`, `httpjson`, `aws-cloudwatch`, `aws/metrics`) must render `use_cloud_connectors` — a missing one is **HIGH** (the `aws` 8.1.3 AccessDenied regression was two unsampled `aws/metrics` streams). Pinned inputs (`aws-s3` with `deployment_modes: ["default"]`) sit under the same template and must **not** render it; do not flag them. `aws/metrics` has no dedicated guide — apply the **Stream template** flat shape from `federated-identity-aws.md` directly. Each federated stream should carry a `_dev/test/policy/test-<input>-agentless-cloud-connector.yml` fixture — **MEDIUM** if absent. A major bump for the floor raise pairs a `breaking-change` entry with the `enhancement` entry — flag a lone `enhancement` on a `1.x → 2.0.0` jump as **MEDIUM**.
