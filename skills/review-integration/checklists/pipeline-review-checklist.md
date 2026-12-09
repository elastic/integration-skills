# Ingest pipeline review checklist

Severity-tagged checklist. Each item: what to check, violation criteria, severity.

### Prohibited patterns (quick reject)

- [ ] Pipeline does NOT set `event.ingested` -- managed by Elasticsearch -- **HIGH**
- [ ] No NEW use of `preserve_duplicate_custom_fields` anywhere in the data stream: manifest `vars` entry, `tags` entry in the stream template (`*.yml.hbs`), pipeline `if: ... ctx.tags.contains('preserve_duplicate_custom_fields')` conditional, or `_dev/test/pipeline/test-common-config.yml` tag. Check the manifest and template, not just the pipeline -- the variable is usually copied in before the pipeline conditional is. **HIGH** on a new package or a new data stream (directory added in the diff). Pre-existing use in an unchanged data stream is not a finding; see `references/domains/pipeline/rubric.md` and `conflict-resolutions.md` for the reroute exception
- [ ] Pipeline does NOT have a trailing `remove` processor deleting `event.original` based on absence of `preserve_original_event` tag -- deprecated pattern -- **HIGH**

### JSE00001 (event.original preservation)

- [ ] Rename `message` to `event.original` (if absent) with description and tag -- **HIGH** if missing
- [ ] Remove `message` when `event.original` is set, with description and tag -- **HIGH** if missing
- [ ] No additional processors modifying `event.original` after the initial rename -- **MEDIUM**

### Pipeline-level on_failure

- [ ] on_failure block present at pipeline level -- **HIGH** if missing
- [ ] First action: append full `error.message` using `_ingest.on_failure_*` template variables -- **HIGH** if wrong template
- [ ] Second: set `event.kind: pipeline_error` -- **HIGH** if missing
- [ ] Third: append `preserve_original_event` to `tags` -- **MEDIUM** if missing
- [ ] Order matters: error.message THEN event.kind THEN tags -- **MEDIUM** if wrong order

### ECS version

- [ ] Pipeline sets `ecs.version: 9.3.0` for standard streams -- **HIGH** if wrong version; must match the `build.yml` ECS pin. For entity data streams (`event.kind: asset`), apply the `entity_ecs_pin_minimum` floor from the [entity field catalog](../../entity-mappings/references/entity-field-catalog.md#ecs-availability-matrix) -- a pin at or above the floor is not a finding even below the new-package recommendation. For GenAI data streams (`gen_ai.*` fields), apply the `genai_ecs_pin_minimum` floor (`9.5.0`) from the [GenAI field catalog](../../genai-mappings/references/genai-field-catalog.md#ecs-availability-matrix)

### Processor-level checks

- [ ] Every processor has a `tag` field -- **MEDIUM** if missing
- [ ] ECS field mapping uses `rename` where possible, not `set` + `copy_from` duplication -- **MEDIUM**
- [ ] Mustache template syntax uses triple braces with single quotes: `'{{{field.name}}}'` not double braces `"{{field.name}}"` (double braces HTML-escape). Exception: `{{ IngestPipeline "..." }}` is Go template, not Mustache -- **MEDIUM**
- [ ] Grok patterns anchored with `^...$` for full-line matching -- **MEDIUM**
- [ ] `@timestamp` set from a parsed date field, not left as default ingest time -- **HIGH** if no date parsing
- [ ] Type conversions: numeric fields use `convert` processor for long/double -- **MEDIUM**

### Enrichment

- [ ] In NEW pipelines, geoip processors have an `if` condition checking field existence (e.g., `if: ctx.source?.ip != null`) in addition to `ignore_missing: true` -- the geoip database lookup is the expensive case worth guarding. Bare `ignore_missing: true` on user_agent, and on geoip in existing pipelines, is NOT a finding (see `references/conflict-resolutions.md`) -- **MEDIUM** (new pipelines, geoip only)
- [ ] When geoip is used for geolocation (e.g., `source.geo`), there must be a companion ASN lookup using `database_file: GeoLite2-ASN.mmdb` targeting `*.as`, followed by renames `*.as.asn` to `*.as.number` and `*.as.organization_name` to `*.as.organization.name` -- **HIGH** if geo enrichment present but ASN missing
- [ ] `related.ip` populated with every IP field the pipeline sets, one append per field, `allow_duplicates: false`, guarded by `if` condition -- **HIGH** if IP fields not in related.ip

### ECS categorization

- [ ] `event.kind`, `event.category`, `event.type`, `event.outcome` use only allowed ECS values -- **HIGH** if invalid values
- [ ] `event.category` and `event.type` are arrays: must use `append` processor, not `set` -- **HIGH** if using set
- [ ] Categorization values are semantically appropriate for the data (not just valid but correct) -- **MEDIUM**

### Opening processors for API inputs

- [ ] Collector-error `terminate` (on the CEL error placeholder shape): required on NEW CEL data streams, or where sibling pipelines in the same package already carry it (consistency). On existing pre-Agentless pipelines its absence is NOT a finding (at most a LOW modernization note) -- **MEDIUM** when missing in those two cases only
- [ ] `remove_agentless_tags` (`remove` of `organization`/`division`/`team` when all are strings, before any `terminate`) on `cel` and `httpjson` streams: required only when the package enables agentless AND its `conditions.kibana.version` admits a Kibana release without elastic/kibana#230479 (below 8.18.5, 8.19.0–8.19.1, 9.0.0–9.0.4, 9.1.0–9.1.1). Not required on packages limited to fixed releases (all new packages on `^9.4.0`); its presence on existing packages is a harmless no-op, not a finding -- **MEDIUM** when missing in the required case on a NEW `cel` or `httpjson` stream
- [ ] `terminate` must NOT be present on non-CEL streams, and `remove_agentless_tags` must NOT be present on streams whose inputs never run agentless (types on Fleet's `AGENTLESS_DISABLED_INPUTS`, such as `tcp`, `aws-s3`, `logfile`) -- **MEDIUM** if present for the wrong input type

### Deduplication for re-collected data

- [ ] If the data stream's input re-collects the same records on every interval (inventory, posture, feed, or any CEL program with no time watermark), the pipeline sets `_id` with a `fingerprint` processor over the record identifier plus a change marker (for example `json.id` + `json.updatedAt`), `ignore_missing: true`, placed right after `event.original` is decoded -- **HIGH** if absent on such a stream
- [ ] The fingerprint fields identify the *record version*, not the collection run: do not include `@timestamp`, `event.ingested`, or anything the collector sets per run, or every copy gets a fresh `_id` -- **HIGH** if a per-run field is in the fingerprint

### GenAI data streams

- [ ] Apply the detection rule and checklist in the [GenAI review checklist](../../genai-mappings/references/genai-review-checklist.md) (body decoding, message shape, scalars and depth in `flattened` fields, token totals, tool-call arrays, truncation tags), and read the GenAI references it names for each stream that fires -- severities as listed there

### Performance

- [ ] Cheap checks (conditionals, renames) before expensive operations (grok, geoip, user_agent) -- **LOW**
- [ ] Dissect preferred over grok when the format is fixed/delimited -- **LOW**

### Security

- [ ] No hardcoded sensitive values in processors -- **CRITICAL**
- [ ] Credential-shaped policy vars referenced by the stream (tokens, secrets, passwords, API keys) are declared with `secret: true` in the manifest -- **HIGH** if plain

### When reviewing a diff

Prioritize: the changed processors, their error handling (do they have processor-level on_failure or at least correct pipeline-level handling?), and their field declarations (are the new fields declared in fields/ files?).
