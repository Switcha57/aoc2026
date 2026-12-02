# Advent of Code 2026

Workspace and CLI submitter for [Advent of Code 2026](https://adventofcode.com/2026).

## Setup

1. **Configure your own User-Agent** (required by [Advent of Code's automation guidelines](https://www.reddit.com/r/adventofcode/wiki/faqs/automation/) — include your own GitHub repo/profile URL or email):

   ```bash
   cp .env.example .env
   # Edit .env and set AOC_USER_AGENT to your own contact info
   ```

   *(Alternatively, export `AOC_USER_AGENT`, or set it interactively during `./aoc.py login`.)*

2. **Save your `session` cookie** from `adventofcode.com` (DevTools → Application/Storage → Cookies → `session`):

   ```bash
   ./aoc.py login
   ```

   Alternatively, set `AOC_SESSION=...` in your environment or `.env`.

## Usage

```bash
# Scaffold day01/ with solve.cpp, statement.md, sample.txt, and input.txt
./aoc.py init 1

# Fetch (and cache) input.txt and/or refresh statement.md (e.g. after unlocking Part 2)
./aoc.py fetch 1
./aoc.py fetch 1 --statement

# Compile (if C++) and run against sample.txt or input.txt
./aoc.py run 1 1 --sample
./aoc.py run 1 1
./aoc.py run 1 2

# Submit directly, from stdin, or by running your solution
./aoc.py submit 1 1 186276
./aoc.py run 1 1 | ./aoc.py submit 1 1 -
./aoc.py submit 1 1 --run
./aoc.py submit 1 1 --run --dry-run

# Check local progress, stars, and known too-low/too-high bounds
./aoc.py status
```

## Automation Guidelines

This tool follows the [Advent of Code automation guidelines](https://www.reddit.com/r/adventofcode/wiki/faqs/automation) on the `/r/adventofcode` community wiki. Specifically:

- **Outbound calls are throttled** in `throttle_request()` (called by `http_request()` in `aoc.py`), enforcing a minimum 3-second interval between consecutive HTTP calls persisted across runs in `.aoc_cache.json`. No background polling is ever performed, and server-returned submission cooldowns are enforced in `check_cache_before_submit()`.
- **Once inputs are downloaded, they are cached locally** in `dayXX/input.txt` by `fetch_input()` (and statements in `dayXX/statement.md` by `fetch_statement()`), so subsequent runs never re-download them.
- **If you suspect your input is corrupted**, you can manually request a fresh copy using `./aoc.py fetch <day> --force` (handled by `cmd_fetch()` → `fetch_input(..., force=True)`).
- **The `User-Agent` header** in `get_user_agent()` is required before any outbound request and must be set to your own contact information (repo URL or email) via `AOC_USER_AGENT`, `.env`, or `.user_agent`; placeholder values are rejected.

## Submitter Safeguards

- Caches downloaded inputs in `dayXX/input.txt` (never re-fetches unless `--force`).
- Tracks solved parts, rejected answers, numeric `too_low`/`too_high` bounds, and cooldowns in `.aoc_cache.json`.
- Blocks duplicate wrong answers, out-of-bounds guesses, and requests during an active cooldown (use `--wait` to wait out a cooldown, or `--force` to override).
- Automatically refreshes `dayXX/statement.md` after Part 1 is accepted so Part 2 is available locally.
