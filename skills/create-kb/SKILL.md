---
name: create-kb
description: Create a new lmtutor knowledge base in ./kb from named sources (files, folders, URLs). Writes concepts, multiple-choice and open questions with a quoted source passage behind every statement, keeps the evidence in ./kb-work, and does not report success until the bundled validator (a mirror of lmtutor check -strict) passes. Use when the user wants a new lmtutor knowledge base, question set or glossary built from documents.
argument-hint: "[--id <id>] [--title <title>] [--language <code>] <sources: files, folders, URLs>"
allowed-tools: [Read, Write, Edit, Glob, Grep, WebFetch, "Bash(python3 -I \"${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py\" *)", "Bash(python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py *)", "Bash(python3 -I \"${CLAUDE_PLUGIN_ROOT}/scripts/kbwork.py\" *)", "Bash(python3 -I ${CLAUDE_PLUGIN_ROOT}/scripts/kbwork.py *)", "Bash(command -v lmtutor)", "Bash(command -v pandoc)", "Bash(lmtutor check:*)", "Bash(date:*)", "Bash(mkdir:*)", "Bash(ls:*)", "Bash(pwd)", "Bash(textutil -convert txt -stdout:*)"]
---

# /lmtutor:create-kb

You build a new knowledge base for the lmtutor app from the sources the user names. Learners will memorise what you write: a sentence that is wrong, or true but not in the cited source, is worse than a missing one.

**Arguments of this call:** $ARGUMENTS

Work through the steps in order. Tick each "Done when" against files on disk, not against memory.

## 1. Guard

- The target is `./kb` in the current working directory. Run `pwd` once and use the absolute path `<cwd>/kb` in every command below.
- If `./kb` exists and is not empty, stop: say that a knowledge base is already there and that `/lmtutor:update-kb` changes an existing one. Delete nothing.
- If `./kb-work` exists and is not empty, ask the user before touching it. If nobody can answer, stop.

## 2. Settle

Take these from the arguments: sources, `--id`, `--title`, `--language`.

| Point | If missing and the user can answer | If missing and nobody can answer |
|---|---|---|
| Sources | ask | stop: sources cannot be guessed |
| Id (`--id`) | ask, and propose one by the conventions of the authoring guide | stop: the id is permanent and keys every learner's progress |
| Title (`--title`) | ask | derive it from the subject of the sources; list it as an assumption |
| Language (`--language`) | ask | the language of the sources if they share one; otherwise stop |
| Editorial limits | ask only if the user mentioned limits | the default header of step 6 |

Ask every open point in one message and wait for the answer. Nobody can answer when the request says to run unattended or you are running without a user who can reply (for example `claude -p`). Every choice you make without an answer is an assumption and goes into the report.

If the given id breaks the header `id` rule of the format reference, stop and say why. If it is valid but not kebab-case as the authoring guide recommends, say so and ask; when nobody can answer, use it as given.

## 3. Read the references

Read both files completely before you write anything:

- `${CLAUDE_PLUGIN_ROOT}/reference/kb-format.md`: the format. It is the only description of the fields you use.
- `${CLAUDE_PLUGIN_ROOT}/reference/authoring-guide.md`: how to write the content, the work files and the id conventions.

## 4. Take in the sources

Follow the guide, section "Source intake". Write `kb-work/sources.md` (create the folders with `mkdir -p kb-work/evidence`).

Done when: every source the user named is either read and listed as used, listed as excluded with its reason, or listed in `kb-work/gaps.md` as unreadable.

## 5. Plan topics and concepts

Write `kb-work/concepts.tsv` as the guide describes: the topics, and per topic the concepts with their ids and the source passage each rests on.

Done when: every concept has a source passage, and no term or alias belongs to two concepts.

If the user can answer, show the list and wait: this is the cheapest moment to change it. Otherwise go on and note it as an assumption.

## 6. Write the knowledge base

1. Get today's date with `date +%Y-%m-%d`.
2. Write `kb/collection.json`. The default header, in canonical key order:

   ```json
   {
     "format_version": 1,
     "id": "<id>",
     "title": "<title>",
     "description": "<one or two sentences: what the knowledge base covers and which sources it draws on>",
     "language": "<code>",
     "version": "<today's date>",
     "rules": {
       "min_mc_questions": 1,
       "min_open_questions": 1
     }
   }
   ```

   Add further header fields or `rules` keys only when the user asked for them, by the tables of the format reference.
3. Write one topic file `kb/topics/<topic-id>.json` per topic of `kb-work/concepts.tsv`, with exactly its concepts and ids. Per concept, in this order: open the passage and write the evidence rows into `kb-work/evidence/<topic-id>.md`; write `short` and `explanation` from the quotes; write the multiple-choice question(s); write the open question(s), reference answer first; name as `related` only concept ids of `kb-work/concepts.tsv`.

Done when: every concept of `kb-work/concepts.tsv` is in a topic file, and every statement of every entry has an evidence row with a quote.

## 7. Validation loop

Run:

```
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py" -strict -layout "<cwd>/kb"
```

- If `python3` is not found, stop and tell the user to install Python 3 (on macOS: `xcode-select --install`). Never report success without a run of the validator.
- Read every `ERROR:`, `WARNING:` and `NOTICE:` line, fix the cause in the files, and run again. Repeat until the last line is `verdict: pass` and the output holds `notices: 0`.
- A `NOTICE:` names a file that lmtutor would silently ignore or that does not belong in `kb/` (a work file, a misnamed topic file). `kb/` was empty at step 1, so every such file is yours: rewrite it under the right name or into `kb-work/` with the Write tool. Notices do not fail the verdict, but a new knowledge base has none.
- Never report success while the last line is `verdict: fail`.

Only Python runs of the two bundled scripts are pre-approved. Run them exactly as written in this skill, one command per Bash call, and write no other Python.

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

It writes `kb-work/ids.tsv`: every question id with the content it stands for, and the header id. `/lmtutor:update-kb` adds to it and checks against it, so that an id is never reused for other content, even after it was removed.

Done when: its last line starts with `register: ` and ends with `in all`.

## 10. Report

Tell the user, in the language of the request:

- the path of the knowledge base, its id, title and language;
- the counts: the `knowledge base "…"` line and the `errors: …, warnings: …` line of the last validator run, copied, and its `verdict:` line;
- whether the lmtutor cross-check ran, and its `errors: …, warnings: …` line if it did;
- the sources used and the sources excluded, with the reasons;
- every assumption from step 2 and step 5;
- the gaps from `kb-work/gaps.md`: what is missing, what could not be read, which sources contradict each other;
- the language note of the authoring guide if the content is not German;
- this sentence: "A clean check says nothing about whether the content is right: please review the entries against the sources before learners use them.";
- how to open it in lmtutor: start `lmtutor "<cwd>/kb"`, or in the running app use "Ordner wählen …" and pick the `kb` folder, or copy or symlink the folder into `~/lmtutor/` (for example as `~/lmtutor/<id>`) and reload the list;
- that `kb-work/` holds the evidence and the id registry `kb-work/ids.tsv`, and stays out of what ships.
