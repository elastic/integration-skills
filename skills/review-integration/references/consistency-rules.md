# Cross-domain consistency rules

Rules that span multiple skills. Each rule specifies which files to compare.

This file is the authoritative inventory of cross-domain rules. Each rule
group carries a rule key and the domain that owns it, so a review split
across domains knows who judges what. **In a single-pass review you own
every rule below** -- the owner annotations tell you which domain tag the
finding takes, not which rules to skip.

A reviewer that checks another reviewer's claim uses the same rules. Each
rule names the files to compare, and a claim made under a rule is true only
when those files show it at the commit under review.

> **Rule keys:** a host may name a rule by its key in its output, its checks
> or its metrics (`vera-review-bot` does for the keys that have a host
> observation). Do not rename or reuse a key; add a new one for a new rule.

## Pipeline to fields consistency

- Every field SET by a pipeline processor (rename target, set target, append target, convert target) must have a declaration in `fields/ecs.yml` (if ECS) or `fields/fields.yml` (if custom) -- EXCEPT standard keyword/date and standard-prefix geo ECS fields on packages whose `conditions.kibana.version` floor is >= 8.13.0, which the `ecs@mappings` component template (applied by the stack at install time from 8.13; package-spec version is not the gate) maps dynamically. For those packages, declarations are required only for types dynamic mapping cannot infer (geo_point on non-standard prefixes, geo_shape, nested, flattened) or where `elastic-package` fails validation (see `conflict-resolutions.md`).
- Every field DECLARED in field files should be written by the pipeline. Declared-but-never-written fields indicate stale declarations or missing pipeline logic.
- Field types must match: a field extracted as a number must not be declared as `keyword` unless specifically needed for range queries.

Rule key: `pipeline_set_fields_declared` -- owned by the pipeline reviewer.

## Build config to pipeline consistency

- `_dev/build/build.yml` must exist when field files are present.
- ECS reference pin in build.yml must match the `ecs.version` value set in the pipeline. New packages usually pin `git@v9.3.0` or later (`ecs.version: 9.3.0`); any ECS version is acceptable as long as the pipeline and build.yml are consistent with each other and every field declared with `external: ecs` exists at the pin. Only flag HIGH if there is a mismatch between the two or a declared field is undefined at the pin, not because the version is older or newer than the usual one.

Rule key: `ecs_pin_judgment_residue` -- owned by the pipeline reviewer.

- A package containing an entity data stream must pin `git@v9.4.0` or higher in `_dev/build/build.yml` (`git@v9.5.0` is the recommendation for new packages). Compare the pin against each data stream's entity classification: `entity.attributes.*`, `entity.lifecycle.*`, and `entity.relationships.*` leaf fields are undefined at `git@v9.3.0` and fail the build. This is a presence check on the pin, not a judgment call.

Rule key: `entity_ecs_pin_minimum` -- reviewed against source by the reviewer; optional tooling provides evidence only.

- A package containing a GenAI data stream must pin `git@v9.5.0` or higher in `_dev/build/build.yml`, with a matching `ecs.version` in the pipelines. Compare the pin against each data stream's GenAI classification: `gen_ai.provider.name` and the `flattened` content fields (`gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.system_instructions`, `gen_ai.tool.definitions`, `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`) do not exist below `v9.5.0`, and older pins only have the removed `gen_ai.system`. **HIGH** on a new GenAI stream; **MEDIUM** on an existing GenAI stream that the change touches. A package that maps `gen_ai.conversation.id`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.cache_write.input_tokens` or `gen_ai.tool.source.*` must pin `git@v9.6.0` (they do not exist below it): **HIGH** when the change adds the field; **LOW** for a pre-existing local definition in a stream the change does not touch, as in the GenAI review checklist. See the [GenAI field catalog](../../genai-mappings/references/genai-field-catalog.md#ecs-availability-matrix).

Rule key: `genai_ecs_pin_minimum` -- reviewed against source by the reviewer.

## Manifest to template consistency

A stream template (`agent/stream/*.yml.hbs`) may reference a variable declared at any of three sites, and all three count as declared:

- the data stream `manifest.yml`, under `streams[].vars`;
- the root `manifest.yml`, under `policy_templates[].vars`;
- the root `manifest.yml`, under `policy_templates[].inputs[].vars` for the stream's input type -- the usual home of settings shared across streams (`proxy_url`, `ssl`, OAuth credentials).

Handlebars block parameters (`{{#each tags as |tag|}}` ... `{{tag}}`) and helper names (`#if`, `#contains`, `escape_string`) are not variables and need no declaration.

Check per stream, not per diff hunk. For every data stream the change touches, list the variables its manifest declares and the variables its templates reference side by side, then reconcile in both directions. A template reference counts in every form: `{{x}}`, `{{ x }}`, `{{{x}}}`, and block helper arguments such as `{{#if x}}`, `{{#unless x}}`, `{{else if x}}`, `{{#each x}}`, `{{#contains "v" x}}`. The spaced and block-helper forms are where real bugs hide.

- Every variable declared in data stream `manifest.yml` must be referenced in at least one stream template (`agent/stream/*.yml.hbs`).
- No unused variables (declared but never referenced, in any form above, in any template).
- Variable names in manifest must match exactly what the template references.
- A variable a template references but no site declares renders empty when the policy is compiled. Before reporting one as undeclared, read the root `manifest.yml` and check the `inputs[].vars` block for the stream's input type; a tool report or digest that lists only stream-level declarations is not sufficient evidence.
- **Mismatch pairing is HIGH.** An unused manifest variable together with an undeclared template variable of a similar name in the same stream (`interval` / `bucket_list_interval`, `api_timeput` / `api_timeout`, `enrich_host_metadata` / `enrich_metadata`) means the user-facing setting does nothing. Report it as HIGH under `domain:consistency` even when the change did not introduce it. A single-direction result without a partner is often harmless (a `{{#if x}}` guard in a template shared by streams that declare `x`, a leftover branch for a removed setting) and stays a judgment call.
- **Templates copied from a sibling stream.** When a new data stream's template was copied from an existing stream in the same package, diff the two templates in both directions and check every variable name that differs against the new stream's manifest. Comparing the copy only against its sibling makes a copied bug look correct.
- **Policy test key presence.** Every variable set under `vars:` in a `_dev/test/policy/*.yml` fixture should produce a visible effect in the matching `.expected` file: the value appears, or a block guarded by the variable is rendered. A fixture that sets a variable whose value is absent from its `.expected` is direct evidence that the template does not read that name. Reading the `.expected` for this one key-presence check (for example, grepping for the fixture's value) is a narrow, explicit exception to the generated-output exclusion; do not read it for anything else.
- **Pre-existing findings.** When this check surfaces a mismatch the change did not introduce, report it in a separate "Pre-existing" list under Cross-Domain Consistency. It keeps its severity so the package gets fixed, but it does not affect the verdict for the change under review.

Rule key: `template_vars_judgment_residue` -- owned by the input reviewer.

## Root manifest to data stream manifest

- Data stream `manifest.yml` must NOT set its own `format_version` or `conditions` -- these belong only in the root manifest.
- Root manifest `format_version` and `conditions.kibana.version` must agree with each other and with what the package uses. A new package takes `"3.6.5"` with `"^9.4.0"`; flag as HIGH a new package below either. For an existing package neither has a fixed value: `format_version` must have the features used (Federated Identity needs `3.6.4` or later), and every Kibana line the constraint admits must be able to read it and to provide the agent and Kibana features the package uses. An existing package's constraint is not a finding because it is low. The Kibana lines, the spec each reads and the severities are in the [structure rubric](domains/structure/rubric.md#the-kibana-floor-and-the-package-spec). For existing packages, raise a mismatch only when the pull request changes either value or adds the feature that needs the newer version.

Rule key: `stream_manifest_root_duplication` -- owned by the structure reviewer.

## Test coverage

- Review handwritten pipeline inputs and test configurations for scenario coverage: if a router sends to sub-pipelines, check that relevant branches have test input.
- Input fixtures follow naming: `test-<package>-<datastream>-<type>-sample.log` (or `.json`).
- `test-common-config.yml` should include `fields.tags: [preserve_original_event]`. The file is optional in package-spec: its absence is MEDIUM when a pipeline of the data stream reads `tags` (for example to keep or remove `event.original` by that tag), since no pipeline test reaches that branch, and LOW when no pipeline depends on it.
- `source.geo.*` fields should NOT be in `dynamic_fields`. For new packages, fix the field declarations instead. For existing packages where that is not in scope, `source.geo` in `dynamic_fields` may be an acceptable workaround -- note as technical debt.
- Do not read or compare generated expected outputs. Snapshot freshness, generation, and pipeline-output mismatches belong to `elastic-package` in CI, not review findings. The only exception is the policy test key-presence check described under "Manifest to template consistency".

Rule key: `fixtures_cover_pipeline_branches` -- owned by the tests reviewer.

## Generated sample events

Do not read `sample_event*.json` or audit its freshness/provenance. Leave generated
artifact validation to CI. A supplied compact test digest is optional evidence
for demanding scenarios only; it does not justify reading raw snapshots.

## Routing rules to manifest datasets

- Every target dataset named by a package-local routing rule (`data_stream/*/routing_rules.yml`) must be a dataset the package actually defines -- compare each rule's `target_dataset` against the data stream directory names and any `elasticsearch.index_template.data_stream.dataset` override in the data stream manifests. A rule pointing at a dataset the package does not ship routes documents into an index nobody owns.
- Routing to a dataset owned by a different package is valid only when that package is a declared dependency of the deployment; say so in the finding rather than assuming it is a typo.

Rule key: `routing_rule_targets` -- owned by the pipeline reviewer.

## Dashboards to fields and manifest

- Every field a dashboard panel references (in its query, filter, axis, or column configuration) must be declared in some `fields/*.yml` of the package, or be an ECS field the pipeline sets. A dashboard referencing an undeclared field renders empty and gives no error.
- Every dataset a dashboard filters on (`data_stream.dataset: <value>`) must be a dataset the package ships.
- Compare `kibana/dashboard/*.json` against `data_stream/*/fields/*.yml` and the data stream manifests.

Rule key: `dashboard_references_exist` -- owned by the dashboard reviewer.

## Kibana asset reference resolution

- Every by-reference panel, saved search, index pattern, or map a Kibana asset points at must resolve to an asset the package ships under `kibana/`. An unresolvable reference breaks the asset at install time.
- This is a presence check across `kibana/**/*.json` -- the referenced id either exists in the package or it does not.

Rule key: `kibana_reference_resolution` -- reviewed against source by the reviewer; optional tooling provides evidence only.

## ILM and lifecycle consistency across data streams

- ILM policies and lifecycle settings must be consistent across the package's data streams. Compare `data_stream/*/lifecycle.yml` and any `elasticsearch.ilm_policy` set in the data stream manifests: streams carrying the same kind of data should not have divergent retention without a reason visible in the change.
- A lifecycle policy on some streams and not others is a finding only when the streams are comparable; a metrics stream and a logs stream legitimately differ.
- A data stream whose input re-collects the whole collection every interval (see `cel_cursor_and_relist_bound` below) and has neither an attached ILM policy nor a `lifecycle.yml` is a finding regardless of what sibling streams do.

Rule key: `ilm_lifecycle_consistency` -- owned by the structure reviewer.

## Retention assets and README

Fleet applies retention differently per deployment type. On stateful stacks (self-managed, Elastic Cloud Hosted) the data stream manifest's `ilm_policy` names a policy shipped at `elasticsearch/ilm/<name>.json`; `lifecycle.yml` is ignored there. On Serverless, ILM does not exist and Fleet applies `lifecycle.yml` (`data_retention`) instead. A package that bounds growth must therefore ship **both**, and they must agree.

- A data stream with `elasticsearch/ilm/*.json` but no `ilm_policy:` in its `manifest.yml` is a finding: the policy is installed but never attached, so stateful backing indices fall back to the default `logs` policy, which never deletes (elastic/integrations#21661 fixed this in ti_misp).
- A data stream with `ilm_policy` but no `lifecycle.yml` (or package-level `lifecycle.yml`) is a finding: Serverless deployments have no retention at all.
- A data stream with `lifecycle.yml` but no ILM policy is a finding unless the package is Serverless-only: stateful deployments get the default `logs` policy.
- The ILM delete age and the lifecycle `data_retention` should express the same intent. ILM `delete.min_age` counts from rollover, so the effective stateful retention is between `min_age` and `rollover.max_age + min_age`; a 2d/3d ILM policy next to a 30d lifecycle (or the reverse) is a finding.
- Data stream lifecycle `data_retention` is counted the same way: per backing index, from its rollover ([data stream lifecycle](https://www.elastic.co/docs/manage-data/lifecycle/data-stream#data-streams-lifecycle-how-it-works)). A document stays for the retention plus up to one rollover interval, so text that says "deleted N days after it is ingested" is inaccurate on both deployment types.
- Every data stream that ships retention must be covered in `_dev/build/docs/README.md`: the period, the reason (usually repeated collection per interval), which mechanism applies on stateful versus Serverless, and how to override each (edit the ILM policy; `PUT _data_stream/<name>/_lifecycle` on Serverless). Compare `data_stream/*/lifecycle.yml`, `data_stream/*/manifest.yml` `ilm_policy`, and `elasticsearch/ilm/` against the README.
- README text that describes only ILM, or only a lifecycle, or states "deleted after N days" without saying which deployment type that applies to, is incomplete.

Rule key: `retention_assets_and_readme` -- owned by the structure reviewer.

## CEL cursor placement and re-list bound

- In every CEL stream template, pagination position (page token, offset, next URL, worklist, "more pending" flag) must be read from and written to `state.cursor.*`. Top-level `state.<position>` is lost on restart and the walk restarts from the beginning. Compare the keys the program reads before its request against the keys it writes under `cursor`.
- A CEL stream that sends no change-timestamp lower bound to the API (fetches the full collection every interval) must have a `fingerprint → _id` processor in `elasticsearch/ingest_pipeline/default.yml` and bounded retention on both deployment types: `ilm_policy` + `elasticsearch/ilm/*.json` for stateful and `lifecycle.yml` for Serverless (see `retention_assets_and_readme`). Compare the stream template, the pipeline, and the data stream directory.

Rule key: `cel_cursor_and_relist_bound` -- owned by the input reviewer.

## Link files

- A `*.link` file stands for a copy of another file of the repository. Its first line has the included file's path, relative to the link file's folder, and the SHA-256 of that file's content. `elastic-package check` fails with "linked file is not up to date" when the recorded checksum is not that of the content, and a link with no checksum is never up to date (`internal/files/linkedfiles.go` in elastic/elastic-package).
- A link goes stale when its included file changes and the link file is not in the diff. CI fails on a stale link until it is refreshed (`elastic-package links update`), so a stale checksum is not a review finding.
- Review a link file as the file it stands for. A change to a shared field file or template changes every data stream that links to it: look for the links that name the file, not only at the link files the change touches, and read the change against each of them. CI does not do this part.

Rule key: `link_checksum` -- the checksum is enforced by CI; a host's `link_checksum` observation is context, not a finding.

## Repeated keys

- A YAML or JSON mapping that names one key twice is rejected by some parsers and accepted by others, which keep one value and drop the other without a word: an ingest processor with two `if` keys runs on one condition, a saved object with two `options` keys loses one set.
- HIGH when the dropped value changes behaviour (a condition, a processor option, a setting a user relies on); MEDIUM when the two values are equal or the dropped one is cosmetic. Name both lines. Do not say which value survives unless you know the parser that reads the file.
- Generated outputs and `.hbs` templates are outside this rule: a template is not YAML until it is rendered.

Rule key: `duplicate_key` -- reviewed against source by the reviewer; a host may supply a `duplicate_key` observation as evidence.

## README to package reality

- The README (`_dev/build/docs/README.md`, and the generated `docs/README.md`) must describe what the package actually ships: every data stream it lists must exist, every data stream the package defines should be documented, and the described inputs, requirements, and setup steps must match the manifests.
- Compare the README against the root manifest, the data stream directories, the data stream manifests, and the pipelines. A README describing a data stream that was renamed or removed in the same change is a finding, as is one describing fields the pipelines no longer produce.
- Every statement about behaviour that the documentation or a changelog entry makes must be true of the code at this commit. Check the statements a change adds, and the ones it makes untrue:
  - how a stream collects: "a full snapshot on every interval" is false when the template keeps a cursor and asks for changes since it;
  - a version requirement, against `conditions` in the manifest and the versions the features need;
  - an instruction, against what it acts on: editing the package's ILM policy does nothing for a data stream that references none;
  - what is redacted or removed, against the processors that do it;
  - a field said to be populated, against the pipeline;
  - troubleshooting advice, for each stream it names;
  - new text against existing notes about the same stream.
- A changelog entry describes its own package's diff. In a change that edits many packages with one description, read each package's entry against that package's changes: a description that is true of some is false of the others.
- MEDIUM when a user would act on the false statement or be misled about what is collected or protected; LOW otherwise.

Rule key: `readme_matches_package_reality` -- owned by the structure reviewer.
