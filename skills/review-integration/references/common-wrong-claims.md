# Claims that are often made and are wrong

Review comments on elastic/integrations pull requests repeat a small set of
claims that the platform or these skills contradict. Other reviewers, people
and tools, make them; so has a reviewer following these skills. Before making
or accepting one of these claims, read the source named beside it. Before
dismissing a claim because it looks like one of these, read the code: each row
is about one exact statement, not about every finding on the same subject.

| The claim | What is true | Source |
|---|---|---|
| "The pipeline must remove `event.original` at the end unless `preserve_original_event` is set" | The trailing remove is a deprecated pattern. A final pipeline outside the package does the removal and honours the tag. The presence of the processor is the finding | `domains/pipeline/rubric.md`, "Additional review exceptions" |
| "The pipeline does not call its `@custom` pipeline" | Fleet adds the `@custom` hooks at install time. A package pipeline that calls its own runs the user's pipeline twice | `domains/pipeline/rubric.md`, "Additional review exceptions" |
| "A single-object CEL error loses (or resets) the cursor" | The input ignores the cursor that the failed evaluation returned and keeps the last good one | `cel-validator-procedure.md`, "Error shape validation" |
| "An input-level (or package-level) variable set under `data_stream.vars` in a system test config is not applied" | From elastic-package v0.121.0, a value under `data_stream.vars` is also applied to an input-level or package-level variable of the same name; a value under top-level `vars` wins. Top-level `vars` is still the documented place: a LOW layout note at most | [`packagepolicy.go` at v0.121.0](https://github.com/elastic/elastic-package/blob/13fc1d8d8bc4feacd224bffe4c476d9e57902a69/internal/kibana/packagepolicy.go#L34-L45) |
| "`max_attempts: 0` turns retries off" | The `cel` and `httpjson` inputs refuse it: "max_attempts must be greater than zero". One attempt is `max_attempts: 1` | [`config.go` at v9.4.0](https://github.com/elastic/beats/blob/b988690b1bd5ae02f00c3facb413d4ee758563fe/x-pack/filebeat/input/cel/config.go#L184-L185) |
| "`max_executions` is missing" | It defaults to 1000. Its absence is not a finding. A finding that works out the budget (`max_executions` times the page size) and shows that a full walk exceeds it is another claim, and valid (CEL-41) | `domains/input/rubric.md`, "Additional review exceptions" |
| "A variable with `show_user: false` cannot be configured" | `show_user` says whether the variable is shown by default. A hidden variable is under the advanced options and can be set | `show_user` in [`data_stream/manifest.spec.yml`](https://github.com/elastic/package-spec/blob/045c3eebc7037c48fc97df2415fa4db83f3ee2bb/spec/integration/data_stream/manifest.spec.yml#L128-L131) |
| "The `rate_limit()` result is not used, so the limit does nothing" | Calling it and ignoring the result is valid. Before 9.3.0 the result must be in `state.rate_limit` for the limit to apply; from 9.3.0 it applies at once | `domains/input/conflict-resolutions.md` |
| "This existing package must be raised to Kibana 9.4" or "to `format_version` 3.6.5" | The 9.4 floor and `3.6.5` are for new packages. An existing package keeps its constraint; it is wrong only when a Kibana line it admits cannot read the package's spec or lacks a feature it uses | `domains/structure/rubric.md`, "Version-related rules" |
| "The ECS pin must be `git@v9.3.0`" | The pin must agree with `ecs.version` and have every field the package declares. A newer pin is not a finding | `domains/fields/rubric.md`, "Version-related rules" |
| "A change to `conditions.kibana.version` is a breaking change" | It is not, and needs no `breaking-change` entry | `repo-conventions.md`, "Version-constraint hygiene" |
| "A latest transform's `unique_key` must include `data_stream.namespace`" (or must not) | It depends on the kind. A CDR latest transform includes it. A threat intelligence IOC transform must not: indicators are global | `cdr-transform-requirements.md`, `ti-transform-requirements.md` |
| "New dashboards must carry Kibana asset tags" | Fleet tags every asset it installs | `dashboard-review/SKILL.md`, "Kibana asset tags" |
| "The ECS field must be declared in `ecs.yml`" (for a standard keyword or date field) | On a package whose floor is 8.13 or later, `ecs@mappings` maps it. Only types that dynamic mapping cannot infer need a declaration | `domains/conflicts-core.md`, "ECS field declarations vs dynamic mapping" |
