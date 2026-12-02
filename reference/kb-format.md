# lmtutor knowledge base format

Mirrors lmtutor `internal/kb` and `docs/FORMAT.md` at commit `4b9a2cc` (2026-12-01). lmtutor is authoritative; where this file and lmtutor disagree, lmtutor wins and this file is out of date.

`scripts/kbcheck.py` implements exactly these rules and moves with this file: a newer lmtutor commit changes both, and the commit hash in both.

## Path resolution

Every tool takes one path to a knowledge base. Exactly one of four cases applies, checked in this order:

| Case | Condition | Result |
|---|---|---|
| a | The path is not a readable directory | Error; nothing else is read |
| b | The directory holds a regular file `collection.json` | Root = this directory. Topics directory = `<root>/<topics_dir>` |
| c | No `collection.json` here, but the parent directory has one whose `topics_dir` names this directory | Root = the parent directory, as if the parent had been given |
| d | Anything else | Headerless knowledge base: root and topics directory are the given directory |

Case c compares the two directories through the file system, so a symbolic link or another spelling of the path still matches. A parent header that cannot say where its topic files are (not valid JSON, a `format_version` above 1, an invalid `topics_dir`) names no directory, and case d applies.

A headerless knowledge base (case d) gets these values:

| Value | Derived as |
|---|---|
| id | `lokal-` followed by the first 12 hex characters of the SHA-256 of the directory's canonical path: absolute, symbolic links resolved, every name spelled as its parent directory lists it |
| title | the directory name |
| editorial limits | the defaults of the `rules` table |

The derived id changes when the directory moves or is renamed, and learner progress stored under the old id is lost. A knowledge base meant to last has a header file.

## Directory layout

```
kb/                     root
  collection.json       header file
  topics/               topics directory (name from "topics_dir", default "topics")
    first-topic.json    one topic file per topic
    second-topic.json
  eval/                 optional; read only by "lmtutor eval"
```

The root folder's own name means nothing to lmtutor. The topic id is the `id` inside the file, not the file name; file names and their number carry no meaning. Topic files are read in code-point order of their names.

## File rules

These hold for the header file and every topic file:

- Encoding is UTF-8. A byte order mark is invalid JSON.
- The file holds exactly one JSON value, and for these files that value is an object.
- At most 8 MiB (8 x 2^20 bytes). A larger file is an error and nothing of it is read.
- No key occurs twice in one object.
- Nesting is at most 10000 levels deep.
- An integer is written as an integer: `1`, never `1.0` or `1e0`. It must fit a signed 64-bit integer. `true` and `false` are not integers. `NaN` and `Infinity` are not JSON.

## Value rules

These apply to every field in the tables below:

- **Required string:** present, a JSON string, and not blank. Blank means empty or whitespace only, where whitespace is Unicode White_Space (tab, line feed, vertical tab, form feed, carriage return, space, U+0085, U+00A0, U+1680, U+2000 to U+200A, U+2028, U+2029, U+202F, U+205F, U+3000). The control characters U+001C to U+001F are not whitespace. Texts are stored as written, never trimmed.
- **Optional string:** may be absent. Empty or blank reads as absent. Any other type, `null` included, is an error.
- **String list:** a JSON list whose every item is a non-blank string. Each other item is one error.
- **`null`** is a value of the wrong type wherever a type is required. In a required string it reads as missing (still an error).
- **Unknown key:** a key that the object's table does not list is a warning and is not read. It is never an error.
- **Optional object list** (`sources` aside): absent reads as empty. Each item that is not an object is one error.

## Header `collection.json`

| Field | Required | Type | Rule |
|---|---|---|---|
| `format_version` | yes | integer | Exactly `1`. A value above 1 is an error and nothing else of the knowledge base is read. A missing, non-integer or smaller value is an error, and reading continues |
| `id` | yes | string | Matches `[a-z0-9-]+` over the whole text (a trailing line feed fails). Permanent: it keys every learner's progress |
| `title` | yes | string | Display name |
| `description` | no | string | Free text, shown in the library list |
| `language` | no | string | Language code of the content, e.g. `en`. Switches nothing in the app |
| `version` | no | string | Free text, shown in the interface |
| `license` | no | string | Free text |
| `authors` | no | string list | Author names |
| `subject` | no | string | Subject area, inserted into the model's grading and follow-up prompts |
| `topics_dir` | no | string | Topics directory relative to the root. Default `topics`. Not blank, not absolute (no leading `/` or `\`), no `..` segment, and not the root itself (`.`). An invalid value is an error and no topic file is read |
| `rules` | no | object | Editorial limits, table below |
| `evidence_notes` | no | object | Maps an `evidence` value to a note shown on the concept card. Every value is a required string |

## `rules`

Each key is optional. A key that is absent keeps its default. A value outside its accepted range is one error, and the default stays in force.

| Key | Type | Accepted values | Default | Effect |
|---|---|---|---|---|
| `min_mc_questions` | integer | from 0 | `0` | Minimum multiple-choice questions per concept |
| `min_open_questions` | integer | from 0 | `0` | Minimum open questions per concept |
| `options` | [integer, integer] | two integers, smallest from 2, smallest not above largest | `[2, 6]` | Options per multiple-choice question |
| `key_points` | [integer, integer] | two integers, smallest from 1, smallest not above largest | `[1, 8]` | Key points per open question |
| `short_max_chars` | integer | from 1 | no limit | Maximum length of `short` in Unicode code points, not bytes |
| `explanation_words` | [integer, integer] | two integers, smallest from 0, smallest not above largest | no limit | Word count of `explanation`; words are separated by whitespace |
| `question_kinds` | string list | non-empty | any value | When set, every multiple-choice question needs a `kind` from the list; a missing `kind` fails |
| `evidence_values` | string list | non-empty | any value | When set, every concept needs an `evidence` from the list; a missing `evidence` fails |

An empty list for `question_kinds` or `evidence_values` is one error and sets no constraint. A non-empty list whose items are all invalid gives one error per item and leaves an empty constraint, which every question or concept then fails.

## Topic file

| Field | Required | Type | Rule |
|---|---|---|---|
| `schema_version` | yes | integer | Exactly `1`. Any other value (`1.0` included) is one error and the rest of the file is not checked |
| `topic` | yes | object | Table "Topic object" |
| `concepts` | yes | list of Concept | May be empty in a single file |

## Topic object

| Field | Required | Type | Rule |
|---|---|---|---|
| `id` | yes | string | Non-blank. Unique among the topic ids of the knowledge base |
| `title` | yes | string | Display name. Topics are listed sorted by title |

## Concept

| Field | Required | Type | Rule |
|---|---|---|---|
| `id` | yes | string | Lowercase ASCII kebab-case over the whole text: `[a-z0-9]+(-[a-z0-9]+)*` (no double, leading or trailing hyphen). Unique among the concept ids of the knowledge base |
| `term` | yes | string | The term the learner must explain |
| `aliases` | no | string list | Synonyms, abbreviations, long forms |
| `short` | yes | string | Short definition. Length only through `rules.short_max_chars` |
| `explanation` | yes | string | Plain text, no Markdown. Paragraphs separated by a blank line (`\n\n`). Word count only through `rules.explanation_words` |
| `related` | no | string list | Ids of other concepts. A target no concept carries is a warning, and an error in strict mode; the app skips it |
| `sources` | yes | list of Source | At least one. Absent, not a list, or no valid item is an error |
| `evidence` | no | string | How well the entry is supported. Values only through `rules.evidence_values` |
| `questions` | no | list of Question | Multiple-choice questions |
| `open_questions` | no | list of OpenQuestion | Open questions |

## Source

| Field | Required | Type | Rule |
|---|---|---|---|
| `title` | yes | string | Name of the source |
| `url` | no | string | If present, a non-blank string. Leave the key out when there is no URL |
| `locator` | yes | string | Where in the source: page, section, heading |
| `accessed` | no | string | A real calendar date `YYYY-MM-DD` in the proleptic Gregorian calendar (`2026-02-30` fails, `0000-02-29` passes). Any other type is an error |

## Question (multiple choice)

| Field | Required | Type | Rule |
|---|---|---|---|
| `id` | yes | string | Non-blank. Unique among all question ids, multiple-choice and open together |
| `kind` | no | string | Type of question. Values only through `rules.question_kinds` |
| `stem` | yes | string | The question text |
| `options` | yes | list of Option | Count of object items within `rules.options` (default 2 to 6). Texts unique after trimming whitespace. Exactly one option has `correct: true` |

A missing `options` list is two errors: the list is missing, and no option is correct. An `options` value that is not a list is three: wrong type, count outside the range, no option correct.

The app shuffles options, so an option must not refer to other options or to its position ("all of the above", "A and B"). No checker can detect this.

## Option

| Field | Required | Type | Rule |
|---|---|---|---|
| `text` | yes | string | The option as shown |
| `correct` | yes | boolean | `true` or `false`, present in every option. A string `"true"` is an error and does not count as correct |

## OpenQuestion

| Field | Required | Type | Rule |
|---|---|---|---|
| `id` | yes | string | Non-blank. Shares the question namespace with multiple-choice ids |
| `prompt` | yes | string | The question |
| `reference_answer` | yes | string | Model answer |
| `key_points` | yes | string list | The points a good answer contains. Count of valid items within `rules.key_points` (default 1 to 8) |

## Whole knowledge base

- Ids are unique within three namespaces across all topic files: topic ids, concept ids, question ids (multiple-choice and open together). The same string may appear in two different namespaces.
- At least one question, multiple-choice or open, in the whole knowledge base. This error is reported only when there is no other error.
- No topic file at all in the topics directory is an error. An unreadable or missing topics directory is an error.
- A `related` target that no concept carries: warning by default, error with `-strict`. It is the only finding that `-strict` changes.
- Any error, of any kind, keeps the knowledge base from opening. Warnings do not.

## Silently ignored

lmtutor reads nothing of the following and reports nothing about it:

| Content | Why |
|---|---|
| A file in the topics directory whose name does not end in lowercase `.json` (`notes.md`, `Extra.JSON`) | The suffix test is case-sensitive |
| A file whose name starts with `.` (`.DS_Store`, `.hidden.json`, `._first-topic.json`) | Hidden files are skipped |
| A subdirectory of the topics directory and everything in it | Subdirectories are not read |
| Any root entry other than `collection.json` and the topics directory | The root is not scanned |
| `eval/` | Read only by `lmtutor eval` |

A symbolic link in the topics directory is read as a file; a link to a directory is an unreadable file and an error.

Everything in the root ships with the knowledge base when it is copied or packaged. Work files (evidence, notes, copies of sources, snapshots) belong outside it.

`kbcheck.py` reports the likely slips among these as notices, which lmtutor does not: a non-lowercase `.json` name and a hidden `.json` name in the topics directory, a subdirectory of the topics directory that holds `.json` files, and any root entry other than `collection.json`, the topics directory, `eval/`, `.DS_Store` and the `._` companions macOS writes on foreign volumes (lmtutor names those as expected and skips them). A notice is advice: a root entry can be a file the owner keeps there on purpose, such as a `LICENSE`, so notices do not fail the verdict.

## Canonical form (recommended)

The check reads content, not layout. lmtutor's own writers (`lmtutor new`, the in-app editor) emit one canonical form; writing it avoids a reformatting diff on the next save from the editor:

- 2-space indentation, no escaping of `<`, `>` and `&`, a line feed at the end of the file.
- Key order, with any other key after these in alphabetical order:
  - header: `format_version`, `id`, `title`, `description`, `language`, `version`, `license`, `authors`, `subject`, `topics_dir`, `rules`, `evidence_notes`; inside `rules` the order of its table
  - topic file: `schema_version`, `topic`, `concepts`; topic object: `id`, `title`
  - concept: `id`, `term`, `aliases`, `short`, `explanation`, `related`, `sources`, `evidence`, `questions`, `open_questions`
  - source: `title`, `url`, `locator`, `accessed`
  - multiple-choice question: `id`, `kind`, `stem`, `options`; option: `text`, `correct`
  - open question: `id`, `prompt`, `reference_answer`, `key_points`

## Learner progress and id stability

lmtutor stores learner progress per knowledge base under the header `id`, and inside it per question id. Concept and topic ids are not part of it.

- Changing the header `id` loses every learner's progress.
- Removing a question id loses that question's history.
- Reusing a question id for different content corrupts its history. A multiple-choice question counts as changed when the text of its correct option changes; an open question when its prompt changes; either when it switches between multiple-choice and open. Whitespace differences do not count. A changed question gets a new id and the old id is retired.
- Moving a concept between topic files is safe as long as ids stay unique.

Recommended question ids: `<concept-id>-q<n>` for multiple choice, `<concept-id>-o<n>` for open questions. The app derives no meaning from them.

## Example

Invented content:

```json
{
  "format_version": 1,
  "id": "kitchen-chemistry",
  "title": "Kitchen chemistry",
  "language": "en",
  "rules": { "min_mc_questions": 1, "min_open_questions": 1 }
}
```

`topics/acids-and-bases.json`:

```json
{
  "schema_version": 1,
  "topic": { "id": "acids-and-bases", "title": "Acids and bases" },
  "concepts": [
    {
      "id": "baking-soda",
      "term": "Baking soda",
      "aliases": ["sodium bicarbonate"],
      "short": "A mild base that releases carbon dioxide when it meets an acid.",
      "explanation": "Baking soda is a white powder that reacts with acidic ingredients.\n\nThe gas it releases makes a batter rise in the oven.",
      "sources": [
        { "title": "Invented kitchen handbook", "url": "https://example.org/kitchen", "locator": "chapter 2", "accessed": "2026-11-20" }
      ],
      "questions": [
        {
          "id": "baking-soda-q1",
          "stem": "What does baking soda release when it meets an acid?",
          "options": [
            { "text": "Carbon dioxide", "correct": true },
            { "text": "Oxygen", "correct": false },
            { "text": "Steam only", "correct": false },
            { "text": "Nitrogen", "correct": false }
          ]
        }
      ],
      "open_questions": [
        {
          "id": "baking-soda-o1",
          "prompt": "Why does a batter with baking soda rise?",
          "reference_answer": "The soda reacts with an acid and releases carbon dioxide, which forms bubbles.",
          "key_points": ["reaction with an acid", "carbon dioxide forms bubbles"]
        }
      ]
    }
  ]
}
```

## Checking

`python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/kbcheck.py" [-strict] [-layout] [-previous <dir>] [-registry <file>] <path>` prints, one item per line:

1. `WARNING: <finding>` lines, then `ERROR: <finding>` lines. Each finding starts with its place: file, concept, question.
2. `knowledge base "<id>": <n> topics, <n> concepts, <n> questions, <n> open questions`. Topics counts unique topic ids; concepts and questions count every object read.
3. `errors: <n>, warnings: <n>`
4. `notices: <n>`, then one `NOTICE: <finding>` line each.
5. With `-previous <dir>`: `previous: ID-CHANGED header <old> -> <new>`, `previous: ID-REMOVED <id>` and `previous: ID-REUSED <id>` lines, then `id-stability: <n> changed, <n> reused, <n> removed`. When either knowledge base has errors, one `previous: skipped ...` line instead. When both are headerless, their ids derive from two different paths and say nothing: a `previous: header id not compared, ...` line replaces the header comparison.
   With `-registry <file>` (the id registry `kb-work/ids.tsv`, written by `scripts/kbwork.py register`): `registry: ID-CHANGED header <old> -> <new>` when the header id differs from the last one recorded, `registry: ID-REUSED <id>` for each question id whose kind or anchor differs from what the registry last recorded for it, retired ids included, then `id-registry: <n> changed, <n> reused, <n> new, <n> retired`. When the knowledge base has errors or the registry cannot be read, one `registry: skipped ...` line instead.
6. With `-layout` and no errors: `layout root: <absolute root>`, `layout topics: <topics directory relative to root>` (`.` when headerless), `layout header: yes|no`.
7. Last: `verdict: pass` when errors and warnings are both 0, else `verdict: fail`. Notices and the id lines do not change it; the skills check those lines themselves.

Lines 1 to 3 and 6 are the lines `lmtutor check` prints, in the same order and with the same counts; finding texts are English paraphrases of lmtutor's German ones. Exit status: 0 without errors, 1 with errors, 2 for wrong usage. Notices, `-previous` and `-registry` never change the exit status.
