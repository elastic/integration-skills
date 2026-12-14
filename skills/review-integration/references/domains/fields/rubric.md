# Severity rubric — fields

Canonical review guidance for standalone and hosted reviewers. Apply the
[shared definitions and calibration](../severity-core.md) and
[shared conflict resolutions](../conflicts-core.md).

## Universal rules (same severity regardless of package age)

| Domain | Finding | Severity |
|--------|---------|----------|
| Fields | Pipeline field not in ecs.yml (non-dynamic-mapped type) | HIGH |
| Fields | Wrong field type | HIGH |
| Fields | Missing field description | LOW |
| Fields | build.yml ECS pin mismatches pipeline ecs.version | HIGH |

## Rules with new-vs-existing severity adjustment

| Domain | Finding | New package | Existing package |
|--------|---------|------------|-----------------|
| Fields | base-fields.yml wrong entry count | HIGH | MEDIUM (verify minimum entries present) |
| Fields | beats.yml absent | HIGH (file-based inputs) | MEDIUM for file-based; N/A for CEL/HTTPJSON |

## ECS field declarations

- Only flag missing `external: ecs` declarations when `elastic-package` would fail validation or the field type genuinely requires it (e.g., `geo_point`, `geo_shape`, `nested`, `flattened`)
- Standard keyword/date ECS fields that work via dynamic mapping do NOT need explicit declaration — do not flag their absence

## Version-related rules

Use these new/existing package adjustments for version-related findings.

| Rule | New package | Existing package |
|------|-----------|-----------------|
| `ecs.version` in pipeline | Must match the `build.yml` ECS pin -- HIGH on a mismatch. `9.3.0` or later is usual; a version is not a finding because it is older or newer than that. For entity data streams (`event.kind: asset`), apply the entity floor: the "ECS pin rule" paragraph of the [entity field catalog](../../../../entity-mappings/references/entity-field-catalog.md#ecs-availability-matrix), which is the rule `entity_ecs_pin_minimum` in [consistency-rules.md](../../consistency-rules.md#build-config-to-pipeline-consistency), instead of a version restated here. For GenAI data streams (`gen_ai.*` fields), apply the GenAI floor: the "Pin rule" paragraph of the [GenAI field catalog](../../../../genai-mappings/references/genai-field-catalog.md#ecs-availability-matrix), which is the rule `genai_ecs_pin_minimum` in [consistency-rules.md](../../consistency-rules.md#build-config-to-pipeline-consistency), instead of a version restated here | Any version is acceptable as long as it matches the `build.yml` ECS pin. Only HIGH if pipeline and build.yml are inconsistent with each other. |
| `build.yml` ECS pin | `git@v9.3.0` or later is usual (of the 50 packages added to elastic/integrations from May to December 2026, 18 pin 9.3.0, 9 pin 9.4.0 and 19 pin 9.5.0); a newer pin is not a finding. HIGH when the pin mismatches the pipeline `ecs.version`, or when a field declared with `external: ecs` does not exist at the pin (the build fails with `field is undefined`). An older pin with neither problem is not a finding. For entity data streams (`event.kind: asset`), apply the entity floor: the "ECS pin rule" paragraph of the [entity field catalog](../../../../entity-mappings/references/entity-field-catalog.md#ecs-availability-matrix), which is the rule `entity_ecs_pin_minimum` in [consistency-rules.md](../../consistency-rules.md#build-config-to-pipeline-consistency), instead of a pin restated here; a host may supply an `entity_ecs_pin` observation in `context/diagnostics.json` when a PR adds such a stream on a lower pin -- confirm the pipeline and `build.yml` in the checkout before reporting. For GenAI data streams (`gen_ai.*` fields), apply the GenAI floor: the "Pin rule" paragraph of the [GenAI field catalog](../../../../genai-mappings/references/genai-field-catalog.md#ecs-availability-matrix), which is the rule `genai_ecs_pin_minimum` in [consistency-rules.md](../../consistency-rules.md#build-config-to-pipeline-consistency), instead of a pin restated here | Must match pipeline `ecs.version`. Only HIGH if mismatch between the two, not because the version is older. A pin at or above the catalog floor is not a finding even when below the new-package recommendation. |

## Field-file details

New `base-fields.yml` uses six entries. For existing packages, verify the minimum
`data_stream.type`, `data_stream.dataset`, `data_stream.namespace`, and `@timestamp`.
Missing `event.module` or `event.dataset` is MEDIUM. CEL and HTTPJSON inputs do not
emit `log.offset`, so they do not require `beats.yml`.
