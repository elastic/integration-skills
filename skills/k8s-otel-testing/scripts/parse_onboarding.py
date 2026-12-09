#!/usr/bin/env python3
"""parse_onboarding.py - turn the Kibana onboarding command into .env entries, without it entering the chat.

The user saves the command shown by Kibana's Kubernetes OTel onboarding (the block with
'kubectl create secret ... --from-literal=elastic_otlp_endpoint=... elastic_api_key=...' and
'helm upgrade --install ...') into a git-ignored file, then runs:

    parse_onboarding.py FILE [--env-file .env] [--dry-run] [--delete-source]

Sets ELASTIC_OTLP_ENDPOINT, ELASTIC_OTLP_API_KEY, KUBE_STACK_CHART_VERSION, EDOT_VALUES_URL,
STACK_VERSION and ONBOARDING_ID (when present). Only masked values are printed. .env is written mode 600.
"""
import argparse
import os
import re
import sys


def mask(name, v):
    if "KEY" in name:
        return v[:3] + "…" + "(%d chars)" % len(v)
    if "ENDPOINT" in name:
        return re.sub(r"^(https?://)[^.]{3}[^.]*", r"\1***", v)
    return v


def first(pat, text):
    m = re.search(pat, text)
    return m.group(1).strip("'\"") if m else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--env-file", default=".env")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--delete-source", action="store_true")
    a = ap.parse_args()

    try:
        text = open(a.file, encoding="utf-8").read().replace("\\\n", " ")
    except OSError as e:
        print("  ✗ cannot read %s: %s" % (a.file, e), file=sys.stderr)
        return 1

    found = {
        "ELASTIC_OTLP_ENDPOINT": first(r"elastic_otlp_endpoint=([^\s\\]+)", text),
        "ELASTIC_OTLP_API_KEY": first(r"elastic_api_key=([^\s\\]+)", text),
        "KUBE_STACK_CHART_VERSION": first(r"--version[ =]+['\"]?([0-9][^\s\\'\"]*)", text),
        "EDOT_VALUES_URL": first(r"--values\s+['\"]?([^\s'\"]+)", text),
        "ONBOARDING_ID": first(r"onboarding_id\.attributes\[0\]\.value=([^\s\\]+)", text),
    }
    url = found["EDOT_VALUES_URL"] or ""
    found["STACK_VERSION"] = first(r"/tags/v([0-9][^/]*)/", url)
    found = {k: v for k, v in found.items() if v}

    for req in ("ELASTIC_OTLP_ENDPOINT", "ELASTIC_OTLP_API_KEY"):
        if req not in found:
            print("  ✗ %s not found in %s: is this the full onboarding command?" % (req, a.file), file=sys.stderr)
            return 1

    for k, v in found.items():
        print("  %s %-26s %s" % ("·", k, mask(k, v)))
    if a.dry_run:
        print("  [dry-run] %s not modified" % a.env_file)
        return 0

    lines = open(a.env_file, encoding="utf-8").read().splitlines() if os.path.exists(a.env_file) else []
    for k, v in found.items():
        row = "%s=%s" % (k, v)
        for i, ln in enumerate(lines):
            if re.match(r"^\s*#?\s*%s=" % re.escape(k), ln):
                lines[i] = row
                break
        else:
            lines.append(row)
    fd = os.open(a.env_file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    os.chmod(a.env_file, 0o600)
    print("  ✓ wrote %d variables to %s (mode 600)" % (len(found), a.env_file))
    if a.delete_source:
        os.remove(a.file)
        print("  ✓ deleted %s" % a.file)
    else:
        print("  · you can now delete %s (it still holds the key)" % a.file)
    return 0


if __name__ == "__main__":
    sys.exit(main())
