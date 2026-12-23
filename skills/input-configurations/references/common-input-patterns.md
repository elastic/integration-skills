# Common input patterns

Patterns that appear in virtually every Elastic integration input template regardless of input type. Load this file before any type-specific guide.

## Tags

### `preserve_original_event`

The `preserve_original_event` tag must be conditional so users can opt in or out:

```yaml
{{#if preserve_original_event}}
  - preserve_original_event
{{/if}}
```

### User-defined tags

User-defined tags from the manifest variable are iterated with an `{{#each}}` block:

```yaml
{{#each tags as |tag|}}
  - {{escape_string tag}}
{{/each}}
```

### `forwarded` tag and `publisher_pipeline.disable_host`

When the default tags in the data stream manifest include `forwarded`, the template must include the corresponding `publisher_pipeline.disable_host` directive. These two are always coupled:

```yaml
tags:
{{#if preserve_original_event}}
  - preserve_original_event
{{/if}}
{{#each tags as |tag|}}
  - {{escape_string tag}}
{{/each}}
{{#contains "forwarded" tags}}
publisher_pipeline.disable_host: true
{{/contains}}
```

The manifest `vars` section should define `tags` with a default that includes both `forwarded` and the dataset tag:

```yaml
- name: tags
  type: text
  title: Tags
  description: Tags to include in the published event.
  multi: true
  required: true
  show_user: false
  default:
    - forwarded
    - <package>-<datastream>
```

## Custom processors passthrough

Integration templates must pass through user-defined processors with a top-level conditional block:

```yaml
{{#if processors}}
processors:
{{processors}}
{{/if}}
```

This block must be at the top level of the input configuration, not nested inside another key. Integration-specific processors (e.g., `script` processors that transform data before indexing) are separate from this passthrough and appear elsewhere in the template.

## Escaping string variables

Fleet renders `agent/stream/*.yml.hbs` and `agent/input/*.yml.hbs` with Handlebars and then parses the result as YAML. It does not escape values: a value that contains YAML syntax either breaks the policy or is silently changed. Fleet's position is that the template owner must escape values, because Fleet cannot tell whether a variable is a whole YAML scalar or part of a larger string (elastic/kibana#184972). Manual quoting does not fix it, because `key: "{{v}}"` breaks on `"` and `\`, and single quotes break on `'`.

Use `escape_string` on new or modified substitutions of free-text variables (`text`, `password`, `textarea`, `url`, `email`) that are the whole YAML value:

```yaml
bucket_list_prefix: {{escape_string bucket_list_prefix}}
password: {{escape_string password}}
```

For `multi: true` variables, escape each item inside the loop:

```yaml
paths:
{{#each paths as |path|}}
  - {{escape_string path}}
{{/each}}
```

Rules:

- Don't rewrite existing unescaped substitutions that the change doesn't touch, unless fixing them is the task. Rewriting them changes rendered policies, so it needs policy test updates and a changelog entry. If an untouched line holds a high-risk variable (a non-secret credential, a query or filter, a path, prefix or name, or tags), report it instead.
- Use it on strings only. It throws on numbers, booleans and arrays, so never use it on `integer`, `bool`, `yaml`, `select`, `duration` or `time_zone` variables, never on `text` values that a CEL program reads as numbers, and never directly on a `multi: true` variable (iterate it instead).
- It only works when the variable is the whole value. It cannot be used for an embedded substitution such as `host: "{{host}}:{{port}}"` or inside a block scalar such as a CEL `program: |`. Those need another approach, such as passing the value through `state`.
- It returns nothing for an empty or unset value, so the key renders as null. Fleet restores `''` only for a top-level key with the same name as the variable, so a template that moves from `key: "{{v}}"` (which always rendered `''`) can change behaviour. Wrap optional variables in `{{#if}}`:

  ```yaml
  {{#if bucket_list_prefix}}
  bucket_list_prefix: {{escape_string bucket_list_prefix}}
  {{/if}}
  ```

- On Kibana 8.19.19, 9.3.8, 9.4.3 and 9.4.4, a value that contains `"` still breaks the policy: Fleet drops the newline after the escaped value, so policy creation fails. This is fixed in 8.19.20, 9.4.5 and 9.5.0 (elastic/kibana#279391, elastic/kibana#279714). Check whether the package's `conditions.kibana.version` admits an affected release.
- Escaping turns a number-like text value such as `5` into the string `'5'`. That is fine for Beats inputs, but a value that a CEL program reads from `state` stays a string. If the variable is really a number or boolean, give it type `integer` or `bool` instead.

Values that break an unescaped substitution include `logs #1: x` (cut at `#`, or parsed as a map), `- x`, `{prefix}`, `!important`, `[0-9]+\.gz$`, `C:\logs\app`, and number-like or boolean-like strings such as `012345678901`, `0x1F`, `true` or `null`. See elastic/integrations#22937 for the full table.

Test it in a policy test: set at least one such variable to a value with YAML syntax (for example `logs #1: x`) and check that the generated `.expected` file shows that value unchanged.

## Variables over hardcoded values

All user-configurable values must use Handlebars variables sourced from the data stream manifest. Nothing that a user might need to change should be hardcoded in the template.

Applies to:
- API endpoints, base URLs, resource paths
- Credentials, tokens, API keys
- Bucket names, queue URLs, topic IDs, container names
- Timeouts, intervals, batch sizes, and other tuning parameters
- Proxy URLs and SSL configuration

Each variable must have a sensible default defined in the manifest `vars` section. Sensitive values (credentials, tokens) should use `type: password` and `show_user: true` in the manifest.

## What to flag during review

| Issue | Severity | Description |
|---|---|---|
| Hardcoded credentials or tokens | **CRITICAL** | Credentials must always be manifest variables with `type: password` |
| Hardcoded API URLs or endpoints | **MEDIUM** | URLs should be variables so users can point to different environments |
| Hardcoded bucket/queue/topic IDs | **MEDIUM** | Cloud resource identifiers must be user-configurable |
| Missing `forwarded` / `publisher_pipeline.disable_host` coupling | **MEDIUM** | If default tags include `forwarded`, the `publisher_pipeline.disable_host` block must be present, and vice versa |
| Processors passthrough not at top level | **LOW** | The `{{#if processors}}` block must not be nested inside another key |
| Missing `preserve_original_event` conditional | **MEDIUM** | The tag should be conditional, not hardcoded |
| Hardcoded timeouts or intervals | **LOW** | Tuning parameters should be variables with defaults |
| Free-text variable inserted without `escape_string` on a new or changed line | **MEDIUM** | `key: {{var}}`, `- {{this}}` or `key: "{{var}}"` for a `text`, `password`, `textarea`, `url` or `email` variable breaks or changes values containing YAML syntax. On lines the change doesn't touch, mention it as a note, not a finding |
