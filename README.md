# lmtutor plugin for Claude Code

Create and update knowledge bases for lmtutor, the learning app that quizzes you with multiple-choice and open questions, from your own sources. The plugin adds two commands to Claude Code:

- `/lmtutor:create-kb` reads the files, folders and web pages you name and writes a new knowledge base into `./kb`: topics, concepts, multiple-choice questions and open questions, each statement backed by a quoted passage of a source.
- `/lmtutor:update-kb` changes an existing `./kb` (new sources, new concepts, corrected wording, fixed findings, restructured topics) without breaking the ids that learner progress depends on.

Both commands gate their result on a bundled validator that mirrors `lmtutor check -strict`. They do not report success until it passes. lmtutor itself is not needed; when it is installed, its own checker is used as a cross-check.

## Install

```
/plugin install lmtutor --marketplace tenzoki/claude-plugins
```

Or in two steps:

```
/plugin marketplace add tenzoki/claude-plugins
/plugin install lmtutor@tenzoki-plugins
```

## Requirements

- Claude Code.
- `python3`, version 3.8 or later, standard library only. On macOS it comes with the Command Line Tools (`xcode-select --install`).
- lmtutor is optional. If `lmtutor` is on `PATH`, both commands also run `lmtutor check -strict` on the result.
- Optional, for `.docx`, `.pptx` and `.rtf` sources: `textutil` (macOS) or `pandoc`. `pandoc` is not pre-approved, so Claude Code asks before it runs.

## Usage

Run the commands in the folder where the knowledge base should live. The examples are invented.

```
/lmtutor:create-kb --id kitchen-chemistry --title "Kitchen chemistry" --language en notes/baking.md handbook.pdf https://example.org/leavening
```

`--id` is the permanent id of the knowledge base: lmtutor keys every learner's progress on it. Without `--id` the command asks for one, and in a non-interactive run (`claude -p`) it stops rather than guess. A missing title or language is asked for, or derived from the sources and reported as an assumption.

```
/lmtutor:update-kb add the new chapter in handbook-2nd-edition.pdf
/lmtutor:update-kb fix the findings
/lmtutor:update-kb add one more multiple-choice question to the concept baking-soda
```

`update-kb` snapshots `./kb` before it changes anything, never changes an id on its own, and warns and waits for confirmation before an id change you ask for. A question whose correct answer changes gets a new id, and the old one is retired, so no learner's history is attached to the wrong content. Retired ids stay recorded in `kb-work/ids.tsv`, and a later run that tries to give one of them new content is stopped. Files you keep in `kb/` yourself, such as a `LICENSE`, are left where they are.

## What lands where

| Folder | Content | Ships to learners |
|---|---|---|
| `kb/` | `collection.json` (header) and `topics/<topic-id>.json` (one file per topic) | yes |
| `kb-work/` | `sources.md` (sources used and excluded), `concepts.tsv` (the concept plan), `evidence/<topic-id>.md` (a verbatim quote for every statement), `gaps.md` (what is missing, unreadable or contradictory), `snapshots/<YYMMDD-HHMM>/kb/` (copies taken by `update-kb`), `ids.tsv` (every id the knowledge base ever carried, so none is reused) | no |

Keep `kb-work/`: it is how you, or a reviewer, check each statement against its source, and `ids.tsv` is how `update-kb` knows the ids of questions removed in earlier runs.

## Open the knowledge base in lmtutor

- Start `lmtutor /absolute/path/to/kb`, or
- in the running app use "Ordner wählen …" and pick the `kb` folder, or
- copy or symlink the folder into `~/lmtutor/` (for example as `~/lmtutor/kitchen-chemistry`) and reload the list.

## The validator

`scripts/kbcheck.py` checks a knowledge base the way `lmtutor check` does, with the same exit codes (0 without errors, 1 with errors, 2 for wrong usage) and the same summary lines. It also works on its own, from a clone of this repository:

```
python3 -I scripts/kbcheck.py -strict -layout path/to/kb
```

Beyond lmtutor's own lines it prints `notices: N` for files lmtutor silently ignores (a topic file named `Extra.JSON`, a work file left inside `kb/`), with `-previous <earlier copy>` an id-stability comparison (`ID-CHANGED`, `ID-REUSED`, `ID-REMOVED`), with `-registry kb-work/ids.tsv` a comparison against every id the knowledge base ever carried, and last `verdict: pass` or `verdict: fail`. The verdict passes when lmtutor would report no error and no warning; notices are advice and do not fail it.

`scripts/kbwork.py` does the two work-folder steps of the commands: `snapshot <dir>` copies `<dir>/kb` into `<dir>/kb-work/snapshots/`, and `register <dir>` records the ids in `<dir>/kb-work/ids.tsv`. It writes nothing outside `<dir>/kb-work/`, overwrites nothing, and runs only when `<dir>` is the current directory. The commands pre-approve exactly these two scripts and no other Python. The format it checks is described in [`reference/kb-format.md`](reference/kb-format.md); the writing conventions the commands follow are in [`reference/authoring-guide.md`](reference/authoring-guide.md).

## Limits

- The validator and the format reference mirror lmtutor's checker at lmtutor commit `4b9a2cc`. Format changes lmtutor made after that commit are unknown to them. When lmtutor is installed, `lmtutor check -strict` is authoritative, and the commands do not claim success when the two disagree.
- A clean check says the files have the right form. It says nothing about whether the content is right: the checker reads no source. Review the entries against the sources before learners use them.
- lmtutor's grading by the model and its follow-up questions use German prompts. Content in other languages works for multiple-choice practice and open questions with reference answers, but model grading of it is unmeasured.

## Development

- Unit tests: `python3 -I -m unittest discover -s tests -v`
- Conformance against the real lmtutor: `LMTUTOR_BIN=/path/to/lmtutor python3 -I -m unittest discover -s tests -p test_conformance.py -v`. It runs every test fixture through both checkers and compares exit codes and counts. Further knowledge bases to compare come from `LMTUTOR_CONFORMANCE_KBS` (paths separated by `:`) or from `tests/conformance.local` (one path per line, gitignored). Without a binary every conformance test is skipped.
- Moving to a newer lmtutor commit changes `scripts/kbcheck.py` and `reference/kb-format.md` together, with the commit hash in both, and needs a green conformance run.

## Licence

MIT, see [LICENSE](LICENSE).
