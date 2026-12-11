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
| CEL | .as() depth exceeds 5 (no run-time effect; maintainability) | MEDIUM if 8 or more, or if the nesting hides duplicated branches; LOW for 6-7 |
| CEL | Single-use .as() binding | LOW |
| Input | Hardcoded credentials | CRITICAL |
| Input | A request tracer's `enabled` is rendered from a variable (`enabled: {{enable_request_tracer}}`) that has no `default` at any declaration site, or is declared nowhere (host observation `tracer_default`) | HIGH -- the rendered value is null until a user sets the variable, and the `cel`, `httpjson` and `http_endpoint` inputs treat a tracer with a null `enabled` as on ([`config.go` at v9.4.0](https://github.com/elastic/beats/blob/b988690b1bd5ae02f00c3facb413d4ee758563fe/x-pack/filebeat/input/cel/config.go#L283-L285)): requests and responses are written to disk by default. Give the variable `default: false`. The guarded form, `{{#if enable_request_tracer}}` around the tracer lines, is not a finding |
| Input | Hardcoded URL | MEDIUM |
| Input | Missing forwarded/disable_host coupling | MEDIUM |
| Input | Unused manifest var paired with similarly named undeclared template var in the same stream | HIGH |
| Input | Template var undeclared at every scope, no paired manifest var | MEDIUM (judgment: shared-template guards may be intended) |

## Input facts the diff does not show

- **`aws-cloudwatch` needs a region with a log group name.** The input rejects
  a configuration that gives `log_group_name` or `log_group_name_prefix` and no
  `region_name` ([`config.go` at v9.4.0](https://github.com/elastic/beats/blob/b988690b1bd5ae02f00c3facb413d4ee758563fe/x-pack/filebeat/input/awscloudwatch/config.go#L67-L70)).
  A template whose defaults render a log group prefix and an empty
  `region_name` gives a policy that fails when the agent starts -- HIGH.
- **`aws-cloudwatch` emits a fixed set of fields:** `message`,
  `log.file.path`, `event.id`, `event.ingested`, `aws.cloudwatch.log_group`,
  `aws.cloudwatch.log_stream`, `aws.cloudwatch.ingestion_time`,
  `cloud.provider` and `cloud.region`
  ([`createEvent`](https://github.com/elastic/beats/blob/b988690b1bd5ae02f00c3facb413d4ee758563fe/x-pack/filebeat/input/awscloudwatch/processor.go#L43-L70)). A pipeline that
  reads any other `aws.cloudwatch.*` field reads nothing in production, even
  when a test fixture supplies it -- HIGH when a mapped field depends on it.
- **A free-text variable in a YAML template needs `escape_string`** when its
  value can hold a quote, a colon, a `#` or a newline:
  `{{escape_string password}}`. Fleet's helper wraps the value in single
  quotes and doubles the quotes inside
  ([`agent.ts` at v9.4.0](https://github.com/elastic/kibana/blob/b2e39752e03b56f48f51943214475ddba1f8e974/x-pack/platform/plugins/shared/fleet/server/services/epm/agent/agent.ts#L242-L250)).
  MEDIUM for a secret or a value users paste (a password, a token, a filter
  expression); LOW for other free text.

## Additional review exceptions

The following exceptions apply to CEL inputs.

- `max_executions` in CEL — defaults to 1000 if not specified. Do not flag its absence.
  A budget that a full walk of the collection exceeds is a finding of its own
  (CEL-41 in the CEL checklist): it is about the number, not about the missing key.
- CEL error shape: single-object `{"events": {"error": {...}}}` is intentional —
  it signals retry/halt semantics. The input drops only the cursor that this
  evaluation returned and keeps the last good cursor, so the next evaluation
  retries from it (source in `../../cel-validator-procedure.md`). Do NOT flag
  this as 'cursor lost', 'cursor deleted' or 'the lookback is reset'. The
  single-object shape is the correct pattern when data was not collected.
