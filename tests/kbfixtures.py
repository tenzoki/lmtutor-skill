"""Test knowledge bases for scripts/kbcheck.py, built in code.

One valid base knowledge base ("Kitchen chemistry", invented content) and a
table of named cases, each one mutation of the base. A case is written into
a temporary directory by build(); nothing here is committed as a file, so no
byte-level oddity (invalid UTF-8, a BOM, a file over 8 MiB) lives in git.

Every expected number is derived from lmtutor's Go source at commit 4b9a2cc
(internal/kb), not from kbcheck.py's output. The unit tests
(test_kbcheck.py) and the conformance test against the real lmtutor
(test_conformance.py) consume the same CASES.
"""

import copy
import hashlib
import json
import os
import re

HEADER = "collection.json"
FILE_A = "topics/acids-and-bases.json"
FILE_B = "topics/heat-and-browning.json"

BASE_COUNTS = {"topics": 2, "concepts": 4, "questions": 4, "open_questions": 4, "id": "kitchen-chemistry"}


class Dir(object):
    """An (empty) directory entry in a file map."""


class Symlink(object):
    """A symbolic link entry in a file map; target is relative to the link."""

    def __init__(self, target):
        self.target = target


def _mc(qid, stem, right, wrong):
    options = [{"text": right, "correct": True}] + [{"text": w, "correct": False} for w in wrong]
    return {"id": qid, "stem": stem, "options": options}


def _open(qid, prompt, answer, points):
    return {"id": qid, "prompt": prompt, "reference_answer": answer, "key_points": points}


def base_files():
    """The valid base knowledge base as {relative path: JSON value}."""
    header = {
        "format_version": 1,
        "id": "kitchen-chemistry",
        "title": "Kitchen chemistry",
        "description": "Invented practice entries about chemistry in an ordinary kitchen.",
        "language": "en",
        "version": "2026-12-01",
        "rules": {"min_mc_questions": 1, "min_open_questions": 1},
    }
    acids = {
        "schema_version": 1,
        "topic": {"id": "acids-and-bases", "title": "Acids and bases"},
        "concepts": [
            {
                "id": "baking-soda",
                "term": "Baking soda",
                "aliases": ["sodium bicarbonate"],
                "short": "A mild base that releases carbon dioxide when it meets an acid.",
                "explanation": "Baking soda is a white powder that reacts with acidic ingredients.\n\n"
                               "The gas it releases makes a batter rise in the oven.",
                "sources": [{"title": "Invented kitchen handbook", "url": "https://example.org/kitchen",
                             "locator": "chapter 2", "accessed": "2026-11-20"}],
                "questions": [_mc("baking-soda-q1", "What does baking soda release when it meets an acid?",
                                  "Carbon dioxide", ["Oxygen", "Steam only", "Nitrogen"])],
                "open_questions": [_open("baking-soda-o1", "Why does a batter with baking soda rise?",
                                         "The soda reacts with an acid and releases carbon dioxide, which forms bubbles.",
                                         ["reaction with an acid", "carbon dioxide forms bubbles"])],
            },
            {
                "id": "vinegar",
                "term": "Vinegar",
                "short": "A dilute solution of acetic acid used for flavour and pickling.",
                "explanation": "Vinegar tastes sour because it contains acetic acid.\n\n"
                               "It can react with baking soda in a kitchen experiment.",
                "related": ["baking-soda"],
                "sources": [{"title": "Invented kitchen handbook", "locator": "chapter 3"}],
                "questions": [_mc("vinegar-q1", "Which acid gives vinegar its sour taste?",
                                  "Acetic acid", ["Citric acid", "Lactic acid", "Malic acid"])],
                "open_questions": [_open("vinegar-o1", "What happens when vinegar meets baking soda?",
                                         "The acid and the base react and the mixture foams with carbon dioxide.",
                                         ["acid and base react", "the mixture foams"])],
            },
        ],
    }
    heat = {
        "schema_version": 1,
        "topic": {"id": "heat-and-browning", "title": "Heat and browning"},
        "concepts": [
            {
                "id": "maillard-reaction",
                "term": "Maillard reaction",
                "short": "Browning of food in which sugars react with amino acids under heat.",
                "explanation": "The Maillard reaction gives bread crust and seared meat their colour.\n\n"
                               "It needs heat, sugars and amino acids together.",
                "related": ["caramelisation"],
                "sources": [{"title": "Invented kitchen handbook", "locator": "chapter 5"}],
                "questions": [_mc("maillard-reaction-q1", "Which two kinds of molecule react in the Maillard reaction?",
                                  "Sugars and amino acids", ["Fats and water", "Salts and acids", "Starch and oil"])],
                "open_questions": [_open("maillard-reaction-o1", "What does a cook need for the Maillard reaction?",
                                         "Heat, sugars and amino acids must come together on the surface of the food.",
                                         ["heat", "sugars and amino acids"])],
            },
            {
                "id": "caramelisation",
                "term": "Caramelisation",
                "short": "Browning of sugar on its own when it is heated strongly.",
                "explanation": "Caramelisation starts when sugar is heated well above its melting point.\n\n"
                               "No amino acids are involved.",
                "sources": [{"title": "Invented kitchen handbook", "locator": "chapter 6"}],
                "questions": [_mc("caramelisation-q1", "What browns during caramelisation?",
                                  "Sugar", ["Protein", "Water", "Salt"])],
                "open_questions": [_open("caramelisation-o1", "How does caramelisation differ from the Maillard reaction?",
                                         "Caramelisation browns sugar alone, without amino acids.",
                                         ["sugar alone", "no amino acids"])],
            },
        ],
    }
    return {HEADER: header, FILE_A: acids, FILE_B: heat}


# --- writing ---------------------------------------------------------------

def dumps(value):
    """Canonical-style JSON text: 2-space indent, no escaping, final newline."""
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def write_files(files, root):
    """Write a file map below root."""
    os.makedirs(root, exist_ok=True)
    for rel in sorted(files):
        value = files[rel]
        path = os.path.join(root, *rel.split("/"))
        if isinstance(value, Dir):
            os.makedirs(path, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if isinstance(value, Symlink):
            os.symlink(value.target, path)
        elif isinstance(value, bytes):
            with open(path, "wb") as handle:
                handle.write(value)
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(dumps(value))


def build(case, dest):
    """Write the case's knowledge base below dest; return the path to check."""
    files = base_files()
    if case.mutate is not None:
        case.mutate(files)
    write_files(files, os.path.join(dest, "kb"))
    return os.path.join(dest, *case.target.split("/"))


def build_previous(case, dest):
    """Write the case's earlier version below dest; return its path."""
    files = base_files()
    if case.previous is not None:
        case.previous(files)
    root = os.path.join(dest, "previous", "kb")
    write_files(files, root)
    return root


# --- cases -----------------------------------------------------------------

class Case(object):
    def __init__(self, name, mutate=None, target="kb", strict=None, default=None,
                 previous=None, id_stability=None):
        self.name = name
        self.mutate = mutate
        self.target = target
        self.expect = {"strict": strict, "default": default if default is not None else strict}
        self.previous = previous  # mutation of the base for the earlier copy
        self.id_stability = id_stability  # (changed, reused, removed)


def expect(errors=0, warnings=0, notices=0, **counts):
    out = dict(BASE_COUNTS)
    out.update(counts)
    out.update({"errors": errors, "warnings": warnings, "notices": notices, "exit": 1 if errors else 0})
    return out


def only_b(errors=1, **extra):
    """File A was not read past its first finding: only file B counts."""
    return expect(errors, topics=1, concepts=2, questions=2, open_questions=2, **extra)


def nothing_read(errors=1, ident="kitchen-chemistry", notices=0):
    return expect(errors, notices=notices, topics=0, concepts=0, questions=0, open_questions=0, id=ident)


def headerless_id(kb_path):
    """lokal- + 12 hex of SHA-256 over the canonical path (resolve.go case d).
    The test directories carry no case or symlink spelling to normalise
    beyond what realpath resolves."""
    canonical = os.path.realpath(kb_path)
    return "lokal-" + hashlib.sha256(os.fsencode(canonical)).hexdigest()[:12]


def _concept(files, cid):
    for rel in (FILE_A, FILE_B):
        value = files.get(rel)
        if isinstance(value, dict):
            for con in value["concepts"]:
                if con.get("id") == cid:
                    return con
    raise KeyError(cid)


def _all_concepts(files):
    return [c for rel in (FILE_A, FILE_B) for c in files[rel]["concepts"]]


def _rules(files):
    return files[HEADER].setdefault("rules", {})


def _set(path, value):
    """Mutation that sets files[file][k1][k2]... = value."""
    rel, keys = path[0], path[1:]

    def mutate(files):
        target = files[rel]
        for key in keys[:-1]:
            target = target[key]
        target[keys[-1]] = value
    return mutate


def _delete(path):
    rel, keys = path[0], path[1:]

    def mutate(files):
        target = files[rel]
        for key in keys[:-1]:
            target = target[key]
        del target[keys[-1]]
    return mutate


def _concept_set(cid, key, value):
    def mutate(files):
        _concept(files, cid)[key] = value
    return mutate


def _raw_a(transform):
    """Replace file A by bytes derived from its canonical JSON text."""
    def mutate(files):
        files[FILE_A] = transform(dumps(files[FILE_A]).encode("utf-8"))
    return mutate


def _raw_header(text):
    def mutate(files):
        files[HEADER] = text.encode("utf-8")
    return mutate


def _skeleton(files):
    files.clear()
    files[HEADER] = {"format_version": 1, "id": "sample-kb", "title": "Sample", "language": "en"}
    files["topics/basics.json"] = {
        "schema_version": 1,
        "topic": {"id": "basics", "title": "Basics"},
        "concepts": [{
            "id": "sample-term",
            "term": "Sample term",
            "short": "An invented entry that only shows the shape.",
            "explanation": "This entry shows the required fields of a concept.\n\nIt carries no subject content.",
            "sources": [{"title": "Sample source (invented)", "locator": "section 1"}],
            "open_questions": [_open("sample-term-o1", "What does this entry show?",
                                     "It shows the required fields of a concept and carries no subject content.",
                                     ["shows the required fields", "carries no subject content"])],
        }],
    }


def _headerless(files):
    del files[HEADER]
    for rel in (FILE_A, FILE_B):
        files[rel.split("/", 1)[1]] = files.pop(rel)


def _custom_topics_dir(files):
    files[HEADER]["topics_dir"] = "content"
    for rel in (FILE_A, FILE_B):
        files["content/" + rel.split("/", 1)[1]] = files.pop(rel)


def _all_optional(files):
    header = files[HEADER]
    header.update({
        "license": "CC0",
        "authors": ["Invented author"],
        "subject": "Kitchen chemistry",
        "topics_dir": "topics",
        "rules": {
            "min_mc_questions": 1, "min_open_questions": 1, "options": [3, 4], "key_points": [2, 5],
            "short_max_chars": 300, "explanation_words": [5, 220],
            "question_kinds": ["definition", "application"], "evidence_values": ["confirmed", "single-source"],
        },
        "evidence_notes": {"single-source": "This entry rests on one source only."},
    })
    for con in _all_concepts(files):
        con["evidence"] = "confirmed"
        con.setdefault("aliases", ["an alias"])
        con.setdefault("related", [])
        for q in con["questions"]:
            q["kind"] = "definition"
    _concept(files, "caramelisation")["evidence"] = "single-source"


def _empty_concepts_file(files):
    files["topics/empty.json"] = {"schema_version": 1, "topic": {"id": "empty", "title": "Empty"}, "concepts": []}


def _option(cid, index, key, value):
    def mutate(files):
        _concept(files, cid)["questions"][0]["options"][index][key] = value
    return mutate


def _delete_option_key(cid, index, key):
    def mutate(files):
        del _concept(files, cid)["questions"][0]["options"][index][key]
    return mutate


def _one_option(files):
    q = _concept(files, "baking-soda")["questions"][0]
    q["options"] = q["options"][:1]


def _duplicate_option_text(files):
    options = _concept(files, "baking-soda")["questions"][0]["options"]
    options[1]["text"] = "  " + options[0]["text"] + " "


def _no_options(files):
    del _concept(files, "baking-soda")["questions"][0]["options"]


def _kinds_one_missing(files):
    _rules(files)["question_kinds"] = ["definition"]
    for con in _all_concepts(files):
        for q in con["questions"]:
            q["kind"] = "definition"
    del _concept(files, "vinegar")["questions"][0]["kind"]


def _evidence_one_missing(files):
    _rules(files)["evidence_values"] = ["confirmed"]
    for con in _all_concepts(files):
        con["evidence"] = "confirmed"
    del _concept(files, "vinegar")["evidence"]


def _no_topic_files(files):
    del files[FILE_A]
    del files[FILE_B]
    files["topics"] = Dir()


def _no_questions(files):
    del files[HEADER]["rules"]
    for con in _all_concepts(files):
        con.pop("questions", None)
        con.pop("open_questions", None)


def _accented_short_limit(files):
    # 12 code points, 16 UTF-8 bytes: the limit counts characters.
    _rules(files)["short_max_chars"] = 12
    for con in _all_concepts(files):
        con["short"] = "Cr\u00e8me br\u00fbl\u00e9e"


def _extra_file(rel, value=None):
    def mutate(files):
        files[rel] = value if value is not None else copy.deepcopy(files[FILE_A])
    return mutate


def _add_question_q2(files):
    _concept(files, "vinegar")["questions"].append(
        _mc("vinegar-q2", "Which kitchen use of vinegar is named here?", "Pickling",
            ["Whipping cream", "Kneading dough", "Freezing water"]))


def _change_correct_text(files):
    _concept(files, "vinegar")["questions"][0]["options"][0]["text"] = "Ethanoic acid"


def _clean_update(files):
    # Whitespace inside an anchor is no content change (audit anchorKey);
    # a new question id is no change either.
    _concept(files, "vinegar")["questions"][0]["options"][0]["text"] = "Acetic  acid"
    _concept(files, "caramelisation")["open_questions"].append(
        _open("caramelisation-o2", "At what point does caramelisation start?",
              "It starts when sugar is heated well above its melting point.", ["well above the melting point"]))


def _mc_to_open(files):
    # The same id moves from multiple choice to open, with the old correct
    # option as its prompt: the anchor text is equal, the kind is not.
    con = _concept(files, "vinegar")
    q = con["questions"].pop(0)
    con["open_questions"].append(_open(q["id"], q["options"][0]["text"],
                                       "Vinegar owes its sour taste to acetic acid.", ["acetic acid"]))
    _add_question_q2(files)  # the header asks for one multiple-choice question per concept


def _license_in_root(files):
    files["LICENSE"] = b"Invented licence text.\n"


def _symlink_to_directory(files):
    files["topics/sub"] = Dir()  # holds no .json file, so no notice
    files["topics/linked.json"] = Symlink("sub")


def _strip_ff(raw):
    return raw.replace(b"Baking soda", b"Baking \xff soda", 1)


CASES = [
    # valid
    Case("base", strict=expect()),
    Case("analysis-skeleton", _skeleton,
         strict=expect(topics=1, concepts=1, questions=0, open_questions=1, id="sample-kb")),
    Case("headerless", _headerless, strict=expect(id=headerless_id)),
    Case("path-to-topics-dir", target="kb/topics", strict=expect()),
    Case("custom-topics-dir", _custom_topics_dir, strict=expect()),
    Case("all-optional-fields", _all_optional, strict=expect()),
    Case("empty-concepts-file", _empty_concepts_file, strict=expect(topics=3)),
    Case("accessed-year-0000", _concept_set("baking-soda", "sources",
                                            [{"title": "Invented almanac", "locator": "p. 1", "accessed": "0000-02-29"}]),
         strict=expect()),
    Case("term-u001c-not-space", _concept_set("baking-soda", "term", "\u001c"), strict=expect()),
    Case("short-limit-counts-characters", _accented_short_limit, strict=expect()),
    # file level
    Case("not-utf8", _raw_a(_strip_ff), strict=only_b()),
    Case("bom", _raw_a(lambda raw: b"\xef\xbb\xbf" + raw), strict=only_b()),
    Case("invalid-json", _raw_a(lambda raw: raw.rstrip()[:-1]), strict=only_b()),
    Case("duplicate-key", _raw_a(lambda raw: raw.replace(b'"schema_version": 1,', b'"schema_version": 1, "schema_version": 1,', 1)),
         strict=only_b()),
    Case("file-over-8mib", _raw_a(lambda raw: raw + b" " * (8 << 20)), strict=only_b()),
    Case("top-level-not-object", _extra_file(FILE_A, []), strict=only_b()),
    Case("nan-in-header", _raw_header('{"format_version": NaN, "id": "kitchen-chemistry", "title": "Kitchen chemistry"}'),
         strict=nothing_read(ident="")),
    # Go's JSON scanner allows 10000 nested levels; the header object is one.
    Case("nesting-10000-levels", _raw_header(
        '{"format_version": 1, "id": "kitchen-chemistry", "title": "Kitchen chemistry", "deep": '
        + "[" * 9999 + "]" * 9999 + "}"), strict=expect(0, 1)),
    Case("nesting-10001-levels", _raw_header(
        '{"format_version": 1, "id": "kitchen-chemistry", "title": "Kitchen chemistry", "deep": '
        + "[" * 10000 + "]" * 10000 + "}"), strict=nothing_read(ident="")),
    # header
    Case("format-version-2", _set((HEADER, "format_version"), 2), strict=nothing_read(ident="")),
    Case("format-version-1.0", _raw_header('{"format_version": 1.0, "id": "kitchen-chemistry", "title": "Kitchen chemistry"}'),
         strict=expect(1)),
    Case("format-version-1e0", _raw_header('{"format_version": 1e0, "id": "kitchen-chemistry", "title": "Kitchen chemistry"}'),
         strict=expect(1)),
    Case("format-version-true", _set((HEADER, "format_version"), True), strict=expect(1)),
    Case("format-version-beyond-int64", _raw_header(
        '{"format_version": 99999999999999999999, "id": "kitchen-chemistry", "title": "Kitchen chemistry"}'),
         strict=expect(1)),
    Case("format-version-missing", _delete((HEADER, "format_version")), strict=expect(1)),
    Case("header-id-bad", _set((HEADER, "id"), "Kitchen_Chemistry"), strict=expect(1, id="Kitchen_Chemistry")),
    Case("header-id-trailing-newline", _set((HEADER, "id"), "kitchen-chemistry\n"),
         strict=expect(1, id="kitchen-chemistry\n")),
    Case("topics-dir-dotdot", _set((HEADER, "topics_dir"), "../topics"), strict=nothing_read()),
    Case("topics-dir-absolute", _set((HEADER, "topics_dir"), "/topics"), strict=nothing_read()),
    Case("topics-dir-dot", _set((HEADER, "topics_dir"), "."), strict=nothing_read()),
    # The header points at a directory that does not exist; the real one,
    # "topics", is then a stray entry beside the header (one notice).
    Case("topics-dir-unreadable", _set((HEADER, "topics_dir"), "lessons"), strict=nothing_read(notices=1)),
    Case("rules-options-1-3", _set((HEADER, "rules", "options"), [1, 3]), strict=expect(1)),
    Case("rules-key-points-3-2", _set((HEADER, "rules", "key_points"), [3, 2]), strict=expect(1)),
    Case("rules-short-max-chars-0", _set((HEADER, "rules", "short_max_chars"), 0), strict=expect(1)),
    Case("rules-question-kinds-empty", _set((HEADER, "rules", "question_kinds"), []), strict=expect(1)),
    Case("rules-min-mc-true", _set((HEADER, "rules", "min_mc_questions"), True), strict=expect(1)),
    # Every item blank: one error for the list, and the resulting empty
    # (not absent) list then rejects every concept's evidence.
    Case("rules-evidence-values-blank", _set((HEADER, "rules", "evidence_values"), ["  "]), strict=expect(5)),
    # topic file
    Case("schema-version-2", _set((FILE_A, "schema_version"), 2), strict=only_b()),
    Case("schema-version-1.0", _raw_a(lambda raw: raw.replace(b'"schema_version": 1,', b'"schema_version": 1.0,', 1)),
         strict=only_b()),
    Case("topic-missing", _delete((FILE_A, "topic")), strict=expect(1, topics=1)),
    Case("duplicate-topic-id", _set((FILE_B, "topic", "id"), "acids-and-bases"), strict=expect(1, topics=1)),
    Case("no-topic-files", _no_topic_files, strict=nothing_read()),
    # A symbolic link to a directory is listed as a file and fails as
    # unreadable: one error, the rest is read.
    Case("symlink-to-directory", _symlink_to_directory, strict=expect(1)),
    # concept
    Case("term-blank", _concept_set("baking-soda", "term", "   "), strict=expect(1)),
    Case("term-ideographic-space", _concept_set("baking-soda", "term", "\u3000"), strict=expect(1)),
    Case("term-null", _concept_set("baking-soda", "term", None), strict=expect(1)),
    Case("evidence-wrong-type", _concept_set("baking-soda", "evidence", 5), strict=expect(1)),
    Case("aliases-null", _concept_set("baking-soda", "aliases", None), strict=expect(1)),
    Case("aliases-blank-item", _concept_set("baking-soda", "aliases", ["soda", " "]), strict=expect(1)),
    Case("concept-id-bad", _concept_set("vinegar", "id", "Vinegar"), strict=expect(1)),
    Case("duplicate-concept-id", lambda files: (_concept(files, "vinegar").update(id="caramelisation")),
         strict=expect(1)),
    Case("question-id-collision", lambda files: _concept(files, "baking-soda")["open_questions"][0].update(id="baking-soda-q1"),
         strict=expect(1)),
    Case("no-sources", _concept_set("baking-soda", "sources", []), strict=expect(1)),
    Case("source-without-locator", _concept_set("vinegar", "sources", [{"title": "Invented kitchen handbook"}]),
         strict=expect(1)),
    Case("accessed-2026-02-30", _concept_set("baking-soda", "sources",
                                             [{"title": "Invented almanac", "locator": "p. 1", "accessed": "2026-02-30"}]),
         strict=expect(1)),
    # multiple choice and open questions
    Case("one-option", _one_option, strict=expect(1)),
    Case("duplicate-option-text", _duplicate_option_text, strict=expect(1)),
    Case("zero-correct", _option("baking-soda", 0, "correct", False), strict=expect(1)),
    Case("two-correct", _option("baking-soda", 1, "correct", True), strict=expect(1)),
    Case("correct-missing", _delete_option_key("baking-soda", 1, "correct"), strict=expect(1)),
    # A string is no boolean (one error), so no option is correct (another).
    Case("correct-string", _option("baking-soda", 0, "correct", "true"), strict=expect(2)),
    # The list is missing (one error) and no option is correct (another).
    Case("no-options", _no_options, strict=expect(2)),
    Case("key-points-empty", lambda files: _concept(files, "vinegar")["open_questions"][0].update(key_points=[]),
         strict=expect(1)),
    # editorial limits
    Case("min-mc-questions-2", _set((HEADER, "rules", "min_mc_questions"), 2), strict=expect(4)),
    Case("min-open-questions-2", _set((HEADER, "rules", "min_open_questions"), 2), strict=expect(4)),
    Case("short-max-chars-10", _set((HEADER, "rules", "short_max_chars"), 10), strict=expect(4)),
    Case("explanation-words-1-3", _set((HEADER, "rules", "explanation_words"), [1, 3]), strict=expect(4)),
    Case("question-kinds-one-missing", _kinds_one_missing, strict=expect(1)),
    Case("evidence-values-one-missing", _evidence_one_missing, strict=expect(1)),
    # whole knowledge base
    Case("unknown-key", _concept_set("baking-soda", "difficulty", 3), strict=expect(0, 1)),
    Case("related-unknown", _concept_set("vinegar", "related", ["baking-soda", "sourdough"]),
         strict=expect(1), default=expect(0, 1)),
    Case("no-question", _no_questions, strict=expect(1, questions=0, open_questions=0)),
    # notices: silently ignored by lmtutor, reported by kbcheck only
    Case("notice-uppercase-json", _extra_file("topics/Extra.JSON"), strict=expect(notices=1)),
    Case("notice-hidden-json", _extra_file("topics/.hidden.json"), strict=expect(notices=1)),
    Case("notice-subdirectory", _extra_file("topics/archive/old.json"), strict=expect(notices=1)),
    Case("notice-stray-root-file", _extra_file("notes.md", b"working notes\n"), strict=expect(notices=1)),
    # The "._" companions macOS writes on foreign volumes are skipped by
    # lmtutor as expected (load.go topicFiles): no notice, in either place.
    Case("appledouble-companions", lambda files: files.update({
        "topics/._acids-and-bases.json": b"\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X",
        "._collection.json": b"\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X"}), strict=expect()),
    # -previous: id stability against an earlier copy
    Case("previous-header-id-changed", _set((HEADER, "id"), "kitchen-chem"), strict=expect(id="kitchen-chem"),
         previous=None, id_stability=(1, 0, 0)),
    Case("previous-question-removed", None, strict=expect(), previous=_add_question_q2, id_stability=(0, 0, 1)),
    Case("previous-correct-text-changed", _change_correct_text, strict=expect(), previous=None, id_stability=(0, 1, 0)),
    Case("previous-clean-update", _clean_update, strict=expect(open_questions=5), previous=None, id_stability=(0, 0, 0)),
    # A switch between multiple choice and open under one id is reuse.
    Case("previous-mc-to-open", _mc_to_open, strict=expect(open_questions=5), previous=None,
         id_stability=(0, 1, 0)),
    # Both headerless: the earlier copy lies at another path, so its derived
    # id differs and says nothing; the header id is not compared.
    Case("previous-headerless", _headerless, strict=expect(id=headerless_id), previous=_headerless,
         id_stability=(0, 0, 0)),
    # A file the owner keeps in the root, there before the update and after:
    # a notice, but the verdict passes and the ids are stable.
    Case("previous-root-license", _license_in_root, strict=expect(notices=1), previous=_license_in_root,
         id_stability=(0, 0, 0)),
]


CASES_BY_NAME = {c.name: c for c in CASES}
assert len(CASES_BY_NAME) == len(CASES), "case names must be unique"


# --- reading the output ----------------------------------------------------

SUMMARY = re.compile(r'^knowledge base (".*"): (\d+) topics, (\d+) concepts, (\d+) questions, (\d+) open questions$')
COUNTS = re.compile(r"^errors: (\d+), warnings: (\d+)$")
NOTICES = re.compile(r"^notices: (\d+)$")
STABILITY = re.compile(r"^id-stability: (\d+) changed, (\d+) reused, (\d+) removed$")


def parse_frame(stdout):
    """The frame lines of `lmtutor check` or kbcheck.py as a dict. Keys that
    the output lacks are absent."""
    out = {"lines": {}}
    for line in stdout.splitlines():
        m = SUMMARY.match(line)
        if m:
            out["summary_line"] = line
            out["id"] = json.loads(m.group(1))
            out["topics"], out["concepts"], out["questions"], out["open_questions"] = map(int, m.groups()[1:])
            continue
        m = COUNTS.match(line)
        if m:
            out["counts_line"] = line
            out["errors"], out["warnings"] = int(m.group(1)), int(m.group(2))
            continue
        m = NOTICES.match(line)
        if m:
            out["notices"] = int(m.group(1))
            continue
        m = STABILITY.match(line)
        if m:
            out["id_stability"] = tuple(map(int, m.groups()))
            continue
        for key in ("layout root", "layout topics", "layout header", "verdict"):
            if line.startswith(key + ": "):
                out["lines"][key] = line[len(key) + 2:]
    return out
