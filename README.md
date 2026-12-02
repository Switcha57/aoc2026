# Advent of Code 2026

Workspace and CLI submitter for [Advent of Code 2026](https://adventofcode.com/2026).

## Setup

Save your `session` cookie from `adventofcode.com` (DevTools → Application/Storage → Cookies → `session`):

```bash
./aoc.py login
```

Alternatively, set `AOC_SESSION=...` in your environment or in a `.env` file here.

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

## Submitter Safeguards

- Caches downloaded inputs in `dayXX/input.txt` (never re-fetches unless `--force`).
- Tracks solved parts, rejected answers, numeric `too_low`/`too_high` bounds, and cooldowns in `.aoc_cache.json`.
- Blocks duplicate wrong answers, out-of-bounds guesses, and requests during an active cooldown (use `--wait` to wait out a cooldown, or `--force` to override).
- Automatically refreshes `dayXX/statement.md` after Part 1 is accepted so Part 2 is available locally.
