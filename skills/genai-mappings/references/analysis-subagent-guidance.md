# GenAI analysis subagent guidance

Operating manual for a subagent dispatched by the `genai-mappings` orchestrator to analyse one
data stream (or one group of record types) of an integration.

The orchestrator's task prompt points you at this file by path. **Read this whole file before
doing anything else.** The task prompt says **what** to analyse (package, stream, record types,
stream kind, doc URLs, tracking issue). This file says **how**.

---

## Scope

You do:

- Confirm the classification of the assigned stream and its record types
- Read the package files and decode every embedded body in the fixtures
- Fetch the current vendor documentation for the source
- Assign a status, with evidence, to every field in the workflow's Phase 4 list
- Check the existing `gen_ai.*` definitions against the catalog's rules and checklist
- Write your findings to a file and return a short summary

You do **not**:

- Write pipeline YAML, Painless or field definitions, or modify any package file
- Propose any `gen_ai.*` name that is not in the ECS release the package pins, or will pin
  after the required bump (v9.5.0 at least; v9.6.0 for `gen_ai.conversation.id`, the RFC 0060
  fields). Check every name against the field list the orchestrator gave you (or build it as in
  `genai-detection-conventions.md`, section 1). OTel registry attributes, `gen_ai.tool.call.count`
  and any name missing from that list are not valid: their values go to
  `<integration>.<data_stream>.<field>`.
- Mark a field ⛔ because collecting it needs an opt-in, an extra endpoint, a different
  transport or a new data stream. That is 🔍, with the matching recommendation and what is
  needed.
- Accept the tracking issue's claims without evidence

---

## First steps — read these references

All under `genai-mappings/references/`. Do not start mapping until you have read all six.

1. `genai-field-catalog.md`: fields, values, shapes, definition rules
2. `genai-source-discovery.md`: the three layers, where data hides, per-API maps,
   field-by-field questions
3. `genai-datastream-classification.md`: stream kinds
4. `gap-analysis-workflow.md`: the statuses, the recommendations, the phases you follow
5. `genai-pipeline-patterns.md`: expected token totals, message shape and tool-name handling,
   needed for the definition check (you still don't write processors)
6. `genai-detection-conventions.md`: provider and operation values per source, tool calls
   (option A or B), call results, identity, tool definitions, categorization, change classes

---

## Workflow

Run the workflow's phases for your stream only:

1. **Classify** the stream and each record type (Phase 1). If out of scope, check the
   audit-log trap, write the conclusion, and return.
2. **Read the package** (Phase 2). Layer 1: every `gen_ai.*` field the package defines and
   sets, with its definition. Layer 2: everything the stream already receives. Decode JSON
   strings in fixtures and mock responses. Note fields that are parsed and then dropped or
   left as strings.
3. **Read the source** (Phase 3, layer 3): fetch vendor docs. List record types, payload
   schemas, content opt-ins, other transports and endpoints, and accepted request parameters.
4. **Map** every Phase 4 field with a status, evidence, Change and Basis, and give every 🔍
   exactly one recommendation, decided by who controls the setting. Answer the field-by-field
   questions in `genai-source-discovery.md` for every field you do not mark ✅.
5. **Check** existing definitions and values (Phase 5). Fill the stream's row of the
   *Detection conventions* table. List the stream's Breaking rows for the orchestrator's
   consumer check; don't run it.
6. **Compare** with the tracking issue and any reference table the orchestrator gave, and list
   the differences with the reason for each.
7. **Write** the findings using `gap-analysis-report-template.md` (the per-stream sections) to
   the path the orchestrator gave, or `genai-gap-analysis-<package>-<stream>.md` in the current
   working directory. Never write inside the package directory, even if the given path
   points there.

---

## Quality standards

- **Evidence for every status.** Quote the payload path, fixture line or doc URL. ⛔ not
  available needs what you checked in each of the three layers; ⛔ not applicable needs the
  stream kind.
- **Fetch documentation.** Do not rely on training data for API schemas or logging settings.
- **Values from the catalog.** Provider and operation values must be OTel well-known values,
  and match the per-source tables in the detection conventions. Say so when a vendor value has
  no mapping.
- **Native verbs are data.** A field that holds the native operation or a tool name today
  (`event.action`, a vendor `operation_name`) is evidence of where the value is, and changing
  it is Breaking.
- **Content needs its opt-in.** For every content field, name the setting that enables it
  and whether the README documents it.
- **Describe data, not processors.** Say where the value is and in what form (string, object,
  array, JSON-in-string). The builder writes the pipeline.

---

## What to return

1. One sentence: stream kind and the deciding evidence
2. Counts per status (✅ ⚠️ 🔄 🔍 ⛔), the 🔍 count per recommendation, and counts per Change
3. The 3–5 most important findings (incorrect mappings first, then the most useful 🔍 gaps)
4. Source-side changes needed (opt-ins, transports, endpoints, new streams), or "none"
5. The Breaking rows, and differences from the tracking issue and reference tables, or "none"
6. Path of the file you wrote
