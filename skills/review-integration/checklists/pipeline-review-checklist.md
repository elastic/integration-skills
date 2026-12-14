# Ingest pipeline review checklist

Severity-tagged checklist. Each item: what to check, violation criteria, severity.

Each item has an id (`PIPE-1`). Ids are stable: a new item takes the next free number wherever it is
placed, and the number of a removed item is not used again. A host may ask for the id of the rule
behind a finding.

### Prohibited patterns (quick reject)

- [ ] PIPE-1 Pipeline does NOT set `event.ingested` -- managed by Elasticsearch -- **HIGH**
- [ ] PIPE-2 No NEW use of `preserve_duplicate_custom_fields` anywhere in the data stream: manifest `vars` entry, `tags` entry in the stream template (`*.yml.hbs`), pipeline `if: ... ctx.tags.contains('preserve_duplicate_custom_fields')` conditional, or `_dev/test/pipeline/test-common-config.yml` tag. Check the manifest and template, not just the pipeline -- the variable is usually copied in before the pipeline conditional is. **HIGH** on a new package or a new data stream (directory added in the diff). Pre-existing use in an unchanged data stream is not a finding; see `references/domains/pipeline/rubric.md` and `conflict-resolutions.md` for the reroute exception
- [ ] PIPE-3 Pipeline does NOT have a trailing `remove` processor deleting `event.original` based on absence of `preserve_original_event` tag -- deprecated pattern -- **HIGH**

### JSE00001 (event.original preservation)

- [ ] PIPE-4 Rename `message` to `event.original` (if absent) with description and tag -- **HIGH** if missing
- [ ] PIPE-5 Remove `message` when `event.original` is set, with description and tag -- **HIGH** if missing
- [ ] PIPE-6 No additional processors modifying `event.original` after the initial rename -- **MEDIUM**

### Pipeline-level on_failure

- [ ] PIPE-7 on_failure block present at pipeline level -- **HIGH** if missing
- [ ] PIPE-8 First action: append full `error.message` using `_ingest.on_failure_*` template variables -- **HIGH** if wrong template
- [ ] PIPE-9 Second: set `event.kind: pipeline_error` -- **HIGH** if missing
- [ ] PIPE-10 Third: append `preserve_original_event` to `tags` -- **MEDIUM** if missing
- [ ] PIPE-11 Order matters: error.message THEN event.kind THEN tags -- **MEDIUM** if wrong order

### ECS version

- [ ] PIPE-12 Pipeline sets `ecs.version` to the version of the `build.yml` ECS pin (`9.3.0` or later is usual; a newer version is not a finding) -- **HIGH** if the two differ. For entity data streams (`event.kind: asset`), apply the entity floor: the "ECS pin rule" paragraph of the [entity field catalog](../../entity-mappings/references/entity-field-catalog.md#ecs-availability-matrix), which is the rule `entity_ecs_pin_minimum` in [consistency-rules.md](../references/consistency-rules.md#build-config-to-pipeline-consistency) -- a pin at or above the floor is not a finding even below the new-package recommendation. For GenAI data streams (`gen_ai.*` fields), apply the GenAI floor: the "Pin rule" paragraph of the [GenAI field catalog](../../genai-mappings/references/genai-field-catalog.md#ecs-availability-matrix), which is the rule `genai_ecs_pin_minimum` in [consistency-rules.md](../references/consistency-rules.md#build-config-to-pipeline-consistency)

### Processor-level checks

- [ ] PIPE-13 Every processor has a `tag` field -- **MEDIUM** if missing
- [ ] PIPE-14 ECS field mapping uses `rename` where possible, not `set` + `copy_from` duplication -- **MEDIUM**
- [ ] PIPE-15 Mustache template syntax uses triple braces with single quotes: `'{{{field.name}}}'` not double braces `"{{field.name}}"` (double braces HTML-escape). Exception: `{{ IngestPipeline "..." }}` is Go template, not Mustache -- **MEDIUM**
- [ ] PIPE-16 Grok patterns anchored with `^...$` for full-line matching -- **MEDIUM**
- [ ] PIPE-17 `@timestamp` set from a parsed date field, not left as default ingest time -- **HIGH** if no date parsing
- [ ] PIPE-18 Type conversions: numeric fields use `convert` processor for long/double -- **MEDIUM**

### Enrichment

- [ ] PIPE-19 In NEW pipelines, geoip processors have an `if` condition checking field existence (e.g., `if: ctx.source?.ip != null`) in addition to `ignore_missing: true` -- the geoip database lookup is the expensive case worth guarding. Bare `ignore_missing: true` on user_agent, and on geoip in existing pipelines, is NOT a finding (see `references/conflict-resolutions.md`) -- **MEDIUM** (new pipelines, geoip only)
- [ ] PIPE-20 When geoip is used for geolocation (e.g., `source.geo`), there must be a companion ASN lookup using `database_file: GeoLite2-ASN.mmdb` targeting `*.as`, followed by renames `*.as.asn` to `*.as.number` and `*.as.organization_name` to `*.as.organization.name` -- **HIGH** if geo enrichment present but ASN missing
- [ ] PIPE-21 `related.ip` populated with every IP field the pipeline sets, one append per field, `allow_duplicates: false`, guarded by `if` condition -- **HIGH** if IP fields not in related.ip

### ECS categorization

- [ ] PIPE-22 `event.kind`, `event.category`, `event.type`, `event.outcome` use only allowed ECS values -- **HIGH** if invalid values
- [ ] PIPE-23 `event.category` and `event.type` are arrays: written by `append`, or by a `set` whose `value` is a YAML list (a common and correct form) -- **HIGH** if a `set` writes a scalar value (a string where ECS wants an array) or overwrites a value that an earlier processor or pipeline wrote (a category is lost); **LOW** at most (consistency) for a `set` with a list value on a field that nothing earlier writes
- [ ] PIPE-24 Categorization values are semantically appropriate for the data (not just valid but correct) -- **MEDIUM**

### Opening processors for API inputs

- [ ] PIPE-25 Collector-error `terminate` (on the CEL error placeholder shape): required on NEW CEL data streams, or where sibling pipelines in the same package already carry it (consistency). On existing pre-Agentless pipelines its absence is NOT a finding (at most a LOW modernization note) -- **MEDIUM** when missing in those two cases only
- [ ] PIPE-26 `remove_agentless_tags` (`remove` of `organization`/`division`/`team` when all are strings, before any `terminate`) on `cel` and `httpjson` streams: required only when the package enables agentless AND its `conditions.kibana.version` admits a Kibana release without elastic/kibana#230479 (below 8.18.5, 8.19.0–8.19.1, 9.0.0–9.0.4, 9.1.0–9.1.1). Not required on packages limited to fixed releases (for example `^9.4.0`, or `^8.19.2 || ^9.4.0`; a constraint of `^8.19.0 || ^9.4.0` admits 8.19.0 and 8.19.1 and does need it); its presence on existing packages is a harmless no-op, not a finding -- **MEDIUM** when missing in the required case on a NEW `cel` or `httpjson` stream
- [ ] PIPE-27 `terminate` must NOT be present on non-CEL streams, and `remove_agentless_tags` must NOT be present on streams whose inputs never run agentless (types on Fleet's `AGENTLESS_DISABLED_INPUTS`, such as `tcp`, `aws-s3`, `logfile`) -- **MEDIUM** if present for the wrong input type

### Deduplication for re-collected data

- [ ] PIPE-28 If the data stream's input re-collects the same records on every interval (inventory, posture, feed, or any CEL program with no time watermark), the pipeline sets `_id` with a `fingerprint` processor over the record identifier plus a change marker (for example `json.id` + `json.updatedAt`), `ignore_missing: true`, placed right after `event.original` is decoded -- **HIGH** if absent on such a stream
- [ ] PIPE-29 The fingerprint fields identify the *record version*, not the collection run: do not include `@timestamp`, `event.ingested`, or anything the collector sets per run, or every copy gets a fresh `_id` -- **HIGH** if a per-run field is in the fingerprint

### GenAI data streams

- [ ] PIPE-39 Apply the detection rule and checklist in the [GenAI review checklist](../../genai-mappings/references/genai-review-checklist.md) (body decoding, message shape, scalars and depth in `flattened` fields, token totals, tool-call arrays, truncation tags), and read the GenAI references it names for each stream that fires -- severities as listed there

### Performance

- [ ] PIPE-30 Cheap checks (conditionals, renames) before expensive operations (grok, geoip, user_agent) -- **LOW**
- [ ] PIPE-31 Dissect preferred over grok when the format is fixed/delimited -- **LOW**

### Security

- [ ] PIPE-32 No hardcoded sensitive values in processors -- **CRITICAL**
- [ ] PIPE-33 Credential-shaped policy vars referenced by the stream (tokens, secrets, passwords, API keys) are declared with `secret: true` in the manifest -- **HIGH** if plain

### Scripts that redact, sanitise or reshape

For each `script` processor the change adds or edits, ask what happens when a value is not the shape the script expects: absent, null, empty, a list where it expects a string, a map where it expects a list, shorter than it indexes.

- [ ] PIPE-34 A script that removes or masks sensitive content fails closed: when the value it decides on is absent, empty or of another type, the content is dropped, not kept. A comparison such as `ctx.kind == 'secret'` is false for `['secret']` and for `''`, and the content then stays in `_source` -- **HIGH** if an unexpected shape lets sensitive content through
- [ ] PIPE-35 The removal reaches the same structure where it is nested: each item of a list, and each object of a list or watch response, not only the top-level object -- **MEDIUM** (**HIGH** for sensitive content)
- [ ] PIPE-36 A type guard leaves a value that the later processors and the field mapping accept: a guard that admits more types than the next comparison or the mapping can take only moves the failure -- **MEDIUM**
- [ ] PIPE-37 Normalising an empty value also covers the key being absent, which is what a source that omits empty fields sends -- **MEDIUM**
- [ ] PIPE-38 An index into a list or into the result of a split is used only after the length is checked, and a placeholder or wildcard value (`-`, `*`, an empty segment) is not treated as a real identifier -- **MEDIUM**; **HIGH** if ordinary events fail into `pipeline_error`

### When reviewing a diff

Prioritize: the changed processors, their error handling (do they have processor-level on_failure or at least correct pipeline-level handling?), and their field declarations (are the new fields declared in fields/ files?).
