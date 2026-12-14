# Field mapping review checklist

Each item has an id (`FLD-1`). Ids are stable: a new item takes the next free number wherever it is
placed, and the number of a removed item is not used again. A host may ask for the id of the rule
behind a finding.

### Build configuration

- [ ] FLD-1 `_dev/build/build.yml` exists when any field files are present -- **HIGH** if missing
- [ ] FLD-2 Every field declared with `external: ecs` exists at the ECS reference the package pins (`git@v9.3.0` or later is usual for a new package; a newer pin is not a finding, and an older pin is a finding only for a field it lacks) -- **HIGH** if a declared field is undefined at the pin. For packages with entity data streams (`event.kind: asset`), apply the entity floor: the "ECS pin rule" paragraph of the [entity field catalog](../../entity-mappings/references/entity-field-catalog.md#ecs-availability-matrix), which is the rule `entity_ecs_pin_minimum` in [consistency-rules.md](../references/consistency-rules.md#build-config-to-pipeline-consistency) -- a pin at or above the floor is not a finding even below the new-package recommendation. For packages with GenAI data streams (`gen_ai.*` fields), apply the GenAI floor: the "Pin rule" paragraph of the [GenAI field catalog](../../genai-mappings/references/genai-field-catalog.md#ecs-availability-matrix), which is the rule `genai_ecs_pin_minimum` in [consistency-rules.md](../references/consistency-rules.md#build-config-to-pipeline-consistency)
- [ ] FLD-3 ECS pin consistent with `ecs.version` set in pipeline -- **HIGH** if mismatch

### base-fields.yml

- [ ] FLD-4 Exists in every data stream's `fields/` directory -- **HIGH** if missing
- [ ] FLD-5 Exactly 6 entries: `data_stream.type`, `data_stream.dataset`, `data_stream.namespace`, `event.module`, `event.dataset`, `@timestamp` -- **HIGH** if wrong entries
- [ ] FLD-6 All 6 entries use `external: ecs` (all are ECS fields; descriptions inherited from ECS) -- **HIGH** if missing
- [ ] FLD-7 `event.module` and `event.dataset` override `type: constant_keyword` with `value` -- **MEDIUM**
- [ ] FLD-8 `event.module` value matches package name -- **MEDIUM**
- [ ] FLD-9 `event.dataset` value matches `<package>.<stream>` -- **MEDIUM**
- [ ] FLD-10 `@timestamp` uses single-quoted key `'@timestamp'` with `external: ecs` -- **MEDIUM**

### ECS fields (ecs.yml)

- [ ] FLD-11 ECS fields set by the pipeline are declared in `fields/ecs.yml` using `name` + `external: ecs`. When the `conditions.kibana.version` floor is >= 8.13.0, declarations are required ONLY for `geo_point` on non-standard parent prefixes, `geo_shape`, `nested`, `flattened`, or where `elastic-package` fails validation; if the constraint admits stacks below 8.13, EVERY pipeline-set ECS field needs a declaration -- **HIGH** if missing in either case
- [ ] FLD-12 Standard keyword/date and standard-prefix geo ECS fields on packages with `conditions.kibana.version` floor >= 8.13.0 are covered by the `ecs@mappings` component template (applied by the stack from 8.13; package-spec version is not the gate) -- their absence from `ecs.yml` is NOT a finding, and existing `external: ecs` declarations are NOT removable-noise findings either
- [ ] FLD-13 No extra metadata on ECS fields beyond `name` and `external: ecs` (except where type/value overrides are explicitly needed) -- **LOW**

### Custom fields (fields.yml)

- [ ] FLD-14 Correct types: `keyword` for identifiers, `long`/`double` for numbers, `date` for timestamps, `ip` for IP addresses -- **HIGH** if wrong type
- [ ] FLD-15 Vendor-namespaced under appropriate group (not at root level) -- **MEDIUM**
- [ ] FLD-16 No `geo_point` fields at root level -- geo fields nested under parent entities (`source.geo`, `destination.geo`, etc.) -- **HIGH** if at root
- [ ] FLD-17 No duplicate field definitions across field files -- **MEDIUM**
- [ ] FLD-18 Every declared field should be written by the pipeline -- **MEDIUM** if orphan declaration

### Field descriptions

- [ ] FLD-19 Every field has a `description` set -- **LOW** if empty
- [ ] FLD-20 Descriptions are meaningful, not just the field name restated -- **LOW**

### ECS categorization values

- [ ] FLD-21 `event.kind`: only `alert`, `asset`, `enrichment`, `event`, `metric`, `state`, `pipeline_error`, `signal` -- **HIGH** if invalid
- [ ] FLD-22 `event.category`: only allowed values (api, authentication, configuration, database, driver, email, file, host, iam, intrusion_detection, library, malware, network, package, process, registry, session, threat, vulnerability, web) -- **HIGH** if invalid
- [ ] FLD-23 `event.type`: only allowed values (access, admin, allowed, change, connection, creation, deletion, denied, device, end, error, group, indicator, info, installation, protocol, start, user) -- **HIGH** if invalid
- [ ] FLD-24 `event.outcome`: only `failure`, `success`, `unknown` -- **HIGH** if invalid
- [ ] FLD-25 Values are semantically appropriate for the data source -- **MEDIUM**
- [ ] FLD-26 `event.kind: asset` and entity/inventory data streams (one-document-per-entity snapshots of users, hosts, devices, apps) go together: entity streams set `asset` (not `event` or `state`), and `asset` never appears on event logs, metric streams, or findings streams -- **MEDIUM** either way
- [ ] FLD-27 GenAI data streams: apply the detection rule and checklist in the [GenAI review checklist](../../genai-mappings/references/genai-review-checklist.md) (`nested` and `flattened` definitions, fields not in the pinned ECS release, provider and operation values, message shape, content-capture docs), and read the GenAI references it names for each stream that fires -- severities as listed there

### When reviewing a diff

Check: are new fields from changed pipeline processors declared? Are removed pipeline fields cleaned up from declarations? Do type changes in the pipeline match field type declarations?
