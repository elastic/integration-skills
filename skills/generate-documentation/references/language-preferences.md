# Language preferences

Wording rules for the README. They follow the Elastic Docs
[technical writing style guide](https://www.elastic.co/docs/contribute-docs/style-guide):
its word choice, grammar and spelling, and accessibility pages, and the
rules of the [Elastic Vale style](https://www.elastic.co/docs/contribute-docs/vale-linter).
The voice, tone, and "words to avoid" rules below add to it.

`references/validation.md` lists each rule below with its severity. The
script checks em dashes, exclamation points, ellipses, image alt text,
link text, and private links; you check the rest in the review step.

## Voice and tone

- Write for a technical audience: DevOps engineers, SREs, security analysts.
- Address the user as "you". No first person: I, me, my, mine. "We recommend" is fine when it replaces a passive.
- Use contractions: "you'll", "don't", "can't", "it's".
- Use active voice and present tense. Instructions are imperative: "Run
  the command", not "The command should be run".
- Be specific. Instead of "configure the service", give the setting or the
  numbered steps. Explain why a step is needed, not only what to do.
- Summary first, then detail.
- State what something is rather than what it is not. Avoid "cannot X
  without Y"; write "you must Y before X".
- No exclamation points and no ellipses.
- Spell out an acronym on its first use in body text, unless it is common
  (API, TCP, URL).

## American English

Use American spelling:

| Avoid | Use |
|---|---|
| -ise, -isation (organise, customisation) | -ize, -ization (organize, customization) |
| -yse (analyse) | -yze (analyze) |
| -our (behaviour, colour) | -or (behavior, color) |
| -ence (licence, defence) | -ense (license, defense) |
| -ogue (catalogue) | -og (catalog) |
| -re (centre) | -er (center) |
| -ll- (cancelled, labelled, modelling) | -l- (canceled, labeled, modeling) |
| grey, programme, enrolment | gray, program, enrollment |

Keep a vendor's British spelling when it is part of a product, feature, or
UI name. Put the UI name in bold.

## Word choice

Do not use: "just", "please", "and/or", "note that",
"realtime" (use "real time" or "real-time"), "thus", "very", "quite", "at
this point", "aka", "a.k.a.", "simply", "delve", "dive in", "leverage",
"it's important to note", "in the realm of".

Wordy phrases:

| Avoid | Use |
|---|---|
| in order to | to |
| utilize, make use of | use |
| due to the fact that | because |
| at the present time, at this point in time | now |
| has the ability to, has the capacity to | can |
| in the event that | if |
| prior to, previous to | before |
| subsequent to | after |

Latin terms:

| Avoid | Use |
|---|---|
| e.g. | for example |
| i.e. | that is |
| etc. | and so on |
| via | using, through |
| vs | versus |
| ad hoc | if needed |
| vice versa | and the reverse |

Versions use "later" and "earlier":

| Avoid | Use |
|---|---|
| and higher, or higher, and newer, or newer | and later, or later |
| and lower, or lower, and older, or older | and earlier, or earlier |
| newer version, higher version | later version |
| older version, lower version | earlier version |

Device-agnostic verbs: "select", not "click"; "select and
hold", not "long press"; "zoom", not "pinch".

## Articles before acronyms

The article follows the sound, not the letter: "an API",
"an HTTP endpoint", "an S3 bucket", "a URL", "a UDP socket". Acronyms said
as words take the article of that word: "a SIEM", "a SAML provider", "a
REST API".

## Punctuation

- Use the Oxford comma: "TCP, UDP, and log files".
- No em dashes. Use a colon or a comma, or split the
  sentence.
- End an introductory sentence before a list with a colon.
- Do not use an apostrophe to make an abbreviation plural: "APIs", not
  "API's".
- Headings do not end with punctuation, except the template's question
  headings.

## Accessibility

- Every image has alt text that describes it.
- Link text describes the target. Never "click here", "here", "this link",
  "read more", or a raw URL.
- Do not describe where something is on screen: "on the left", "the
  top-right corner", "the right pane". Name the UI element
  instead. Referring to another part of this document as "the following
  section" or "the Reference section below" is fine.
- No links to local or private addresses (localhost, 127.0.0.1, 10.x,
  192.168.x, 172.16-31.x, `.local`, `.internal`).

## Inclusive language

These are `MINOR` findings, because some have technical
meanings that are correct in context:

| Avoid | Use |
|---|---|
| whitelist, blacklist | allowlist, denylist |
| master, slave | primary, replica (or the product's own term) |
| sanity check | quick check |
| dummy | placeholder, sample |
| he, she, him, his, her, he/she | they, them, their |
| guys, mankind, manpower, man-hours | everyone, humanity, workforce, person-hours |
| cripple, lame | slow down, break |
| rockstar, ninja, crush | describe the actual skill or outcome |
| abort | stop |

Words such as "execute", "kill", and "invalid" are normal technical terms
and are fine.

## Vague phrases

These are `MINOR` findings. Replace them with the fact they
stand in for: "should work", "expected to work", "in most cases",
"easily", "seamless", "robust", "powerful", "comprehensive",
"world-class", "best-in-class", "unparalleled", "cutting-edge",
"state-of-the-art", "a variety of", "various", "currently".
