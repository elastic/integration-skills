#!/usr/bin/env python3
"""Static validator for Elastic integration package documentation.

Checks <package root>/_dev/build/docs/<doc file> for rules that have a
definite answer: document structure against
references/package-docs-readme.md.tmpl, template functions against the
package contents, links and markup, and a few banned characters. Rules
that need judgment (wording, accuracy, completeness) are in
references/validation.md and are checked in the skill's review step, not
here. Each finding's rule ID matches an ID in references/validation.md.

The script only reports findings. It never changes the document.

Requires Python 3.9 or later and nothing outside the standard library.

Exit codes:
  0  no critical or major findings
  1  at least one critical or major finding
  2  usage error, or the package or document was not found
"""

import argparse
import glob
import json
import os
import re
import sys

# --- Rule data ----------------------------------------------------------------

# Required sections and their required subsections, from
# package-docs-readme.md.tmpl. Keep in sync with the template.
REQUIRED_SECTIONS = [
    ("Overview", ["Compatibility", "How it works"]),
    ("What data does this integration collect?", ["Supported use cases"]),
    ("What do I need to use this integration?", []),
    ("How do I deploy this integration?",
     ["Agent-based deployment", "Set up steps in <product>", "Set up steps in Kibana", "Validation"]),
    ("Troubleshooting", ["Common configuration issues"]),
    ("Performance and scaling", []),
    ("Reference", ["Inputs used", "Vendor documentation links", "Data streams"]),
]
REQ_INDEX = {title.lower(): i for i, (title, _) in enumerate(REQUIRED_SECTIONS)}

DEPLOY_H2 = "how do i deploy this integration?"
DEPLOY_RANK = {
    "agent-based deployment": 1,
    "elastic managed enabled integration": 2,
    # "set up steps in <product>" is rank 3
    "set up steps in kibana": 4,
    "validation": 5,
}

# Subsections whose content the package files define; a placeholder there is
# a gap the writer can close.
PACKAGE_DEFINED = {"set up steps in kibana", "inputs used", "data streams"}

# Inputs that collect from an API, a cloud service, or an HTTP endpoint.
API_INPUTS = {
    "cel", "httpjson", "http_endpoint", "aws-s3", "aws-cloudwatch", "gcs",
    "gcp-pubsub", "azure-blob", "azure-eventhub",
}

BAD_LINK_TEXT = {"click here", "here", "this link", "link", "read more", "more",
                 "this page", "this", "learn more", "more info", "more information"}

PRIVATE_HOST = re.compile(
    r"^(localhost|127\.|10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.|0\.0\.0\.0|\[::1\])")
PLACEHOLDER = "INFORMATION NOT AVAILABLE"

# --- Package facts --------------------------------------------------------------


def read_lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def strip_yaml_value(v):
    v = re.sub(r"\s+#.*$", "", v.strip()).strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    return v


def yaml_top(key, path):
    """Top-level scalar from a YAML file, unquoted."""
    prefix = key + ":"
    for line in read_lines(path):
        if line.startswith(prefix):
            return strip_yaml_value(line[len(prefix):])
    return ""


def leading_spaces(s):
    return len(s) - len(s.lstrip(" "))


class Package:
    def __init__(self, root):
        manifest = os.path.join(root, "manifest.yml")
        self.title = yaml_top("title", manifest)
        self.name = yaml_top("name", manifest)
        self.version = yaml_top("version", manifest)

        # Data streams: name -> has sample_event.json.
        self.data_streams = {}
        self.datasets = []
        manifests = [manifest]
        for ds_dir in sorted(glob.glob(os.path.join(root, "data_stream", "*", ""))):
            ds_name = os.path.basename(os.path.normpath(ds_dir))
            self.data_streams[ds_name] = os.path.isfile(os.path.join(ds_dir, "sample_event.json"))
            ds_manifest = os.path.join(ds_dir, "manifest.yml")
            dataset = ""
            if os.path.isfile(ds_manifest):
                manifests.append(ds_manifest)
                dataset = yaml_top("dataset", ds_manifest)
            self.datasets.append(dataset or "%s.%s" % (self.name, ds_name))

        self.api_inputs = False
        for path in manifests:
            for line in read_lines(path):
                m = re.match(r"^\s*-?\s*(?:type|input):(.*)$", line)
                if m and re.sub(r"[\"'\s]", "", re.sub(r"\s+#.*$", "", m.group(1))) in API_INPUTS:
                    self.api_inputs = True

        self.agentless = self._agentless(manifest)
        self.dashboards = bool(glob.glob(os.path.join(root, "kibana", "dashboard", "*.json")))

    @staticmethod
    def _agentless(manifest):
        """An "enabled: true" nested under an "agentless:" key."""
        in_block = False
        block_indent = 0
        for line in read_lines(manifest):
            if re.match(r"^\s*(#|$)", line):
                continue
            if in_block:
                if leading_spaces(line) <= block_indent:
                    in_block = False
                elif re.match(r"^\s*enabled:\s*[\"']?true[\"']?\s*(#.*)?$", line):
                    return True
            if re.match(r"^\s*agentless:\s*(#.*)?$", line):
                in_block = True
                block_indent = leading_spaces(line)
        return False


# --- Text helpers -----------------------------------------------------------------


def heading_text(s):
    """Heading text without the leading #s and without a trailing [anchor-id]."""
    s = re.sub(r"^#+[ \t]+", "", s).strip()
    s = re.sub(r"[ \t]*\[[^\]]+\]$", "", s)
    return s.strip()


def prose(s):
    """The line without comments, code, URLs, link targets, template
    functions, bold UI labels, and quoted text."""
    s = re.sub(r"<!--.*?-->", " ", s)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"`[^`]*`", " ", s)
    s = re.sub(r"\{\{[^}]*\}\}", " ", s)
    s = re.sub(r"\]\([^)]*\)", "]", s)
    s = re.sub(r"https?://[^ \t)>]+", " ", s)
    s = re.sub(r"\*\*[^*]+\*\*", " ", s)
    return re.sub(r'"[^"]*"', " ", s)


# --- Validator --------------------------------------------------------------------


class Validator:
    def __init__(self, pkg, doc_path):
        self.pkg = pkg
        self.doc_path = doc_path
        self.findings = []
        self.expected_h1 = pkg.title + " Integration for Elastic"
        self.known_datasets = set(pkg.datasets)

        self.in_code = False
        self.fence = ""
        self.fence_line = 0
        self.code_lines = 0
        self.prev_blank = False
        self.heading_pending = None  # (line, text) of a heading not yet followed by a line
        self.nheadings = 0
        self.prev_level = 0
        self.prev_line = 0
        self.prev_text = ""
        self.content_since_heading = False
        self.in_list = False
        self.last_nonblank = ""
        self.cur_label = ""
        self.cur_h2 = ""
        self.cur_h3 = ""
        self.cur_h4 = ""
        self.prev_h3 = ""
        self.last_req_seen = -1
        self.deploy_last = 0
        self.h1_count = 0
        self.first_h1 = ""
        self.first_h1_line = 0
        self.h2_order = []
        self.h2_name = {}
        self.h2_line = {}
        self.h2_count = {}
        self.h3_count = {}
        self.h3_under = set()
        self.h2_buf = {}
        self.h3_buf = {}
        self.numbered = set()
        self.vendor_setup = set()
        self.vendor_h3 = ""
        self.vendor_h3_text = ""
        self.agentless_headings = 0
        self.ds_h4 = set()
        self.sample_heading = {}
        self.placeholders = 0
        self.ph_count = {}
        self.has_input_docs = False
        self.has_ilm = False
        self.has_transform = False
        self.fn_line = {}
        self.fn_names = []

    def report(self, sev, line, rule, msg):
        self.findings.append({"severity": sev, "line": line, "rule": rule, "message": msg})

    def buffer(self, low):
        if self.cur_h2:
            self.h2_buf[self.cur_h2] = self.h2_buf.get(self.cur_h2, "") + " " + low
        if self.cur_h3:
            key = (self.cur_h2, self.cur_h3)
            self.h3_buf[key] = self.h3_buf.get(key, "") + " " + low

    # --- Main pass ---

    def run(self, lines):
        for n, line in enumerate(lines, 1):
            self.line(n, line.rstrip("\r"))
        self.finish()

    def line(self, n, s):
        # Merge conflict markers and work markers (anywhere, code included).
        if re.match(r"^(<<<<<<<|>>>>>>>)( |$)", s) or s == "=======":
            self.report("CRITICAL", n, "file.merge-conflict", "Merge conflict marker. Resolve the conflict")
        if re.search(r"(^|[^A-Za-z])(TODO|FIXME|TBD|XXX)([^A-Za-z]|$)", s):
            self.report("MAJOR", n, "file.work-marker",
                        "Work marker (TODO, FIXME, TBD, XXX). Resolve it or use the "
                        "missing-information placeholder")

        self.buffer(s.lower())
        for m in re.finditer(r'data_stream\.dataset[ \t]*:[ \t]*"?([A-Za-z0-9_.-]+)', s):
            if m.group(1) not in self.known_datasets:
                self.report("MAJOR", n, "package.dataset",
                            'Dataset "%s" does not exist in the package. Use one of: %s'
                            % (m.group(1), " ".join(self.pkg.datasets)))

        blank = not s.strip()
        if self.heading_pending and not blank:
            self.report("MINOR", self.heading_pending, "format.blank-lines",
                        "No blank line after the heading. Add one")
        self.heading_pending = None

        # Fenced code blocks: ``` or ~~~, closed by the same marker, at least as long.
        m = re.match(r"^[ \t]*(`{3,}|~{3,})(.*)$", s)
        if m:
            marker, rest = m.group(1), m.group(2)
            if not self.in_code:
                self.in_code = True
                self.fence, self.fence_line, self.code_lines = marker, n, 0
                self.content_since_heading = True
                if not re.match(r"^[ \t]", s):
                    self.in_list = False
                    self.last_nonblank = s
                if not rest.strip():
                    self.report("MINOR", n, "code.language",
                                "Code block without language specification. Add one after the "
                                "opening fence, for example ```yaml")
                self.prev_blank = False
                return
            if marker[0] == self.fence[0] and len(marker) >= len(self.fence) and not rest.strip():
                self.in_code = False
                if self.code_lines == 0:
                    self.report("CRITICAL", self.fence_line, "code.empty", "Empty code block. Add content or remove it")
                self.prev_blank = False
                return
        if self.in_code:
            if s.strip():
                self.code_lines += 1
            if "{{" in s:
                self.report("MAJOR", n, "code.template-syntax",
                            "Go template syntax ({{) inside a code block. elastic-package build "
                            "renders it; remove it or rewrite the example")
            if "{[" in s or PLACEHOLDER in s:
                self.report("MAJOR", n, "code.placeholder",
                            "Placeholder inside a code block. Replace it with real content")
            return

        if blank and self.prev_blank and n > 1:
            self.report("MINOR", n, "format.blank-lines", "More than one blank line in a row. Remove the extra one")
        self.prev_blank = blank

        is_heading = bool(re.match(r"^#{1,6}[ \t]", s))
        if is_heading:
            self.heading(n, s)
            self.heading_pending = n
        elif not re.match(r"^#+[ \t]", s):
            self.list_line(n, s)
            if not blank:
                self.content_since_heading = True

        self.links(n, s)
        self.template(n, s)
        if not blank:
            self.characters(n, s)

    def heading(self, n, s):
        level = len(re.match(r"^#+", s).group(0))
        text = heading_text(s)
        lower = text.lower()
        self.nheadings += 1

        if self.nheadings == 1 and level != 1:
            self.report("MAJOR", n, "structure.h1", "Document should start with a single # heading (H1)")
        if self.prev_level > 1 and level <= self.prev_level and not self.content_since_heading:
            self.report("MINOR", self.prev_line, "structure.empty-section",
                        'Empty section "%s". Add content or the missing-information placeholder' % self.prev_text)
        self.content_since_heading = False
        self.prev_line, self.prev_text, self.cur_label = n, text, text
        self.in_list = False
        self.last_nonblank = s
        if re.search(r"[.:;,!]$", text):
            self.report("MINOR", n, "structure.heading-punctuation",
                        'Heading "%s" ends with punctuation. Remove it' % text)
        if self.prev_level > 0 and level > self.prev_level + 1:
            self.report("MAJOR", n, "structure.heading-levels",
                        'Heading level jumps from H%d to H%d: "%s". Use sequential heading levels'
                        % (self.prev_level, level, text))
        self.prev_level = level

        if level == 1:
            self.h1_count += 1
            if self.h1_count == 1:
                self.first_h1, self.first_h1_line = text, n
        elif level == 2:
            self.cur_h2, self.cur_h3, self.cur_h4 = lower, "", ""
            if lower not in self.h2_count:
                self.h2_order.append(lower)
                self.h2_name[lower] = text
                self.h2_line[lower] = n
            self.h2_count[lower] = self.h2_count.get(lower, 0) + 1
            if lower in REQ_INDEX:
                idx = REQ_INDEX[lower]
                expected = REQUIRED_SECTIONS[idx][0]
                if text != expected:
                    self.report("MINOR", n, "structure.section-title",
                                'Section "## %s" should use the exact template title "## %s"' % (text, expected))
                if idx < self.last_req_seen:
                    self.report("MAJOR", n, "structure.section-order",
                                'Section "## %s" is out of order. Expected order follows the template' % text)
                else:
                    self.last_req_seen = idx
            else:
                self.report("MAJOR", n, "structure.unexpected-section",
                            'Unexpected section "## %s". Only the seven template sections are allowed' % text)
            self.prev_h3 = ""
            self.deploy_last = 0
        elif level == 3:
            self.h3_count[lower] = self.h3_count.get(lower, 0) + 1
            if (self.cur_h2, lower) in self.h3_under:
                self.report("MAJOR", n, "structure.duplicate-subsection",
                            'Duplicate subsection "### %s" in the same section. Consolidate it' % text)
            self.h3_under.add((self.cur_h2, lower))
            self.cur_h3, self.cur_h4 = lower, ""
            if lower.startswith("set up steps in ") and lower != "set up steps in kibana":
                self.vendor_setup.add(self.cur_h2)
                self.vendor_h3, self.vendor_h3_text = lower, text
            if lower == "elastic managed enabled integration":
                self.agentless_headings += 1
                if self.cur_h2 != DEPLOY_H2 or self.prev_h3 != "agent-based deployment":
                    self.report("MAJOR", n, "structure.agentless",
                                '"### Elastic Managed enabled integration" must come directly after '
                                '"### Agent-based deployment"')
            if lower == "agentless deployment":
                self.report("MAJOR", n, "structure.agentless",
                            'Legacy heading "### Agentless deployment". Use '
                            '"### Elastic Managed enabled integration"')
            if self.cur_h2 == DEPLOY_H2:
                rank = DEPLOY_RANK.get(lower, 3 if lower.startswith("set up steps in ") else 0)
                if rank:
                    if rank < self.deploy_last:
                        self.report("MAJOR", n, "structure.subsection-order",
                                    'Subsection "### %s" is out of order. Use: Agent-based deployment, '
                                    "Elastic Managed enabled integration, Set up steps in <product>, "
                                    "Set up steps in Kibana, Validation" % text)
                    else:
                        self.deploy_last = rank
            self.prev_h3 = lower
        elif level == 4:
            self.cur_h4 = lower
            if self.cur_h2 == "reference" and self.cur_h3 == "data streams":
                self.ds_h4.add(lower)
        elif level == 5 and lower.endswith(" sample event"):
            self.sample_heading[lower[:-len(" sample event")]] = n
        if re.search(r" (fields|sample event)$", lower) and level != 5 and self.cur_h3 == "data streams":
            self.report("MINOR", n, "structure.data-stream-headings",
                        'Heading "%s" should be an H5 (#####) under its data stream heading' % text)

    def list_line(self, n, s):
        """Every list needs an introductory sentence ending with a colon."""
        if re.match(r"^([-*+]|[0-9]+\.)[ \t]+", s):
            if not self.in_list and not self.last_nonblank.strip().endswith(":"):
                self.report("MAJOR", n, "format.list-intro",
                            "List without an introductory sentence ending with a colon")
            self.in_list = True
            if re.match(r"^[0-9]+\.[ \t]", s):
                self.numbered.add((self.cur_h2, self.cur_h3))
            self.last_nonblank = s
        elif not s.strip():
            pass  # blank lines do not end a list
        elif re.match(r"^[ \t]+", s):
            if not self.in_list:
                self.last_nonblank = s
        else:
            self.in_list = False
            self.last_nonblank = s

    def links(self, n, s):
        if re.search(r"\[[^\]]*\][ \t]+\((https?:|/|#)", s):
            self.report("MAJOR", n, "links.malformed", "Malformed markdown link (space between ] and ( )")
        if re.search(r"\[[^\]]+\]\(#[^)]+\)", s):
            self.report("CRITICAL", n, "links.anchor",
                        "Anchor link found. These break when published; refer to the section by name instead")
        if "docs-content://" in s:
            self.report("CRITICAL", n, "links.docs-content",
                        "docs-content:// link found. Use a full https://www.elastic.co/... URL")
        for m in re.finditer(r"\]\((https?://[^)\s]+)\)|<(https?://[^>\s]+)>", s):
            host = re.sub(r"[/:?#].*$", "", re.sub(r"^https?://", "", m.group(1) or m.group(2)))
            if PRIVATE_HOST.match(host) or re.search(r"\.(local|internal|localdomain|corp|lan)$", host):
                self.report("MAJOR", n, "links.private-host",
                            "Link to a local or private address (%s). Use a public URL" % host)
        for m in re.finditer(r"\[([^\]]*)\]\(", s):
            lt = m.group(1)
            if m.start() > 0 and s[m.start() - 1] == "!":
                if not lt.strip():
                    self.report("MAJOR", n, "links.image-alt", "Image without alt text. Describe the image in the brackets")
                continue
            if lt.strip().lower() in BAD_LINK_TEXT:
                self.report("MAJOR", n, "links.text",
                            'Link text "%s" does not describe the target. Use the page title or a description' % lt)
            elif re.match(r"^https?://", lt):
                self.report("MINOR", n, "links.text", "Link text is a raw URL. Use the page title or a description")
        if re.search(r"<img[ \t>]", s) and not re.search(r'alt="[^"]+"', s):
            self.report("MAJOR", n, "links.image-alt", "Image without alt text. Add an alt attribute")

    def template(self, n, s):
        # Leftover template content and placeholders.
        if "{{/*" in s or "*/}}" in s:
            self.report("MAJOR", n, "template.leftover",
                        "Leftover template comment ({{/* ... */}}). Remove the instruction text")
        if "{[" in s:
            self.report("CRITICAL", n, "template.variable",
                        "Unresolved template variable ({[ ... ]}). Replace it with the package value")
        if "www.vendor.com/documentation" in s:
            self.report("MAJOR", n, "template.leftover",
                        "Template placeholder link (www.vendor.com). Replace it with a real link or remove it")
        if "{data stream name}" in s.lower() or "generatedHeader" in s:
            self.report("MAJOR", n, "template.leftover", "Leftover template placeholder. Replace or remove it")
        if ("uncomment and use" in s or "template function will be replace" in s
                or "For each data_stream_name" in s):
            self.report("MAJOR", n, "template.leftover", "Template instruction text left in the document. Remove it")
        if PLACEHOLDER in s:
            self.placeholders += 1
            lbl = self.cur_label or "(before the first section)"
            self.ph_count[lbl] = self.ph_count.get(lbl, 0) + 1
            if self.cur_h3 in PACKAGE_DEFINED or (self.cur_h2 == "reference" and self.cur_h3 == "data streams"):
                self.report("MAJOR", n, "template.package-placeholder",
                            'Missing-information placeholder in "%s", which the package files define. '
                            "Fill it in from the package" % lbl)

        # Template functions, and where they sit.
        if re.search(r"\{\{-?[ \t]*inputDocs[ \t]*-?\}\}", s):
            self.has_input_docs = True
            if self.cur_h3 != "inputs used":
                self.report("MAJOR", n, "template.placement", '{{ inputDocs }} belongs under "### Inputs used"')
        for fn, attr in (("ilm", "has_ilm"), ("transform", "has_transform")):
            if re.search(r"\{\{-?[ \t]*" + fn + r"[ \t]*-?\}\}", s):
                setattr(self, attr, True)
                if self.cur_h2 != "reference":
                    self.report("MAJOR", n, "template.placement", '{{ %s }} belongs at the end of "## Reference"' % fn)
        for m in re.finditer(r'\{\{-?[ \t]*(fields|event)[ \t]+"([^"]+)"', s):
            kind, name = m.group(1), m.group(2)
            self.fn_line.setdefault((kind, name), n)
            if name not in self.fn_names:
                self.fn_names.append(name)
            if name in self.pkg.data_streams and not (
                    self.cur_h2 == "reference" and self.cur_h3 == "data streams" and self.cur_h4 == name.lower()):
                self.report("MAJOR", n, "template.placement",
                            '{{ %s "%s" }} belongs under "#### %s" in "### Data streams"' % (kind, name, name))

    def characters(self, n, s):
        """Banned characters in prose, and the stated package version."""
        if re.match(r"^##[ \t]", s) and heading_text(s).lower() in REQ_INDEX:
            return
        c = prose(re.sub(r"^#+[ \t]+", "", s))
        if "..." in c or "…" in c:
            self.report("MAJOR", n, "format.ellipsis", 'Ellipsis or leftover template placeholder ("..."). Replace it')
        if "!" in c:
            self.report("MAJOR", n, "format.exclamation", "Exclamation point. Use a period")
        if "—" in c:
            self.report("MAJOR", n, "format.em-dash", "Em dash. Use a colon or a comma, or split the sentence")
        lowc = c.lower()
        m = (re.search(r"(integration|package) version v?[0-9]+\.[0-9]+\.[0-9]+", lowc)
             or re.search(r"version v?[0-9]+\.[0-9]+\.[0-9]+ of (this|the) (integration|package)", lowc))
        if m:
            v = re.search(r"[0-9]+\.[0-9]+\.[0-9]+", m.group(0)).group(0)
            if self.pkg.version and v != self.pkg.version:
                self.report("MAJOR", n, "package.version",
                            "Stated package version %s does not match manifest.yml (%s)" % (v, self.pkg.version))

    # --- Document-level checks ---

    def finish(self):
        pkg = self.pkg
        if self.prev_level > 1 and not self.content_since_heading:
            self.report("MINOR", self.prev_line, "structure.empty-section",
                        'Empty section "%s". Add content or the missing-information placeholder' % self.prev_text)
        if not pkg.title:
            self.report("MINOR", 0, "structure.title", "Could not read the title from manifest.yml; the H1 title was not checked")
        with open(self.doc_path, "rb") as f:
            data = f.read()
        if not data.endswith(b"\n"):
            self.report("MINOR", 0, "file.newline", "File does not end with a newline")
        elif data.endswith(b"\n\n"):
            self.report("MINOR", 0, "file.newline", "File ends with more than one newline")
        if self.in_code:
            self.report("CRITICAL", self.fence_line, "code.unclosed", "Code block is never closed")

        if self.nheadings == 0:
            self.report("CRITICAL", 0, "structure.h1", "No headings found in document")
        else:
            if self.h1_count > 1:
                self.report("CRITICAL", 0, "structure.h1",
                            "Multiple H1 headings found (%d). The document has exactly one title; a line "
                            "starting with # outside a code block is an H1" % self.h1_count)
            if self.h1_count >= 1 and pkg.title and self.first_h1 != self.expected_h1:
                self.report("MAJOR", self.first_h1_line, "structure.title", 'Title should be "# %s"' % self.expected_h1)

        # Required sections and subsections.
        for title, subs in REQUIRED_SECTIONS:
            key = title.lower()
            if key not in self.h2_count:
                self.report("CRITICAL", 0, "structure.required-section", 'Missing required section: "## %s"' % title)
                continue
            for sub in subs:
                if sub == "Set up steps in <product>":
                    if key not in self.vendor_setup:
                        self.report("MAJOR", self.h2_line[key], "structure.required-subsection",
                                    'Missing required subsection "### Set up steps in <product>" under "## %s"' % title)
                elif (key, sub.lower()) not in self.h3_under:
                    self.report("MAJOR", self.h2_line[key], "structure.required-subsection",
                                'Missing required subsection "### %s" under "## %s"' % (sub, title))

        for key in self.h2_order:
            if self.h2_count[key] > 1:
                self.report("CRITICAL", 0, "structure.duplicate-section",
                            'Duplicate section "## %s" found %d times' % (self.h2_name[key], self.h2_count[key]))

        # Standard template text.
        abd = self.h3_buf.get((DEPLOY_H2, "agent-based deployment"))
        if abd is not None and "elastic agent must be installed" not in abd:
            self.report("MAJOR", 0, "template.standard-text",
                        '"### Agent-based deployment" is missing the standard first paragraph '
                        '("Elastic Agent must be installed...") from the template')
        tb = self.h2_buf.get("troubleshooting")
        if tb is not None and "troubleshoot/ingest/fleet/common-problems" not in tb:
            self.report("MAJOR", 0, "template.standard-text",
                        '"## Troubleshooting" is missing the standard first sentence that links to Common problems')
        ps = self.h2_buf.get("performance and scaling")
        if ps is not None and "ingest-reference-architectures" not in ps:
            self.report("MAJOR", 0, "template.standard-text",
                        '"## Performance and scaling" is missing the standard Ingest Architectures sentence from the template')

        # Content the package determines.
        vb = self.h3_buf.get((DEPLOY_H2, "validation"))
        if vb is not None:
            if "data_stream.dataset" not in vb and "information not available" not in vb:
                self.report("MAJOR", 0, "package.validation-dataset",
                            '"### Validation" does not show a data_stream.dataset filter for Discover')
            if pkg.dashboards and "dashboard" not in vb:
                self.report("MINOR", 0, "package.validation-dashboards",
                            'The package ships dashboards, but "### Validation" does not mention them')
        kkey = (DEPLOY_H2, "set up steps in kibana")
        if kkey in self.h3_buf and kkey not in self.numbered and "information not available" not in self.h3_buf[kkey]:
            self.report("MINOR", 0, "format.numbered-steps", '"### Set up steps in Kibana" has no numbered steps')
        vkey = (DEPLOY_H2, self.vendor_h3)
        if self.vendor_h3 and vkey not in self.numbered and "information not available" not in self.h3_buf.get(vkey, ""):
            self.report("MINOR", 0, "format.numbered-steps", '"### %s" has no numbered steps' % self.vendor_h3_text)
        if pkg.api_inputs and "api usage" not in self.h3_count:
            self.report("MINOR", 0, "structure.api-usage",
                        'Package uses API, cloud, or http_endpoint inputs. Consider adding "### API usage" under "## Reference"')
        if not pkg.api_inputs and "api usage" in self.h3_count:
            self.report("MINOR", 0, "structure.api-usage",
                        '"### API usage" is present but the package has no API, cloud, or http_endpoint input. Remove it')

        # Elastic Managed (agentless) subsection.
        if pkg.agentless and self.agentless_headings == 0:
            self.report("MAJOR", 0, "structure.agentless",
                        'Agentless is enabled in manifest.yml but "### Elastic Managed enabled integration" is missing')
        if not pkg.agentless and self.agentless_headings > 0:
            self.report("MAJOR", 0, "structure.agentless",
                        '"### Elastic Managed enabled integration" is present but agentless is not enabled in manifest.yml')
        if self.agentless_headings > 1:
            self.report("MAJOR", 0, "structure.agentless",
                        '"### Elastic Managed enabled integration" appears %d times' % self.agentless_headings)

        # Template functions against the package contents.
        if not self.has_input_docs:
            self.report("MAJOR", 0, "template.functions", 'Missing {{ inputDocs }} under "### Inputs used"')
        if not self.has_ilm:
            self.report("MAJOR", 0, "template.functions", 'Missing {{ ilm }} at the end of "## Reference"')
        if not self.has_transform:
            self.report("MAJOR", 0, "template.functions", 'Missing {{ transform }} at the end of "## Reference"')
        for name, line in self.sample_heading.items():
            if not pkg.data_streams.get(name):
                self.report("MAJOR", line, "template.functions",
                            'Heading "##### %s sample event" but data stream "%s" has no sample_event.json. '
                            "Remove the heading" % (name, name))
        for name, has_sample in pkg.data_streams.items():
            if name.lower() not in self.ds_h4:
                self.report("MINOR", 0, "structure.data-stream-headings",
                            'Missing "#### %s" heading under "### Data streams"' % name)
            if ("fields", name) not in self.fn_line:
                self.report("MAJOR", 0, "template.functions", 'Missing {{ fields "%s" }} for data stream "%s"' % (name, name))
            has_event = ("event", name) in self.fn_line
            if has_sample and not has_event:
                self.report("MAJOR", 0, "template.functions",
                            'Missing {{ event "%s" }}: data stream "%s" has a sample_event.json' % (name, name))
            if not has_sample and has_event:
                self.report("MAJOR", self.fn_line[("event", name)], "template.functions",
                            '{{ event "%s" }} used but data stream "%s" has no sample_event.json' % (name, name))
        for name in self.fn_names:
            if name not in pkg.data_streams:
                line = self.fn_line.get(("fields", name)) or self.fn_line.get(("event", name))
                self.report("CRITICAL", line, "template.functions",
                            'Template function references data stream "%s", which does not exist in the package' % name)

        if self.placeholders:
            where = ", ".join("%s (%d)" % (k, v) for k, v in self.ph_count.items())
            self.report("MINOR", 0, "template.placeholder-count",
                        '%d "%s" placeholder(s) left for a human to fill in: %s'
                        % (self.placeholders, PLACEHOLDER, where))

    def counts(self):
        c = {"CRITICAL": 0, "MAJOR": 0, "MINOR": 0}
        for f in self.findings:
            c[f["severity"]] += 1
        return c


# --- Entry point ------------------------------------------------------------------


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Static validator for an Elastic integration package README. "
                    "Reports findings only; it never changes the document.",
        epilog="Text output prints one finding per line, [CRITICAL|MAJOR|MINOR] line N: message (rule-id), "
               "followed by a summary line. Exits 1 on any critical or major finding.")
    parser.add_argument("package_root", help="Directory containing the package manifest.yml")
    parser.add_argument("doc_file", nargs="?", default="README.md",
                        help="File name in _dev/build/docs/ (default: README.md)")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format (default: text)")
    try:
        args = parser.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code == 0 else 2

    doc_file = args.doc_file
    if not doc_file or "/" in doc_file:
        print("error: doc-file must be a file name in _dev/build/docs/, not a path: '%s'" % doc_file, file=sys.stderr)
        return 2
    if not doc_file.endswith(".md"):
        print("error: doc-file must end in .md: '%s'" % doc_file, file=sys.stderr)
        return 2
    root = args.package_root.rstrip("/") or "/"
    if not os.path.isfile(os.path.join(root, "manifest.yml")):
        print("error: no manifest.yml in '%s' (not a package root)" % root, file=sys.stderr)
        return 2
    doc = os.path.join(root, "_dev", "build", "docs", doc_file)
    if not os.path.isfile(doc):
        print("error: document not found: %s" % doc, file=sys.stderr)
        return 2

    v = Validator(Package(root), doc)
    v.run(read_lines(doc))
    counts = v.counts()
    if args.format == "json":
        json.dump({"document": doc, "findings": v.findings,
                   "summary": {k.lower(): n for k, n in counts.items()}}, sys.stdout, indent=2)
        print()
    else:
        for f in v.findings:
            print("[%s] %s%s (%s)" % (f["severity"], ("line %d: " % f["line"]) if f["line"] else "",
                                      f["message"], f["rule"]))
        print("Summary: %s critical=%d major=%d minor=%d" % (doc, counts["CRITICAL"], counts["MAJOR"], counts["MINOR"]))
    return 1 if counts["CRITICAL"] + counts["MAJOR"] else 0


if __name__ == "__main__":
    sys.exit(main())
