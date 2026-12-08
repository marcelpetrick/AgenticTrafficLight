# SPDX-License-Identifier: GPL-3.0-or-later
import re
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import build_release

UDEV_STARTERS = re.compile(
    r'TAG\+="systemd"|\bSYSTEMD_(?:USER_)?WANTS\b|\bPROGRAM\b|\bRUN\b|IMPORT\{program\}'
)


def starters_in_rule(text):
    """Return the udev keys in text that start a program or a systemd unit."""
    return UDEV_STARTERS.findall(text)


class ReleaseArchiveTest(unittest.TestCase):
    def test_archive_excludes_untracked_documentation_and_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.git(root, "init", "--quiet")
            files = (
                "traffic_light.py",
                "agent_status.py",
                "requirements-monitor.txt",
                "README.md",
                "LICENSE",
                "docs/example.md",
                "udev/example.rules",
            )
            for name in files:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("websockets==17.4\n", encoding="utf-8")
            (root / "agent_status.py").write_text(
                '__version__ = "1.0.0"\n', encoding="utf-8"
            )
            self.git(root, "add", *files)
            self.git(
                root,
                "-c",
                "user.name=Release fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "commit",
                "--quiet",
                "-m",
                "test(usb): prepare release fixture",
            )
            (root / "docs" / "local-note.md").touch()
            (root / "udev" / "local-only.rules").touch()

            with patch.object(build_release, "ROOT", root):
                archive = build_release.build_release("v1.0.0", root / "dist")
            with tarfile.open(archive) as bundle:
                packaged = {
                    member.name.split("/", 1)[1]
                    for member in bundle.getmembers()
                    if member.isfile()
                }
            self.assertEqual(packaged, set(files))

    def test_release_ships_nothing_that_starts_the_monitor(self):
        # USB-07: the owner starts the monitor by hand. Nothing may autostart it.
        root = Path(build_release.__file__).resolve().parents[1]
        tracked = subprocess.check_output(
            ["git", "ls-files"], cwd=root, encoding="utf-8"
        ).splitlines()
        autostart = [
            name
            for name in tracked
            if name.endswith((".service", ".timer", ".desktop", ".socket"))
            or "autostart" in name
            or "cron" in name
        ]
        self.assertEqual(autostart, [])
        rules = [name for name in tracked if name.endswith(".rules")]
        self.assertEqual(rules, ["udev/70-cleware-ampel.rules"])
        for name in rules:
            text = (root / name).read_text(encoding="utf-8")
            self.assertEqual(starters_in_rule(text), [], name)

    def test_rule_check_finds_programs_and_units(self):
        rule = (
            'SUBSYSTEM=="hidraw", TAG+="systemd", '
            'ENV{SYSTEMD_USER_WANTS}+="monitor.service", PROGRAM="/bin/x", '
            'RUN+="/bin/y", IMPORT{program}="/bin/z"'
        )
        self.assertEqual(
            starters_in_rule(rule),
            [
                'TAG+="systemd"',
                "SYSTEMD_USER_WANTS",
                "PROGRAM",
                "RUN",
                "IMPORT{program}",
            ],
        )
        self.assertEqual(starters_in_rule('TAG+="uaccess"'), [])

    def test_changelog_starts_after_the_previous_release(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.git(root, "init", "--quiet")
            for name in ("traffic_light.py", "README.md", "LICENSE"):
                (root / name).touch()
            (root / "agent_status.py").write_text(
                '__version__ = "1.1.0"\n', encoding="utf-8"
            )
            (root / "requirements-monitor.txt").write_text(
                "websockets==17.4\n", encoding="utf-8"
            )
            self.git(root, "add", ".")
            self.commit(root, "feat(usb): first release")
            self.git(root, "tag", "v1.0.0")
            (root / "README.md").write_text("Changed.\n", encoding="utf-8")
            self.git(root, "add", "README.md")
            self.commit(root, "fix(usb): second release")
            self.git(root, "tag", "v1.1.0")

            with patch.object(build_release, "ROOT", root):
                build_release.build_release("v1.1.0", root / "dist")
            changelog = (root / "dist" / "CHANGELOG.md").read_text(encoding="utf-8")
            self.assertIn("- fix(usb): second release", changelog)
            self.assertNotIn("first release", changelog)

    def release_root(self, directory, version="1.0.0", pins="websockets==17.4\n"):
        root = Path(directory)
        (root / "agent_status.py").write_text(
            f'__version__ = "{version}"\n', encoding="utf-8"
        )
        (root / "requirements-monitor.txt").write_text(pins, encoding="utf-8")
        return root

    def test_tag_must_match_the_monitor_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.release_root(directory, version="1.0.0")
            with (
                patch.object(build_release, "ROOT", root),
                self.assertRaisesRegex(ValueError, "does not match version 1.0.0"),
            ):
                build_release.build_release("v1.0.1", root / "dist")

    def test_default_tag_is_the_monitor_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.release_root(directory, version="2.3.4")
            with patch.object(build_release, "ROOT", root):
                self.assertEqual(build_release.default_tag(), "v2.3.4")
            (root / "agent_status.py").write_text("", encoding="utf-8")
            with (
                patch.object(build_release, "ROOT", root),
                self.assertRaisesRegex(ValueError, "no __version__"),
            ):
                build_release.default_tag()

    def test_sbom_lists_each_pinned_monitor_dependency(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.release_root(
                directory,
                pins="# SPDX-License-Identifier: GPL-3.0-or-later\n\nwebsockets==17.4\n",
            )
            with patch.object(build_release, "ROOT", root):
                self.assertEqual(
                    build_release.monitor_dependencies(), [("websockets", "17.4")]
                )

    def test_unpinned_or_unknown_monitor_dependencies_fail(self):
        for pins, message in [
            ("websockets>=17\n", "Pin each monitor dependency exactly"),
            ("requests==2.0\n", "Record the license of requests"),
        ]:
            with (
                self.subTest(pins=pins),
                tempfile.TemporaryDirectory() as directory,
            ):
                root = self.release_root(directory, pins=pins)
                with (
                    patch.object(build_release, "ROOT", root),
                    self.assertRaisesRegex(ValueError, message),
                ):
                    build_release.monitor_dependencies()

    def tagged_history(self, directory, version):
        """Two commits: v1.0.0 and v1.2.0 tag the first, HEAD is the second."""
        root = self.release_root(directory, version=version)
        for name in ("traffic_light.py", "README.md", "LICENSE"):
            (root / name).touch()
        self.git(root, "init", "--quiet")
        self.git(root, "add", ".")
        self.commit(root, "feat(usb): first release")
        self.git(root, "tag", "v1.0.0")
        self.git(root, "tag", "v1.2.0")
        (root / "README.md").write_text("Changed.\n", encoding="utf-8")
        self.git(root, "add", "README.md")
        self.commit(root, "fix(usb): next release")
        return root

    def test_a_release_must_be_newer_than_every_previous_release(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.tagged_history(directory, "1.1.0")
            with (
                patch.object(build_release, "ROOT", root),
                self.assertRaisesRegex(ValueError, "must be newer than v1.2.0"),
            ):
                build_release.build_release("v1.1.0", root / "dist", release=True)
            # A pipeline build of the same version is fine before the bump.
            with patch.object(build_release, "ROOT", root):
                build_release.build_release("v1.1.0", root / "dist")

    def test_a_release_tag_must_point_at_the_built_commit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = self.tagged_history(directory, "1.2.0")
            with (
                patch.object(build_release, "ROOT", root),
                self.assertRaisesRegex(
                    ValueError, "v1.2.0 already tags another commit"
                ),
            ):
                build_release.build_release("v1.2.0", root / "dist", release=True)
            self.git(root, "tag", "v1.3.0")
            (root / "agent_status.py").write_text(
                '__version__ = "1.3.0"\n', encoding="utf-8"
            )
            with patch.object(build_release, "ROOT", root):
                build_release.build_release("v1.3.0", root / "dist", release=True)

    def test_sbom_ids_use_only_allowed_characters(self):
        self.assertEqual(
            build_release.spdx_id("typing_extensions"), "SPDXRef-typing-extensions"
        )
        self.assertEqual(
            build_release.spdx_id("zope.interface"), "SPDXRef-zope.interface"
        )

    def commit(self, root, message):
        self.git(
            root,
            "-c",
            "user.name=Release fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "commit",
            "--quiet",
            "-m",
            message,
        )

    @staticmethod
    def git(root, *args):
        subprocess.run(["git", *args], cwd=root, check=True)
