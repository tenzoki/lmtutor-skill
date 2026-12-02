# lmtutor plugin

**Language:** de
**Artifact language:** en

This repository is the Claude Code plugin `lmtutor` (repository root = plugin root). It creates and updates lmtutor knowledge bases with two skills and gates every result on a bundled validator that needs neither lmtutor nor anything beyond Python.

## Rules

Every change touches the validator, the format reference, a skill or a test, and all four are bound by the rules below. A violation of any of them is invisible in a diff of one file.

1. **Mirror commit.** `scripts/kbcheck.py` and `reference/kb-format.md` mirror lmtutor `internal/kb` at the commit both name (`4b9a2cc`). Moving to a newer lmtutor commit changes both files and the commit hash in both, and requires a green conformance run (below). A rule is ported from the Go source, never re-derived.
2. **No client content.** The repository is public. No content, term, id, statistic, path or name from a client knowledge base enters a tracked file: not in fixtures, tests, comments, skip messages, docs or commit messages. Fixtures are invented. Conformance targets on this machine are listed only in the gitignored `tests/conformance.local` or in `LMTUTOR_CONFORMANCE_KBS`.
3. **Standard library only.** Python 3.8 or later, no third-party package, scripts called with `python3 -I`.
4. **English ships.** Skills, references, README and script messages are English.
5. **One-line commands.** Shell commands in docs and skills are written on one line, without backslash continuations.
6. **Versions move together.** The version in `.claude-plugin/plugin.json` and in the marketplace entry change in the same release.
7. **Narrow pre-approval.** The skills read untrusted sources, so their `allowed-tools` pre-approve no interpreter and no tool that runs code or writes anywhere: Python only as the two bundled scripts (`kbcheck.py`, `kbwork.py`), each rule in the quoted and the unquoted spelling of the command, and no `pandoc`. A file operation a skill needs goes into `scripts/kbwork.py`, not into a broader rule. `tests/test_skills.py` checks it.

## Commands

- Unit tests: `python3 -I -m unittest discover -s tests -v`
- Conformance against the real lmtutor: `LMTUTOR_BIN=<path to lmtutor> python3 -I -m unittest discover -s tests -p test_conformance.py -v` (without a binary every conformance test is skipped; extra knowledge bases come from `tests/conformance.local`, one path per line)
- Validator by hand: `python3 -I scripts/kbcheck.py -strict -layout <kb>`
