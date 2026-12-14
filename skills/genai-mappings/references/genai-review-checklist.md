# GenAI review checklist

Review-time rule and checklist for `gen_ai.*` fields. It is short on purpose: hosts preload it
on every pipeline and fields review. The full references are read only for streams that pass
the detection rule.

## Detection

Apply this rule to each data stream in scope. First hit wins. It summarizes the review-time rule
in `genai-mappings/references/genai-datastream-classification.md`. You do not need to read that
file to apply it.

1. **Definitive:** any pipeline or `fields/*.yml` sets or declares a `gen_ai.*` field.
2. **Definitive:** handwritten input fixtures (pipeline test inputs, mock API responses,
   `_dev/deploy/` samples) carry an LLM model identifier (such as `gpt-4o`,
   `claude-sonnet-4-5`, `anthropic.claude-*`, `gemini-*`) or LLM token counts.
3. **Strong:** the package is about an LLM provider, AI gateway, agent platform or AI
   assistant, and the stream is not an admin audit or billing stream without a model
   dimension.

A `messages` or `contents` array, a request/response body, a tool/function call, or an agent or
session id is **not** evidence on its own: chat, email, identity and EDR packages carry them
too. Count them only in a package that passes check 3. When check 3 is unclear, treat the
stream as GenAI: a missed GenAI stream loses the checks below, while a wrong hit only costs a
read.

If no stream fires, stop here.

If a stream fires, apply *What to flag* to it, and read these files from
`genai-mappings/references/` before writing up its findings:

- `genai-field-catalog.md`: field types, definition rules, values and message shapes. Always.
- `genai-pipeline-patterns.md`: processors. When a pipeline is in scope.
- `genai-detection-conventions.md`: provider and operation values per source, tool calls and
  results, identity, categorization, changes to published fields. When the stream has tool
  calls or a caller identity, or the change renames or removes a published field.

## What to flag

Severities follow `review-integration`'s rubric. Fields are beta, so cap findings that only
concern value precision at MEDIUM.

- [ ] GenAI stream in a package pinned below `git@v9.5.0`, or `ecs.version` not matching the pin -- **HIGH** on a new stream / **MEDIUM** on an existing stream being changed
- [ ] `gen_ai.response.finish_reasons` / `request.stop_sequences` / `request.encoding_formats` defined with `external: ecs` -- **HIGH** (documents rejected)
- [ ] `flattened` `gen_ai.*` field without `ignore_above` -- **HIGH** (documents rejected on long content)
- [ ] A scalar can reach a `flattened` field (plain-string system prompt, unparsed JSON string) -- **HIGH**
- [ ] Field under `gen_ai.*` (or any ECS field set) that is not in the pinned ECS release, including OTel registry attributes, and `gen_ai.conversation.id` or the RFC 0060 fields at a pin below v9.6.0 -- **HIGH** on new fields; **LOW** for pre-existing ones in unchanged streams
- [ ] `gen_ai.system` emitted on a stream pinned at v9.5.0+ -- **MEDIUM**
- [ ] `gen_ai.provider.name` value not an OTel well-known value when one exists -- **MEDIUM**
- [ ] `constant_keyword` provider on a stream that can be served by several providers -- **MEDIUM**
- [ ] `gen_ai.operation.name` holding a vendor operation name (`acompletion`, `InvokeModel`, `repl_main_thread`) instead of a lookup with the raw value in `event.action` -- **MEDIUM**
- [ ] Message fields not in the OTel shape (`role` + `parts[]`), for example a raw vendor body copied into `gen_ai.output.messages` -- **MEDIUM**
- [ ] `gen_ai.usage.input_tokens` excluding cached tokens when the source reports them separately -- **MEDIUM**
- [ ] `gen_ai.tool.call.arguments` / `.result` holding several calls -- **MEDIUM**
- [ ] `gen_ai.tool.call.arguments` holding product metadata instead of the tool input -- **MEDIUM**
- [ ] `gen_ai.operation.name: execute_tool` on a record where the tool did not run (rejected decision, or a call requested in a provider log), or `event.category` set from a call requested in a provider log -- **LOW**
- [ ] Source field available in fixtures or vendor docs that maps to a `gen_ai.*` field but is not mapped -- **MEDIUM** (state the source field)
- [ ] Source carries a conversation id, cache read or write counts, or a tool source, and the package does not map them to the v9.6.0 fields (with the `git@v9.6.0` pin) -- **MEDIUM** (state the source field; the fix includes the pin)
- [ ] Pin raised to v9.6.0 with no v9.6.0 field mapped -- **LOW**
- [ ] `gen_ai.conversation.id` filled from a generated UUID, trace id, request id or content hash -- **HIGH**
- [ ] Content is only collected after a vendor-side opt-in and the README does not say how to enable it -- **MEDIUM**
- [ ] `flattened` value that can nest deeper than 20 levels with no depth cap (deep tool schemas, tool inputs or results, raw copies that existing packages still keep under `preserve_duplicate_custom_fields`) -- **HIGH** (documents rejected)
- [ ] Removal or rename of a published field with no deprecation release before it, or with no check of the rules and ML jobs that read it -- **HIGH**
- [ ] `gen_ai.tool.definitions[].type` holding a native tool type -- **MEDIUM**
- [ ] Tool results under `role: user` in `gen_ai.input.messages` -- **MEDIUM**
- [ ] Multi-call tool arrays not order-aligned, sorted, deduplicated, or holding calls from the request (result ids of earlier calls included) -- **MEDIUM**
- [ ] `user.name` not the stable principal, or its derivation not in the README -- **MEDIUM**
- [ ] Content removed or cut by the pipeline with no marker in `tags` -- **MEDIUM**
- [ ] Empty-value cleanup that reaches `gen_ai.tool.definitions` -- **MEDIUM**
- [ ] Option B tool arrays without the README note on generation order, `_source` pairing and `MV_COUNT` -- **LOW**
- [ ] `gen_ai.response.model` copied from `request.model` without a documented reason -- **LOW**
- [ ] `gen_ai.request.*` parameter filled from a provider default instead of the request -- **LOW**

## When gen_ai fields are NOT required

Do not flag missing `gen_ai.*` fields on streams classified as out of scope by
`genai-datastream-classification.md` (admin audit logs, billing without a model dimension,
infrastructure metrics).
