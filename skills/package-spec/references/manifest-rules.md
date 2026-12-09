# Manifest Rules Reference

Comprehensive rules for `manifest.yml` validation in Elastic integration packages. Covers format_version selection, variable scoping, Handlebars template declarations, routing rules, YAML structure, and agentless deployment for API inputs.

---

## Variable shadowing

### The rule

Fleet variables can be declared at four levels:

1. **Package level** -- `manifest.yml` top-level `vars:`
2. **Policy template level** -- `manifest.yml` under `policy_templates[].vars:`
3. **Input level** -- `manifest.yml` under `policy_templates[].inputs[].vars:`
4. **Data stream level** -- `data_stream/*/manifest.yml` under `streams[].vars:`

A variable declared in an inner scope MUST NOT reuse the name of a variable in an outer scope. This is **variable shadowing** and is rejected by `elastic-package` validation.

### Why it is rejected

When a variable name appears at multiple levels, Fleet cannot determine which value the user intended. The inner declaration shadows the outer one, leading to:
- confusing UI where the same variable appears twice
- ambiguous Handlebars template resolution
- validation failures in `elastic-package check`

### Correct vs incorrect

```yaml
# WRONG -- "api_key" declared at package level AND input level
# manifest.yml
vars:
  - name: api_key          # Package-level
    type: password
    title: API Key
    required: true

policy_templates:
  - name: events
    inputs:
      - type: cel
        vars:
          - name: api_key  # Shadows package-level "api_key"
            type: password
            title: API Key
```

```yaml
# CORRECT -- unique names at each scope
# manifest.yml
vars:
  - name: api_key
    type: password
    title: API Key
    required: true

policy_templates:
  - name: events
    inputs:
      - type: cel
        vars:
          - name: initial_interval  # Different name, no shadow
            type: text
            title: Initial Interval
```

### Common shadowing patterns

| Outer scope | Inner scope | Typical variable |
|-------------|------------|-----------------|
| Package | Input | `api_key`, `url` |
| Package | Data stream | `proxy_url`, `ssl` |
| Policy template | Input | `interval`, `tags` |

### How to detect and fix

1. List all variable names at each scope level across the root `manifest.yml` and all `data_stream/*/manifest.yml` files.
2. Check that no name appears in both an outer and inner scope.
3. If shadowing is found, rename the inner variable to be more specific (e.g., `events_api_key` instead of `api_key`).

---

## Handlebars variable declarations

### The rule

Every Handlebars variable referenced in agent input templates (`*.yml.hbs` files) MUST be declared as a variable in the corresponding manifest. Undeclared variables silently resolve to empty strings, causing broken configs at runtime.

Variables can be declared at any manifest scope:
- Package-level: `manifest.yml` -> `vars:`
- Policy template: `manifest.yml` -> `policy_templates[].vars:`
- Input-level: `manifest.yml` -> `policy_templates[].inputs[].vars:`
- Data stream: `data_stream/*/manifest.yml` -> `streams[].vars:`

### How to check

Work per stream, in both directions. A manual scan that only looks for `{{variable_name}}` misses the references that cause real bugs, so collect every form:

1. List every variable the `.yml.hbs` file references. Include all of these forms, not only the plain mustache:
   - plain expressions: `{{x}}`, `{{ x }}` (spaces are common), `{{{x}}}`
   - block helper arguments: `{{#if x}}`, `{{#unless x}}`, `{{else if x}}`, `{{#each x}}`, `{{#contains "value" x}}`
   - helper arguments inside expressions: `{{escape_string x}}`, `{{url_encode x}}`
   Exclude helper names, block parameters declared with `as |p|` and paths starting from them, string literals, comments, and the built-in variables listed below.
2. List every variable the stream's manifest declares, at all four scopes above. For scopes in the root manifest, use the `policy_templates[].inputs[].vars` block whose `type` matches the stream's `input`.
3. Compare both ways. A template variable missing from every scope is undeclared. A stream-level manifest variable that no template references is unused.
4. Pair the results. An unused manifest variable next to an undeclared template variable with a similar name in the same stream is almost always a rename or typo, and the user-facing setting does nothing. Report that pairing as HIGH. A single-direction result on its own is often harmless (a `{{#if x}}` guard in a template shared by streams that declare `x` elsewhere, or a leftover branch for a removed setting) and needs judgment.

### Correct vs incorrect

```yaml
# CORRECT -- all template variables are declared
# data_stream/events/agent/stream/cel.yml.hbs
interval: {{interval}}
resource.url: {{url}}/api/v1/events
{{#if proxy_url}}
resource.proxy_url: {{proxy_url}}
{{/if}}
{{#if ssl}}
resource.ssl: {{ssl}}
{{/if}}

# data_stream/events/manifest.yml -- variables declared
streams:
  - input: cel
    vars:
      - name: interval
        type: text
        title: Polling Interval
        default: 5m
      - name: url
        type: text
        title: API URL
        required: true
      - name: proxy_url
        type: text
        title: Proxy URL
      - name: ssl
        type: yaml
        title: SSL Configuration
```

```yaml
# WRONG -- "api_version" used in template but not declared
# data_stream/events/agent/stream/cel.yml.hbs
resource.url: {{url}}/api/{{api_version}}/events
#                         ^^^^^^^^^^^^^^^^ NOT in any manifest!
```

```yaml
# WRONG -- manifest declares "interval", template reads "bucket_list_interval"
# data_stream/audit/manifest.yml
streams:
  - input: aws-s3
    vars:
      - name: interval
        type: text
        title: Bucket List Interval
        default: 2m

# data_stream/audit/agent/stream/aws-s3.yml.hbs
{{#if bucket_list_interval }}
bucket_list_interval: {{ bucket_list_interval }}
{{/if}}
```

The template never reads `interval`, and `bucket_list_interval` is declared nowhere, so the `{{#if}}` is always false and the user's setting is ignored with no error. The reference sits inside a block helper argument with spaces around the name, which a scan for `{{variable_name}}` does not find. Policy tests do not catch it either: `elastic-package test policy --generate` records the broken rendering as the expected output. The fix is to make the names agree, usually by renaming the manifest variable to what the template reads.

### Built-in variables

Some variables are provided by Fleet automatically and do NOT need declaration in manifests:

- `{{data_stream.type}}` -- logs, metrics, etc.
- `{{data_stream.dataset}}` -- the data stream dataset name
- `{{data_stream.namespace}}` -- the namespace
- `{{output}}` -- output configuration

### Handlebars helpers (not variables)

These are control-flow helpers, not variable references. Do not flag the helper names themselves, but do check their arguments: `var`, `items`, and `array` below are variable references and must be declared.

- `{{#if var}}...{{/if}}`
- `{{#unless var}}...{{/unless}}`
- `{{#each items as |item|}}...{{/each}}` (`item` is a block parameter and needs no declaration)
- `{{#contains "value" array}}...{{/contains}}`

### Common mistakes

1. **Copy-paste from another integration** -- template references a variable from the source integration that was never added to this package's manifest.
2. **Renamed variable** -- manifest variable was renamed but the template still uses the old name. Shows up as an unused manifest variable paired with an undeclared template variable in the same stream.
3. **Template copied from a sibling stream** -- the new stream's manifest was written by hand while the template was copied, so the two disagree on a name. Diff the new template against the one it was copied from and check any variable name that differs.
4. **Wrong scope** -- variable declared at package level but template expects it at data stream level. This works at runtime, but may confuse users when reviewing the code.

---

## Routing rules configuration

### The rule

When a data stream uses `routing_rules.yml` to route documents to different backing indices based on field values, the data stream manifest **must** declare both:

```yaml
elasticsearch:
  dynamic_dataset: true
  dynamic_namespace: true
```

Without these flags, Elastic Agent does not have write permissions to the dynamically-named data streams that routing rules create. Documents are rejected with permission errors at index time.

### Why both flags are required

- `dynamic_dataset: true` -- allows the data stream name's dataset component to vary based on routing rules (e.g., `logs-mypackage.alerts` vs `logs-mypackage.events`).
- `dynamic_namespace: true` -- allows the namespace component to vary (e.g., routing to a different namespace per tenant).

Even if only one dimension varies, both flags are typically needed because Fleet's permission model grants write access based on the full `{type}-{dataset}-{namespace}` triple.

### Correct vs incorrect

```yaml
# WRONG -- routing_rules.yml exists but manifest lacks dynamic flags
# data_stream/events/manifest.yml
title: Events
type: logs
streams:
  - input: cel
    title: Events

# data_stream/events/routing_rules.yml exists
```

```yaml
# CORRECT -- dynamic flags declared alongside routing_rules
# data_stream/events/manifest.yml
title: Events
type: logs
elasticsearch:
  dynamic_dataset: true
  dynamic_namespace: true
streams:
  - input: cel
    title: Events

# data_stream/events/routing_rules.yml
- source_dataset: events
  rules:
    - target_dataset: alerts
      if: ctx.severity == "critical"
  default_dataset: events
```

### Routing rules file structure

```yaml
# data_stream/*/routing_rules.yml
- source_dataset: <original_dataset>
  rules:
    - target_dataset: <new_dataset>
      if: <painless condition>
      namespace: <optional namespace override>
  default_dataset: <fallback_dataset>
```

### Checklist

1. Does the data stream have a `routing_rules.yml` file?
2. If yes, does the data stream manifest declare `dynamic_dataset: true`?
3. Does it also declare `dynamic_namespace: true`?
4. Are both flags under a properly nested `elasticsearch:` key (not dot-notation)?
5. Are the routing rule conditions valid Painless expressions?
6. Is there a `default_dataset` fallback for unmatched documents?

---

## YAML structure

### The rule

YAML keys must use proper dictionary nesting, not dot-separated flat keys. While some YAML parsers treat `elasticsearch.dynamic_dataset` as a literal key name, Fleet and `elastic-package` expect nested structure.

Dot-notation keys create a single key whose name contains a literal dot, rather than a nested object. This can cause validation failures or silent misinterpretation.

### Correct vs incorrect

```yaml
# WRONG -- dot in key name, creates a single key "elasticsearch.dynamic_dataset"
elasticsearch.dynamic_dataset: true
elasticsearch.dynamic_namespace: true
```

```yaml
# CORRECT -- proper YAML nesting
elasticsearch:
  dynamic_dataset: true
  dynamic_namespace: true
```

```yaml
# WRONG
elasticsearch.source_mode: synthetic
elasticsearch.index_mode: time_series
```

```yaml
# CORRECT
elasticsearch:
  source_mode: synthetic
  index_mode: time_series
```

### Where this applies

This rule applies to all manifest files in the package:
- `manifest.yml` (top-level package manifest)
- `data_stream/*/manifest.yml` (data stream manifests)
- any YAML file validated by `elastic-package`

The most common occurrence is the `elasticsearch` section in data stream manifests, where `dynamic_dataset`, `dynamic_namespace`, `source_mode`, and `index_mode` must be nested under an `elasticsearch:` parent key.

---

## Input names are not validated

### The rule

The *name* of an input is a free-form string in the spec. Nothing checks it
against what the agent can actually run:

| Package type | Field holding the input name |
|---|---|
| integration | `policy_templates[].inputs[].type`, and `streams[].input` in the data stream manifest |
| input | `policy_templates[].input` |

All three are declared `type: string` with no `enum` and no `pattern`
(`spec/integration/manifest.spec.yml`, `spec/integration/data_stream/manifest.spec.yml`,
`spec/input/manifest.spec.yml`). A nonexistent name passes `elastic-package
lint` **and** `elastic-package check` -- the latter still builds the zip.

### Do not confuse it with the enum-backed `type`

One nearby field *is* enum-backed: the data stream's own `type`, and its
`policy_templates[].type` equivalent in an input package. A bad value there is
rejected outright:

```
field type: type must be one of the following: "metrics", "logs", "synthetics", "traces", "profiles"
```

(`profiles` is marked technical preview in the spec.)

This matters most in an integration package, where the field holding the *input
name* is also called `type` -- just one level deeper, under `inputs`. It is not
the enum:

```yaml
# lints and checks green, builds a zip -- the input does not exist
policy_templates:
  - name: nginx
    inputs:
      - type: bogus_input_xyz
```

### How to check

Confirm an input against the agent's own capabilities -- the "Detected available
inputs and outputs" line in the agent log -- not against a passing build. The
scaffolder's `--inputs` allowlist is no substitute either; it is narrower than
what the agent supports (see
`create-integration/references/scaffold-commands.md`).

*(Verified with elastic-package v0.125.1 on a `format_version: "3.0.2"`
integration package.)*

---

## Agentless (Elastic Managed) deployment for API inputs

### The rule

A policy template that contains a `cel` or `httpjson` input MUST enable agentless deployment. This applies to new packages, and to existing packages when a change adds a `cel` or `httpjson` input to a policy template that does not have it yet. Users see agentless as "Elastic Managed" in Kibana; see `review-integration/references/repo-conventions.md` for the naming rule.

The two inputs only call a remote API, so Elastic can run them for the user. Shipping one without agentless is a gap reviewers have had to catch by hand: Netskope's REST API v2 data export support (elastic/integrations#21358) shipped without it.

```yaml
policy_templates:
  - name: <vendor>
    title: ...
    description: ...
    deployment_modes:
      default:
        enabled: true
      agentless:
        enabled: true
        release: beta
        organization: <organization>
        division: <division>
        team: <owning-team>
    inputs:
      - type: cel
        ...
```

- `release` is always `beta` when agentless support is added, for a new package or an existing one. It changes to `ga` only after the integration passes the Agentless ORR (operational readiness review), in its own change. Never set `ga` in the PR that adds agentless support. A package that is already `ga` keeps that value when a stream is added.
- `release` does not justify a `format_version` or Kibana bump. package-spec added it in 3.6.3 (elastic/package-spec#1130), but no older spec version rejects it: about 150 packages on elastic/integrations main declare it on lower `format_version` values, most on 3.3.2. Kibana reads it only from 9.5.0. When enabling agentless on an existing package, keep its `format_version` and `conditions.kibana.version`. A bump to 3.6.x is costly: Fleet only installs packages up to its built-in spec maximum (3.4 on Kibana 8.19 and 9.1, 3.5 on 9.2 and 9.3, 3.6 from 9.4), so a 3.6.x package also needs a `^9.4.0` Kibana floor and drops users on older stacks. It also turns on the 3.6.0 pipeline tag and `on_failure` validators.
- `organization`, `division` and `team` identify the team that owns the package; replace the placeholders, never copy another team's values. Take them from a sibling package with the same `owner.github`. For example, packages owned by `elastic/security-service-integrations` use `organization: security`, `division: engineering`, `team: security-service-integrations`, and observability packages use values such as `organization: observability`, `team: obs-signals-integrations-team`.

### Scope: `cel` and `httpjson` only

The rule is limited to `cel` and `httpjson` on purpose. Across elastic/integrations, they are the inputs our API packages actually run agentless (`cel` in 118 agentless-enabled packages, `httpjson` in 46). Other agentless-capable inputs belong to packages with their own guidance:

- `aws-cloudwatch` and `aws/metrics` (AWS packages): follow `input-configurations` -> `references/federated-identity-aws.md`.
- `azure/metrics`, cloudbeat inputs, `connectors-py`: owned by other teams; do not add or remove agentless on them as part of this rule.
- `entity-analytics`: the `entityanalytics_*` packages run agentless; follow `review-integration/checklists/entity-analytics-review-checklist.md`.

Do not enable agentless on packages that read the host (kernel, event logs, local files, network interfaces), even if they also have an API input. See `review-integration/references/repo-conventions.md`.

### Other inputs in the same policy template

Fleet decides per input whether it shows in agentless mode (`x-pack/platform/plugins/shared/fleet/common/services/agentless_policy_helper.ts` in elastic/kibana):

1. If the input declares `deployment_modes`, that list wins.
2. Otherwise the input is allowed unless its type is in `AGENTLESS_DISABLED_INPUTS` (`x-pack/platform/plugins/shared/fleet/common/constants/agentless.ts`). That list includes `tcp`, `udp`, `filestream`, `logfile`, `http_endpoint`, `winlog`, `aws-s3`, `gcs`, `azure-blob-storage`, `azure-eventhub`, `gcp-pubsub`, `o365audit` and `streaming`.

So a template that mixes `cel` with `aws-s3`, `gcs` or `tcp` needs no extra configuration: Fleet hides the listed inputs in agentless mode. Read the Kibana file for the current list rather than relying on the copy above. Add input-level `deployment_modes: ["default"]` only to an input whose type is not on the list but cannot run agentless:

```yaml
    inputs:
      - type: cel
        ...
      - type: some-input-not-on-the-fleet-list
        deployment_modes: ["default"]
        ...
```

### What goes with it

- **README**: `_dev/build/docs/README.md` needs the "Elastic Managed enabled integration" and "Agent-based installation" subsections. The `elastic-package create package` template still has an older commented "Agentless deployment" block; replace it with the current wording, for example from `packages/sentinel_one/_dev/build/docs/README.md`:

  ```markdown
  This integration supports both Elastic Managed and Agent-based installations.

  ### Elastic Managed enabled integration

  Elastic Managed integrations are only supported on Elastic Cloud Serverless and Elastic Cloud Hosted deployments. An Elastic Managed integration lets you ingest data from a cloud source while avoiding the orchestration, management, and maintenance associated with standard ingest infrastructure. Elastic runs the collector for you, so you can focus on your data instead of the infrastructure that collects it.

  For more information, refer to [Elastic Managed integrations](https://www.elastic.co/docs/manage-data/ingest/managed-integrations/managed-integrations) and the [Elastic Managed integrations FAQ](https://www.elastic.co/docs/manage-data/ingest/managed-integrations/managed-integrations-faq).

  ### Agent-based installation

  Elastic Agent must be installed. For more details, check the Elastic Agent [installation instructions](docs-content://reference/fleet/install-elastic-agents.md). You can install only one Elastic Agent per host.
  ```

- **Ingest pipeline**: no change for new packages. The `remove_agentless_tags` processor is only needed when the package's `conditions.kibana.version` admits a Kibana release that still injects `organization`/`division`/`team` (below 8.18.5, 8.19.0–8.19.1, 9.0.0–9.0.4, 9.1.0–9.1.1; fixed in elastic/kibana#230479). When enabling agentless on an existing package with such a constraint, add it to each `cel` and `httpjson` stream's pipeline. See `ingest-pipelines` -> "Opening processors for API inputs".
- **Changelog**: enabling agentless on an existing package is an `enhancement` with a minor bump. Keep it a separate entry from any bugfix in the same release.
- **Testing**: `elastic-package test system` runs agent-based only. Agentless is checked by `elastic-package check` (manifest schema) and by a manual install on Elastic Cloud or Serverless.

---

## format_version selection

### The rule

The `format_version` field in `manifest.yml` declares which package spec version the package conforms to. Always use the **minimum version that supports the features the package actually uses**, not the latest available spec version.

New packages use `"3.6.5"` with a `^9.4.0` Kibana floor (see `../SKILL.md`, which also gives the pair for a new package that must install on Kibana 8.19). For existing packages, higher versions are correct when the package uses features that require them.

### Why minimum matters

Using the latest spec version without needing its features:
- forces users to run a newer Kibana than necessary
- breaks backward compatibility for no reason
- makes it harder to determine which features the package actually depends on

### Feature-to-version mapping

Only bump when the package uses a feature introduced in a newer spec version:

| Feature | Minimum format_version |
|---------|----------------------|
| Basic package structure | 1.0.0 |
| Input-level variables | 2.0.0 |
| `elasticsearch.privileges` | 2.3.0 |
| `routing_rules.yml` support | 2.9.0 |
| `lifecycle` field | 3.0.0 |
| Secret variables (`secret: true`) | 3.0.0 |
| `elasticsearch.source_mode` | 3.0.3 |
| `var_groups` | 3.6.1 |
| `provider_permissions` | 3.6.4 |

See `format-version-features.md` for the full 3.5.0+ table, and `var-groups-and-provider-permissions.md` for schema details.

### When bumping is justified

A `format_version` bump is justified only when the PR also introduces a feature that requires the higher version. Review questions:

1. What `format_version` is declared?
2. Does the package use any feature that requires this version?
3. Could a lower version work?
4. If the PR bumps `format_version`, does it also introduce a feature that requires the bump?

**Worked example — Federated Identity:** introducing `provider_permissions` (and usually `var_groups`) requires `format_version: "3.6.4"`. That jump activates 3.6.0 pipeline tag / `on_failure` validators on files the federation change may not touch — apply only the bump first, run `elastic-package lint`, and land hygiene as a separate PR if needed before the federation change.

---

## Review checklist

- [ ] format_version matches package needs -- **HIGH** if wrong
- [ ] No variable shadowing across scopes -- **HIGH**
- [ ] Every `{{var}}` in templates declared in manifest -- **HIGH**
- [ ] Routing rules have dynamic_dataset + dynamic_namespace -- **HIGH** if routing_rules.yml present but flags missing
- [ ] YAML uses nested structure, not dotted keys -- **MEDIUM**
- [ ] Input names verified against agent capabilities, not a green lint -- **MEDIUM**
- [ ] A PR that adds agentless support sets `release: beta`, not `ga`; `ga` comes only after the Agentless ORR -- **MEDIUM**
- [ ] A policy template with a `cel` or `httpjson` input enables agentless (`deployment_modes.agentless.enabled: true` with `release`, `organization`, `division`, `team`) and the README has the Elastic Managed subsection -- **MEDIUM** when the input is new or changed in the PR (see **Agentless (Elastic Managed) deployment for API inputs**)
- [ ] All variables have title, description, type, required -- **MEDIUM**
- [ ] Defaults present for optional variables -- **LOW**
- [ ] Deprecated streams/inputs set `enabled: false` so the replacement is the default collection path (precedent: `o365` `audit`, `island_browser` `admin_actions`; formal `deprecated:` field available from format_version 3.6.0) -- **MEDIUM**
- [ ] If `var_groups` includes `identity_federation`: `vars` is `[role_arn, supports_identity_federation]` (no `external_id`) and `iac_template_url` points at `cloudformation-federated-identity-aws-<Kibana-floor>.yml` with no `param_ElasticResourceId` — not the GuardDuty-only CFT -- **HIGH** when in scope (see `input-configurations` -> `references/federated-identity-aws.md`)
- [ ] If `provider_permissions` is declared: `format_version >= 3.6.4` and IAM action names match the collector's real API calls -- **HIGH** when in scope
