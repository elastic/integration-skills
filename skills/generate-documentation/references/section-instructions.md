# Section instructions

Per-section requirements. Each section lists what to write, its required
subsections, and which research brief sections to read for it. Write the
seven `##` sections of `package-docs-readme.md.tmpl` in the order below.
Do not add, rename, or reorder `##` sections.

The "Research brief sections" lines name sections of the brief written by
`research-integration`. They apply when a brief is available. When there
is none, the matching section of the existing README is the vendor
knowledge source. Anything the brief lists under "8. Open Questions and
Gaps" is unconfirmed: do not state it as fact.

A required subsection is never removed. If there is no sourced content
for it, put the missing-information placeholder from `style-rules.md`
under its heading. Only `#### Vendor resources`, `### Elastic Managed
enabled integration`, and `### API usage` are omitted when they do not
apply.

Input classes, used below:

| Class | Input types |
|---|---|
| Listener | `tcp`, `udp`, `syslog`, `netflow`, `http_endpoint` |
| File | `logfile`, `filestream`, `winlog`, `journald` |
| API | `cel`, `httpjson` |
| Cloud | `aws-s3`, `aws-cloudwatch`, `gcs`, `gcp-pubsub`, `azure-blob`, `azure-eventhub` |

## 1. Overview

Research brief sections: 1.1 What is it?, 1.3 Data generated, 2.1
Recommended method, 3.1 Connection and authentication (for the API or
product version).

- Write one or two sentences only, summarizing what data the integration
  collects. Use the form: "The {Title} integration for Elastic enables
  collection of ...".
- Do not put use cases, bullet lists, or feature descriptions in the
  overview paragraph. Use cases belong only in `### Supported use cases`.

Required subsections:

- `### Compatibility`
  - List the compatible versions of the third-party software or hardware.
  - State the Elastic Stack versions from `conditions.kibana.version`.
    Each part between `||` is a range: `^X.Y.Z` runs from X.Y.Z up to the
    next major version, `~X.Y.Z` up to the next minor version, and
    `>=X.Y.Z` has no end. Join ranges where one starts exactly where the
    previous one ends. Then:
    - If one range is left, write "This integration is compatible with
      Elastic Stack version X.Y.Z or later."
    - If there are gaps, give the start of each range and the versions it
      covers, so no version in a gap reads as supported.
    - Never state the end of the last range.

    | Constraint | Write |
    |---|---|
    | `^8.13.0 \|\| ^9.0.0` | Elastic Stack version 8.13.0 or later |
    | `^8.19.2 \|\| ^9.0.5` | Elastic Stack version 8.19.2 or later 8.x versions, and 9.0.5 or later |
    | `^8.19.4 \|\| ~9.0.7 \|\| ^9.1.4` | Elastic Stack version 8.19.4 or later 8.x versions, 9.0.7 or later 9.0.x versions, and 9.1.4 or later |
- `### How it works`
  - Explain the collection method (syslog, API, log files, and so on).
  - Describe the data flow from the source to Elastic.

## 2. What data does this integration collect?

Research brief sections: 1.3 Data generated, 4.2 Event types, 7.2 Data
streams. Describe only the data streams the package ships, which can
differ from the ones the brief recommends.

- List the specific data types collected (logs, metrics, traces) as
  bullets with brief descriptions.
- Use monospace for data stream names.

Required subsection:

- `### Supported use cases`
  - List three to five key use cases the integration enables. If the
    sources support fewer, derive the rest from the data types collected;
    do not stop at fewer than three.
  - Focus on value to the user (threat detection, compliance, monitoring).
  - Be specific: "Real-time threat detection", not "security".

## 3. What do I need to use this integration?

Research brief sections: 2.3 Vendor-side setup required, 3.1 Connection
and authentication (credentials, scopes, permissions), 6.3 Deployment
notes.

- List all prerequisites needed before installation, under these `###`
  headings:
  - `### Vendor prerequisites`: admin access, API keys or credentials,
    network connectivity.
  - `### Elastic prerequisites`: Fleet and Elastic Agent, subscriptions.
  - Add `### For <input> collection` headings only when inputs need
    different vendor-side prerequisites, and put the input-specific
    items there instead of under `### Vendor prerequisites`.
- Exclude Elastic Stack version requirements. They belong in
  `### Compatibility`.

## 4. How do I deploy this integration?

Research brief sections: 2.3 Vendor-side setup required, 3.1 Connection
and authentication, 3.5 Reference documentation, 6.3 Deployment notes.
Take the Kibana configuration options from the package manifests, not
from the brief's "6. Configuration Plan".

Required subsections, in this order:

- `### Agent-based deployment`
  - Keep the first template paragraph ("Elastic Agent must be
    installed...") verbatim.
  - Replace the second template paragraph with the sentence for the
    package's input class. When the package has several classes, combine
    their verbs in one sentence:
    - Listener: "Elastic Agent is required to receive data from
      {source} and ship it to Elastic, where the integration's ingest
      pipelines process the events."
    - File: "Elastic Agent is required to read log files from {source}
      and ship the data to Elastic, where the integration's ingest
      pipelines process the events."
    - API or Cloud: "Elastic Agent is required to collect data from
      {source} and ship it to Elastic, where the integration's ingest
      pipelines process the events."
  - For network requirements use a `#### Network requirements` heading.
- `### Elastic Managed enabled integration`
  - Only when the manifest has
    `policy_templates[].deployment_modes.agentless.enabled: true`. Copy
    the block from the template comment verbatim.
- `### Set up steps in {[.Manifest.Title]}`
  - Vendor-side configuration only: what to do in the third-party system
    so it sends data to Elastic. Do not explain how to install the vendor
    product.
  - Use numbered steps with specific UI paths, for example "Navigate to
    **Settings** > **Logging**". Include CLI commands and example
    configuration where they apply.
  - For alternative methods use `####` headings, for example
    `#### For syslog collection`.
  - End with `#### Vendor resources`, listing the vendor setup links
    from the research brief's "3.5 Reference documentation" table or
    from the existing README. Omit it if there are no vendor setup links.
- `### Set up steps in Kibana`
  - Elastic-side configuration: find the integration in Kibana, add it,
    configure it.
  - Describe each configuration option, taken from the `vars` in
    `manifest.yml` and `data_stream/*/manifest.yml`, as a list item:
    `- <Title>: <description>`. Use the real variable titles and
    defaults. Do not use tables for settings.
  - When the package supports multiple input types, add one `####`
    subsection per input, titled with the input's `title` from the
    manifest, and tell the user to choose the setup instructions that
    match their configuration.
- `### Validation`
  - Steps to verify data is flowing, as a plain numbered list.
  - If needed, say how to trigger events in the vendor product.
  - Tell the user what to check in Discover. Use the actual dataset names
    in KQL filters, for example `data_stream.dataset : "cisco_asa.log"`.
    The dataset is the `dataset` value in `data_stream/<name>/manifest.yml`
    if set, otherwise `<package name>.<data stream name>`. Never assume a
    dataset name.
  - Mention the built-in dashboards if the package ships any under
    `kibana/dashboard/`.

## 5. Troubleshooting

Research brief sections: 3.1 Connection and authentication (rate limits,
token lifetime, required permissions), 4.6 Special parsing
considerations, 6.3 Deployment notes. The brief has no troubleshooting
section, so write only the issues these sections support.

- Every item must be specific to this integration.
- Start with this sentence:

  ```markdown
  For help with Elastic ingest tools, check [Common problems](https://www.elastic.co/docs/troubleshoot/ingest/fleet/common-problems).
  ```

- Put all issues in one `### Common configuration issues` subsection, in
  problem-solution bullet format. Input-specific issues are bullets in
  this list, not separate subsections:

  ```markdown
  ### Common configuration issues

  The following issues are commonly encountered with this integration:
  - No data is being collected:
    - Verify network connectivity between the source and Elastic Agent host.
    - Confirm the listening port in the integration matches the destination port on the source device.
  - TCP framing issues:
    - When using TCP input with reliable syslog mode, ensure both sides use matching framing, for example `rfc6587`.
  ```

- Link to vendor troubleshooting documentation where it exists.

Exclude:

- Generic steps such as "Verify Elastic Agent health", "Check integration
  status", or "Capture agent diagnostics"
- Anything that applies to all integrations
- Tables with Symptom, Cause, Solution columns

## 6. Performance and scaling

Research brief sections: 3.1 Connection and authentication (rate
limits), 3.3 Pagination, 3.4 Time-based filtering, 6.3 Deployment notes.

- Give scaling guidance specific to the inputs this integration uses and
  to sending this data to Elasticsearch. Do not describe the vendor
  product's own performance.
- Keep the standard sentence from the template:

  ```markdown
  For more information on architectures that can be used for scaling this integration, check the [Ingest Architectures](https://www.elastic.co/docs/manage-data/ingest/ingest-reference-architectures) documentation.
  ```

- If you add per-input guidance, use `###` headings.
- Use monospace for configuration settings.

## 7. Reference

Research brief sections: 3.2 Endpoints / data paths, 3.5 Reference
documentation.

Required subsections:

- `### Inputs used`, kept verbatim:

  ```markdown
  ### Inputs used

  {{ inputDocs }}
  ```

- `### API usage`
  - Only for packages with an API or Cloud class input, or
    `http_endpoint`.
  - API class: list the vendor API endpoints the package calls, with
    links to their documentation.
  - Cloud class: list the storage, queue, or log service APIs the input
    reads from, for example S3 `GetObject` and SQS `ReceiveMessage`.
  - `http_endpoint`: link the vendor documentation for the webhook or
    push feature that sends data to the endpoint.
- `### Vendor documentation links`
  - Links that give useful general information about the product. Do not
    include links that are specific to troubleshooting or setup.
- `### Data streams`
  - One `####` subsection per data stream directory under `data_stream/`,
    all under this single `###` heading, in this exact shape:

    ```markdown
    #### audit

    The `audit` data stream provides events from {source} of the following types: {types}.

    ##### audit fields

    {{ fields "audit" }}

    ##### audit sample event

    {{ event "audit" }}
    ```

  - Use the real directory name of the data stream.
  - Write the `##### <name> sample event` heading and its
    `{{ event "<name>" }}` only when
    `data_stream/<name>/sample_event.json` exists.

End the section with these two lines, which render as empty strings when
the package defines no ILM policies or transforms:

```markdown
{{ ilm }}

{{ transform }}
```
