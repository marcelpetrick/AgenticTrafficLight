# SPDX-License-Identifier: GPL-3.0-or-later
import codecs
import contextlib
import fcntl
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import unittest
from concurrent.futures import Future
from pathlib import Path
from threading import Thread
from unittest.mock import Mock, call, patch

from websockets.sync.server import unix_serve

import agent_status as monitor
import traffic_light as light
from agent_status import State


def run_now(function, *args):
    """Run background work at once, so the blink tests stay deterministic."""
    future = Future()
    future.set_result(function(*args))
    return future


def within(seconds, function, *args):
    """Run function in a helper thread. Fail if it is not done in time."""
    outcome = Future()

    def work():
        try:
            outcome.set_result(function(*args))
        except BaseException as error:
            outcome.set_exception(error)

    threading.Thread(target=work, daemon=True).start()
    try:
        return outcome.result(timeout=seconds)
    except TimeoutError:
        raise AssertionError(f"not done after {seconds} s") from None


def sleep_budget(calls=40):
    """Let a blink sleep a few times, then fail instead of looping forever."""
    return [None] * calls + [AssertionError("the blink never stopped")]


class StatusTest(unittest.TestCase):
    def test_priority(self):
        for states, color in (
            ([], "off"),
            ([State.IDLE], "off"),
            ([State.RUNNING], "green"),
            ([State.RUNNING, State.WAITING], "yellow"),
            ([State.BLOCKED, State.RUNNING], "red"),
            ([State.WAITING, State.BLOCKED, State.RUNNING], "red+yellow"),
            ([State.RUNNING, State.UNKNOWN], "off"),
        ):
            self.assertEqual(monitor.color_for(states), color)

    def test_claude_states(self):
        for row, expected in (
            ({"state": "blocked", "status": "waiting"}, State.WAITING),
            ({"state": "blocked"}, State.BLOCKED),
            ({"state": "working", "status": "busy"}, State.RUNNING),
            ({"state": "failed"}, State.BLOCKED),
            ({"status": "busy"}, State.RUNNING),
            ({"status": "shell"}, State.IDLE),
            ({"status": "new"}, State.UNKNOWN),
        ):
            self.assertEqual(monitor.claude_state(row), expected)

    def test_codex_states(self):
        for status, goal, expected in (
            ({"type": "systemError"}, {}, State.BLOCKED),
            ({"type": "active"}, {"status": "blocked"}, State.BLOCKED),
            ({"type": "idle"}, {"status": "budgetLimited"}, State.BLOCKED),
            (
                {"type": "active", "activeFlags": ["waitingOnApproval"]},
                {},
                State.WAITING,
            ),
            (
                {"type": "active", "activeFlags": ["waitingOnUserInput"]},
                {},
                State.WAITING,
            ),
            ({"type": "active", "activeFlags": []}, {}, State.RUNNING),
            ({"type": "notLoaded"}, {}, State.IDLE),
            ({"type": "other"}, {}, State.UNKNOWN),
        ):
            self.assertEqual(monitor.codex_state(status, goal), expected)

    def test_failed_subagent_does_not_block(self):
        self.assertEqual(
            monitor.codex_state({"type": "systemError"}, {}, True), State.IDLE
        )
        self.assertEqual(
            monitor.codex_state({"type": "systemError"}, {"status": "blocked"}, True),
            State.BLOCKED,
        )

    def test_detects_subagent_threads(self):
        for thread, expected in (
            ({"threadSource": "subagent"}, True),
            ({"parentThreadId": "parent"}, True),
            ({"threadSource": "user", "parentThreadId": None}, False),
            ({}, False),
        ):
            self.assertEqual(monitor.is_subagent(thread), expected)

    def test_failed_subagent_beside_active_parent_shows_green(self):
        connection = Mock()
        connection.recv.side_effect = [
            '{"id":1,"result":{}}',
            '{"id":2,"result":{"data":["parent","child"]}}',
            '{"id":3,"result":{"thread":{"threadSource":"user",'
            '"status":{"type":"active","activeFlags":[]}}}}',
            '{"id":4,"result":{"goal":null}}',
            '{"id":5,"result":{"thread":{"threadSource":"subagent",'
            '"parentThreadId":"parent","status":{"type":"systemError"}}}}',
            '{"id":6,"result":{"goal":null}}',
            '{"id":7,"result":{"ordinaryUsageAllowed":true,"rateLimits":{}}}',
        ]
        with patch.object(monitor, "unix_connect") as connect:
            connect.return_value.__enter__.return_value = connection
            states = monitor.CodexSource(Path("socket")).status(10)
        self.assertEqual(states, [State.RUNNING, State.IDLE])
        self.assertEqual(monitor.color_for(states), "green")

    def test_quota_only_blocks_exhaustion_before_reset(self):
        for value, reset, expected in (
            (100, 20, True),
            (100, 10, False),
            (99, 20, False),
        ):
            self.assertEqual(monitor.exhausted(value, reset, now=10), expected)
        self.assertFalse(monitor.exhausted(None, 20, now=10))

    def test_codex_window_exhaustion(self):
        quota = {"rateLimits": {"secondary": {"usedPercent": 100, "resetsAt": 20}}}
        self.assertTrue(monitor.codex_quota(quota, 10))
        self.assertFalse(monitor.codex_quota(quota, 20))

    def test_codex_spend_control_blocks(self):
        self.assertTrue(
            monitor.codex_quota({"rateLimits": {"spendControlReached": True}}, 10)
        )
        self.assertFalse(
            monitor.codex_quota({"rateLimits": {"spendControlReached": None}}, 10)
        )

    def test_profiles_skip_missing_and_report_errors(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            for name in (".claude", ".claude-dmo", ".codex"):
                (home / name).mkdir()
            codex = Mock()
            codex.status.return_value = [State.RUNNING]
            replies = {".claude": [State.WAITING], ".claude-dmo": OSError()}

            def claude_status(root, _now):
                reply = replies[root.name]
                if isinstance(reply, Exception):
                    raise reply
                return reply

            with patch.object(monitor, "claude_status", side_effect=claude_status):
                self.assertEqual(
                    within(5, monitor.read_profiles, home, {"codex": codex}, 10),
                    {
                        "claude": [State.WAITING],
                        "claude-dmo": [State.UNKNOWN],
                        "codex": [State.RUNNING],
                    },
                )

    def test_claude_cli_and_quota_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            cache = home / "abtop-rate-limits.json"
            cache.write_text(
                json.dumps(
                    {
                        "updated_at": 10,
                        "five_hour": {"used_percentage": 100, "resets_at": 1000},
                    }
                ),
                encoding="utf-8",
            )
            with patch.object(monitor.subprocess, "run") as run:
                run.return_value.stdout = '[{"status":"busy"}]'
                self.assertEqual(
                    monitor.claude_status(home, 20), [State.RUNNING, State.BLOCKED]
                )
                self.assertEqual(
                    run.call_args.kwargs["env"]["CLAUDE_CONFIG_DIR"], str(home)
                )
                self.assertEqual(run.call_args.kwargs["timeout"], 10)
                self.assertEqual(monitor.claude_status(home, 400), [State.RUNNING])
                run.return_value.stdout = "{}"
                with self.assertRaises(ValueError):
                    monitor.claude_status(home, 20)
                run.return_value.stdout = "[]"
                self.assertEqual(monitor.claude_status(home, 20), [])
                cache.write_text("broken", encoding="utf-8")
                run.return_value.stdout = '[{"status":"busy"}]'
                self.assertEqual(monitor.claude_status(home, 20), [State.RUNNING])

    def test_claude_quota_ignores_a_cache_from_the_future(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            (home / "abtop-rate-limits.json").write_text(
                json.dumps(
                    {
                        "updated_at": 100,
                        "five_hour": {"used_percentage": 100, "resets_at": 1000},
                    }
                ),
                encoding="utf-8",
            )
            self.assertFalse(monitor.claude_quota(home, 50))
            self.assertTrue(monitor.claude_quota(home, 150))

    def test_background_work_runs_in_a_daemon_thread(self):
        # A daemon thread never delays exit after the light is switched off.
        self.assertTrue(
            monitor.run_in_background(lambda: threading.current_thread().daemon).result(
                timeout=2
            )
        )
        failure = monitor.run_in_background(lambda: 1 / 0)
        with self.assertRaises(ZeroDivisionError):
            failure.result(timeout=2)

    def test_profiles_are_read_at_the_same_time(self):
        # Each read waits for the other, so a serial scan breaks the barrier.
        barrier = threading.Barrier(2, timeout=2)

        def claude_status(_root, _now):
            barrier.wait()
            return [State.RUNNING]

        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            for name in (".claude", ".claude-dmo"):
                (home / name).mkdir()
            with patch.object(monitor, "claude_status", side_effect=claude_status):
                self.assertEqual(
                    within(5, monitor.read_profiles, home, {}, 10),
                    {"claude": [State.RUNNING], "claude-dmo": [State.RUNNING]},
                )


class CodexSocketTest(unittest.TestCase):
    def test_waiting_thread_and_quota_poll(self):
        methods = []

        def handler(connection):
            for message in connection:
                request = json.loads(message)
                method = request["method"]
                methods.append(method)
                if method == "initialized":
                    continue
                result = {
                    "initialize": {},
                    "thread/loaded/list": {"data": ["thread"]},
                    "thread/read": {
                        "thread": {
                            "status": {
                                "type": "active",
                                "activeFlags": ["waitingOnUserInput"],
                            }
                        }
                    },
                    "thread/goal/get": {"goal": None},
                    "account/rateLimits/read": {"ordinaryUsageAllowed": False},
                }[method]
                connection.send(json.dumps({"id": request["id"], "result": result}))

        with tempfile.TemporaryDirectory() as directory:
            socket = Path(directory) / "app-server-control.sock"
            with unix_serve(handler, str(socket)) as server:
                worker = Thread(target=server.serve_forever)
                worker.start()
                self.addCleanup(worker.join)
                self.addCleanup(server.shutdown)
                source = monitor.CodexSource(socket)
                self.assertEqual(source.status(10), [State.WAITING, State.BLOCKED])
                self.assertEqual(source.status(20), [State.WAITING, State.BLOCKED])
        self.assertEqual(methods.count("account/rateLimits/read"), 1)

    def test_paginated_rpc_skips_notifications_and_handles_optional_errors(self):
        connection = Mock()
        connection.recv.side_effect = [
            '{"method":"notification"}',
            '{"id":1,"result":{}}',
            '{"id":2,"result":{"data":[],"nextCursor":"next"}}',
            '{"id":3,"result":{"data":["thread"]}}',
            '{"id":4,"result":{"thread":{"status":{"type":"idle"}}}}',
            '{"id":5,"error":{}}',
            '{"id":6,"error":{}}',
        ]
        with patch.object(monitor, "unix_connect") as connect:
            connect.return_value.__enter__.return_value = connection
            self.assertEqual(
                monitor.CodexSource(Path("socket")).status(10), [State.IDLE]
            )
        requests = [json.loads(call.args[0]) for call in connection.send.call_args_list]
        self.assertEqual(requests[3]["params"], {"cursor": "next"})

    def test_skips_the_quota_call_without_loaded_threads(self):
        connection = Mock()
        connection.recv.side_effect = [
            '{"id":1,"result":{}}',
            '{"id":2,"result":{"data":[]}}',
        ]
        with patch.object(monitor, "unix_connect") as connect:
            connect.return_value.__enter__.return_value = connection
            self.assertEqual(monitor.CodexSource(Path("socket")).status(10), [])
        methods = [
            json.loads(call.args[0]).get("method")
            for call in connection.send.call_args_list
        ]
        self.assertNotIn("account/rateLimits/read", methods)

    def test_treats_a_missing_or_dead_server_as_no_threads(self):
        for error in (FileNotFoundError(), ConnectionRefusedError()):
            with (
                self.subTest(error=type(error).__name__),
                patch.object(monitor, "unix_connect", side_effect=error),
            ):
                self.assertEqual(monitor.CodexSource(Path("socket")).status(10), [])

    def test_reports_other_connection_errors_as_unavailable(self):
        with (
            patch.object(monitor, "unix_connect", side_effect=PermissionError()),
            self.assertRaises(PermissionError),
        ):
            monitor.CodexSource(Path("socket")).status(10)

    def test_preserves_a_blocker_when_threads_vanish_or_return_invalid_json(self):
        connection = Mock()
        connection.recv.side_effect = [
            '{"id":1,"result":{}}',
            '{"id":2,"result":{"data":["blocked","closed","malformed","running"]}}',
            '{"id":3,"result":{"thread":{"status":{"type":"systemError"}}}}',
            '{"id":4,"result":{"goal":null}}',
            '{"id":5,"error":{"code":-32602}}',
            "[]",
            '{"id":7,"result":{"thread":{"status":{"type":"active","activeFlags":[]}}}}',
            '{"id":8,"result":{"goal":null}}',
            '{"id":9,"result":{"rateLimits":["invalid"]}}',
        ]
        with patch.object(monitor, "unix_connect") as connect:
            connect.return_value.__enter__.return_value = connection
            states = monitor.CodexSource(Path("socket")).status(10)
        self.assertEqual(
            states, [State.BLOCKED, State.UNKNOWN, State.UNKNOWN, State.RUNNING]
        )
        self.assertEqual(monitor.color_for(states), "red")

    def test_repeated_pagination_preserves_previous_results(self):
        connection = Mock()
        connection.recv.side_effect = [
            '{"id":1,"result":{}}',
            '{"id":2,"result":{"data":["thread"],"nextCursor":"repeat"}}',
            '{"id":3,"result":{"thread":{"status":{"type":"active","activeFlags":["waitingOnApproval"]}}}}',
            '{"id":4,"result":{"goal":null}}',
            '{"id":5,"result":{"data":[],"nextCursor":"repeat"}}',
            '{"id":6,"result":{}}',
        ]
        with patch.object(monitor, "unix_connect") as connect:
            connect.return_value.__enter__.return_value = connection
            self.assertEqual(
                monitor.CodexSource(Path("socket")).status(10),
                [State.WAITING, State.UNKNOWN],
            )

    def test_invalid_list_is_unknown(self):
        for row in ('{"noData":true}', '{"data":[1]}'):
            with (
                self.subTest(row=row),
                patch.object(monitor, "unix_connect") as connect,
            ):
                connection = connect.return_value.__enter__.return_value
                connection.recv.side_effect = [
                    '{"id":1,"result":{}}',
                    '{"id":2,"result":' + row + "}",
                    '{"id":3,"result":{}}',
                ]
                self.assertEqual(
                    monitor.CodexSource(Path("socket")).status(10), [State.UNKNOWN]
                )

    def test_invalid_status_is_detected(self):
        with self.assertRaises(ValueError):
            monitor.codex_state(None, {})

    def test_known_quota_block_survives_a_failed_refresh_until_reset(self):
        source = monitor.CodexSource(Path("socket"))
        frames = [
            '{"id":1,"result":{}}',
            '{"id":2,"result":{"data":["thread"]}}',
            '{"id":3,"result":{"thread":{"status":{"type":"active","activeFlags":[]}}}}',
            '{"id":4,"result":{"goal":null}}',
        ]
        with patch.object(monitor, "unix_connect") as connect:
            connection = connect.return_value.__enter__.return_value
            connection.recv.side_effect = frames + [
                '{"id":5,"result":{"rateLimits":{"primary":{"usedPercent":100,"resetsAt":100}}}}'
            ]
            self.assertEqual(source.status(10), [State.RUNNING, State.BLOCKED])
            connection.recv.side_effect = frames + ['{"id":5,"error":{}}']
            self.assertEqual(source.status(70), [State.RUNNING, State.BLOCKED])
            connection.recv.side_effect = frames
            self.assertEqual(source.status(100), [State.RUNNING])

    def test_quota_cache_drops_an_expired_block_without_a_reset_time(self):
        source = monitor.CodexSource(Path("socket"))
        frames = [
            '{"id":1,"result":{}}',
            '{"id":2,"result":{"data":["thread"]}}',
            '{"id":3,"result":{"thread":{"status":{"type":"active","activeFlags":[]}}}}',
            '{"id":4,"result":{"goal":null}}',
        ]
        with patch.object(monitor, "unix_connect") as connect:
            connection = connect.return_value.__enter__.return_value
            connection.recv.side_effect = frames + [
                '{"id":5,"result":{"ordinaryUsageAllowed":false}}'
            ]
            self.assertEqual(source.status(10), [State.RUNNING, State.BLOCKED])
            connection.recv.side_effect = frames + ['{"id":5,"error":{}}']
            self.assertEqual(source.status(310), [State.RUNNING])

    def test_rpc_stops_at_deadline(self):
        with (
            patch.object(monitor, "unix_connect"),
            patch.object(monitor.time, "monotonic", side_effect=(0, 0, 4)),
            self.assertRaises(TimeoutError),
        ):
            monitor.CodexSource(Path("socket")).status(10)


class CliTest(unittest.TestCase):

    def setUp(self):
        # A test that forgets to stop the loop fails instead of sleeping for real.
        self.sleep_patch = patch.object(
            monitor.time, "sleep", side_effect=sleep_budget()
        )
        self.sleep_patch.start()
        self.addCleanup(patch.stopall)

    def test_dry_run_and_usb(self):
        with (
            patch.object(
                monitor, "read_profiles", return_value={"claude-dmo": [State.WAITING]}
            ),
            patch.object(monitor, "show_color") as show,
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            monitor.main(["--once", "--dry-run"])
            show.assert_not_called()
            self.assertIn("yellow", output.getvalue())
            monitor.main(["--once", "--usb-port", "1-2"])
            show.assert_called_once_with("yellow", "1-2")

    def test_reports_usb_failure_and_recovers_on_later_scan(self):
        with (
            patch.object(
                monitor, "read_profiles", return_value={"claude": [State.RUNNING]}
            ),
            patch.object(
                monitor,
                "show_color",
                side_effect=[OSError("unplugged"), OSError("unplugged"), None, None],
            ) as show,
            patch.object(
                monitor.time, "sleep", side_effect=[None, None, KeyboardInterrupt]
            ),
            contextlib.redirect_stdout(io.StringIO()) as output,
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            monitor.main([])
            self.assertEqual(
                [call.args[0] for call in show.call_args_list],
                ["green", "green", "green", "off"],
            )
            status_lines = output.getvalue().splitlines()[1:]
            self.assertEqual(len(status_lines), 2)
            self.assertIn(
                "usb=unavailable shown=red:0,red+yellow:0,yellow:0,green:0,off:0",
                status_lines[0],
            )
            self.assertTrue(
                status_lines[1].endswith(
                    "shown=red:0,red+yellow:0,yellow:0,green:1,off:0"
                )
            )
            self.assertEqual(errors.getvalue(), "unplugged\n")
            show.side_effect = OSError("unplugged")
            with self.assertRaises(SystemExit) as failure:
                monitor.main(["--once"])
            self.assertEqual(failure.exception.code, 1)

    def test_termination_signal_requests_cleanup(self):
        with self.assertRaises(KeyboardInterrupt):
            monitor.on_terminate(monitor.signal.SIGTERM, None)

    def test_interrupted_dry_run_leaves_the_light_alone(self):
        with (
            patch.object(monitor, "read_profiles", side_effect=KeyboardInterrupt),
            patch.object(monitor, "show_color") as show,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            monitor.main(["--dry-run"])
        show.assert_not_called()

    def test_interrupt_during_the_first_write_still_clears_the_light(self):
        with (
            patch.object(
                monitor, "read_profiles", return_value={"claude": [State.RUNNING]}
            ),
            patch.object(
                monitor, "show_color", side_effect=[KeyboardInterrupt, None]
            ) as show,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            monitor.main([])
        self.assertEqual(
            [call.args[0] for call in show.call_args_list], ["green", "off"]
        )

    def test_monitor_can_stop_after_the_light_is_unplugged(self):
        with (
            patch.object(
                monitor, "read_profiles", return_value={"claude": [State.RUNNING]}
            ),
            patch.object(
                monitor, "show_color", side_effect=[None, OSError("unplugged")]
            ),
            patch.object(monitor.time, "sleep", side_effect=KeyboardInterrupt),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            monitor.main([])
            self.assertEqual(errors.getvalue(), "unplugged\n")

    def test_real_output_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "hid"
            with patch.object(light, "find_device", return_value=fixture):
                monitor.show_color("yellow")
                self.assertEqual(
                    fixture.read_bytes(), bytes.fromhex("00001000 00001200 00001101")
                )
                monitor.show_color("off")
                self.assertEqual(
                    fixture.read_bytes(), bytes.fromhex("00001000 00001100 00001200")
                )
                monitor.show_color("red+yellow")
                self.assertEqual(
                    fixture.read_bytes(), bytes.fromhex("00001200 00001001 00001101")
                )

    def test_show_color_writes_under_the_device_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "hid"
            fixture.touch()
            locked = []

            def write(descriptor, report):
                with fixture.open("rb") as other:
                    try:
                        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        locked.append(True)
                return len(report)

            with (
                patch.object(light, "find_device", return_value=fixture),
                patch.object(light.os, "write", side_effect=write),
            ):
                monitor.show_color("green")
            self.assertEqual(locked, [True, True, True])

    def test_busy_light_does_not_stall_the_monitor(self):
        # The lock wait needs real time.
        self.sleep_patch.stop()
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "hid"
            fixture.touch()
            with (
                fixture.open("rb") as other,
                patch.object(light, "find_device", return_value=fixture),
            ):
                fcntl.flock(other, fcntl.LOCK_EX)
                with self.assertRaises(light.LightBusyError):
                    monitor.show_color("green")
        with (
            patch.object(monitor, "read_profiles", return_value={"codex": []}),
            patch.object(
                monitor, "show_color", side_effect=light.LightBusyError("busy")
            ),
            patch.object(monitor.time, "sleep", side_effect=KeyboardInterrupt),
            contextlib.redirect_stdout(io.StringIO()) as output,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            monitor.main([])
        self.assertIn("usb=busy", output.getvalue())

    def test_counts_distinct_display_periods_and_reports_version(self):
        observations = [
            {"claude": [State.RUNNING]},
            {"claude": [State.RUNNING, State.IDLE]},
            {"claude": [State.WAITING]},
            {"claude": [State.BLOCKED]},
            {"claude": [State.RUNNING]},
            {"claude": [State.IDLE]},
        ]
        with (
            patch.object(monitor, "read_profiles", side_effect=observations),
            patch.object(monitor, "show_color"),
            patch.object(
                monitor.time, "sleep", side_effect=[None] * 14 + [KeyboardInterrupt]
            ),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            monitor.main([])
        banner, first, same, waiting, blocked, running, idle = (
            output.getvalue().splitlines()
        )
        self.assertRegex(banner, r"^Cleware agent monitor [0-9]+\.[0-9]+\.[0-9]+$")
        self.assertIn("shown=red:0,red+yellow:0,yellow:0,green:1,off:0", first)
        self.assertIn("shown=red:0,red+yellow:0,yellow:0,green:1,off:0", same)
        self.assertTrue(
            waiting.endswith("shown=red:0,red+yellow:0,yellow:1,green:1,off:0")
        )
        self.assertTrue(
            blocked.endswith("shown=red:1,red+yellow:0,yellow:1,green:1,off:0")
        )
        self.assertTrue(
            running.endswith("shown=red:1,red+yellow:0,yellow:1,green:2,off:0")
        )
        self.assertTrue(
            idle.endswith("shown=red:1,red+yellow:0,yellow:1,green:2,off:1")
        )

    def run_blinking(self, states, shows=None, sleeps=10):
        with (
            # A loop that never sleeps fails here instead of hanging.
            patch.object(
                monitor,
                "read_profiles",
                side_effect=[{"claude": states}] * 20
                + [AssertionError("the monitor never slept")],
            ) as read,
            patch.object(monitor, "show_color", side_effect=shows) as show,
            patch.object(monitor, "run_in_background", side_effect=run_now),
            patch.object(
                monitor.time, "sleep", side_effect=[None] * sleeps + [KeyboardInterrupt]
            ) as wait,
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            monitor.main([])
        self.scans = read.call_count
        return (
            [call.args[0] for call in show.call_args_list],
            [call.args[0] for call in wait.call_args_list],
            output.getvalue(),
        )

    def test_waiting_blinks_yellow_between_scans(self):
        shows, sleeps, _ = self.run_blinking([State.WAITING])
        self.assertEqual(shows, ["yellow", *["off", "yellow"] * 5, "yellow", "off"])
        self.assertEqual(sleeps, [0.5] * 11)
        # The second scan ran during the blink. The loop does not scan again.
        self.assertEqual(self.scans, 2)

    def test_blink_starts_the_next_scan_before_its_last_on_step(self):
        events = []
        with (
            patch.object(
                monitor,
                "show_color",
                side_effect=lambda color, _port: events.append(color),
            ),
            patch.object(monitor.time, "sleep", side_effect=sleep_budget()),
        ):
            monitor.blink("yellow", None, prefetch=lambda: events.append("scan"))
        self.assertEqual(events, ["off", "yellow"] * 4 + ["off", "scan", "yellow"])

    def test_blink_continues_until_a_slow_scan_is_ready(self):
        events = []
        scan = Mock()
        scan.done.side_effect = [False, True]
        with (
            patch.object(
                monitor,
                "show_color",
                side_effect=lambda color, _port: events.append(color),
            ),
            patch.object(monitor.time, "sleep", side_effect=sleep_budget()),
        ):
            monitor.blink("yellow", None, prefetch=lambda: scan)
        self.assertEqual(events, ["off", "yellow"] * 6)

    def test_a_question_blinks_yellow_beside_steady_red(self):
        shows, _, output = self.run_blinking([State.BLOCKED, State.WAITING])
        self.assertEqual(
            shows, ["red+yellow", *["red", "red+yellow"] * 5, "red+yellow", "off"]
        )
        self.assertIn("red+yellow claude=blocked,waiting", output)
        self.assertIn("shown=red:0,red+yellow:1,yellow:0,green:0,off:0", output)

    def test_steady_colors_wait_for_the_full_scan_interval(self):
        shows, sleeps, _ = self.run_blinking([State.BLOCKED], sleeps=1)
        self.assertEqual(shows, ["red", "red", "off"])
        self.assertEqual(sleeps, [5, 5])

    def test_a_failed_blink_write_waits_out_the_scan(self):
        shows, sleeps, _ = self.run_blinking(
            [State.WAITING], shows=[None, OSError("unplugged"), None, None], sleeps=2
        )
        self.assertEqual(shows, ["yellow", "off", "yellow", "off"])
        self.assertEqual(sleeps, [0.5, 4.5, 0.5])

    def test_a_failed_scan_write_does_not_blink(self):
        shows, sleeps, _ = self.run_blinking(
            [State.WAITING], shows=[OSError("unplugged"), None], sleeps=0
        )
        self.assertEqual(shows, ["yellow", "off"])
        self.assertEqual(sleeps, [5])

    def test_dry_run_does_not_blink(self):
        with (
            patch.object(
                monitor, "read_profiles", return_value={"claude": [State.WAITING]}
            ),
            patch.object(monitor, "show_color") as show,
            patch.object(monitor.time, "sleep", side_effect=KeyboardInterrupt) as wait,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            monitor.main(["--dry-run"])
        show.assert_not_called()
        wait.assert_called_once_with(5)

    def test_reconnect_counts_a_new_period_for_the_same_color(self):
        with (
            patch.object(
                monitor, "read_profiles", return_value={"claude": [State.RUNNING]}
            ),
            patch.object(
                monitor,
                "show_color",
                side_effect=[None, OSError("unplugged"), None, None],
            ),
            patch.object(
                monitor.time, "sleep", side_effect=[None, None, KeyboardInterrupt]
            ),
            contextlib.redirect_stdout(io.StringIO()) as output,
            contextlib.redirect_stderr(io.StringIO()),
        ):
            monitor.main([])
        _, first, disconnected, recovered = output.getvalue().splitlines()
        self.assertTrue(
            first.endswith("shown=red:0,red+yellow:0,yellow:0,green:1,off:0")
        )
        self.assertTrue(
            disconnected.endswith(
                "usb=unavailable shown=red:0,red+yellow:0,yellow:0,green:1,off:0"
            )
        )
        self.assertTrue(
            recovered.endswith("shown=red:0,red+yellow:0,yellow:0,green:2,off:0")
        )

    def test_dry_run_counts_without_usb_and_version_exits_before_scanning(self):
        with (
            patch.object(
                monitor, "read_profiles", return_value={"claude": [State.WAITING]}
            ) as read,
            patch.object(monitor, "show_color") as show,
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            with self.assertRaises(SystemExit) as exit_status:
                monitor.main(["--version"])
            self.assertEqual(exit_status.exception.code, 0)
            read.assert_not_called()
            monitor.main(["--dry-run", "--once"])
            show.assert_not_called()
        self.assertIn(
            "planned=red:0,red+yellow:0,yellow:1,green:0,off:0", output.getvalue()
        )

    def test_normal_cli_entrypoint(self):
        result = subprocess.run(
            [monitor.sys.executable, "agent_status.py", "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("--dry-run", result.stdout)


def monitor_help():
    """Return the monitor help with its line breaks removed."""
    output = io.StringIO()
    with (
        patch.dict(os.environ, {"COLUMNS": "200"}),
        contextlib.redirect_stdout(output),
        contextlib.suppress(SystemExit),
    ):
        monitor.main(["--help"])
    return " ".join(output.getvalue().split())


def codex_connection(*responses):
    """Return a fake App Server connection that answers in order."""
    connection = Mock()
    connection.recv.side_effect = [json.dumps(response) for response in responses]
    return connection


def sent_requests(connection):
    return [json.loads(c.args[0]) for c in connection.send.call_args_list]


class ContractTest(unittest.TestCase):
    """Pin the exact values that other programs and the operator rely on."""

    def setUp(self):
        # A test that forgets to stop the loop fails instead of sleeping for real.
        self.sleep_patch = patch.object(
            monitor.time, "sleep", side_effect=sleep_budget()
        )
        self.sleep_patch.start()
        self.addCleanup(patch.stopall)

    def test_claude_states_by_state_or_status_alone(self):
        for row, expected in (
            ({"state": "working"}, State.RUNNING),
            ({"state": "done"}, State.IDLE),
            ({"state": "stopped"}, State.IDLE),
            ({"status": "idle"}, State.IDLE),
        ):
            with self.subTest(row=row):
                self.assertEqual(monitor.claude_state(row), expected)

    def test_codex_usage_limit_and_missing_flags(self):
        self.assertEqual(
            monitor.codex_state({"type": "idle"}, {"status": "usageLimited"}),
            State.BLOCKED,
        )
        self.assertEqual(monitor.codex_state({"type": "active"}, {}), State.RUNNING)
        with self.assertRaisesRegex(ValueError, "^Invalid Codex thread status$"):
            monitor.codex_state(None, {})

    def test_claude_quota_window_edges(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            cache = home / "abtop-rate-limits.json"
            for window in ("five_hour", "seven_day"):
                cache.write_text(
                    json.dumps(
                        {
                            "updated_at": 100,
                            window: {"used_percentage": 100, "resets_at": 1000},
                        }
                    ),
                    encoding="utf-8",
                )
                with self.subTest(window=window):
                    self.assertTrue(monitor.claude_quota(home, 100))
                    self.assertTrue(monitor.claude_quota(home, 400))
                    self.assertFalse(monitor.claude_quota(home, 401))

    def test_claude_cli_call(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(monitor.subprocess, "run") as run,
        ):
            run.return_value.stdout = "[]"
            monitor.claude_status(Path(directory), 0)
            self.assertEqual(
                run.call_args,
                call(
                    ["claude", "agents", "--json"],
                    env={**os.environ, "CLAUDE_CONFIG_DIR": directory},
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    encoding="utf-8",
                    timeout=10,
                    check=True,
                ),
            )
            run.return_value.stdout = "[1]"
            with self.assertRaisesRegex(ValueError, "^Invalid Claude status$"):
                monitor.claude_status(Path(directory), 0)

    def test_codex_requests_and_connection(self):
        connection = codex_connection(
            {"id": 1, "result": {}},
            {"id": 2, "result": {"data": ["thread"], "nextCursor": ""}},
            {"id": 3, "result": {"thread": {"status": {"type": "idle"}}}},
            {"id": 4, "result": {"goal": {"status": "blocked"}}},
            {"id": 5, "result": {}},
        )
        with patch.object(monitor, "unix_connect") as connect:
            connect.return_value.__enter__.return_value = connection
            self.assertEqual(
                monitor.CodexSource(Path("socket")).status(0), [State.BLOCKED]
            )
        self.assertEqual(
            connect.call_args,
            call("socket", uri="ws://localhost/", open_timeout=2, close_timeout=0.2),
        )
        requests = sent_requests(connection)
        client = {"name": "cleware_status_light", "version": monitor.__version__}
        self.assertEqual(requests[0]["params"], {"clientInfo": client})
        self.assertEqual(
            [(r.get("method"), r.get("params")) for r in requests[2:]],
            [
                ("thread/loaded/list", {}),
                ("thread/read", {"threadId": "thread", "includeTurns": False}),
                ("thread/goal/get", {"threadId": "thread"}),
                ("account/rateLimits/read", {}),
            ],
        )

    def test_codex_rpc_timeouts(self):
        connection = codex_connection(
            {"id": 1, "result": {}}, {"id": 2, "result": {"data": []}}
        )
        with (
            patch.object(monitor, "unix_connect") as connect,
            patch.object(
                monitor.time, "monotonic", side_effect=[100, 100, 102.5, 106, 106]
            ),
        ):
            connect.return_value.__enter__.return_value = connection
            self.assertEqual(monitor.CodexSource(Path("socket")).status(0), [])
        self.assertEqual(
            [c.kwargs for c in connection.recv.call_args_list],
            [{"timeout": 0.5}, {"timeout": 2}],
        )

    def test_codex_rpc_gives_up_at_its_deadline(self):
        connection = codex_connection({"id": 1, "result": {}})
        with (
            patch.object(monitor, "unix_connect") as connect,
            patch.object(monitor.time, "monotonic", side_effect=[100, 100, 103]),
            self.assertRaisesRegex(TimeoutError, "^Codex response timed out$"),
        ):
            connect.return_value.__enter__.return_value = connection
            monitor.CodexSource(Path("socket")).status(0)
        connection.recv.assert_not_called()

    def test_codex_protocol_errors(self):
        for response, error in (
            ([], "^Invalid Codex response object$"),
            ({"id": 1, "error": {}}, "^Codex request failed: initialize$"),
        ):
            with (
                self.subTest(error=error),
                patch.object(monitor, "unix_connect") as connect,
                self.assertRaisesRegex(ValueError, error),
            ):
                connect.return_value.__enter__.return_value = codex_connection(response)
                monitor.CodexSource(Path("socket")).status(0)

    def test_profiles_get_the_scan_time(self):
        source = Mock()
        source.status.return_value = []
        self.assertEqual(monitor.read_profile("codex", None, {"codex": source}, 42), [])
        source.status.assert_called_once_with(42)
        with patch.object(monitor, "claude_status", return_value=[]) as status:
            monitor.read_profile("claude", Path("root"), {}, 42)
        status.assert_called_once_with(Path("root"), 42)
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(monitor, "read_profile", return_value=[]) as read,
        ):
            home = Path(directory)
            (home / ".codex-dmo").mkdir()
            self.assertEqual(
                within(5, monitor.read_profiles, home, {}, 42), {"codex-dmo": []}
            )
        read.assert_called_once_with("codex-dmo", home / ".codex-dmo", {}, 42)

    def test_background_work_returns_its_result(self):
        self.assertEqual(monitor.run_in_background(sum, (1, 2)).result(timeout=2), 3)

    def test_show_color_opens_the_chosen_port_and_waits_briefly(self):
        with (
            patch.object(monitor, "open_device") as device,
            patch.object(monitor, "set_lights") as lights,
        ):
            monitor.show_color("off", "1-2")
            monitor.show_color("red+yellow", "1-2")
        self.assertEqual(device.call_args_list, [call(port="1-2", wait=0.2)] * 2)
        handle = device.return_value.__enter__.return_value
        self.assertEqual(
            lights.call_args_list,
            [call(handle, ()), call(handle, ("red", "yellow"))],
        )

    def test_blink_without_prefetch_uses_the_port_and_stops(self):
        with (
            patch.object(
                monitor.time, "sleep", side_effect=[None] * 10 + [AssertionError]
            ),
            patch.object(monitor, "show_color") as show,
        ):
            monitor.blink("yellow", "1-2")
        self.assertEqual(show.call_count, 10)
        self.assertEqual({c.args[1] for c in show.call_args_list}, {"1-2"})

    def test_a_failed_blink_write_waits_out_the_rest_of_the_scan(self):
        for failing_step, rest in ((3, 3.0), (9, 0.0)):
            with (
                self.subTest(step=failing_step),
                patch.object(
                    monitor.time, "sleep", side_effect=sleep_budget()
                ) as sleep,
                patch.object(
                    monitor,
                    "show_color",
                    side_effect=[None] * failing_step + [OSError("unplugged")],
                ),
            ):
                monitor.blink("yellow", None)
            self.assertEqual(sleep.call_args_list[-1], call(rest))

    def test_help_describes_every_option(self):
        text = monitor_help()
        for phrase in (
            "Show the status of local Claude and Codex agents on a Cleware light.",
            "Linux USB port path, for example 3-2.1.4",
            "Check once and exit",
            "Print status without writing to USB",
        ):
            with self.subTest(phrase=phrase):
                self.assertRegex(text, rf"(?<!\S){re.escape(phrase)}(?!\S)")

    def test_scan_uses_both_codex_sockets_and_the_current_time(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(monitor.Path, "home", return_value=Path(directory)),
            patch.object(monitor, "CodexSource", side_effect=lambda path: path),
            patch.object(monitor.time, "time", return_value=42),
            patch.object(monitor, "read_profiles", return_value={"claude": []}) as read,
            patch("builtins.print") as output,
        ):
            monitor.main(["--once", "--dry-run"])
        home = Path(directory)
        socket = "app-server-control/app-server-control.sock"
        read.assert_called_once_with(
            home,
            {
                "codex": home / ".codex" / socket,
                "codex-dmo": home / ".codex-dmo" / socket,
            },
            42,
        )
        banner = f"Cleware agent monitor {monitor.__version__}"
        totals = "planned=red:0,red+yellow:0,yellow:0,green:0,off:1"
        self.assertEqual(
            output.call_args_list,
            [call(banner, flush=True), call(f"off claude=idle {totals}", flush=True)],
        )

    def test_prefetch_reads_with_the_same_sources_and_time(self):
        with (
            patch.object(monitor, "read_profiles", return_value={}) as read,
            patch.object(monitor, "run_in_background", side_effect=run_now) as start,
            patch.object(monitor.time, "time", return_value=42),
            patch.object(monitor, "show_color"),
            patch.object(monitor.time, "sleep", side_effect=KeyboardInterrupt),
            patch.object(
                monitor, "blink", side_effect=[None, KeyboardInterrupt]
            ) as blink,
            contextlib.redirect_stdout(io.StringIO()),
            patch.object(monitor, "color_for", return_value="yellow"),
        ):
            monitor.main(["--usb-port", "1-2"])
            color, port, prefetch = blink.call_args.args
            self.assertEqual((color, port), ("yellow", "1-2"))
            prefetch()
        home, codex, now = read.call_args.args
        self.assertEqual(
            (home, set(codex), now), (Path.home(), {"codex", "codex-dmo"}, 42)
        )
        self.assertEqual(start.call_args.args[1:], read.call_args.args)

    def test_usb_errors_are_flushed_and_cleanup_uses_the_port(self):
        with (
            patch.object(monitor, "read_profiles", return_value={"claude": []}),
            patch.object(
                monitor,
                "show_color",
                side_effect=[light.LightBusyError("busy"), OSError("gone")],
            ) as show,
            patch.object(monitor.time, "sleep", side_effect=KeyboardInterrupt),
            patch("builtins.print") as output,
        ):
            monitor.main(["--usb-port", "1-2"])
        self.assertEqual(show.call_args_list, [call("off", "1-2"), call("off", "1-2")])
        errors = [c for c in output.call_args_list if "file" in c.kwargs]
        self.assertEqual(
            [(str(c.args[0]), c.kwargs["flush"]) for c in errors],
            [("busy", True), ("gone", True)],
        )
        lines = [c.args[0] for c in output.call_args_list if "file" not in c.kwargs]
        self.assertIn("usb=busy", lines[1].split())

    def test_reads_the_quota_cache_as_utf8(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(
                monitor.Path, "read_text", autospec=True, side_effect=Path.read_text
            ) as read,
        ):
            (Path(directory) / "abtop-rate-limits.json").write_text(
                "{}", encoding="utf-8"
            )
            monitor.claude_quota(Path(directory), 0)
        encoding = read.call_args.kwargs.get("encoding")
        self.assertEqual(codecs.lookup(encoding or "locale").name, "utf-8")

    def test_an_error_without_text_is_still_reported_each_time(self):
        with (
            patch.object(monitor, "read_profiles", return_value={}),
            patch.object(
                monitor,
                "show_color",
                side_effect=[OSError(), None, OSError(), None],
            ),
            patch.object(
                monitor.time, "sleep", side_effect=[None, None, KeyboardInterrupt]
            ),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()) as errors,
        ):
            monitor.main([])
        self.assertEqual(errors.getvalue(), "\n\n")

    def test_once_reports_the_usb_error_text(self):
        with (
            patch.object(monitor, "read_profiles", return_value={}),
            patch.object(monitor, "show_color", side_effect=OSError("unplugged")),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()) as errors,
            self.assertRaises(SystemExit),
        ):
            monitor.main(["--once"])
        self.assertEqual(errors.getvalue(), "unplugged\n")
