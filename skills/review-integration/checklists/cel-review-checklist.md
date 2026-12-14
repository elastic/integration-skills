# CEL review checklist

Severity-tagged checklist for reviewing CEL input programs. Use for self-review before submitting a PR, or for formal review. Items are grouped by domain. For systematic version compatibility verification, load the `review-integration` skill's version check references.

Each item has an id (`CEL-1`). Ids are stable: a new item takes the next free number wherever it is
placed, and the number of a removed item is not used again. A host may ask for the id of the rule
behind a finding.

## Structure

- [ ] CEL-1 `interval: {{interval}}` uses Handlebars variable, not hardcoded -- **HIGH** if hardcoded
- [ ] CEL-2 Request tracer path matches input type: `../../logs/cel/http-request-trace-*.ndjson`. Two formats: conditional `{{#if enable_request_tracer}}` (works wherever `resource.tracer` exists) or block `resource.tracer:` with `enabled:` field (the `enabled` field itself requires v8.15.0+; see `config-options-by-version.md`). Using a `*` placeholder requires v8.7.1 or later. Tracer should be at data stream level, not input level -- **MEDIUM** if wrong path or wrong level
- [ ] CEL-3 `state` initializes all fields the program reads -- **HIGH** if program reads uninitialized state
- [ ] CEL-4 `redact.fields` lists every secret key in state. Use `redact.fields: ~` if none. Cross-check against any `secret_fields` in manifest -- **HIGH** if secrets not redacted
- [ ] CEL-5 `secret_state` is available for encrypted credential state from v8.19.14 / v9.2.8 / v9.3.3 / v9.4.0 (beats#49207); templating Fleet `secret: true` vars into it additionally requires the string-unpack fix, v8.19.16 / v9.3.5 / v9.4.2, never on 9.2.x (beats#50508). Preferred for NEW packages whose stack floor meets the relevant version. Existing redact-based packages are NOT findings -- **LOW** suggestion only when a new package's stack floor allows it
- [ ] CEL-6 `max_executions` defaults to 1000 if not specified. Only flag if the default is inappropriate for the specific API (e.g., API with known infinite pagination bugs), or too small for a full walk (CEL-41). Do NOT flag absence as a routine finding -- **LOW** if missing with no evidence of need

## State and cursor

- [ ] CEL-7 `want_more` is explicitly set on ALL execution paths (success, error, empty response, pagination complete) -- **HIGH** if any path omits want_more
- [ ] CEL-8 `want_more` derives from API response (next cursor present, has_more field, etc.), NOT from `size(events) > 0` or event count -- **HIGH** if gated on event count (causes missed pages)
- [ ] CEL-9 Cursor values only persist when at least one event is published. If empty pages with new cursors are expected, emit a placeholder event and drop it in the pipeline -- **MEDIUM** if empty-page cursor scenario not handled
- [ ] CEL-10 Mid-walk position is stored under `state.cursor.*`: page token, offset, next URL, worklist, and any "more pages pending" flag. Grep the program for reads such as `state.next`, `state.?next_page`, `state.offset`, `state.worklist`, `state.page`; each is lost on restart and the walk restarts from the top. Auth-token caches on `state.next.access_token`/`expiry` are not position and are not findings -- **HIGH** if pagination position is read from top-level `state` and a restart loses or duplicates data (no deduplicating `_id`, or the position cannot be found again) (elastic/integrations#20022); **MEDIUM** or **LOW** when the only cost of a restart is pages fetched again that a fingerprint `_id` deduplicates
- [ ] CEL-11 When the persisted position is an opaque token that the API can expire (`nextLink`, `skiptoken`, `after`, `nextPageToken`, scroll ID, vendor `cursor`), a non-expiring anchor (timestamp, last ID, or worklist) is stored beside it under `cursor`, and the program has a branch for the API's invalid-token response that clears the token and resumes from the anchor rather than returning the single-object error shape -- **MEDIUM** if the token is the only resumable state or an invalid token falls through to the generic error path
- [ ] CEL-12 Full re-list streams (no "updated since" filter sent to the API, whole collection fetched every interval) have a `fingerprint → _id` processor in the pipeline **and** bounded retention for both deployment types: `ilm_policy` in the manifest pointing at `elasticsearch/ilm/*.json` (stateful; `lifecycle.yml` is ignored there) and a `lifecycle.yml` (Serverless). A long interval is not a mitigation. If the API accepts a change-timestamp lower bound, a watermark in `cursor` is expected instead -- **HIGH** if neither dedup nor retention is present; **MEDIUM** if only one is, or if only one deployment type is covered (elastic/integrations#20211)
- [ ] CEL-41 Work out what one interval can collect: `max_executions` (1000 when it is not set) times the page size. When that budget runs out the input logs a warning and starts again at the next interval ([`max_executions`](https://github.com/elastic/beats/blob/main/docs/reference/filebeat/filebeat-input-cel.md)). A walk that restarts from the first page each interval (no position under `state.cursor`, as in a full re-list) never reaches the items past that product. A walk that keeps its position advances by one budget an interval, so a backlog takes that many intervals. Compare the product with what the API can hold and give the number in the finding -- **MEDIUM** when the collection can exceed it and the walk restarts; the fix is a larger `max_executions`, a larger page, or a position kept in the cursor
- [ ] CEL-13 Optional access patterns: use `.?field`, `.orValue(default)`, `has(obj.field)` for fields that may be absent -- **MEDIUM** if direct access on optional fields
- [ ] CEL-14 A key that is present with the value `null` is not absent: `body.?items.orValue([])` yields `null`, not `[]`, and a macro over it fails the evaluation. Where an API can send `"items": null` (many do for an empty result), expect a type or null check before `map`, `filter`, `size` or an index -- **HIGH** if a normal empty response stops collection; **MEDIUM** otherwise
- [ ] CEL-15 An index into a list or into the result of `split` is used only after the length is checked, and a placeholder value in a path (`-`, `*`, an empty segment) is not emitted as a real identifier -- **MEDIUM**
- [ ] CEL-16 On error paths, cursor handling must match the error shape:
  - Single-object `{"events": {"error": {...}}}` — the input ignores the cursor this evaluation returned and keeps the last good one, so the next evaluation retries from it (`references/cel-validator-procedure.md` has the source). Do NOT flag cursor absence here, and do not claim that the cursor is reset, deleted or lost.
  - Array `{"events": [{"error": {...}}]}` — cursor MUST be preserved (event indexed, processing continues). **HIGH** if cursor lost with array error shape.

## Error handling

- [ ] CEL-17 HTTP status code checked after every request (`resp.StatusCode != 200` or similar) -- **HIGH** if no status check
- [ ] CEL-18 Error shape: single-object `{"events": {"error": {"code": "...", "id": "...", "message": "..."}}, "want_more": false}` = retry/halt semantics (the returned cursor is ignored, the last good cursor is kept, the next evaluation retries). Array `{"events": [{"error": {"code": "...", "id": "...", "message": "..."}}], "want_more": false}` = advance semantics (cursor preserved, event indexed). Choose shape based on whether the error is recoverable -- **HIGH** if error events use wrong shape for the scenario
- [ ] CEL-19 `want_more` is false on all error paths -- **CRITICAL** if want_more true on error (causes infinite error loop)

## Pagination

- [ ] CEL-20 Pagination terminates: there must be a condition that sets `want_more: false` (empty response, no next cursor, max page reached) -- **CRITICAL** if no termination condition
- [ ] CEL-21 Pagination continuation uses API response fields (next_cursor, has_more, etc.), not event count -- **HIGH** if `want_more: size(events) > 0`
- [ ] CEL-22 For timestamp-based cursors, cursor defaults use `now` global for upper bound, not `now()` function -- **MEDIUM** if using `now()` (unstable within evaluation)
- [ ] CEL-23 Keyset pagination (the next request asks for "rows after the last key seen") orders by a key that is unique. A timestamp alone cannot tell apart rows that share it: a page that ends inside a group of equal timestamps drops the rest of the group with `>` and repeats it with `>=`. Expect a unique tie-breaker column in the order and in the cursor -- **HIGH** if rows can be skipped or a page can repeat without end
- [ ] CEL-24 A cursor taken from a timestamp keeps the source's full precision. A value cut to milliseconds and compared against microsecond rows loses or repeats the rows inside that millisecond, and a full page of such ties never advances -- **HIGH** if a loop or a loss can happen; **MEDIUM** otherwise

## Authentication transport

- [ ] CEL-25 Config-level auth (`auth.oauth2`, `auth.digest`, `auth.aws`, `auth.file`) applies to direct HTTP calls (`get()`, `post()`) AND `do_request()` calls
- [ ] CEL-26 If using `do_request()` with `auth.basic` or `auth.token` config: these are NOT applied to `do_request()` calls (only to direct calls). Must set auth headers manually in the request map for `do_request()` -- **HIGH** if relying on config auth that is not applied
- [ ] CEL-27 For new integrations whose stack floor is v8.19.0+ or v9.1.0+ (no 9.0.x release has the setting): prefer `auth.token` for static Bearer/Token auth on direct calls over manual header construction -- **LOW** informational
- [ ] CEL-28 If Federated Identity is in scope: `cel.yml.hbs` has `use_cloud_connectors` gated on `supports_identity_federation` per `input-configurations/references/federated-identity-aws.md` (**Stream template**). Do not leave a hand-rolled credential gate that `auth.aws` replaces -- **HIGH** when in scope

## Type safety

- [ ] CEL-29 All CEL numbers are float64 (IEEE 754 double). Integers >= 10^7 will appear in scientific notation. Integers >= 2^53 lose precision -- **HIGH** if large integer IDs not handled
- [ ] CEL-30 Pipeline must use `convert` processor for fields that need specific types (long, double). CEL delivers everything as JSON numbers which Elasticsearch may interpret differently -- **MEDIUM** if numeric fields lack convert processor
- [ ] CEL-31 String IDs that look numeric (e.g., Snowflake IDs, large event IDs) should be kept as strings in CEL using `.string()` or extracted from the string representation -- **HIGH** if precision-sensitive IDs treated as numbers

## Code quality

- [ ] CEL-32 `.as()` nesting depth does not exceed 5 levels from `state.with()` inward. HTTP core should be 2 levels: `do_request().as(resp, decode_json().as(body, {...}))` inside `state.with()`. Depth has no run-time effect; it is a maintainability point -- **MEDIUM** if 8 or more, or if the nesting hides duplicated branches; **LOW** for 6-7
- [ ] CEL-33 Cursor defaults and window/time-range bounds extracted as pre-bindings BEFORE `state.with()`, not stacked inside the HTTP chain -- **MEDIUM** if pre-bindings inside HTTP chain
- [ ] CEL-34 Single-use values (e.g., `int(state.batch_size)` used once) are inlined at the call site, not wrapped in their own `.as()` binding -- **LOW**

## Configuration

- [ ] CEL-35 `redact.fields` and `secret_fields` (if present in manifest) are consistent. Every secret in manifest should be redacted in CEL config -- **HIGH** if mismatch
- [ ] CEL-36 No Handlebars `{{` syntax inside the `program:` block. Use `state` to pass manifest variables into the CEL program -- **CRITICAL** if Handlebars in program (breaks CEL compilation)
- [ ] CEL-37 Request tracer: prefer data stream level `enable_request_tracer` variable over input-level. Default value should be `false` -- **MEDIUM** if at wrong level; **HIGH** when `enabled:` is rendered from a variable that has no default at all (the input rubric says why)

## Formatting

- [ ] CEL-38 celfmt output is the canonical formatting authority. Do not flag or "fix" formatting that celfmt produces. If unsure about syntax, run `celfmt -agent -i cel.yml.hbs -o cel.yml.hbs` -- informational

## Rate limiting

- [ ] CEL-39 It is valid to call `rate_limit()` and ignore the return value (for logging/diagnostics). Only flag rate limiting issues when: API docs show rate limit headers AND the integration does not handle them AND incorrect arguments are passed to `rate_limit()` -- **MEDIUM** if genuinely wrong, do not over-flag
- [ ] CEL-40 Before v9.3.0: `rate_limit()` return must be placed in `state.rate_limit` for the limit to take effect (next cycle only). From v9.3.0: immediate apply, state placement optional -- **HIGH** if targeting pre-v9.3.0 and return not in state

## Version awareness

If the program uses a function or config option introduced after v8.6.0, verify that `conditions.kibana.version` in the root manifest allows a high enough beats version. See `cel-polymorphic-patterns.md` for version-tagged patterns. For systematic version verification during formal reviews, use the `review-integration` skill's version check references.
