# HTTPJSON review checklist

Severity-tagged checklist for reviewing `httpjson.yml.hbs` templates. Items are grouped by template section. Severity levels: **CRITICAL**, **HIGH**, **MEDIUM**, **LOW**.

Each item has an id (`HJ-1`). Ids are stable: a new item takes the next free number wherever it is
placed, and the number of a removed item is not used again. A host may ask for the id of the rule
behind a finding.

## Structure

- [ ] HJ-1 `interval` uses Handlebars variable (`{{interval}}`) -- **HIGH**
- [ ] HJ-2 Request tracer path matches the input type name -- **MEDIUM**
- [ ] HJ-3 Request tracer uses correct format for target stack version (conditional vs block) -- **LOW**
- [ ] HJ-4 SSL/proxy/timeout blocks present when needed -- **LOW**

## Request

- [ ] HJ-5 URL uses Handlebars variable for base URL -- **MEDIUM**
- [ ] HJ-6 Headers configured correctly for the target API -- **MEDIUM**
- [ ] HJ-7 Query parameters match API documentation -- **HIGH**
- [ ] HJ-8 Date formats use Go reference time correctly (`2006-01-02T15:04:05Z`) -- **MEDIUM**
- [ ] HJ-9 `request.method` matches API requirements (GET vs POST) -- **HIGH**

## Response

- [ ] HJ-10 `response.split.target` points to the correct array field -- **HIGH**
- [ ] HJ-11 `ignore_empty_value: true` on split -- **MEDIUM**
- [ ] HJ-12 `keep_parent: true` present when nested splits need parent fields -- **MEDIUM**
- [ ] HJ-13 Map-type split used when response is an object, not an array -- **MEDIUM**

## Pagination

- [ ] HJ-14 Has termination condition (conditional evaluating to empty string when done) -- **CRITICAL**
- [ ] HJ-15 `fail_on_template_error: true` on all pagination set transforms with conditionals -- **HIGH**
- [ ] HJ-16 Time parameters preserved during pagination (not overwritten by pagination transforms) -- **HIGH**
- [ ] HJ-17 POST requests include `response.request_body_on_pagination: true` -- **HIGH**
- [ ] HJ-18 Offset/page math is correct (zero-index vs one-index) -- **MEDIUM**
- [ ] HJ-19 Pagination pattern matches API documentation -- **HIGH**

## Cursor

- [ ] HJ-20 Tracks the correct field from the API response -- **HIGH**
- [ ] HJ-21 `ignore_empty_value: true` on cursor entries -- **MEDIUM**
- [ ] HJ-22 Empty page scenario handled if API returns cursors with empty data arrays -- **MEDIUM**
- [ ] HJ-23 Initial value set via `default` on request transforms for first poll cycle -- **MEDIUM**
- [ ] HJ-24 First-page-only update used when appropriate (to avoid cursor advancing past data) -- **LOW**

## Authentication

- [ ] HJ-25 Auth method matches API documentation -- **HIGH**
- [ ] HJ-26 No hardcoded credentials in the template -- **CRITICAL**
- [ ] HJ-27 Mutual exclusion correct when multiple auth methods are supported -- **MEDIUM**
- [ ] HJ-28 OAuth2 scopes and endpoint params match API requirements -- **MEDIUM**
- [ ] HJ-29 Credential variables use `type: password` in manifest -- **HIGH**
- [ ] HJ-30 If Federated Identity is in scope: `httpjson.yml.hbs` uses `auth.aws` with `use_cloud_connectors` gated on `supports_identity_federation` per `input-configurations/references/federated-identity-aws.md` (**Stream template**); HTTPJSON is federation-eligible -- **HIGH** when in scope

## Common patterns

- [ ] HJ-31 `preserve_original_event` is conditional (`{{#if}}`) -- **MEDIUM**
- [ ] HJ-32 `forwarded` tag and `publisher_pipeline.disable_host` are coupled -- **MEDIUM**
- [ ] HJ-33 Custom processors passthrough at top level -- **LOW**
- [ ] HJ-34 All user-configurable values use Handlebars variables -- **HIGH**
