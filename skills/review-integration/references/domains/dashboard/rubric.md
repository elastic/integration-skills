# Severity rubric — dashboard

Apply the [shared severity guidance](../severity-core.md) and
[shared conflict resolutions](../conflicts-core.md).

Dashboard-specific rules live in the `dashboard-review` skill's
`references/review-procedure.md` and the `dashboard-guidelines` skill. This
file gives severities only; the rules themselves stay in those skills.

Severities for the Kibana 9.x checks in `dashboard-review/SKILL.md`:

| Finding | Severity |
|---------|----------|
| Dashboards API request body committed in `kibana/dashboard/` instead of a saved object | HIGH |
| ES\|QL `FROM` hard-codes a namespace (for example `-default`) | HIGH |
| ES\|QL-sourced control values (`values_source: esql`) on a package whose Kibana floor is below 9.5 -- the controls are silently dropped | MEDIUM |
| ES\|QL metric trend background on a package whose Kibana floor is below 9.5, or below 9.6 when the trendline layer is not stored (no time filter in the query) -- cosmetic only | LOW |
| Gradient area fill on a package whose Kibana floor is below 9.6 -- ignored, cosmetic only | LOW |
| All-ES\|QL dashboard with `lens` panels and no dashboard-level `data_stream.dataset` filter (fails `SVR00002`), or a new `SVR00002` exclusion without a documented reason | MEDIUM |
| All-ES\|QL dashboard with `vis` panels and no dashboard-level `data_stream.dataset` filter (passes CI, unscoped) | LOW |
| New dashboard title does not follow `[<Logs\|Metrics> <Package>] <Name>` (or `[<Product> OTel] <Name>` in OTel content packages) | LOW |
| New dashboard on a 9.4+ package without a description, or without sections at roughly 6+ visualization panels | LOW |

## What a panel says

The checks above are about structure. They do not tell whether a chart says
something true. For each panel a change adds or edits, read the query, the
aggregation and the formatter together:

| Finding | Severity |
|---------|----------|
| A stacked chart of series that do not add up (rates, percentages, averages): the height of the stack means nothing | MEDIUM |
| A ratio whose numerator and denominator cover different populations: the total counts items that the numerator can never include | MEDIUM |
| A duration or size formatter whose unit is not the unit of the field. Read the unit from the field's name and mapping; milliseconds, microseconds and nanoseconds all occur | MEDIUM |
| Panels on one dashboard that show the same measure and compute it differently | MEDIUM |
| A drilldown or link that assumes one space or namespace when the panel can show rows from several | MEDIUM |
| An ES\|QL control that allows multiple selections (`single_select: false` in the saved object) whose variable a panel query uses with `IN (?var)` or `==`. A multi-selection control needs `MV_CONTAINS(field, ?var)`, which matches when the field holds all selected values, or `MV_INTERSECTS(field, ?var)` from Kibana 9.4, which matches any of them; on a single-valued field two selections match nothing with `MV_CONTAINS`, so `MV_INTERSECTS` is the one that does what the control shows. With another form the panels stop filtering as the control shows once a second value is selected. Read every query that uses the variable | HIGH |
| A label, a title or README text that states a boundary the query does not use (a strict comparison in the text, an inclusive one in the query) | LOW |
| A multi-series chart with its legend hidden, so the series cannot be told apart | LOW |
| Two panels on one dashboard with the same title | LOW |
| A column whose declared type is not the type of the query's result | LOW |

Source: the dashboard findings that maintainers accepted on merged pull
requests of elastic/integrations between July and October 2026. None of them
is reachable from a structure check. The row on multi-selection controls is
from Kibana's documentation of ES|QL variable controls
([multi-value controls](https://github.com/elastic/docs-content/blob/main/explore-analyze/_snippets/multi-value-esql-controls.md)),
where multiple selection is a preview from 9.3.
