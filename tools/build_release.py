# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the Linux source archive and its release metadata."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LICENSE = "GPL-3.0-or-later"
SEMVER = re.compile(r"v(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
CONVENTIONAL_COMMIT = re.compile(r"^[a-z]+(?:\([^)]*\))?!?: .+")
VERSION = re.compile(r'^__version__ = "([^"]+)"$', re.MULTILINE)
PIN = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9.+!-]+)")
# Check each license for GPL-3.0-or-later compatibility before you add a package.
MONITOR_LICENSES = {"websockets": "BSD-3-Clause"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, encoding="utf-8").strip()


def default_tag():
    """Return the release tag for the version in agent_status.py."""
    source = (ROOT / "agent_status.py").read_text(encoding="utf-8")
    if not (match := VERSION.search(source)):
        raise ValueError("agent_status.py has no __version__")
    return f"v{match.group(1)}"


def monitor_dependencies():
    """Return (name, version) for each exact pin in requirements-monitor.txt."""
    dependencies = []
    text = (ROOT / "requirements-monitor.txt").read_text(encoding="utf-8")
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if not (match := PIN.fullmatch(line)):
            raise ValueError(f"Pin each monitor dependency exactly: {line}")
        name, version = match.groups()
        if name.lower() not in MONITOR_LICENSES:
            raise ValueError(f"Record the license of {name} in MONITOR_LICENSES")
        dependencies.append((name, version))
    return dependencies


def spdx_id(name):
    """Return an SPDX element ID. IDs allow only letters, digits, dots and dashes."""
    return "SPDXRef-" + re.sub(r"[^A-Za-z0-9.-]", "-", name)


def semver(tag):
    return tuple(int(part) for part in tag[1:].split("."))


def check_release(tag):
    """A release tag must be new and must tag the commit that is built."""
    previous = [
        candidate
        for candidate in git("tag", "--merged", "HEAD").splitlines()
        if candidate != tag and SEMVER.fullmatch(candidate)
    ]
    if previous and semver(tag) <= semver(newest := max(previous, key=semver)):
        raise ValueError(f"Tag {tag} must be newer than {newest}")
    tagged = git("tag", "--list", tag)
    if tagged and git("rev-parse", f"{tag}^{{commit}}") != git("rev-parse", "HEAD"):
        raise ValueError(f"Tag {tag} already tags another commit")


def build_release(tag, output, release=False):
    if not SEMVER.fullmatch(tag):
        raise ValueError("Use a release tag such as v1.2.3")
    if tag != (version := default_tag()):
        raise ValueError(f"Tag {tag} does not match version {version[1:]}")
    if release:
        check_release(tag)
    name = f"cleware-traffic-light-{tag}-linux"
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"{name}.tar.gz"
    files = [
        "traffic_light.py",
        "agent_status.py",
        "requirements-monitor.txt",
        "README.md",
        "LICENSE",
    ]
    files.extend(
        filter(None, git("ls-files", "-z", "--", "docs/", "udev/").split("\0"))
    )
    with tarfile.open(archive, "w:gz") as bundle:
        for filename in files:
            bundle.add(ROOT / filename, arcname=f"{name}/{filename}", recursive=False)

    history = "HEAD"
    for candidate in git(
        "tag", "--merged", "HEAD", "--sort=-version:refname"
    ).splitlines():
        if candidate != tag and SEMVER.fullmatch(candidate):
            history = f"{candidate}..HEAD"
            break
    changes = git("log", "--format=%s", history, "--", ".").splitlines()
    bullets = [
        f"- {subject}" for subject in changes if CONVENTIONAL_COMMIT.fullmatch(subject)
    ]
    heading = f"# Changes in {tag}"
    (output / "CHANGELOG.md").write_text(
        "\n".join([heading, "", *bullets, ""]), encoding="utf-8"
    )

    dependencies = monitor_dependencies()
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    sbom = {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": name,
        "documentNamespace": f"urn:uuid:{uuid.uuid4()}",
        "creationInfo": {
            "created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "creators": ["Tool: cleware-traffic-light-release"],
        },
        "documentDescribes": ["SPDXRef-Package"],
        "packages": [
            {
                "SPDXID": "SPDXRef-Package",
                "name": name,
                "versionInfo": tag.removeprefix("v"),
                "downloadLocation": "NOASSERTION",
                "filesAnalyzed": False,
                "licenseDeclared": LICENSE,
                "licenseConcluded": LICENSE,
                "copyrightText": "NOASSERTION",
                "checksums": [{"algorithm": "SHA256", "checksumValue": digest}],
            },
            *(
                {
                    "SPDXID": spdx_id(name),
                    "name": name,
                    "versionInfo": version,
                    "downloadLocation": f"https://pypi.org/project/{name}/",
                    "filesAnalyzed": False,
                    "licenseDeclared": MONITOR_LICENSES[name.lower()],
                    "licenseConcluded": MONITOR_LICENSES[name.lower()],
                    "copyrightText": "NOASSERTION",
                }
                for name, version in dependencies
            ),
        ],
        "relationships": [
            {
                "spdxElementId": spdx_id(name),
                "relationshipType": "OPTIONAL_DEPENDENCY_OF",
                "relatedSpdxElement": "SPDXRef-Package",
            }
            for name, _version in dependencies
        ],
    }
    (output / "sbom.spdx.json").write_text(
        json.dumps(sbom, indent=2) + "\n", encoding="utf-8"
    )
    artifacts = (archive, output / "sbom.spdx.json", output / "CHANGELOG.md")
    checksums = [
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}"
        for path in artifacts
    ]
    (output / "SHA256SUMS").write_text("\n".join(checksums) + "\n", encoding="utf-8")
    return archive


def smoke_test(archive):
    with tempfile.TemporaryDirectory() as temporary:
        with tarfile.open(archive) as bundle:
            bundle.extractall(temporary, filter="data")
        script = (
            Path(temporary) / archive.name.removesuffix(".tar.gz") / "traffic_light.py"
        )
        subprocess.run(
            [sys.executable, script.with_name("agent_status.py"), "--help"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        result = subprocess.run(
            [
                sys.executable,
                script,
                "--usb-serial",
                "acceptance-fixture-missing",
                "cycle",
            ],
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if (
            result.returncode != 1
            or "No matching Cleware USB-Ampel found" not in result.stderr
        ):
            sys.exit(f"Packaged command failed the missing-device check: {result}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "tag",
        nargs="?",
        help="Release tag, default: v plus the agent_status.py version",
    )
    parser.add_argument("--output", default=ROOT / "dist", type=Path)
    args = parser.parse_args()
    # An explicit tag is a release. Without one, build the current version as a check.
    smoke_test(
        build_release(args.tag or default_tag(), args.output, release=bool(args.tag))
    )
