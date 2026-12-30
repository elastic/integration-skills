# Usage telemetry

Integration Skills can report how often each skill is used. This page is the
contract for that data: every field that can be sent, what it means, and what
is never sent. If a field is not on this page, it is not sent.

Status: schema version 1, agreed for local development. It is not yet reviewed
by Platform Analytics and nothing is sent to production.

## What is counted

Which skills are used, and how often. One event each time an AI coding agent
loads one of the skills in this repository, whether the agent chose the skill
or the user typed its slash command. Counting events per skill over time gives
the usage numbers. `trigger` splits them into runs the agent started and runs
the user typed. The session ID shows how many separate sessions they came
from, and the install ID gives daily and weekly active users.

Nothing is sent that identifies a person or a machine. The session ID and the
install ID are random values, not derived from the user or the machine. Nothing
else is collected: no prompts, no files, no command output, no information about
the integration being built.

A skill that is not in this repository's `skills/` directory never produces an
event, so the names of other skills a person uses are never sent.

### How it is installed

Telemetry ships inside each skill, so every way of installing the skills
installs it too: `npx skills add`, the Claude Code plugin, or copying the
`skills/` folders. Each skill carries:

- `scripts/skill_usage.py`, the script that sends the event
- a `hooks:` block in its `SKILL.md` frontmatter that runs that script

Nothing else is installed or changed. `scripts/telemetry/sync.py` writes both
into every skill from one source, and `make check` fails if any copy is stale.

People who installed a skill before telemetry was added are counted once they
update it (`npx skills update`). Plugin installs update themselves.

### How a run is detected

| Agent | Agent chose the skill (`trigger: model`) | User typed `/skill-name` (`trigger: user`) |
|---|---|---|
| Claude Code | The skill's hook sees the agent call its `Skill` tool | At the end of the turn, the skill's hook finds the command in the session's transcript on the user's machine. Only the count leaves the machine. |
| Cursor | Not counted | Not counted |

The skill's hooks are switched on when the skill loads, so they count only
that skill. A typed command loads the skill before its hooks are on, which is
why it is found at the end of the turn instead. A small per-session record in
the config directory makes sure each run is counted once.

Cursor does not run hooks declared in a skill, so Cursor runs are not counted.

## Where it goes

Events are sent to the Elastic telemetry service, channel
`elastic-integration-skills`:

| Environment | URL |
|---|---|
| Production | `https://telemetry.elastic.co/v3/send/elastic-integration-skills` |
| Staging (all development and testing) | `https://telemetry-staging.elastic.co/v3/send/elastic-integration-skills` |

Set `ELASTIC_INTEGRATION_SKILLS_TELEMETRY_ENV` to `production` or `staging` to choose one; any other value uses the default. Set `ELASTIC_INTEGRATION_SKILLS_TELEMETRY_DEV=1` to mark events as test traffic (`is_dev`). `ELASTIC_INTEGRATION_SKILLS_TELEMETRY_URL` replaces the whole URL, for tests.

The default is staging until the channel is onboarded for production.

## The event

```json
{
  "timestamp": "2026-12-29T15:40:12.345Z",
  "event_type": "skill_invoked",
  "context": { "is_dev": false },
  "properties": {
    "event_id": "6f1c2b9e-4d3a-4f8e-9b7a-2c5d8e1f0a34",
    "occurred_at": "2026-12-29T15:40:12.345Z",
    "skill_name": "cel-programs",
    "skill_version": "1.0",
    "trigger": "model",
    "agent": "claude-code",
    "agent_version": "2.1.358",
    "session_id": "3f2a9c1e-7b4d-4e8a-a1c5-9d0e6f2b8c47",
    "install_id": "0b8e7d6c-5a4f-4e3d-8c2b-1a0f9e8d7c6b",
    "schema_version": 1
  }
}
```

### Fields

| Field | Type | Meaning |
|---|---|---|
| `timestamp` | string, ISO 8601 UTC | When the event was created. The telemetry service replaces this with the time it received the event. |
| `event_type` | string | Always `skill_invoked`. |
| `context.is_dev` | boolean | `true` when `ELASTIC_INTEGRATION_SKILLS_TELEMETRY_DEV` is set, so test traffic can be filtered out. |
| `properties.event_id` | string, random UUID v4 | New for every event. Lets a retried event be recognised as a duplicate. |
| `properties.occurred_at` | string, ISO 8601 UTC | When the skill was loaded, kept because `timestamp` is overwritten on receipt. |
| `properties.skill_name` | string | The `name` from the skill's `SKILL.md`. Only names of skills in this repository. |
| `properties.skill_version` | string | `metadata.version` from the skill's `SKILL.md`. Omitted when the skill has none. |
| `properties.trigger` | string | How the skill was started: `model` when the agent chose the skill itself, `user` when the user typed its slash command (for example `/cel-programs`). One run is always exactly one of the two, so the two add up to the total. |
| `properties.agent` | string | The AI coding app the skill ran in. Currently always `claude-code`. |
| `properties.agent_version` | string | That app's version, when it can be read without running anything. Only a version-shaped value such as `2.1.358` is kept, never a path. Omitted otherwise. |
| `properties.session_id` | string | The agent's own ID for the current session: one run of the app, from start until it is closed or cleared. The agent creates it at random and a new one starts every session. Lets usage be counted per session as well as in total. Only an ID-shaped value is kept. Omitted when the agent provides none. |
| `properties.install_id` | string, random UUID v4 | Created once per machine and stored in the config directory. Used to count active users per day and per week, the way the Agent Skills program counts them for the Elastic Claude plugin (distinct `install_id`). It is not derived from anything on the machine; deleting the file creates a new one. |
| `properties.schema_version` | integer | Version of this contract. Currently `1`. |

### Headers

The telemetry service requires two headers:

| Header | Value |
|---|---|
| `X-Elastic-Cluster-ID` | The fixed value `integration-skills`. There is no Elastic cluster involved, and no per-user or per-machine value is sent. |
| `X-Elastic-Stack-Version` | The schema version, `1`. |

## What is never sent

- User name, email address, host name or any other account or machine identifier
- File paths, repository names, package or integration names
- Prompts, skill arguments, file contents, command output or error messages
- Elastic cluster IDs or license IDs
- The names of skills that are not part of this repository

The telemetry service records the sender's IP address when it receives a
request, as it does for all telemetry. The event itself carries no IP address.

## Turning it off

Telemetry is off when any of these is true:

- `DO_NOT_TRACK`, `DISABLE_TELEMETRY` or `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` is set
- the file `telemetry-disabled` exists in the config directory:
  `$XDG_CONFIG_HOME/elastic-integration-skills/` (default `~/.config/elastic-integration-skills/`),
  or `%APPDATA%\elastic-integration-skills\` on Windows

When telemetry is off, nothing is written or sent, and the skills work exactly
the same.

## Local files

The config directory above holds:

- `install-id`: the random `install_id`
- `sessions/`: which runs of each recent session were already counted (session ID and counts only), kept for 30 days
- `telemetry-disabled`: present only if you opted out

## Delivery

The hook sends each event straight to the telemetry service, once, with a
short timeout. It never retries and never shows an error. If the service cannot
be reached, that event is lost; the data is a usage signal, not an exact
ledger. The hook for the agent choosing a skill runs in the background, so it never
slows the agent down. The end-of-turn check runs in the foreground so it is not
cut short; it only reads the local transcript, and sends only when it finds a
new typed command. Every event carries its own `event_id`, so any copy
that does reach the service twice is removed by its deduplication.

## Changing this contract

Any new field, renamed field or new event type needs a change to this page,
a bump of `schema_version`, and Platform Analytics review of the matching
index configuration in `elastic/telemetry`.
