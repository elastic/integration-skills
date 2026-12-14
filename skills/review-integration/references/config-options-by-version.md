# CEL config options by beats version

Lookup table for determining when each CEL input config option was introduced. Use this during review to verify that the integration's declared `conditions.kibana.version` is compatible with all config options it uses.

## Top-level config options

| Option | First beats version | Description |
|--------|-------------------|-------------|
| `interval` | v8.6.0 | Polling interval |
| `program` | v8.6.0 | CEL program text |
| `state` | v8.6.0 | Initial state map |
| `regexp` | v8.6.0 | Named regexp patterns for Regexp extension |
| `auth` | v8.6.0 | Authentication configuration |
| `resource` | v8.6.0 | Resource (HTTP client) configuration |
| `redact` | v8.7.0 | Field redaction configuration |
| `max_executions` | v8.9.0 | Maximum evaluation cycles per interval |
| `allowed_environment` | v8.16.0 | Environment variables that the program can read through `env` |
| `secret_state` | v8.19.14 / v9.2.8 / v9.3.3 / v9.4.0 | Encrypted credential state, map form (beats#49207; preferred over plain `state` keys + redact for new packages whose stack floor meets these versions) |
| `secret_state` fed by Fleet `secret: true` vars | v8.19.16 / v9.3.5 / v9.4.2 — never on 9.2.x | Fleet passes `secret: true` var values as strings; templating them into `secret_state` requires the string-unpack fix (beats#50508) |

## Resource sub-config options

| Option | First beats version | Description |
|--------|-------------------|-------------|
| `resource.url` | v8.6.0 | Target URL |
| `resource.ssl` | v8.6.0 | TLS/SSL settings |
| `resource.timeout` | v8.6.0 | HTTP request timeout |
| `resource.keep_alive` | v8.6.1 | HTTP keep-alive settings |
| `resource.retry` | v8.6.0 | Retry configuration (`.max_attempts`, `.wait_min`, `.wait_max` — the sanctioned retry mechanism per `cel-programs`) |
| `resource.redirect` | v8.6.0 | Redirect policy |
| `resource.rate_limit` | v8.6.0 | Per-resource rate limit (`.limit`, `.burst` — the sanctioned rate-limit mechanism per `cel-programs`) |
| `resource.tracer` | v8.6.0 | Request/response debug tracing (the block itself). Before v8.7.1 a `*` in `filename` is not treated correctly as a placeholder for the input's id. |
| `resource.tracer.enabled` | v8.15.0 | The `enabled` field inside the tracer block (older stacks must use the `{{#if enable_request_tracer}}` conditional form instead) |
| `resource.headers` | v8.19.0 / v9.0.1 — in no 8.18.x release, and not in v9.0.0 | Static request headers. The Beats documentation marks the setting `ga 8.18.1`; the input's configuration at the 8.18 tags does not have it |

## Auth sub-config options

| Option | First beats version | Description |
|--------|-------------------|-------------|
| `auth.basic` | v8.6.0 | Basic auth (username/password) |
| `auth.oauth2` | v8.6.0 | OAuth2 client credentials / token |
| `auth.digest` | v8.12.0 | HTTP digest auth |
| `auth.token` | v8.19.0 / v9.1.0 — never on 9.0.x | A fixed token in the `Authorization` header (`type`, `value`). Applied to direct calls (`get()`, `post()`, `head()`), not to `do_request()` |

## Cumulative config set

All options above are available as of v9.4.2 (the latest floor is the Fleet `secret: true` unpack for `secret_state`). The minimum version floor for each config combination is determined by the latest "First beats version" among all options used:

- Uses only v8.6.0 options: minimum is v8.6.0
- Uses `resource.keep_alive`: minimum is v8.6.1
- Uses `redact`: minimum is v8.7.0
- Uses `resource.tracer` with `*` in its `filename`: minimum is v8.7.1 (before v8.7.1 a `*` in `filename` is not treated correctly as a placeholder for the input's id)
- Uses `max_executions`: minimum is v8.9.0
- Uses `auth.digest`: minimum is v8.12.0
- Uses `resource.tracer.enabled` (the field): minimum is v8.15.0
- Uses `allowed_environment`: minimum is v8.16.0
- Uses `resource.headers`: minimum is v8.19.0 / v9.0.1 per release branch — no 8.18.x release has it, and v9.0.0 does not
- Uses `auth.token`: minimum is v8.19.0 / v9.1.0 per release branch — no 9.0.x release has it
- Uses `secret_state` (map form): minimum is v8.19.14 / v9.2.8 / v9.3.3 / v9.4.0 per release branch
- Templates Fleet `secret: true` vars into `secret_state`: minimum is v8.19.16 / v9.3.5 / v9.4.2 — no 9.2.x release supports this

## How to use

1. List every config option the integration uses (top-level, resource, auth).
2. Look up the "First beats version" for each option in the tables above.
3. Take the maximum (latest) version across all options used.
4. Verify that `conditions.kibana.version` in the root `manifest.yml` allows that beats version or later.
5. If the manifest declares a lower version than required, flag it.

Example: An integration using `auth.digest` and the `enabled` field of `resource.tracer` requires v8.15.0 (the `enabled` field is the binding constraint; digest needs v8.12.0). If the manifest says `^8.12.0`, that is incorrect -- must be `^8.15.0` or later.

Note: options that shipped on more than one branch (`secret_state` and its Fleet-secret unpack, `resource.headers`, `auth.token`) have a separate floor per branch. Check the floor within every branch the constraint admits, not just the overall minimum -- and remember no 9.2.x release ever received the `secret: true` unpack fix, and no 9.0.x release has `auth.token`.

The CEL input has no `limits`, `auth.custom` or `resource.transport_security` setting at any release. `auth.custom` is a setting of the websocket and streaming inputs. Before adding a row, find the setting in the input's configuration at the release tag (`x-pack/filebeat/input/cel/config.go` and `config_auth.go` in beats).
