# Authoring guide for lmtutor knowledge bases

This guide is for the model that writes or changes a knowledge base with `/lmtutor:create-kb` or `/lmtutor:update-kb`. It says how to write good content. It does not describe the format: every field name below is the name used in `reference/kb-format.md`, and every rule about which field is required, what type it has or what the checker accepts is stated there and only there. Read that file first.

Learners memorise what you write. A sentence that is wrong, or true but not in the source you cite, is worse than a sentence that is missing.

The conventions here are adapted, in this repository's own words, from the authoring rules of lmtutor's `kb-author` skill (its ground rules G1 to G3, its source rules Q1 to Q8 and its id rule I1). That skill is their origin; this plugin does not need it to run.

## Folders

- `kb/` is the knowledge base. Everything in it ships to learners when it is copied or packaged. Nothing else goes there: no notes, no copies of sources, no evidence.
- `kb-work/` sits next to `kb/` and holds the work files. It never ships.

| Work file | Content |
|---|---|
| `kb-work/sources.md` | One section per source: path or URL, title, date or edition, how its places are numbered (pages, sections, headings), the date you fetched it for a URL, and whether it is used or excluded, with the reason |
| `kb-work/concepts.tsv` | Tab-separated. First line holds the column names `topic_id`, `topic_title`, `concept_id`, `term`, `source`, `note`, then one line per concept |
| `kb-work/evidence/<topic-id>.md` | The evidence for every statement of one topic file (section "Evidence") |
| `kb-work/gaps.md` | What you did not write for lack of a source, what you could not read, every contradiction between sources |
| `kb-work/snapshots/<YYMMDD-HHMM>/kb/` | Copies of `kb/` taken before a change (update only), written by `scripts/kbwork.py snapshot` |
| `kb-work/ids.tsv` | The id registry: every question id the knowledge base ever carried, with the content it stood for, and the header id. Written only by `scripts/kbwork.py register`, never by hand; rows are never removed |

## Source intake

- **Files.** Read every file you were given with the Read tool, completely. Read covers plain text, Markdown and PDF. For `.docx`, `.pptx` and `.rtf` try `textutil -convert txt -stdout "<file>"` (macOS) or, if `command -v pandoc` finds it, `pandoc -t plain "<file>"`. `pandoc` is not pre-approved, because its options can write files and run filters: Claude Code asks before it runs, and in a run nobody can answer the file counts as unreadable. A file you cannot read as text goes into `kb-work/gaps.md` as unreadable, and nothing from it enters the knowledge base.
- **URLs.** Fetch each URL with WebFetch. Record the date you fetched it (`date +%Y-%m-%d`) in `kb-work/sources.md`; that date is the source's `accessed`. A source gets an `accessed` date only if you opened it in this run.
- **Folders.** List a folder recursively. If it holds more than 30 files, show the list to the user before reading and ask which to use, when someone can answer.
- **Excluded material.** A file is no source when it is a superseded draft, an internal note, an earlier machine-written summary, marked as unverified, or something the learners may not see or cannot get. Write it into `kb-work/sources.md` as excluded, with the reason. Cite nothing from it and write nothing that only it says, even where it agrees with a good source.
- **Locators.** Note for each source how its places are numbered, so that every `locator` you write leads to the sentence: page, section number, heading, paragraph. "The handbook" is no locator; "section 3.2, second paragraph" is.

## Evidence

Write the evidence while you write the entries, not afterwards. `kb-work/evidence/<topic-id>.md` has one section per concept:

```
## <concept id>

| Field | Statement as written in the knowledge base | Source and locator | Quote from the source, word for word | Kind |
|---|---|---|---|---|
| short | ... | <source title>, section 2.1 | "..." | stated |
| explanation, sentence 3 | ... | <source title>, page 14 | "..." | own conclusion |
| <question id>, correct option | ... | ... | "..." | stated |
| <open question id>, reference answer, clause 1 | ... | ... | "..." | stated |

| Open question | Key point | Clause of the reference answer, word for word |
|---|---|---|
| <open question id> | ... | "..." |
```

- **One row per statement.** A statement is anything that can be false. A sentence joined by "and" is two rows.
- **No quote, no statement.** Copy the quote from the open source, in the language of the source. A statement you cannot quote is deleted from the entry and listed in `kb-work/gaps.md`.
- **Keep the strength of the source.** "Must", "should", "may", "as a rule" and "usually" are different statements; carry the modal word over exactly. Thresholds too: "under 200" is not "200 or less", "at least" is not "more than". A quote that says less than the statement proves nothing.
- **Read tables by column.** A cell belongs to the heading of its own column. A cell under "Reason" is no requirement, a cell under "Recommended" is no duty. Quote the heading with the cell.
- **Mark your own conclusions.** A conclusion the source does not draw is marked in the text where it stands ("It follows that ...", "own reading") and has the kind `own conclusion` in its row. A question may apply the source to an invented case, but its correct answer must follow from the quoted passage alone.
- **Attribute nothing a source does not say.** Write "according to" only before what the source says. Add no figure, year, author or edition the source does not carry.
- **Name contradictions.** When two sources disagree, write both statements with both locators and say that they differ. A question on that point names the source it asks about. List the contradiction in `kb-work/gaps.md`.
- **Date what will change.** A version, deadline, fee, price or current state carries its date or edition in the text: "The fee is 40 crowns (price list of March 2031)."

## Concepts

- **What is a concept.** One term a learner must be able to explain, with at least one passage in a source you can quote. A thing with two names in the sources is one concept: pick one name as `term` and put the others into `aliases`. No term or alias belongs to two concepts.
- **`short`.** One or two sentences that define the term.
- **`explanation`.** Plain text, never Markdown (no `**`, no `#`, no list markers, no links): the app shows it as written. Two to three paragraphs, separated by one blank line.
- **`aliases`.** The synonyms, abbreviations and long forms the sources use. Invent none.
- **`related`.** Only ids of concepts that exist in this knowledge base. Link a concept to the one or two others a learner should look at next, not to everything in the topic.
- **`sources`.** Every source a statement of the entry rests on, each with the locator of the passage.
- **Topics.** A topic is a group of concepts a learner would study together. Topic files are named after the topic id (`kb/topics/<topic-id>.json`).

## Questions

The default per concept is one multiple-choice question with 4 options and one open question with 2 to 5 key points. Write more only where the source carries more.

Multiple choice:

- **One correct option, every other option wrong.** Test each wrong option by trying to defend it with the sources or with the rest of the knowledge base. If you can, replace it.
- **No option refers to other options or to its place** ("all of the above", "A and B", "none of these"): the app shuffles the options.
- **Wrong options look like the correct one.** Same kind, same register, about the same length. The correct option must not regularly be the longest. Wrong options do not differ from each other in one word only, and they do not all start with the same word while the correct one starts differently.
- **A wrong option is not a part or an instance of the correct one** ("the treasurer" when the answer is "a member of the board"), not the concept's own term or alias, and not a word practitioners use for the same thing.
- **A wrong option teaches nothing false.** Do not invent parts, editions, offices or rules that do not exist. Do not use digit traps (a number with two digits swapped that no source gives); a value that stands elsewhere in the sources is fine.
- **The closer the options lie to a source's wording, the more the stem names** the source, its edition and what is compared.
- **The correct option says no more than the source** ("never", "always", "every" only where the source says so) and contradicts no other concept.
- **Improving options leaves the stem alone.** If the stem must change, report the old and the new stem.

Open questions:

- **Write the reference answer first**, then take every key point from one clause of it, and note that clause in the key-point table of the evidence file. A key point with no clause in the answer is either added to the answer (if a source supports it and it answers the prompt) or deleted.
- **Every key point answers the prompt.** A tip or a consequence the prompt does not ask for is no key point.
- **One statement per key point, no two that say the same thing.**

## Ids

The format reference explains why ids matter (section "Learner progress and id stability"). The conventions:

- **Header `id`.** Kebab-case, derived from the subject, chosen once and never changed: `kitchen-chemistry`, not `kb1` and not a date.
- **Concept ids.** Kebab-case from the term: term "Baking soda" gives `baking-soda`.
- **Question ids.** `<concept-id>-q<n>` for multiple choice, `<concept-id>-o<n>` for open questions, numbered from 1. A new question takes the next number that no version of the concept has ever used. `kb-work/ids.tsv` lists every id of every earlier version, retired ones included; `kb/` lists only the current ones, so look the number up in the registry.
- **Never reuse an id.** A question whose correct option text or open prompt changes is a new question: it gets a new id, and the old id is retired for good. Replacing a wrong option, correcting the stem's typo or completing a reference answer keeps the id.
- **Moving a concept** to another topic file keeps its id and the ids of its questions.

## Language

- Write the content in the language of the sources, and record it as `language` in the header.
- If the sources are in more than one language, ask the user which language the content takes. Quotes in the evidence file stay in the language of their source.
- If the content is not German, tell the user: multiple-choice practice and open questions with reference answer and key points work in any language, but lmtutor's grading by the model, its follow-up questions and its recognition of "I don't know" use German prompts and word lists only. For content in another language they are unmeasured. lmtutor's interface and its `check` findings are German too.

## Writing the JSON

Write every file in the canonical form of `reference/kb-format.md` (section "Canonical form"): its key order, 2-space indentation, a line feed at the end. Write the files with the Write tool, never by building JSON in a shell command. Escape `"` and `\` inside strings, and write a line break inside a string as `\n`.

## Privacy

Nothing about the person who asked for the knowledge base, their organisation, their project or why they need it enters `kb/`: no names, no internal wording, no example taken from their situation. Examples in the content are neutral. Names of people appear only where a source itself names them as its author.

## After a correction

A finding names one place. After you fix it, search the whole knowledge base for the same pattern: the same passage cited elsewhere, the same wording in other concepts, the other questions of the same concept, the locators.

## What a clean check means

A clean check says that the files have the right form. It says nothing about whether the content is right: the checker reads no source. Never report a clean check as a statement about the content.
