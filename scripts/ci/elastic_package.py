"""Get the elastic-package CLI at the version pinned for the lint.

The version is pinned in VERSION below, which Renovate keeps up to date.
The release is downloaded from GitHub into
<repo>/.cache/elastic-package/<version>/, checked against the release's
checksums file, and reused on later runs.

Uses only the Python standard library.
"""

import hashlib
import io
import platform
import subprocess
import tarfile
import urllib.request
from pathlib import Path

CI_DIR = Path(__file__).resolve().parent
REPO = CI_DIR.parents[1]
CACHE = REPO / ".cache" / "elastic-package"
RELEASES = "https://github.com/elastic/elastic-package/releases/download"

# renovate: datasource=github-releases depName=elastic/elastic-package
VERSION = "v0.128.0"

ARCHES = {"x86_64": "amd64", "amd64": "amd64", "arm64": "arm64", "aarch64": "arm64"}


class CLIError(Exception):
    """The pinned elastic-package could not be found or downloaded."""


def download(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read()
    except OSError as exc:
        raise CLIError("cannot download %s: %s" % (url, exc))


def fetch(version, target):
    """Download the release for this platform and write the binary to target."""
    system = platform.system().lower()
    arch = ARCHES.get(platform.machine().lower())
    if system not in ("linux", "darwin") or arch is None:
        raise CLIError(
            "no elastic-package release for %s/%s; install %s yourself"
            % (system, platform.machine(), version)
        )

    number = version.lstrip("v")
    archive = "elastic-package_%s_%s_%s.tar.gz" % (number, system, arch)
    base = "%s/%s" % (RELEASES, version)

    checksums = download("%s/elastic-package_%s_checksums.txt" % (base, number)).decode()
    expected = next(
        (line.split()[0] for line in checksums.splitlines() if line.endswith(" " + archive)),
        None,
    )
    if expected is None:
        raise CLIError("%s is not in the checksums of release %s" % (archive, version))

    data = download("%s/%s" % (base, archive))
    if hashlib.sha256(data).hexdigest() != expected:
        raise CLIError("%s does not match its checksum" % archive)

    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        member = next(
            (m for m in tar.getmembers() if m.isfile() and Path(m.name).name == "elastic-package"),
            None,
        )
        if member is None:
            raise CLIError("%s holds no elastic-package binary" % archive)
        binary = tar.extractfile(member).read()

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial")
    partial.write_bytes(binary)
    partial.chmod(0o755)
    partial.replace(target)


def cli():
    """Return the path of the elastic-package binary at VERSION."""
    cached = CACHE / VERSION / "elastic-package"
    if not cached.is_file():
        fetch(VERSION, cached)
    return cached


def help_commands(binary, *args):
    """Return the names under "Available Commands:" in `<args> --help`."""
    out = subprocess.run(
        [str(binary)] + list(args) + ["--help"],
        capture_output=True, text=True, check=False, timeout=30,
    ).stdout
    names, inside = [], False
    for line in out.splitlines():
        if line.strip() == "Available Commands:":
            inside = True
        elif inside and not line.strip():
            break
        elif inside:
            names.append(line.split()[0])
    return names


def commands(binary):
    """Return {command: set of subcommands} as the CLI reports them."""
    return {name: set(help_commands(binary, name)) for name in help_commands(binary)}
