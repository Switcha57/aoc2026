import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import aoc


class TestSessionLoading(unittest.TestCase):
    def test_clean_session_strips_prefix_and_quotes(self) -> None:
        self.assertEqual(aoc.clean_session("  'session=abc123' \n"), "abc123")
        self.assertEqual(aoc.clean_session('session="xyz"'), "xyz")
        self.assertEqual(aoc.clean_session('"session=xyz"'), "xyz")

    def test_priority_explicit_env_dotenv_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".session").write_text("from_file\n", encoding="utf-8")
            (root / ".env").write_text("export AOC_SESSION=from_dotenv\n", encoding="utf-8")

            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(aoc.load_session(None, root_dir=root), "from_dotenv")
                (root / ".env").unlink()
                self.assertEqual(aoc.load_session(None, root_dir=root), "from_file")

            with mock.patch.dict(os.environ, {"AOC_SESSION": "from_env"}, clear=True):
                self.assertEqual(aoc.load_session(None, root_dir=root), "from_env")
                self.assertEqual(aoc.load_session("explicit_val", root_dir=root), "explicit_val")


class TestUserAgent(unittest.TestCase):
    def test_requires_custom_user_agent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(aoc.AoCError):
                    aoc.get_user_agent(root_dir=root)

    def test_rejects_placeholder_user_agent(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".env").write_text(
                'AOC_USER_AGENT="aoc2026-cli/1.0 (https://github.com/YOUR_USERNAME)"\n',
                encoding="utf-8",
            )
            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(aoc.AoCError):
                    aoc.get_user_agent(root_dir=root)

    def test_priority_explicit_env_dotenv_file(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / ".user_agent").write_text("from-file (alice@alice.dev)\n", encoding="utf-8")
            (root / ".env").write_text('AOC_USER_AGENT="from-dotenv (alice@alice.dev)"\n', encoding="utf-8")

            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(aoc.get_user_agent(root_dir=root), "from-dotenv (alice@alice.dev)")
                (root / ".env").unlink()
                self.assertEqual(aoc.get_user_agent(root_dir=root), "from-file (alice@alice.dev)")

            with mock.patch.dict(os.environ, {"AOC_USER_AGENT": "from-env (alice@alice.dev)"}, clear=True):
                self.assertEqual(aoc.get_user_agent(root_dir=root), "from-env (alice@alice.dev)")
                self.assertEqual(
                    aoc.get_user_agent("explicit (alice@alice.dev)", root_dir=root),
                    "explicit (alice@alice.dev)",
                )


class TestThrottle(unittest.TestCase):
    def test_throttles_consecutive_requests_and_persists_timestamp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache_file = Path(td) / ".aoc_cache.json"
            clock = [1000.0]
            sleeps: list[float] = []

            def fake_now() -> float:
                return clock[0]

            def fake_sleep(seconds: float) -> None:
                sleeps.append(seconds)
                clock[0] += seconds

            # First call does not sleep
            slept1 = aoc.throttle_request(
                cache_file=cache_file, min_interval=3.0, now_fn=fake_now, sleep_fn=fake_sleep
            )
            self.assertEqual(slept1, 0.0)
            self.assertEqual(sleeps, [])

            # Second call 1.0s later sleeps 2.0s
            clock[0] += 1.0
            slept2 = aoc.throttle_request(
                cache_file=cache_file, min_interval=3.0, now_fn=fake_now, sleep_fn=fake_sleep
            )
            self.assertAlmostEqual(slept2, 2.0)
            self.assertEqual(len(sleeps), 1)
            self.assertAlmostEqual(sleeps[0], 2.0)

            # Third call 5.0s later does not sleep
            clock[0] += 5.0
            slept3 = aoc.throttle_request(
                cache_file=cache_file, min_interval=3.0, now_fn=fake_now, sleep_fn=fake_sleep
            )
            self.assertEqual(slept3, 0.0)
            self.assertEqual(len(sleeps), 1)


class TestResponseParsing(unittest.TestCase):
    def test_correct(self) -> None:
        html = "<main><article><p>That's the right answer! You are one gold star closer.</p></article></main>"
        res = aoc.parse_submission_response(html)
        self.assertEqual(res.status, "correct")
        self.assertIsNone(res.hint)

    def test_wrong_too_high_with_wait(self) -> None:
        html = (
            "<main><article><p>That's not the right answer; your answer is too high. "
            "Please wait one minute before trying again.</p></article></main>"
        )
        res = aoc.parse_submission_response(html)
        self.assertEqual(res.status, "wrong")
        self.assertEqual(res.hint, "too_high")
        self.assertEqual(res.wait_seconds, 60)

    def test_wrong_too_low_5_minutes(self) -> None:
        html = (
            "<main><article><p>That's not the right answer; your answer is too low. "
            "Please wait 5 minutes before trying again.</p></article></main>"
        )
        res = aoc.parse_submission_response(html)
        self.assertEqual(res.status, "wrong")
        self.assertEqual(res.hint, "too_low")
        self.assertEqual(res.wait_seconds, 300)

    def test_rate_limited(self) -> None:
        html = (
            "<main><article><p>You gave an answer too recently; you have to wait after submitting an answer "
            "before trying again. You have 1m 23s left to wait.</p></article></main>"
        )
        res = aoc.parse_submission_response(html)
        self.assertEqual(res.status, "rate_limited")
        self.assertEqual(res.wait_seconds, 83)

    def test_already_solved(self) -> None:
        html = (
            "<main><article><p>You don't seem to be solving the right level. "
            "Did you already complete it?</p></article></main>"
        )
        res = aoc.parse_submission_response(html)
        self.assertEqual(res.status, "already_solved")

    def test_auth_error(self) -> None:
        html = "<main><p>To play, please identify yourself via one of these services:</p></main>"
        res = aoc.parse_submission_response(html)
        self.assertEqual(res.status, "auth_error")


class TestCacheAndSubmit(unittest.TestCase):
    def test_bounds_duplicates_and_cooldown(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache_file = Path(td) / ".aoc_cache.json"

            # First submission: too low (100), wait 60s
            low_html = (
                "<main><article><p>That's not the right answer; your answer is too low. "
                "Please wait one minute before trying again.</p></article></main>"
            )
            with mock.patch.object(aoc, "http_request", return_value=(200, low_html)) as mock_req:
                code, res, note = aoc.submit_answer(
                    2026, 1, 1, "100", session="sess", cache_file=cache_file
                )
                self.assertEqual(code, 1)
                self.assertIsNotNone(res)
                assert res is not None
                self.assertEqual(res.hint, "too_low")
                self.assertIsNone(note)
                mock_req.assert_called_once()
                _, kwargs = mock_req.call_args
                self.assertEqual(kwargs["method"], "POST")
                self.assertEqual(kwargs["data"], {"level": "1", "answer": "100"})
                self.assertEqual(kwargs["session"], "sess")

            # Duplicate wrong answer blocked without hitting network
            with mock.patch.object(aoc, "http_request") as mock_req:
                code, res, note = aoc.submit_answer(
                    2026, 1, 1, "100", session="sess", cache_file=cache_file
                )
                self.assertEqual(code, 2)
                self.assertIsNone(res)
                self.assertIn("already submitted", note or "")
                mock_req.assert_not_called()

            # Lower-than-bound answer blocked without hitting network
            with mock.patch.object(aoc, "http_request") as mock_req:
                code, res, note = aoc.submit_answer(
                    2026, 1, 1, "50", session="sess", cache_file=cache_file
                )
                self.assertEqual(code, 2)
                self.assertIn("too-low bound", note or "")
                mock_req.assert_not_called()

            # Valid candidate still blocked by active cooldown
            with mock.patch.object(aoc, "http_request") as mock_req:
                code, res, note = aoc.submit_answer(
                    2026, 1, 1, "200", session="sess", cache_file=cache_file
                )
                self.assertEqual(code, 2)
                self.assertIn("cooldown", (note or "").lower())
                mock_req.assert_not_called()

            # Expire cooldown, submit correct answer
            cache = json.loads(cache_file.read_text(encoding="utf-8"))
            cache["cooldown_until"] = 0.0
            cache_file.write_text(json.dumps(cache), encoding="utf-8")

            ok_html = "<main><article><p>That's the right answer!</p></article></main>"
            with mock.patch.object(aoc, "http_request", return_value=(200, ok_html)) as mock_req:
                code, res, note = aoc.submit_answer(
                    2026, 1, 1, "200", session="sess", cache_file=cache_file
                )
                self.assertEqual(code, 0)
                assert res is not None
                self.assertEqual(res.status, "correct")
                mock_req.assert_called_once()

            # Subsequent attempt blocked as already solved (exit 0)
            with mock.patch.object(aoc, "http_request") as mock_req:
                code, res, note = aoc.submit_answer(
                    2026, 1, 1, "200", session="sess", cache_file=cache_file
                )
                self.assertEqual(code, 0)
                self.assertIn("Already solved", note or "")
                mock_req.assert_not_called()


class TestRunnerAndCppTemplate(unittest.TestCase):
    def test_compile_and_run_template_cpp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            ddir = root / "day01"
            ddir.mkdir()
            (ddir / "solve.cpp").write_text(
                aoc.TEMPLATE_CPP.read_text(encoding="utf-8"), encoding="utf-8"
            )
            sample = ddir / "sample.txt"
            sample.write_text("57\n43\n", encoding="utf-8")

            stdout_text, elapsed = aoc.run_solution(1, 1, input_path=sample, root_dir=root)
            self.assertEqual(aoc.extract_answer_from_output(stdout_text), "0")
            self.assertGreaterEqual(elapsed, 0.0)


if __name__ == "__main__":
    unittest.main()
