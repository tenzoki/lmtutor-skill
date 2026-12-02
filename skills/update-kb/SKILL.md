---
name: update-kb
description: Change an existing lmtutor knowledge base in ./kb (add sources or concepts, edit wording, fix checker findings, restructure topics, change header fields or editorial rules, remove content) while keeping learner progress intact. Snapshots ./kb first, never changes an id on its own initiative, and does not report success until the bundled validator passes and its id-stability comparison against the snapshot is clean. Use when the user wants to extend, correct or repair an lmtutor knowledge base.
argument-hint: "<what to change, e.g. \"add sources X\", \"fix findings\", \"rewrite questions of concept Y\">"
allowed-tools: [Read, Write, Edit, Glob, Grep, WebFetch, "Bash(python3:*)", "Bash(command -v lmtutor)", "Bash(command -v pandoc)", "Bash(lmtutor check:*)", "Bash(date:*)", "Bash(mkdir:*)", "Bash(ls:*)", "Bash(pwd)", "Bash(diff -r:*)", "Bash(textutil:*)", "Bash(pandoc:*)"]
---

# /lmtutor:update-kb

You change an existing lmtutor knowledge base. Learners may already have practised with it: their progress hangs on its ids, so an id you change or drop loses their history. Learners will also memorise what you write: a sentence that is wrong, or true but not in the cited source, is worse than a missing one.

**Request:** $ARGUMENTS

If the request is empty, ask what to change; if nobody can answer, stop.

Work through the steps in order. Tick each "Done when" against files on disk, not against memory.

## 1. Guard

Run `pwd` once and use the absolute path `<cwd>/kb` in every command below. Then run:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py" -strict "<cwd>/kb"
```

- If `python3` is not found, stop and tell the user to install Python 3 (on macOS: `xcode-select --install`).
- If `./kb` does not exist, stop and point to `/lmtutor:create-kb`.
- Report every finding that is already there before you change anything, with the `errors: …, warnings: …` and `verdict:` lines. A knowledge base with errors does not open in lmtutor; fixing them is part of this job only if the request asks for it (for example "fix findings"). If it does not, ask whether to fix them first; if nobody can answer, stop.

## 2. Snapshot

Get the stamp with `date +%y%m%d-%H%M`, then copy with this one command, the stamp written out literally (no shell variables):

```
python3 -I -c "import shutil, sys; shutil.copytree(sys.argv[1], sys.argv[2])" "<cwd>/kb" "<cwd>/kb-work/snapshots/<stamp>/kb"
```

It creates the missing folders and fails if the target exists, so a snapshot is never overwritten; if it fails for that reason, wait a minute and take a new stamp. Do not use `cp` or `ditto` instead: Claude Code asks for approval on a `cp` with flags, so it cannot run unattended. Never write the snapshot file by file. Confirm with `diff -r "<cwd>/kb" "<cwd>/kb-work/snapshots/<stamp>/kb"` that it prints nothing. Never edit the snapshot. `<snapshot>` below means `<cwd>/kb-work/snapshots/<stamp>/kb`.

## 3. Read the references

Read both files completely before you change anything:

- `${CLAUDE_PLUGIN_ROOT}/reference/kb-format.md`: the format. It is the only description of the fields you use.
- `${CLAUDE_PLUGIN_ROOT}/reference/authoring-guide.md`: how to write the content, the work files and the id conventions.

Then read `kb/collection.json` for the language and the editorial `rules`, and the existing work files in `kb-work/` if there are any (`sources.md`, `concepts.tsv`, `gaps.md`, `evidence/`). The existing terms and aliases are the fixed names: use them, and add no second concept for a thing the knowledge base already has.

## 4. Classify the request

Name which of these the request is; it can be more than one:

| Kind | What you do |
|---|---|
| Add sources or concepts | Take in the new sources as the guide says ("Source intake"), add lines to `kb-work/concepts.tsv`, write the new concepts and their questions under new ids |
| Edit wording | Change the named texts, with evidence rows for every new statement |
| Fix findings | Fix each finding of the validator, of lmtutor or of the user at the place where the wrong text originates, then search the neighbours (guide, "After a correction") |
| Restructure topics | Move concepts between topic files or split and merge topic files; every id stays |
| Change rules or header fields | Edit `kb/collection.json`; then fix whatever the new limits make fail |
| Remove content | Remove the named concepts or questions; every question id that goes is listed in the report |

When new sources touch an existing concept: add what the source adds as a new sentence and new questions under new ids, and leave the existing questions alone. When a new source contradicts an entry, state both as the guide says ("Evidence", contradictions) and report it.

When the content changes the header's description of what the knowledge base covers (`title`, `description`), bring it in line and report the old and new text. Set `version` to today's date (`date +%Y-%m-%d`) when the content changes.

## 5. Id policy

- Never change the header `id`, a concept id or a question id on your own initiative.
- Change one only when the user asks for exactly that. Before you do, warn in one message: a changed header `id` loses every learner's progress; a changed or removed question id loses that question's history. Proceed only when the user confirms. If nobody can confirm, do not change it, and say so in the report.
- A question whose correct option text or open prompt changes gets a new id (the next number no version of the concept has used, per the guide), and the old id is retired. That is not an id change: it is the rule that keeps ids honest, and the report lists it.
- Replacing a wrong option, fixing the stem without changing what it asks, or completing a reference answer keeps the id.
- Moving a concept between topic files keeps its id and its question ids.

## 6. Edit

Make the changes. Write an evidence row with a quote for every new or changed statement into `kb-work/evidence/<topic-id>.md`, and list in `kb-work/gaps.md` what you could not support. Keep the canonical form of the format reference.

Done when: every change the request asks for is in the files, and every new or changed statement has its evidence row.

## 7. Validation loop

Run:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py" -strict -layout -previous "<snapshot>" "<cwd>/kb"
```

Fix every `ERROR:`, `WARNING:` and `NOTICE:` line and run again until all of these hold:

- the last line is `verdict: pass`;
- the output holds an `id-stability:` line. The comparison with the snapshot runs only when both knowledge bases load without errors; if you see `previous: skipped …` or no `id-stability:` line, the ids were **not checked**. Then fix the errors and run again. If the snapshot itself has errors (step 1 reported them), the comparison cannot run: say in the report that id stability was not checked by the tool, and compare the question ids of `<snapshot>` and `kb/` yourself;
- no `previous: ID-CHANGED` line, unless the user asked for that header id change and confirmed it (step 5);
- no `previous: ID-REUSED` line, unless the user asked for that question's id to carry new content and confirmed it. Otherwise give the changed question a new id, as step 5 says;
- every `previous: ID-REMOVED` line names a question you removed or retired on purpose, and the report lists it.

Never report success while the last line is `verdict: fail`, and never claim the ids are stable without an `id-stability:` line from this run.

## 8. Optional cross-check with lmtutor

Run `command -v lmtutor`. If it prints a path, also run:

```
lmtutor check -strict -layout "<cwd>/kb"
```

and require its line `errors: 0, warnings: 0`. lmtutor's findings are German sentences; compare by the counts. If lmtutor reports a finding the plugin's validator did not, fix it and run step 7 and this step again. If the two tools still disagree, do not claim success: report both outputs and say that the plugin's validator is out of date with the installed lmtutor, which is authoritative.

If `command -v lmtutor` prints nothing, say in the report that the cross-check was not run.

## 9. Report

Tell the user, in the language of the request:

- what changed: concepts and questions added, changed and retired, by id; topic files moved or split; header fields changed, with old and new text;
- the findings that were there before (step 1) and what became of each;
- the `knowledge base "…"`, `errors: …, warnings: …`, `id-stability: …` and `verdict:` lines of the last validator run, copied, and every `previous:` line with its reason;
- whether the lmtutor cross-check ran, and its `errors: …, warnings: …` line if it did;
- the snapshot path `<snapshot>`, from which the previous state can be restored;
- new gaps and contradictions from `kb-work/gaps.md`, and every id change the user asked for but could not confirm;
- the language note of the authoring guide if new content is not German;
- this sentence: "A clean check says nothing about whether the content is right: please review the changed entries against the sources before learners use them."
