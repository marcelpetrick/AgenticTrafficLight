# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the project history chart with small, fixed inputs."""

import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

from tools import history_chart as history


def point(version, values, commit="a"):
    lines = dict(zip((area.key for area in history.AREAS), values, strict=True))
    files = {area.key: 1 for area in history.AREAS}
    return history.Point(commit * 64, "2026-12-21", version, lines, files)


class ClassifyTest(unittest.TestCase):
    def test_files_are_assigned_to_stable_areas(self):
        cases = {
            "traffic_light.py": "controller",
            "udev/70-cleware-ampel.rules": "controller",
            "agent_status.py": "monitor",
            "tests/test_agent_status.py": "tests",
            "tools/build_release.py": "tooling",
            ".github/workflows/ci.yml": "tooling",
            "localPipeline.sh": "tooling",
            "requirements-dev.txt": "tooling",
            "README.md": "docs",
            "AGENTS.md": "docs",
            "docs/plan.md": "docs",
            "docs/history/loc-history.svg": None,
            "docs/history/loc-current.md": None,
            "docs/cli-help.png": None,
            "LICENSE": None,
        }
        for path, area in cases.items():
            with self.subTest(path=path):
                self.assertEqual(history.classify(path), area)


class CountTest(unittest.TestCase):
    def test_skips_blank_and_comment_lines_but_keeps_markdown_headings(self):
        self.assertEqual(history.count_lines("a.py", b"# c\n\nx = 1\n  # d\n"), 1)
        self.assertEqual(history.count_lines("a.md", b"# Head\n\ntext\n"), 2)

    def test_counts_text_with_accents_and_emoji(self):
        text = "# Ampel 🚦\nGrün = 1\n\n".encode()
        self.assertEqual(history.count_lines("a.md", text), 2)
        self.assertEqual(history.count_lines("a.py", text), 1)


class MeasureTest(unittest.TestCase):
    def test_reads_each_blob_once_and_keeps_the_version(self):
        reads = []

        def git(*args, root):
            if args[0] == "rev-list":
                return b"a\nb\n"
            if args[0] == "show":
                return b"2026-12-21T09:00:00+01:00\n"
            if args[0] == "cat-file":
                reads.append(args[-1])
                if args[-1] == "monitor":
                    return b'__version__ = "0.7.1"\nx = 1\n'
                return b"x = 1\n"
            raise AssertionError(args)

        tree = [("monitor", "agent_status.py"), ("cli", "traffic_light.py")]
        with (
            patch.object(history, "_git", git),
            patch.object(history, "_tree", lambda commit, root: tree),
        ):
            points = history.measure_history(Path("."))
        self.assertEqual([p.version for p in points], ["0.7.1", "0.7.1"])
        self.assertEqual([p.total for p in points], [3, 3])
        self.assertEqual([p.date for p in points], ["2026-12-21", "2026-12-21"])
        self.assertEqual(reads, ["monitor", "cli"])

    def test_reads_a_real_repository_without_touching_the_work_tree(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            env = {"GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}

            def run(*args):
                subprocess.run(args, cwd=root, check=True, capture_output=True, env=env)

            run("git", "init", "-q", "-b", "master")
            (root / "traffic_light.py").write_text("x = 1\n", encoding="utf-8")
            run("git", "add", ".")
            run(
                "git",
                "-c",
                "user.name=T",
                "-c",
                "user.email=t@example.com",
                "commit",
                "-q",
                "-m",
                "first",
            )
            (root / "traffic_light.py").write_text("x = 2\n", encoding="utf-8")
            points = history.measure_history(root)
        self.assertEqual(len(points), 1)
        self.assertEqual(points[0].lines["controller"], 1)
        self.assertIsNone(points[0].version)


class RenderTest(unittest.TestCase):
    def test_svg_is_deterministic_valid_and_labels_releases(self):
        points = [
            point("0.6.0", (10, 5, 8, 3, 2)),
            point("0.7.0", (20, 8, 18, 6, 4), "b"),
        ]
        first = history.render_svg(points, [(0, "v0.6.0")])
        self.assertEqual(history.render_svg(points, [(0, "v0.6.0")]), first)
        ET.fromstring(first)
        self.assertIn("Lines of code per area", first)
        self.assertIn("release v0.6.0", first)
        self.assertIn("v0.7.0", first)
        self.assertIn("test / product-code ratio", first)

    def test_release_labels_never_overlap(self):
        points = [point("0.7.1", (1, 1, 1, 1, 1), str(i % 10)) for i in range(100)]
        releases = [(10, "v0.3.0"), (11, "v0.4.0"), (50, "v0.5.0"), (98, "v0.7.0")]
        svg = history.render_svg(points, releases)
        for tag in ("v0.3.0", "v0.4.0", "v0.5.0", "v0.7.0"):
            self.assertIn(f"release {tag}</title>", svg)
        self.assertIn(">v0.3.0</text>", svg)
        self.assertIn(">v0.5.0</text>", svg)
        self.assertNotIn(">v0.4.0</text>", svg)
        self.assertNotIn(">v0.7.0</text>", svg)
        self.assertIn(">v0.7.1</text>", svg)

    def test_svg_rejects_an_empty_history(self):
        with self.assertRaises(ValueError):
            history.render_svg([], [])

    def test_a_tag_on_head_keeps_the_current_marker(self):
        points = [point("0.6.0", (1, 1, 1, 1, 1)), point("0.7.0", (2, 2, 2, 2, 2), "b")]

        def git(*args, root):
            if args[0] == "tag":
                return b"v0.6.0\nv0.7.0\n"
            return (
                points[0].commit if args[-1] == "v0.6.0" else points[1].commit
            ).encode()

        with patch.object(history, "_git", git):
            self.assertEqual(history.release_positions(points), [(0, "v0.6.0")])

    def test_current_table_adds_up_and_reports_the_test_ratio(self):
        text = history.render_current(point("0.7.1", (20, 10, 30, 5, 5)))
        self.assertTrue(text.startswith("# Current lines of code\n"))
        self.assertIn("**70**", text)
        self.assertIn("**1.00x**", text)
        self.assertIn("v0.7.1", text)


class MainTest(unittest.TestCase):
    def test_check_fails_on_stale_files_and_passes_after_writing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            outputs = {history.OUTPUTS[0]: "svg\n", history.OUTPUTS[1]: "md\n"}
            with (
                patch.object(history, "ROOT", root),
                patch.object(history, "generated", lambda: outputs),
                patch("sys.stdout"),
                patch("sys.stderr"),
            ):
                self.assertEqual(history.main(["--check"]), 1)
                self.assertEqual(history.main([]), 0)
                self.assertEqual(history.main(["--check"]), 0)
            self.assertEqual(
                (root / history.OUTPUTS[1]).read_text(encoding="utf-8"), "md\n"
            )


if __name__ == "__main__":
    unittest.main()
