---
name: update-kb
description: Change an existing lmtutor knowledge base in ./kb (add sources or concepts, edit wording, fix checker findings, restructure topics, change header fields or editorial rules, remove content) while keeping learner progress intact. Snapshots ./kb first, never changes an id on its own initiative, and does not report success until the bundled validator passes and its id checks against the snapshot and against the registry of every id the knowledge base ever carried are clean. Use when the user wants to extend, correct or repair an lmtutor knowledge base.
argument-hint: "<what to change, e.g. \"add sources X\", \"fix findings\", \"rewrite questions of concept Y\">"
allowed-tools: [Read, Write, Edit, Glob, Grep, WebFetch, "Bash(python3 -I \"${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py\" *)", "Bash(python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py *)", "Bash(python3 -I \"${CLAUDE_PLUGIN_ROOT}/scripts/kbwork.py\" *)", "Bash(python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/kbwork.py *)", "Bash(command -v lmtutor)", "Bash(command -v pandoc)", "Bash(lmtutor check:*)", "Bash(date:*)", "Bash(mkdir:*)", "Bash(ls:*)", "Bash(pwd)", "Bash(textutil -convert txt -stdout:*)"]
---

# /lmtutor:update-kb

You change an existing lmtutor knowledge base. Learners may already have practised with it: their progress hangs on its ids, so an id you change or drop loses their history. Learners will also memorise what you write: a sentence that is wrong, or true but not in the cited source, is worse than a missing one.

**Request:** $ARGUMENTS

If the request is empty, ask what to change; if nobody can answer, stop.

Work through the steps in order. Tick each "Done when" against files on disk, not against memory.

## 1. Guard

Run `pwd` once and use the absolute paths `<cwd>` and `<cwd>/kb` in every command below. Then run:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py" -strict -layout "<cwd>/kb"
```

Only Python runs of the two bundled scripts are pre-approved. Run them exactly as written in this skill, one command per Bash call, and write no other Python.

- If `python3` is not found, stop and tell the user to install Python 3 (on macOS: `xcode-select --install`).
- If `./kb` does not exist, stop and point to `/lmtutor:create-kb`.
- Report every finding that is already there before you change anything, with the `errors: …, warnings: …` and `verdict:` lines. A knowledge base with errors does not open in lmtutor; fixing them is part of this job only if the request asks for it (for example "fix findings"). If it does not, ask whether to fix them first; if nobody can answer, stop.
- Keep the `NOTICE:` lines of this run: they name files that were in `kb/` before you started, such as a `LICENSE` or `README.md` the owner keeps there. They are advice and do not fail the verdict. Never move, rename or delete a file you did not write unless the user asks for it.
- If the output says `layout header: no`, the knowledge base has no `collection.json`, and lmtutor derives its id from the folder's path. Tell the user: moving or renaming the folder, or adding a header, gives it a new id and loses every learner's progress. Add no header unless the user asks for one and confirms that consequence (step 5).

## 2. Snapshot and id registry

Run:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbwork.py" snapshot "<cwd>"
```

It copies `kb/` to a new folder `kb-work/snapshots/<YYMMDD-HHMM>/kb`, never overwrites an earlier snapshot, checks the copy against `kb/`, and prints `snapshot: <path>`. `<snapshot>` below means that path. Do not copy with `cp`, `ditto` or file by file instead, and never edit the snapshot. If it prints `snapshot: refused, …`, stop and report the line.

Then record the ids the knowledge base carries before you change it:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbwork.py" register "<cwd>"
```

It adds them to `kb-work/ids.tsv`, the registry of every id the knowledge base ever carried with the content it stood for. When the registry does not exist yet, it is first filled from the earlier snapshots in `kb-work/snapshots/`, so ids removed before are known too.

- `register: refused, the knowledge base has errors …`: go on; you run it again in step 9, after the errors are fixed. Until then the registry cannot vouch for this run, so say so in the report if step 9 cannot run either.
- `register: ID-REUSED <id>` or `register: ID-CHANGED header …` followed by `register: refused, …`: the knowledge base already carries a recorded id with other content than it had before. Report the lines and ask the user whether that change was intended. Only when the user confirms, run the command again with `-accept <id>` for each named question id (`-accept-header` for the header) before `"<cwd>"`. If nobody can confirm, stop.

## 3. Read the references

Read both files completely before you change anything:

- `${CLAUDE_PLUGIN_ROOT}/reference/kb-format.md`: the format. It is the only description of the fields you use.
- `${CLAUDE_PLUGIN_ROOT}/reference/authoring-guide.md`: how to write the content, the work files and the id conventions.

Then read `kb/collection.json`, if there is one, for the language and the editorial `rules`, and the existing work files in `kb-work/` if there are any (`sources.md`, `concepts.tsv`, `gaps.md`, `evidence/`, `ids.tsv`). The existing terms and aliases are the fixed names: use them, and add no second concept for a thing the knowledge base already has.

## 4. Classify the request

Name which of these the request is; it can be more than one:

| Kind | What you do |
|---|---|
| Add sources or concepts | Take in the new sources as the guide says ("Source intake"), add lines to `kb-work/concepts.tsv`, write the new concepts and their questions under new ids |
| Edit wording | Change the named texts, with evidence rows for every new statement |
| Fix findings | Fix each finding of the validator, of lmtutor or of the user at the place where the wrong text originates, then search the neighbours (guide, "After a correction") |
| Restructure topics | Move concepts between topic files or split and merge topic files; every id stays |
| Change rules or header fields | Edit `kb/collection.json`; then fix whatever the new limits make fail. A headerless knowledge base (step 1) has no `collection.json`: creating one changes its id, so it needs the user's confirmation (step 5) |
| Remove content | Remove the named concepts or questions; every question id that goes is listed in the report |

When new sources touch an existing concept: add what the source adds as a new sentence and new questions under new ids, and leave the existing questions alone. When a new source contradicts an entry, state both as the guide says ("Evidence", contradictions) and report it.

When the content changes the header's description of what the knowledge base covers (`title`, `description`), bring it in line and report the old and new text. Set `version` to today's date (`date +%Y-%m-%d`) when the content changes.

## 5. Id policy

- Never change the header `id`, a concept id or a question id on your own initiative.
- Change one only when the user asks for exactly that. Before you do, warn in one message: a changed header `id` loses every learner's progress; a changed or removed question id loses that question's history. Proceed only when the user confirms. If nobody can confirm, do not change it, and say so in the report.
- A question whose correct option text or open prompt changes gets a new id (the next number no version of the concept has used, per the guide), and the old id is retired. That is not an id change: it is the rule that keeps ids honest, and the report lists it.
- Every new question id, whatever the reason, takes a number that `kb-work/ids.tsv` does not list for that concept: the registry holds the ids of every earlier version, including retired ones, while `kb/` holds only the current ones.
- Replacing a wrong option, fixing the stem without changing what it asks, or completing a reference answer keeps the id.
- Moving a concept between topic files keeps its id and its question ids.

## 6. Edit

Make the changes. Write an evidence row with a quote for every new or changed statement into `kb-work/evidence/<topic-id>.md`, and list in `kb-work/gaps.md` what you could not support. Keep the canonical form of the format reference.

Done when: every change the request asks for is in the files, and every new or changed statement has its evidence row.

## 7. Validation loop

Run:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py" -strict -layout -previous "<snapshot>" -registry "<cwd>/kb-work/ids.tsv" "<cwd>/kb"
```

Fix every `ERROR:` and `WARNING:` line, and every `NOTICE:` line that step 1 did not already show, and run again until all of these hold:

- the last line is `verdict: pass`;
- every `NOTICE:` line was already there in step 1, or names a file the user asked you to keep. A notice for a file you wrote is yours to fix; a notice for a file you did not write is left alone and listed in the report;
- the output holds an `id-stability:` line. The comparison with the snapshot runs only when both knowledge bases load without errors; if you see `previous: skipped …` or no `id-stability:` line, the ids were **not checked**. Then fix the errors and run again. If the snapshot itself has errors (step 1 reported them), the comparison cannot run: say in the report that id stability was not checked by the tool, and compare the question ids of `<snapshot>` and `kb/` yourself;
- for a headerless knowledge base the line `previous: header id not compared, …` is expected: an earlier copy lies at another path, so its derived id always differs. The registry checks the header id in place instead;
- the output holds an `id-registry:` line. `registry: skipped, cannot read …` means step 2 could not register the ids; say in the report that the registry did not check this run;
- no `previous: ID-CHANGED` and no `registry: ID-CHANGED` line, unless the user asked for that header id change and confirmed it (step 5);
- no `previous: ID-REUSED` and no `registry: ID-REUSED` line, unless the user asked for that question's id to carry new content and confirmed it. A `registry:` line names an id that an earlier version carried with other content, even if it is gone from `<snapshot>`. Give the question a new, unused number instead, as step 5 says;
- every `previous: ID-REMOVED` line names a question you removed or retired on purpose, and the report lists it.

Never report success while the last line is `verdict: fail`, and never claim the ids are stable without an `id-stability:` and an `id-registry:` line from this run.

## 8. Optional cross-check with lmtutor

Run `command -v lmtutor`. If it prints a path, also run:

```
lmtutor check -strict -layout "<cwd>/kb"
```

and require its line `errors: 0, warnings: 0`. lmtutor's findings are German sentences; compare by the counts. If lmtutor reports a finding the plugin's validator did not, fix it and run step 7 and this step again. If the two tools still disagree, do not claim success: report both outputs and say that the plugin's validator is out of date with the installed lmtutor, which is authoritative.

If `command -v lmtutor` prints nothing, say in the report that the cross-check was not run.

## 9. Record the ids

Run:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbwork.py" register "<cwd>"
```

It adds the new ids to `kb-work/ids.tsv`. Retired ids stay in it, so no later run can reuse them. Add `-accept <id>` (or `-accept-header`) before `"<cwd>"` only for an id change the user confirmed in step 5.

Done when: its last line starts with `register: ` and ends with `in all`. A `register: refused, …` line means step 7 is not clean: go back to it.

## 10. Report

Tell the user, in the language of the request:

- what changed: concepts and questions added, changed and retired, by id; topic files moved or split; header fields changed, with old and new text;
- the findings that were there before (step 1) and what became of each;
- the `knowledge base "…"`, `errors: …, warnings: …`, `id-stability: …`, `id-registry: …` and `verdict:` lines of the last validator run, copied, and every `previous:` and `registry:` line with its reason;
- every `NOTICE:` line left in place, and that the file it names was there before this run;
- whether the lmtutor cross-check ran, and its `errors: …, warnings: …` line if it did;
- the snapshot path `<snapshot>`, from which the previous state can be restored;
- new gaps and contradictions from `kb-work/gaps.md`, and every id change the user asked for but could not confirm;
- the language note of the authoring guide if new content is not German;
- this sentence: "A clean check says nothing about whether the content is right: please review the changed entries against the sources before learners use them."
