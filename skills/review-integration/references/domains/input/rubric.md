# Severity rubric — input

Canonical review guidance for standalone and hosted reviewers. Apply the
[shared definitions and calibration](../severity-core.md) and
[shared conflict resolutions](../conflicts-core.md).
Also read the [relevant conflict resolutions](conflict-resolutions.md).

CEL-specific rows apply only when a CEL input is in scope.

## Universal rules (same severity regardless of package age)

| Domain | Finding | Severity |
|--------|---------|----------|
| CEL | want_more true on error path | CRITICAL |
| CEL | No pagination termination | CRITICAL |
| CEL | Handlebars in program block | CRITICAL |
| CEL | Secrets not in redact.fields | HIGH |
| CEL | Verify error shape matches intended recovery behavior | MEDIUM |
| CEL | .as() depth exceeds 5 (hard cap) | HIGH |
| CEL | Single-use .as() binding | LOW |
| Input | Hardcoded credentials | CRITICAL |
| Input | A request tracer's `enabled` is rendered from a variable (`enabled: {{enable_request_tracer}}`) that has no `default` at any declaration site, or is declared nowhere (host observation `tracer_default`) | HIGH -- the rendered value is null until a user sets the variable, and the `cel`, `httpjson` and `http_endpoint` inputs treat a tracer with a null `enabled` as on ([`config.go` at v9.4.0](https://github.com/elastic/beats/blob/b988690b1bd5ae02f00c3facb413d4ee758563fe/x-pack/filebeat/input/cel/config.go#L283-L285)): requests and responses are written to disk by default. Give the variable `default: false`. The guarded form, `{{#if enable_request_tracer}}` around the tracer lines, is not a finding |
| Input | Hardcoded URL | MEDIUM |
| Input | Missing forwarded/disable_host coupling | MEDIUM |
| Input | Unused manifest var paired with similarly named undeclared template var in the same stream | HIGH |
| Input | Template var undeclared at every scope, no paired manifest var | MEDIUM (judgment: shared-template guards may be intended) |

## Additional review exceptions

The following exceptions apply to CEL inputs.

- `max_executions` in CEL — defaults to 1000 if not specified. Do not flag its absence.
- CEL error shape: single-object `{"events": {"error": {...}}}` is intentional —
  it signals retry/halt semantics. The input drops only the cursor that this
  evaluation returned and keeps the last good cursor, so the next evaluation
  retries from it (source in `../../cel-validator-procedure.md`). Do NOT flag
  this as 'cursor lost', 'cursor deleted' or 'the lookback is reset'. The
  single-object shape is the correct pattern when data was not collected.
