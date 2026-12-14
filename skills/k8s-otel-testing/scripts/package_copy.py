#!/usr/bin/env python3
"""package_copy.py - make a renamed, test-tagged copy of a *content* package (e.g. kubernetes_otel).

Why: Elastic Cloud (hosted and serverless) refuses to upload a package whose name exists in the Fleet
registry ("Cannot upload a package whose name already exists in the package registry"). A copy with a
different package name and different asset ids installs fine, next to the real package, and can be
removed again without touching it.

What changes in the copy (everything else is byte-for-byte the source):
  * manifest.yml: name -> <name>_<tag>, title gets the tag in front
  * kibana/** and validation.yml: every "<name>-" id prefix -> "<name>_<tag>-" (file names, ids, links
    between dashboards, alert/SLO template ids), so nothing collides with the registry package
  * dashboard titles: "[Kubernetes OTel] Nodes" -> "[<tag> Kubernetes OTel] Nodes"

The copy is placed in a throwaway git repository (elastic-package needs a repository root).

Usage: package_copy.py --src PACKAGE_DIR --tag TAG --out WORKDIR
Prints:  name=<new name> / version=<version> / dir=<package dir inside the work repo>
"""
import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys

MARKER = ".k8s-otel-test-copy"


def die(msg):
    print("  ✗ " + msg, file=sys.stderr)
    sys.exit(1)


def read_manifest(path):
    text = open(path, encoding="utf-8").read()

    def field(name):
        m = re.search(r"^%s:\s*(.+?)\s*$" % name, text, re.M)
        return m.group(1).strip("\"'") if m else None

    return text, field("name"), field("type"), field("title"), field("version")


def slug_us(tag):
    return re.sub(r"[^a-z0-9]+", "_", tag.lower()).strip("_")


def find_up(start, filename):
    d = os.path.abspath(start)
    while True:
        cand = os.path.join(d, filename)
        if os.path.isfile(cand):
            return cand
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    src = os.path.abspath(a.src)
    manifest = os.path.join(src, "manifest.yml")
    if not os.path.isfile(manifest):
        die("%s has no manifest.yml: is --src a package directory?" % src)
    text, name, ptype, title, version = read_manifest(manifest)
    if not name or not version:
        die("could not read name/version from %s" % manifest)
    if ptype != "content":
        die("package type is '%s'. This helper only supports 'content' packages (dashboards, alert and SLO templates). "
            "Integration/input packages have data streams whose names would also have to change." % ptype)
    tag_us = slug_us(a.tag)
    if not tag_us:
        die("TEST_TAG must contain letters or digits")
    new_name = "%s_%s" % (name, tag_us)

    out = os.path.abspath(a.out)
    if os.path.exists(out):
        if not os.path.exists(os.path.join(out, MARKER)):
            die("%s exists and was not created by this skill; refusing to delete it" % out)
        shutil.rmtree(out)
    pkg_dir = os.path.join(out, "packages", new_name)
    os.makedirs(os.path.dirname(pkg_dir))
    open(os.path.join(out, MARKER), "w").write("created by k8s-otel-testing\n")

    license_file = find_up(src, "LICENSE.txt")
    if license_file:
        shutil.copy(license_file, os.path.join(out, "LICENSE.txt"))
    subprocess.run(["git", "init", "-q", out], check=True)

    shutil.copytree(src, pkg_dir, ignore=shutil.ignore_patterns("build", ".git", "node_modules"))

    # 1. ids: "<name>-" -> "<new_name>-" in kibana/** and validation.yml (contents and file names)
    old_prefix, new_prefix = name + "-", new_name + "-"
    targets = [p for p in glob.glob(os.path.join(pkg_dir, "kibana", "**", "*"), recursive=True) if os.path.isfile(p)]
    vfile = os.path.join(pkg_dir, "validation.yml")
    if os.path.isfile(vfile):
        targets.append(vfile)
    changed = 0
    for path in targets:
        try:
            data = open(path, encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        if old_prefix in data:
            open(path, "w", encoding="utf-8").write(data.replace(old_prefix, new_prefix))
            changed += 1
    renamed = 0
    for path in sorted(glob.glob(os.path.join(pkg_dir, "kibana", "**", old_prefix + "*"), recursive=True)):
        base = os.path.basename(path)
        os.rename(path, os.path.join(os.path.dirname(path), new_prefix + base[len(old_prefix):]))
        renamed += 1

    # 2. dashboard titles get the tag
    titled = 0
    for path in glob.glob(os.path.join(pkg_dir, "kibana", "dashboard", "*.json")):
        d = json.load(open(path, encoding="utf-8"))
        attrs = d.get("attributes", {})
        t = attrs.get("title")
        if not t:
            continue
        attrs["title"] = ("[%s %s" % (a.tag, t[1:])) if t.startswith("[") else ("[%s] %s" % (a.tag, t))
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=4, ensure_ascii=False)
            fh.write("\n")
        titled += 1

    # 3. manifest: name and title
    mtext = open(os.path.join(pkg_dir, "manifest.yml"), encoding="utf-8").read()
    mtext = re.sub(r"^name:.*$", "name: " + new_name, mtext, count=1, flags=re.M)
    if title:
        mtext = re.sub(r"^title:.*$", 'title: "%s %s"' % (a.tag, title.replace('"', "")), mtext, count=1, flags=re.M)
    open(os.path.join(pkg_dir, "manifest.yml"), "w", encoding="utf-8").write(mtext)

    print("  · copied %s %s -> %s (ids rewritten in %d files, %d files renamed, %d dashboard titles tagged)"
          % (name, version, new_name, changed, renamed, titled), file=sys.stderr)
    print("name=" + new_name)
    print("version=" + version)
    print("dir=" + pkg_dir)


if __name__ == "__main__":
    main()
