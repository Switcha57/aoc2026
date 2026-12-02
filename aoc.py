#!/usr/bin/env python3
"""Advent of Code 2026 CLI & Submitter (zero external dependencies)."""

from __future__ import annotations

import argparse
import getpass
import html
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_YEAR = 2026
DEFAULT_DAYS = 12
CACHE_FILE = ROOT_DIR / ".aoc_cache.json"
SESSION_FILE = ROOT_DIR / ".session"
USER_AGENT_FILE = ROOT_DIR / ".user_agent"
ENV_FILE = ROOT_DIR / ".env"
TEMPLATE_CPP = ROOT_DIR / "template.cpp"
BUILD_DIR = ROOT_DIR / ".build"
BASE_URL = "https://adventofcode.com"
MIN_REQUEST_INTERVAL_SECONDS = 3.0
USER_AGENT_PLACEHOLDERS = (
    "your_username",
    "your-username",
    "your_email",
    "your-email",
    "change_me",
    "changeme",
    "example.com",
)


class AoCError(Exception):
    """Domain error with a user-friendly message."""


@dataclass
class SubmissionResult:
    status: str  # correct | wrong | rate_limited | already_solved | auth_error | unknown
    message: str
    hint: str | None = None  # too_low | too_high | None
    wait_seconds: int | None = None


class _ArticleMarkdownParser(HTMLParser):
    """Converts <main><article>...</article></main> blocks to readable Markdown and collects code blocks."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_main = False
        self.article_depth = 0
        self.in_pre = False
        self.in_code = False
        self.in_em = False
        self.in_h2 = False
        self.articles: list[str] = []
        self.code_blocks: list[str] = []
        self._buf: list[str] = []
        self._code_buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "main":
            self.in_main = True
        elif self.in_main and tag == "article":
            self.article_depth += 1
            if self.article_depth == 1:
                self._buf = []
        elif self.article_depth > 0:
            if tag == "h2":
                self.in_h2 = True
                self._buf.append("\n## ")
            elif tag == "p":
                self._buf.append("\n\n")
            elif tag == "li":
                self._buf.append("\n- ")
            elif tag == "pre":
                self.in_pre = True
                self._code_buf = []
                self._buf.append("\n\n```\n")
            elif tag == "code":
                self.in_code = True
                if not self.in_pre:
                    self._buf.append("`")
            elif tag == "em":
                self.in_em = True
                if not self.in_pre and not self.in_code:
                    self._buf.append("**")

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self.in_main = False
        elif self.in_main and tag == "article" and self.article_depth > 0:
            self.article_depth -= 1
            if self.article_depth == 0:
                text = "".join(self._buf).strip()
                text = re.sub(r"\n{3,}", "\n\n", text)
                self.articles.append(text)
        elif self.article_depth > 0:
            if tag == "h2":
                self.in_h2 = False
                self._buf.append("\n")
            elif tag == "pre":
                self.in_pre = False
                block = "".join(self._code_buf).strip("\n")
                if block:
                    self.code_blocks.append(block)
                if self._buf and not self._buf[-1].endswith("\n"):
                    self._buf.append("\n")
                self._buf.append("```\n")
            elif tag == "code":
                self.in_code = False
                if not self.in_pre:
                    self._buf.append("`")
            elif tag == "em":
                self.in_em = False
                if not self.in_pre and not self.in_code:
                    self._buf.append("**")

    def handle_data(self, data: str) -> None:
        if self.article_depth > 0:
            self._buf.append(data)
            if self.in_pre:
                self._code_buf.append(data)


class _PlainArticleParser(HTMLParser):
    """Extracts plain text from <main><article>...</article></main>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_main = False
        self.article_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "main":
            self.in_main = True
        elif self.in_main and tag == "article":
            self.article_depth += 1
        elif self.article_depth > 0 and tag in {"p", "br", "li"}:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag == "main":
            self.in_main = False
        elif self.in_main and tag == "article" and self.article_depth > 0:
            self.article_depth -= 1

    def handle_data(self, data: str) -> None:
        if self.article_depth > 0:
            self.parts.append(data)


def _strip_quotes(raw: str) -> str:
    value = raw.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1].strip()
    return value


def _read_dotenv_var(name: str, root_dir: Path = ROOT_DIR) -> str | None:
    env_file = root_dir / ".env"
    if not env_file.is_file():
        return None
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if "=" in line:
            k, v = line.split("=", 1)
            if k.strip() == name:
                return v
    return None


def clean_session(raw: str) -> str:
    value = _strip_quotes(raw)
    if value.lower().startswith("session="):
        value = _strip_quotes(value.split("=", 1)[1])
    return value


def load_session(explicit: str | None = None, root_dir: Path = ROOT_DIR) -> str | None:
    if explicit:
        s = clean_session(explicit)
        if s:
            return s

    env_val = os.environ.get("AOC_SESSION")
    if env_val:
        s = clean_session(env_val)
        if s:
            return s

    dotenv_val = _read_dotenv_var("AOC_SESSION", root_dir=root_dir)
    if dotenv_val:
        s = clean_session(dotenv_val)
        if s:
            return s

    session_file = root_dir / ".session"
    if session_file.is_file():
        s = clean_session(session_file.read_text(encoding="utf-8"))
        if s:
            return s

    return None


def require_session(explicit: str | None = None, root_dir: Path = ROOT_DIR) -> str:
    session = load_session(explicit, root_dir=root_dir)
    if not session:
        raise AoCError(
            "No Advent of Code session cookie found.\n"
            "Set AOC_SESSION, add AOC_SESSION=... to .env, or run: ./aoc.py login"
        )
    return session


def is_placeholder_user_agent(value: str) -> bool:
    lower = value.lower()
    return any(token in lower for token in USER_AGENT_PLACEHOLDERS)


def load_user_agent(explicit: str | None = None, root_dir: Path = ROOT_DIR) -> str | None:
    for raw in (
        explicit,
        os.environ.get("AOC_USER_AGENT"),
        _read_dotenv_var("AOC_USER_AGENT", root_dir=root_dir),
    ):
        if raw:
            val = _strip_quotes(raw)
            if val:
                return val

    ua_file = root_dir / ".user_agent"
    if ua_file.is_file():
        val = _strip_quotes(ua_file.read_text(encoding="utf-8"))
        if val:
            return val

    return None


def get_user_agent(explicit: str | None = None, root_dir: Path = ROOT_DIR) -> str:
    ua = load_user_agent(explicit, root_dir=root_dir)
    if not ua or is_placeholder_user_agent(ua):
        raise AoCError(
            "Advent of Code requires a custom User-Agent with your contact info (repo URL or email).\n"
            "Configure your own via one of:\n"
            '  1. Copy .env.example to .env and set AOC_USER_AGENT="aoc2026-cli/1.0 (https://github.com/you)"\n'
            '  2. Export AOC_USER_AGENT="aoc2026-cli/1.0 (you@domain.tld)"\n'
            '  3. Run: ./aoc.py login --user-agent "aoc2026-cli/1.0 (https://github.com/you)"'
        )
    return ua


def throttle_request(
    *,
    cache_file: Path = CACHE_FILE,
    min_interval: float = MIN_REQUEST_INTERVAL_SECONDS,
    now_fn: Any = time.time,
    sleep_fn: Any = time.sleep,
) -> float:
    """Enforce a minimum delay between outbound HTTP calls, persisted in .aoc_cache.json."""
    cache = load_cache(cache_file)
    last_request_at = float(cache.get("last_request_at", 0.0) or 0.0)
    now = float(now_fn())
    elapsed = now - last_request_at
    slept = 0.0
    if last_request_at > 0.0 and elapsed < min_interval:
        slept = min_interval - elapsed
        if slept >= 0.5:
            print(f"Throttling outbound request ({slept:.1f}s)...", file=sys.stderr)
        sleep_fn(slept)
        now = float(now_fn())
    cache["last_request_at"] = now
    save_cache(cache, cache_file)
    return slept


def http_request(
    url: str,
    *,
    session: str | None = None,
    method: str = "GET",
    data: dict[str, str] | None = None,
    timeout: int = 20,
    cache_file: Path = CACHE_FILE,
) -> tuple[int, str]:
    headers = {"User-Agent": get_user_agent()}
    if session:
        headers["Cookie"] = f"session={session}"

    encoded_data: bytes | None = None
    if data is not None:
        encoded_data = urllib.parse.urlencode(data).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"

    throttle_request(cache_file=cache_file)

    req = urllib.request.Request(url, data=encoded_data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            body = resp.read().decode("utf-8", errors="replace")
            return status, body
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return exc.code, body
    except urllib.error.URLError as exc:
        raise AoCError(f"Network error while requesting {url}: {exc.reason}") from exc


def extract_article_text(html_text: str) -> str:
    parser = _PlainArticleParser()
    parser.feed(html_text)
    text = re.sub(r"\s+", " ", "".join(parser.parts)).strip()
    if text:
        return text
    stripped = re.sub(r"<[^>]+>", " ", html_text)
    return re.sub(r"\s+", " ", html.unescape(stripped)).strip()


def parse_wait_seconds(text: str) -> int | None:
    # e.g. "You have 1m 23s left to wait." or "You have 42s left to wait." or "You have 5m left to wait."
    m = re.search(r"You have\s+(?:(\d+)m\s*)?(?:(\d+)s)?\s*left to wait", text, re.IGNORECASE)
    if m and (m.group(1) or m.group(2)):
        mins = int(m.group(1) or 0)
        secs = int(m.group(2) or 0)
        return mins * 60 + secs

    # e.g. "Please wait one minute before trying again."
    if re.search(r"Please wait\s+one\s+minute", text, re.IGNORECASE):
        return 60

    # e.g. "Please wait 5 minutes before trying again."
    m = re.search(r"Please wait\s+(\d+)\s+minutes?", text, re.IGNORECASE)
    if m:
        return int(m.group(1)) * 60

    # e.g. "Please wait 30 seconds before trying again."
    m = re.search(r"Please wait\s+(\d+)\s+seconds?", text, re.IGNORECASE)
    if m:
        return int(m.group(1))

    return None


def parse_submission_response(html_text: str) -> SubmissionResult:
    msg = extract_article_text(html_text)
    lower = msg.lower()

    if "to play, please identify yourself" in lower or "please log in" in lower:
        return SubmissionResult(status="auth_error", message=msg)

    if "that's the right answer" in lower:
        return SubmissionResult(status="correct", message=msg)

    if "you don't seem to be solving the right level" in lower or "did you already complete it" in lower:
        return SubmissionResult(status="already_solved", message=msg)

    if "you gave an answer too recently" in lower:
        return SubmissionResult(
            status="rate_limited",
            message=msg,
            wait_seconds=parse_wait_seconds(msg),
        )

    if "that's not the right answer" in lower:
        hint: str | None = None
        if "too low" in lower:
            hint = "too_low"
        elif "too high" in lower:
            hint = "too_high"
        return SubmissionResult(
            status="wrong",
            message=msg,
            hint=hint,
            wait_seconds=parse_wait_seconds(msg),
        )

    return SubmissionResult(status="unknown", message=msg)


def load_cache(cache_file: Path = CACHE_FILE) -> dict[str, Any]:
    if not cache_file.is_file():
        return {"cooldown_until": 0.0, "last_request_at": 0.0, "puzzles": {}}
    try:
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"cooldown_until": 0.0, "last_request_at": 0.0, "puzzles": {}}
        data.setdefault("cooldown_until", 0.0)
        data.setdefault("last_request_at", 0.0)
        data.setdefault("puzzles", {})
        return data
    except json.JSONDecodeError:
        return {"cooldown_until": 0.0, "last_request_at": 0.0, "puzzles": {}}


def save_cache(cache: dict[str, Any], cache_file: Path = CACHE_FILE) -> None:
    tmp = cache_file.with_suffix(".tmp")
    tmp.write_text(json.dumps(cache, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(cache_file)


def puzzle_key(year: int, day: int, part: int) -> str:
    return f"{year}-{day:02d}-p{part}"


def get_puzzle_entry(cache: dict[str, Any], year: int, day: int, part: int) -> dict[str, Any]:
    puzzles = cache.setdefault("puzzles", {})
    key = puzzle_key(year, day, part)
    entry = puzzles.setdefault(
        key,
        {
            "solved": False,
            "answer": None,
            "wrong": [],
            "too_low": [],
            "too_high": [],
            "history": [],
        },
    )
    return entry


def parse_int_or_none(value: str) -> int | None:
    try:
        return int(value)
    except ValueError:
        return None


def check_cache_before_submit(
    cache: dict[str, Any],
    year: int,
    day: int,
    part: int,
    answer: str,
    *,
    now: float | None = None,
) -> tuple[str | None, int | None]:
    """Returns (block_reason, wait_seconds_if_cooldown). None means safe to submit."""
    current_time = time.time() if now is None else now
    entry = get_puzzle_entry(cache, year, day, part)

    if entry.get("solved"):
        saved = entry.get("answer")
        return f"Already solved {year} Day {day} Part {part} (cached answer: {saved}).", None

    if answer in entry.get("wrong", []):
        return f"Answer '{answer}' was already submitted and rejected as wrong.", None

    val = parse_int_or_none(answer)
    if val is not None:
        too_low = entry.get("too_low", [])
        if too_low:
            max_low = max(too_low)
            if val <= max_low:
                return f"Answer {val} is <= known too-low bound ({max_low}).", None
        too_high = entry.get("too_high", [])
        if too_high:
            min_high = min(too_high)
            if val >= min_high:
                return f"Answer {val} is >= known too-high bound ({min_high}).", None

    cooldown_until = float(cache.get("cooldown_until", 0.0) or 0.0)
    if current_time < cooldown_until:
        remaining = max(1, int(round(cooldown_until - current_time)))
        return f"Local cooldown active ({remaining}s remaining).", remaining

    return None, None


def record_submission_result(
    cache: dict[str, Any],
    year: int,
    day: int,
    part: int,
    answer: str,
    result: SubmissionResult,
    *,
    now: float | None = None,
) -> None:
    current_time = time.time() if now is None else now
    entry = get_puzzle_entry(cache, year, day, part)

    entry.setdefault("history", []).append(
        {
            "timestamp": int(current_time),
            "answer": answer,
            "status": result.status,
            "hint": result.hint,
            "message": result.message,
        }
    )

    if result.status == "correct":
        entry["solved"] = True
        entry["answer"] = answer
        cache["cooldown_until"] = 0.0
    elif result.status == "already_solved":
        entry["solved"] = True
    elif result.status == "wrong":
        wrong = entry.setdefault("wrong", [])
        if answer not in wrong:
            wrong.append(answer)
        val = parse_int_or_none(answer)
        if val is not None:
            if result.hint == "too_low" and val not in entry.setdefault("too_low", []):
                entry["too_low"].append(val)
            elif result.hint == "too_high" and val not in entry.setdefault("too_high", []):
                entry["too_high"].append(val)
        if result.wait_seconds:
            cache["cooldown_until"] = max(
                float(cache.get("cooldown_until", 0.0) or 0.0),
                current_time + result.wait_seconds,
            )
    elif result.status == "rate_limited" and result.wait_seconds:
        cache["cooldown_until"] = max(
            float(cache.get("cooldown_until", 0.0) or 0.0),
            current_time + result.wait_seconds,
        )


def day_dir(day: int, root_dir: Path = ROOT_DIR) -> Path:
    return root_dir / f"day{day:02d}"


def validate_day(day: int) -> None:
    if not (1 <= day <= 25):
        raise AoCError(f"Invalid day {day}: must be between 1 and 25.")


def validate_part(part: int) -> None:
    if part not in (1, 2):
        raise AoCError(f"Invalid part {part}: must be 1 or 2.")


def fetch_input(
    year: int,
    day: int,
    *,
    session: str,
    force: bool = False,
    root_dir: Path = ROOT_DIR,
) -> Path:
    validate_day(day)
    ddir = day_dir(day, root_dir)
    ddir.mkdir(parents=True, exist_ok=True)
    input_path = ddir / "input.txt"

    if input_path.is_file() and input_path.stat().st_size > 0 and not force:
        return input_path

    url = f"{BASE_URL}/{year}/day/{day}/input"
    status, body = http_request(url, session=session)
    if status == 400:
        raise AoCError(f"Authentication failed when fetching {url} (HTTP 400): {body.strip()}")
    if status == 404:
        raise AoCError(f"Puzzle input not available yet at {url} (HTTP 404): {body.strip()}")
    if status != 200:
        raise AoCError(f"Failed to fetch input from {url} (HTTP {status}): {body.strip()[:200]}")

    input_path.write_text(body, encoding="utf-8")
    return input_path


def fetch_statement(
    year: int,
    day: int,
    *,
    session: str | None = None,
    force: bool = False,
    root_dir: Path = ROOT_DIR,
) -> tuple[Path, Path | None]:
    validate_day(day)
    ddir = day_dir(day, root_dir)
    ddir.mkdir(parents=True, exist_ok=True)
    stmt_path = ddir / "statement.md"
    sample_path = ddir / "sample.txt"

    if stmt_path.is_file() and stmt_path.stat().st_size > 0 and not force:
        return stmt_path, (sample_path if sample_path.is_file() else None)

    url = f"{BASE_URL}/{year}/day/{day}"
    status, body = http_request(url, session=session)
    if status != 200:
        raise AoCError(f"Failed to fetch statement from {url} (HTTP {status}).")

    parser = _ArticleMarkdownParser()
    parser.feed(body)
    if not parser.articles:
        raise AoCError(f"Could not find puzzle statement in {url}.")

    stmt_path.write_text("\n\n---\n\n".join(parser.articles) + "\n", encoding="utf-8")

    created_sample: Path | None = None
    if parser.code_blocks and (not sample_path.is_file() or sample_path.stat().st_size == 0):
        sample_path.write_text(parser.code_blocks[0] + "\n", encoding="utf-8")
        created_sample = sample_path

    return stmt_path, created_sample


def resolve_solution_file(day: int, part: int, explicit_file: str | None, root_dir: Path = ROOT_DIR) -> Path:
    if explicit_file:
        p = Path(explicit_file)
        if not p.is_absolute():
            # Try relative to cwd first, then day dir, then root dir
            for candidate in (Path.cwd() / p, day_dir(day, root_dir) / p, root_dir / p):
                if candidate.is_file():
                    return candidate.resolve()
        if p.is_file():
            return p.resolve()
        raise AoCError(f"Solution file not found: {explicit_file}")

    ddir = day_dir(day, root_dir)
    candidates = [
        ddir / f"part{part}.cpp",
        ddir / "solve.cpp",
        ddir / f"day{day:02d}.cpp",
        ddir / f"part{part}.py",
        ddir / "solve.py",
        ddir / f"day{day:02d}.py",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise AoCError(
        f"No solution file found in {ddir}. Expected solve.cpp / part{part}.cpp / solve.py, or pass --file / --cmd."
    )


def build_cpp(source: Path, day: int, root_dir: Path = ROOT_DIR) -> Path:
    build_dir = root_dir / ".build"
    build_dir.mkdir(parents=True, exist_ok=True)
    binary = build_dir / f"day{day:02d}_{source.stem}"
    needs_build = (not binary.is_file()) or (source.stat().st_mtime > binary.stat().st_mtime)
    if needs_build:
        cmd = [
            "g++",
            "-std=c++20",
            "-O2",
            "-Wall",
            "-Wextra",
            str(source),
            "-o",
            str(binary),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise AoCError(f"Compilation failed for {source}:\n{proc.stderr.strip()}")
        if proc.stderr.strip():
            print(proc.stderr.strip(), file=sys.stderr)
    return binary


def run_solution(
    day: int,
    part: int,
    *,
    input_path: Path,
    explicit_file: str | None = None,
    explicit_cmd: str | None = None,
    root_dir: Path = ROOT_DIR,
) -> tuple[str, float]:
    if not input_path.is_file():
        raise AoCError(f"Input file not found: {input_path}")

    env = os.environ.copy()
    env["AOC_DAY"] = str(day)
    env["AOC_PART"] = str(part)

    if explicit_cmd:
        cmd = shlex.split(explicit_cmd)
    else:
        sol = resolve_solution_file(day, part, explicit_file, root_dir=root_dir)
        if sol.suffix in {".cpp", ".cc", ".cxx"}:
            binary = build_cpp(sol, day, root_dir=root_dir)
            cmd = [str(binary), str(part)]
        elif sol.suffix == ".py":
            cmd = [sys.executable, str(sol), str(part)]
        elif os.access(sol, os.X_OK):
            cmd = [str(sol), str(part)]
        else:
            raise AoCError(f"Unsupported solution file type: {sol}")

    input_bytes = input_path.read_bytes()
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        input=input_bytes,
        capture_output=True,
        env=env,
        cwd=day_dir(day, root_dir),
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    stderr_text = proc.stderr.decode("utf-8", errors="replace").strip()
    if stderr_text:
        print(stderr_text, file=sys.stderr)

    if proc.returncode != 0:
        raise AoCError(f"Solution exited with code {proc.returncode}.")

    stdout_text = proc.stdout.decode("utf-8", errors="replace")
    return stdout_text, elapsed_ms


def extract_answer_from_output(stdout_text: str) -> str:
    lines = [line.strip() for line in stdout_text.splitlines() if line.strip()]
    if not lines:
        raise AoCError("Solution produced empty stdout; cannot determine answer.")
    return lines[-1]


def submit_answer(
    year: int,
    day: int,
    part: int,
    answer: str,
    *,
    session: str,
    cache_file: Path = CACHE_FILE,
    force: bool = False,
    wait_for_cooldown: bool = False,
    dry_run: bool = False,
) -> tuple[int, SubmissionResult | None, str | None]:
    validate_day(day)
    validate_part(part)
    answer = answer.strip()
    if not answer:
        raise AoCError("Answer cannot be empty.")

    cache = load_cache(cache_file)
    if not force:
        block_reason, wait_secs = check_cache_before_submit(cache, year, day, part, answer)
        if block_reason:
            if wait_secs is not None and wait_for_cooldown and not dry_run:
                print(f"Waiting {wait_secs}s for Advent of Code cooldown...", file=sys.stderr)
                time.sleep(wait_secs + 1)
            else:
                entry = get_puzzle_entry(cache, year, day, part)
                code = 0 if entry.get("solved") else 2
                return code, None, block_reason

    if dry_run:
        return 0, None, f"[dry-run] Would submit answer '{answer}' to {BASE_URL}/{year}/day/{day}/answer (level={part})."

    url = f"{BASE_URL}/{year}/day/{day}/answer"
    status_code, body = http_request(
        url,
        session=session,
        method="POST",
        data={"level": str(part), "answer": answer},
        cache_file=cache_file,
    )

    if status_code >= 500:
        raise AoCError(
            f"Advent of Code returned HTTP {status_code}. Check that your session cookie is valid and not expired."
        )

    result = parse_submission_response(body)
    cache = load_cache(cache_file)
    record_submission_result(cache, year, day, part, answer, result)
    save_cache(cache, cache_file)

    if result.status in {"correct", "already_solved"}:
        return 0, result, None
    if result.status == "rate_limited":
        return 2, result, None
    return 1, result, None


# --- CLI commands ---


def cmd_login(args: argparse.Namespace) -> int:
    ua = args.user_agent
    if ua:
        ua = _strip_quotes(ua)
        if not ua or is_placeholder_user_agent(ua):
            raise AoCError("Please provide a real User-Agent with your own contact info (repo URL or email).")
        USER_AGENT_FILE.write_text(ua + "\n", encoding="utf-8")
        print(f"Saved User-Agent to {USER_AGENT_FILE}.")
    else:
        existing_ua = load_user_agent()
        if not existing_ua or is_placeholder_user_agent(existing_ua):
            prompted_ua = _strip_quotes(
                input("User-Agent contact (e.g. aoc2026-cli/1.0 (https://github.com/you)): ")
            )
            if not prompted_ua or is_placeholder_user_agent(prompted_ua):
                raise AoCError("A custom User-Agent with your contact info is required.")
            USER_AGENT_FILE.write_text(prompted_ua + "\n", encoding="utf-8")
            print(f"Saved User-Agent to {USER_AGENT_FILE}.")

    raw = args.cookie or args.session
    if not raw:
        raw = getpass.getpass("Paste Advent of Code session cookie: ")
    session = clean_session(raw)
    if not session:
        raise AoCError("Session cookie cannot be empty.")

    if not args.no_verify:
        url = f"{BASE_URL}/{args.year}/day/1/input"
        status, body = http_request(url, session=session)
        if status == 200:
            print("Session verified against Advent of Code.")
        elif status == 404:
            print("Session saved (Day 1 input not unlocked yet, skipping content check).")
        else:
            raise AoCError(f"Session verification failed (HTTP {status}): {body.strip()[:160]}")

    SESSION_FILE.write_text(session + "\n", encoding="utf-8")
    os.chmod(SESSION_FILE, 0o600)
    print(f"Saved session cookie to {SESSION_FILE} (mode 0600).")
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    validate_day(args.day)
    ddir = day_dir(args.day)
    ddir.mkdir(parents=True, exist_ok=True)

    solve_cpp = ddir / "solve.cpp"
    if not solve_cpp.exists() and TEMPLATE_CPP.is_file():
        shutil.copyfile(TEMPLATE_CPP, solve_cpp)
        print(f"Created {solve_cpp}")
    elif solve_cpp.exists():
        print(f"Exists  {solve_cpp}")

    session = load_session(args.session)

    if not args.no_fetch:
        try:
            stmt_path, sample_path = fetch_statement(
                args.year, args.day, session=session, force=args.force
            )
            print(f"Saved   {stmt_path}")
            if sample_path:
                print(f"Saved   {sample_path}")
        except AoCError as exc:
            print(f"Warning: {exc}", file=sys.stderr)

        if session:
            try:
                input_path = fetch_input(args.year, args.day, session=session, force=args.force)
                print(f"Saved   {input_path}")
            except AoCError as exc:
                print(f"Warning: {exc}", file=sys.stderr)
        else:
            print("Skipped input.txt (no session cookie configured; run `./aoc.py login` then `./aoc.py fetch`).")

    sample_file = ddir / "sample.txt"
    if not sample_file.exists():
        sample_file.write_text("", encoding="utf-8")
        print(f"Created {sample_file}")

    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    validate_day(args.day)
    session = load_session(args.session)

    if not args.statement_only:
        req_session = require_session(args.session)
        input_path = fetch_input(args.year, args.day, session=req_session, force=args.force)
        print(f"Input ready: {input_path} ({input_path.stat().st_size} bytes)")

    if args.statement or args.statement_only:
        stmt_path, sample_path = fetch_statement(
            args.year, args.day, session=session, force=args.force or args.statement
        )
        print(f"Statement ready: {stmt_path}")
        if sample_path:
            print(f"Sample extracted: {sample_path}")

    return 0


def cmd_run(args: argparse.Namespace) -> int:
    validate_day(args.day)
    validate_part(args.part)
    ddir = day_dir(args.day)

    if args.input:
        input_path = Path(args.input)
    elif args.sample:
        input_path = ddir / "sample.txt"
    else:
        input_path = ddir / "input.txt"
        if not input_path.is_file():
            session = load_session(args.session)
            if session:
                input_path = fetch_input(args.year, args.day, session=session)

    stdout_text, elapsed_ms = run_solution(
        args.day,
        args.part,
        input_path=input_path,
        explicit_file=args.file,
        explicit_cmd=args.cmd,
    )
    sys.stdout.write(stdout_text)
    if stdout_text and not stdout_text.endswith("\n"):
        sys.stdout.write("\n")
    print(f"[{args.year} Day {args.day:02d} Part {args.part} | {input_path.name} | {elapsed_ms:.1f} ms]", file=sys.stderr)
    return 0


def cmd_submit(args: argparse.Namespace) -> int:
    validate_day(args.day)
    validate_part(args.part)
    session = require_session(args.session) if not args.dry_run else (load_session(args.session) or "dry-run")

    answer: str | None = args.answer
    if args.run or args.file or args.cmd:
        if answer is not None:
            raise AoCError("Pass either an explicit answer or --run/--file/--cmd, not both.")
        ddir = day_dir(args.day)
        input_path = Path(args.input) if args.input else (ddir / "input.txt")
        if not input_path.is_file() and not args.dry_run:
            input_path = fetch_input(args.year, args.day, session=session)
        stdout_text, elapsed_ms = run_solution(
            args.day,
            args.part,
            input_path=input_path,
            explicit_file=args.file,
            explicit_cmd=args.cmd,
        )
        answer = extract_answer_from_output(stdout_text)
        print(f"Computed answer ({elapsed_ms:.1f} ms): {answer}")
    elif answer == "-":
        answer = extract_answer_from_output(sys.stdin.read())
    elif answer is None:
        raise AoCError("Provide an answer, '-' to read from stdin, or --run to run your solution.")

    code, result, note = submit_answer(
        args.year,
        args.day,
        args.part,
        answer,
        session=session,
        force=args.force,
        wait_for_cooldown=args.wait,
        dry_run=args.dry_run,
    )

    if note:
        print(note)
        return code

    assert result is not None
    tag = {
        "correct": "CORRECT",
        "wrong": "WRONG",
        "rate_limited": "RATE LIMITED",
        "already_solved": "ALREADY SOLVED",
        "auth_error": "AUTH ERROR",
        "unknown": "UNKNOWN",
    }.get(result.status, result.status.upper())

    extra = []
    if result.hint:
        extra.append(result.hint.replace("_", " "))
    if result.wait_seconds:
        extra.append(f"wait {result.wait_seconds}s")
    suffix = f" ({', '.join(extra)})" if extra else ""

    print(f"[{tag}{suffix}] {result.message}")

    # On Part 1 correct, automatically refresh statement.md so Part 2 is available locally.
    if result.status == "correct" and args.part == 1 and not args.no_refresh_statement:
        try:
            stmt_path, _ = fetch_statement(args.year, args.day, session=session, force=True)
            print(f"Updated statement with Part 2: {stmt_path}")
        except AoCError:
            pass

    return code


def cmd_status(args: argparse.Namespace) -> int:
    cache = load_cache()
    print(f"Advent of Code {args.year} ({ROOT_DIR})")
    print(f"{'Day':<6} {'Input':<7} {'Code':<12} {'Part 1':<24} {'Part 2':<24}")
    print("-" * 77)

    def fmt_part(day: int, part: int) -> str:
        entry = get_puzzle_entry(cache, args.year, day, part)
        if entry.get("solved"):
            ans = entry.get("answer")
            return f"★ {ans}" if ans is not None else "★ solved"
        bounds = []
        if entry.get("too_low"):
            bounds.append(f">{max(entry['too_low'])}")
        if entry.get("too_high"):
            bounds.append(f"<{min(entry['too_high'])}")
        wrong_cnt = len(entry.get("wrong", []))
        if bounds:
            return f"· {' '.join(bounds)} ({wrong_cnt}x)"
        if wrong_cnt:
            return f"· {wrong_cnt} wrong"
        return "·"

    for day in range(1, args.days + 1):
        ddir = day_dir(day)
        has_input = "yes" if (ddir / "input.txt").is_file() else "-"
        code_name = "-"
        for cand in ("solve.cpp", f"day{day:02d}.cpp", "solve.py", f"day{day:02d}.py"):
            if (ddir / cand).is_file():
                code_name = cand
                break
        print(f"day{day:02d}  {has_input:<7} {code_name:<12} {fmt_part(day, 1):<24} {fmt_part(day, 2):<24}")

    cooldown_until = float(cache.get("cooldown_until", 0.0) or 0.0)
    rem = int(round(cooldown_until - time.time()))
    if rem > 0:
        print(f"\nCooldown active: {rem}s remaining.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aoc.py",
        description="Advent of Code 2026 helper & answer submitter.",
    )
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR, help=f"AoC year (default: {DEFAULT_YEAR})")
    parser.add_argument("--session", help="AoC session cookie (overrides AOC_SESSION/.env/.session)")

    sub = parser.add_subparsers(dest="command", required=True)

    p_login = sub.add_parser("login", help="Save User-Agent and verify your AoC session cookie")
    p_login.add_argument("cookie", nargs="?", help="Session cookie value (omit to prompt securely)")
    p_login.add_argument("--user-agent", help="Custom User-Agent with your contact info (saved to .user_agent)")
    p_login.add_argument("--no-verify", action="store_true", help="Save without verifying against AoC")
    p_login.set_defaults(func=cmd_login)

    p_init = sub.add_parser("init", help="Scaffold dayXX/ with template, statement, sample, and input")
    p_init.add_argument("day", type=int, help="Day number (1-12)")
    p_init.add_argument("--force", action="store_true", help="Re-download statement and input even if cached")
    p_init.add_argument("--no-fetch", action="store_true", help="Only create local files without network requests")
    p_init.set_defaults(func=cmd_init)

    p_fetch = sub.add_parser("fetch", help="Download and cache dayXX/input.txt (and optionally statement.md)")
    p_fetch.add_argument("day", type=int, help="Day number (1-12)")
    p_fetch.add_argument("--force", action="store_true", help="Re-download even if already cached")
    p_fetch.add_argument("--statement", action="store_true", help="Also download/refresh statement.md")
    p_fetch.add_argument("--statement-only", action="store_true", help="Only download statement.md")
    p_fetch.set_defaults(func=cmd_fetch)

    p_run = sub.add_parser("run", help="Compile (if C++) and run a day's solution")
    p_run.add_argument("day", type=int, help="Day number (1-12)")
    p_run.add_argument("part", type=int, nargs="?", default=1, choices=(1, 2), help="Part 1 or 2 (default: 1)")
    p_run.add_argument("--sample", action="store_true", help="Run against dayXX/sample.txt instead of input.txt")
    p_run.add_argument("--input", help="Custom input file path")
    p_run.add_argument("--file", help="Explicit solution file (.cpp, .py, or executable)")
    p_run.add_argument("--cmd", help="Explicit command to execute (receives input on stdin)")
    p_run.set_defaults(func=cmd_run)

    p_submit = sub.add_parser("submit", help="Submit an answer (directly, from stdin '-', or via --run)")
    p_submit.add_argument("day", type=int, help="Day number (1-12)")
    p_submit.add_argument("part", type=int, choices=(1, 2), help="Part 1 or 2")
    p_submit.add_argument("answer", nargs="?", help="Answer value, or '-' to read from stdin")
    p_submit.add_argument("--run", action="store_true", help="Compile/run dayXX solution on input.txt and submit stdout")
    p_submit.add_argument("--file", help="Explicit solution file to run and submit")
    p_submit.add_argument("--cmd", help="Explicit command to run and submit")
    p_submit.add_argument("--input", help="Custom input file path when using --run")
    p_submit.add_argument("--dry-run", action="store_true", help="Validate locally without sending to AoC")
    p_submit.add_argument("--force", action="store_true", help="Bypass local cache/bounds/cooldown checks")
    p_submit.add_argument("--wait", action="store_true", help="Sleep through local cooldown before submitting")
    p_submit.add_argument(
        "--no-refresh-statement",
        action="store_true",
        help="Do not auto-refresh statement.md after solving Part 1",
    )
    p_submit.set_defaults(func=cmd_submit)

    p_status = sub.add_parser("status", help="Show local progress, cached stars, and bounds")
    p_status.add_argument("--days", type=int, default=DEFAULT_DAYS, help=f"Number of days to list (default: {DEFAULT_DAYS})")
    p_status.set_defaults(func=cmd_status)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except AoCError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
