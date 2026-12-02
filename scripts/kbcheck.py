#!/usr/bin/env python3
"""Check an lmtutor knowledge base without lmtutor.

This file is a function-by-function port of lmtutor's checker, package
`internal/kb` at commit 4b9a2cc (2026-12-01): resolve.go, header.go, load.go
and check.go. Each function names its Go counterpart in a comment. The
control flow is copied so that the number of findings is the one lmtutor
reports, not just the verdict. `lmtutor check` is authoritative; where the
two disagree, this file is out of date.

This file and reference/kb-format.md mirror the same commit and move
together: moving to a newer lmtutor commit changes both, and the commit hash
in both, and needs a green conformance run (tests/test_conformance.py).

Usage: python3 -I kbcheck.py [-strict] [-layout] [-previous <dir>] [-registry <file>] <path>

Output, one item per line: the lmtutor-compatible frame (WARNING:/ERROR:
lines, the `knowledge base "<id>": ...` summary, `errors: N, warnings: N`,
and with -layout the three `layout` lines), then this plugin's own lines
(`notices: N` with NOTICE: lines, the `previous:` and `id-stability:` lines
with -previous, the `registry:` and `id-registry:` lines with -registry),
and last `verdict: pass|fail`. The verdict passes when errors and warnings
are 0: notices are advice and do not fail it. Exit status as lmtutor:
0 without errors, 1 with errors, 2 for wrong usage. Notices, -previous and
-registry never change the exit status.

Python standard library only, Python >= 3.8.
"""

import hashlib
import json
import os
import re
import stat
import sys
import unicodedata

MIRRORED_COMMIT = "4b9a2cc"

HEADER_FILE = "collection.json"  # header.go HeaderFile
FORMAT_VERSION = 1  # header.go FormatVersion
DEFAULT_TOPICS_DIR = "topics"  # header.go defaultTopicsDir
HEADERLESS_PREFIX = "lokal-"  # resolve.go headerlessPrefix
MAX_FILE_SIZE = 8 << 20  # load.go MaxFileSize
INT_MIN, INT_MAX = -(1 << 63), (1 << 63) - 1  # Go int on 64-bit platforms

USAGE = "usage: kbcheck.py [-strict] [-layout] [-previous <dir>] [-registry <file>] <path>"

# Go's regexp `$` matches only at the end of the text; Python's `$` also
# matches before a final newline. Every pattern is therefore used with
# fullmatch, never with `^...$` and match.
HEADER_ID_PATTERN = re.compile(r"[a-z0-9-]+")  # header.go headerIDPattern
CONCEPT_ID_PATTERN = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")  # check.go conceptIDPattern
DATE_PATTERN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")  # check.go datePattern

HEADER_KEYS = ["format_version", "id", "title", "description", "language", "version",
               "license", "authors", "subject", "topics_dir", "rules", "evidence_notes"]
RULE_KEYS = ["min_mc_questions", "min_open_questions", "options", "key_points",
             "short_max_chars", "explanation_words", "question_kinds", "evidence_values"]
TOPIC_FILE_KEYS = ["schema_version", "topic", "concepts"]
TOPIC_KEYS = ["id", "title"]
CONCEPT_KEYS = ["id", "term", "aliases", "short", "explanation", "related", "sources",
                "evidence", "questions", "open_questions"]
SOURCE_KEYS = ["title", "url", "locator", "accessed"]
QUESTION_KEYS = ["id", "kind", "stem", "options"]
OPTION_KEYS = ["text", "correct"]
OPEN_KEYS = ["id", "prompt", "reference_answer", "key_points"]

# Go's unicode.IsSpace. Python's str.isspace also counts U+001C to U+001F,
# so it cannot stand in for it.
GO_SPACE = ("\t\n\v\f\r \x85\xa0\u1680\u2000\u2001\u2002\u2003\u2004\u2005"
            "\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000")
_GO_SPACE_SET = frozenset(GO_SPACE)
_GO_FIELDS_SPLIT = re.compile("[" + re.escape(GO_SPACE) + "]+")


def go_is_space(char):
    """unicode.IsSpace."""
    return char in _GO_SPACE_SET


def go_trim_space(text):
    """strings.TrimSpace."""
    return text.strip(GO_SPACE)


def go_fields(text):
    """strings.Fields."""
    return [part for part in _GO_FIELDS_SPLIT.split(text) if part]


def go_quote(text):
    """strconv.Quote, as fmt's %q prints a string."""
    out = ['"']
    escapes = {"\a": "\\a", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r",
               "\t": "\\t", "\v": "\\v", "\\": "\\\\", '"': '\\"'}
    for char in text:
        code = ord(char)
        if char in escapes:
            out.append(escapes[char])
        elif char == " " or unicodedata.category(char)[0] in "LMNPS":
            out.append(char)
        elif code < 0x80:
            out.append("\\x%02x" % code)
        elif code < 0x10000:
            out.append("\\u%04x" % code)
        else:
            out.append("\\U%08x" % code)
    out.append('"')
    return "".join(out)


class Range(object):
    """header.go Range: an inclusive pair of limits."""

    def __init__(self, lo, hi):
        self.min, self.max = lo, hi

    def holds(self, n):
        return self.min <= n <= self.max


def span_text(r):
    """check.go spanText."""
    if r.min == r.max:
        return "exactly %d" % r.min
    return "%d to %d" % (r.min, r.max)


class Rules(object):
    """header.go Rules, with the values of DefaultRules."""

    def __init__(self):
        self.min_mc_questions = 0
        self.min_open_questions = 0
        self.options = Range(2, 6)
        self.key_points = Range(1, 8)
        self.short_max_chars = 0  # 0: no limit
        self.explanation_words = None  # None: no limit
        self.question_kinds = None  # None: any value, "kind" may be missing
        self.evidence_values = None  # None: any value, "evidence" may be missing


class Info(object):
    """header.go Info."""

    def __init__(self, root="", topics_dir="", has_header=False):
        self.root = root
        self.topics_dir = topics_dir  # "" when the topic files cannot be located
        self.has_header = has_header
        self.id = ""
        self.title = ""
        self.rules = Rules()


class Concept(object):
    def __init__(self):
        self.id = ""
        self.short = ""
        self.explanation = ""
        self.evidence = ""
        self.related = []
        self.questions = []
        self.open_questions = []


class Question(object):
    def __init__(self):
        self.id = ""
        self.kind = ""
        self.options = []  # (text, correct)

    def correct_index(self):
        """types.go Question.CorrectIndex."""
        for i, (_, correct) in enumerate(self.options):
            if correct:
                return i
        return -1


class OpenQuestion(object):
    def __init__(self):
        self.id = ""
        self.prompt = ""


class NonInteger(object):
    """A JSON number not written as an integer (1.0, 1e0) or too long for
    int(): Go keeps it as a json.Number that strconv.Atoi rejects."""

    __slots__ = ("literal",)

    def __init__(self, literal):
        self.literal = literal


def _parse_int(literal):
    # Python 3.11 refuses int() on very long digit strings; Go reads them as
    # a json.Number that is no int. Anything longer than 20 characters is
    # outside int64 anyway.
    if len(literal) > 20:
        return NonInteger(literal)
    return int(literal)


def _reject_constant(name):
    # Go's JSON has no NaN or Infinity.
    raise ValueError("invalid literal " + name)


class _DuplicateKey(Exception):
    def __init__(self, key):
        Exception.__init__(self, key)
        self.key = key


def _go_string(text):
    # Go's decoder turns an unpaired surrogate escape into U+FFFD; Python
    # keeps the lone surrogate.
    if any(0xD800 <= ord(c) <= 0xDFFF for c in text):
        return "".join("\ufffd" if 0xD800 <= ord(c) <= 0xDFFF else c for c in text)
    return text


def _pairs_hook(pairs):
    obj = {}
    for key, value in pairs:
        key = _go_string(key)
        if key in obj:
            raise _DuplicateKey(key)
        obj[key] = _go_strings(value)
    return obj


def _go_strings(value):
    if isinstance(value, str):
        return _go_string(value)
    if isinstance(value, list):
        return [_go_strings(item) for item in value]
    return value  # objects are already converted by _pairs_hook


GO_MAX_NESTING_DEPTH = 10000  # encoding/json scanner maxNestingDepth
_STRING_LITERAL = re.compile(r'"(?:[^"\\]|\\.)*"')
_BRACKET = re.compile(r"[\[\]{}]")


def _nesting_depth(text):
    depth = deepest = 0
    for match in _BRACKET.finditer(_STRING_LITERAL.sub("", text)):
        depth += 1 if match.group() in "[{" else -1
        deepest = max(deepest, depth)
    return deepest


def _load_json(text, hook):
    """json.loads with Go's number and constant rules. Go accepts nesting up
    to 10000 levels; Python's recursion limit stops far earlier, so a deeper
    document is parsed again in a thread with room for it."""
    kwargs = {"parse_int": _parse_int, "parse_float": NonInteger, "parse_constant": _reject_constant}
    if hook is not None:
        kwargs["object_pairs_hook"] = hook
    try:
        return json.loads(text, **kwargs)
    except RecursionError:
        pass
    if _nesting_depth(text) > GO_MAX_NESTING_DEPTH:
        raise ValueError("exceeded max depth")
    import threading
    result = {}

    def work():
        try:
            result["value"] = json.loads(text, **kwargs)
        except BaseException as err:  # handed to the caller below
            result["error"] = err

    old_limit, old_stack = sys.getrecursionlimit(), threading.stack_size()
    sys.setrecursionlimit(max(old_limit, 4 * GO_MAX_NESTING_DEPTH))
    threading.stack_size(512 << 20)
    try:
        worker = threading.Thread(target=work)
        worker.start()
        worker.join()
    finally:
        threading.stack_size(old_stack)
        sys.setrecursionlimit(old_limit)
    if "error" in result:
        raise result["error"]
    return result["value"]


def integer(value):
    """check.go integer: a JSON number written as an integer that fits Go's
    int. 1.0, 1e0 and booleans are not integers."""
    if isinstance(value, bool) or not isinstance(value, int):
        return 0, False
    if value < INT_MIN or value > INT_MAX:
        return 0, False
    return value, True


def _days_in_month(year, month):
    if month == 2:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        return 29 if leap else 28
    return 30 if month in (4, 6, 9, 11) else 31


def is_date(value):
    """check.go isDate. time.Parse uses the proleptic Gregorian calendar and
    accepts year 0000, which datetime does not."""
    if not isinstance(value, str) or not DATE_PATTERN.fullmatch(value):
        return False
    year, month, day = int(value[0:4]), int(value[5:7]), int(value[8:10])
    return 1 <= month <= 12 and 1 <= day <= _days_in_month(year, month)


def size_finding(size):
    """load.go sizeFinding."""
    if size <= MAX_FILE_SIZE:
        return ""
    return "file is larger than %d MB and is not read" % (MAX_FILE_SIZE >> 20)


def read_file(path):
    """load.go readFile: (raw, finding)."""
    try:
        with open(path, "rb") as handle:
            try:
                finding = size_finding(os.fstat(handle.fileno()).st_size)
            except OSError:
                finding = ""
            if finding:
                return None, finding
            raw = handle.read(MAX_FILE_SIZE + 1)
    except OSError as err:
        return None, "file cannot be read (%s)" % (err.strerror or err)
    finding = size_finding(len(raw))
    if finding:
        return None, finding
    return raw, ""


def _is_file(path):
    """resolve.go isFile."""
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except OSError:
        return False


def _same_dir(a, b):
    """resolve.go sameDir."""
    try:
        return os.path.samestat(os.stat(a), os.stat(b))
    except OSError:
        return False


def _unreadable_dir(path):
    """resolve.go unreadableDir: the reason path is not a readable
    directory, or ""."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return "the knowledge base directory was not found: " + path
    except OSError as err:
        return "the knowledge base directory cannot be read: %s (%s)" % (path, err.strerror or err)
    if not stat.S_ISDIR(st.st_mode):
        return "the knowledge base path is not a directory: " + path
    try:
        with os.scandir(path) as it:
            next(it, None)
    except OSError as err:
        return "the knowledge base directory cannot be read: %s (%s)" % (path, err.strerror or err)
    return ""


def _listed_name(directory, name):
    """resolve.go listedName."""
    try:
        names = os.listdir(directory)
    except OSError:
        return name
    if name in names:
        return name
    try:
        target = os.lstat(os.path.join(directory, name))
    except OSError:
        return name
    for listed in names:
        try:
            st = os.lstat(os.path.join(directory, listed))
        except OSError:
            continue
        if os.path.samestat(st, target):
            return listed
    return name


def canonical_path(path):
    """resolve.go CanonicalPath. Raises OSError when the path does not
    exist, as filepath.EvalSymlinks fails then."""
    absolute = os.path.abspath(path)
    os.stat(absolute)
    resolved = os.path.realpath(absolute)
    out = os.sep
    for name in resolved.split(os.sep):
        if name == "":
            continue
        out = os.path.join(out, _listed_name(out, name))
    return out


def clean_topics_dir(value):
    """header.go cleanTopicsDir: (dir, ok)."""
    if go_trim_space(value) == "" or value.startswith("/") or value.startswith("\\"):
        return "", False
    for part in re.split(r"[/\\]", value):
        if part == "..":
            return "", False
    directory = os.path.normpath(value)
    if directory == "." or os.path.isabs(directory):
        return "", False
    return directory, True


def is_topic_file_name(name):
    """load.go isTopicFileName."""
    return not name.startswith(".") and name.endswith(".json")


def _sorted_keys(obj):
    """check.go sortedKeys: byte order of the UTF-8 keys, which is code
    point order."""
    return sorted(obj)


class Findings(object):
    """load.go findings. The class and place of a finding are not printed by
    `lmtutor check`, so only the texts are kept."""

    def __init__(self):
        self.errors = []
        self.warnings = []

    def add(self, warning, text):
        (self.warnings if warning else self.errors).append(text)

    def errorf(self, text):
        self.add(False, text)

    def warnf(self, text):
        self.add(True, text)

    def editorialf(self, text):
        self.add(False, text)

    def wholef(self, text):
        self.add(False, text)

    def parse(self, name, raw):
        """load.go findings.parse: (value, ok)."""
        try:
            text = raw.decode("utf-8")  # strict, and a BOM stays in the text
        except UnicodeDecodeError:
            self.errorf("%s: file is not saved as UTF-8" % name)
            return None, False
        try:
            _load_json(text, None)
        except json.JSONDecodeError as err:
            self.errorf("%s: not valid JSON (line %d: %s)" % (name, err.lineno, err.msg))
            return None, False
        except ValueError as err:
            self.errorf("%s: not valid JSON (%s)" % (name, err))
            return None, False
        try:
            value = _load_json(text, _pairs_hook)
        except _DuplicateKey as dup:
            self.errorf('%s: the JSON key "%s" occurs twice in one object' % (name, dup.key))
            return None, False
        return _go_strings(value), True

    def text(self, obj, key, where, label):
        """check.go findings.text: a required string. JSON null reads as
        absent here (Go's `case nil`)."""
        value = obj.get(key)
        if isinstance(value, str):
            if go_trim_space(value) != "":
                return value
        elif value is None:
            pass
        else:
            self.errorf('%s: field "%s" must be a string' % (where, label))
            return ""
        self.errorf('%s: field "%s" is missing or blank' % (where, label))
        return ""

    def opt_text(self, obj, key, where, label):
        """check.go findings.optText."""
        if key not in obj:
            return ""
        value = obj[key]
        if not isinstance(value, str):
            self.errorf('%s: field "%s" must be a string' % (where, label))
            return ""
        if go_trim_space(value) == "":
            return ""
        return value

    def texts(self, obj, key, where, label, required):
        """check.go findings.texts: the non-blank strings of a list, never
        None."""
        result = []
        if key not in obj:
            if required:
                self.errorf('%s: list "%s" is missing' % (where, label))
            return result
        value = obj[key]
        if not isinstance(value, list):
            self.errorf('%s: field "%s" must be a list' % (where, label))
            return result
        for item in value:
            if isinstance(item, str) and go_trim_space(item) != "":
                result.append(item)
            else:
                self.errorf('%s: "%s" may contain only non-blank strings' % (where, label))
        return result

    def objects(self, obj, key, where, required):
        """check.go findings.objects."""
        if key not in obj:
            if required:
                self.errorf('%s: list "%s" is missing' % (where, key))
            return []
        value = obj[key]
        if not isinstance(value, list):
            self.errorf('%s: field "%s" must be a list' % (where, key))
            return []
        result = []
        for i, item in enumerate(value):
            if isinstance(item, dict):
                result.append(item)
            else:
                self.errorf('%s: entry no. %d in "%s" must be an object' % (where, i + 1, key))
        return result

    def unknown(self, obj, where, prefix, known):
        """check.go findings.unknown."""
        for key in _sorted_keys(obj):
            if key not in known:
                self.warnf('%s: unknown key "%s%s" is not read' % (where, prefix, key))

    def rules(self, value, where):
        """header.go findings.rules."""
        rules = Rules()
        if not isinstance(value, dict):
            self.errorf('%s: "rules" must be an object' % where)
            return rules
        obj = value
        self.unknown(obj, where, "rules.", RULE_KEYS)

        def number(key, lowest, current):
            if key not in obj:
                return current
            n, is_int = integer(obj[key])
            if not is_int or n < lowest:
                self.errorf('%s: "rules.%s" must be an integer from %d' % (where, key, lowest))
                return current
            return n

        def span(key, lowest):
            if key not in obj:
                return None
            pair = obj[key]
            if isinstance(pair, list) and len(pair) == 2:
                lo, lo_ok = integer(pair[0])
                hi, hi_ok = integer(pair[1])
                if lo_ok and hi_ok and lowest <= lo <= hi:
                    return Range(lo, hi)
            self.errorf('%s: "rules.%s" must be two integers [smallest, largest], '
                        'the smallest from %d and not above the largest' % (where, key, lowest))
            return None

        def values(key):
            # None (no constraint) and [] (a list whose items were all
            # invalid) are different, as nil and an empty slice in Go.
            if key not in obj:
                return None
            items = obj[key]
            if not isinstance(items, list) or len(items) == 0:
                self.errorf('%s: "rules.%s" must be a non-empty list of strings' % (where, key))
                return None
            return self.texts(obj, key, where, "rules." + key, False)

        rules.min_mc_questions = number("min_mc_questions", 0, rules.min_mc_questions)
        rules.min_open_questions = number("min_open_questions", 0, rules.min_open_questions)
        rules.short_max_chars = number("short_max_chars", 1, rules.short_max_chars)
        r = span("options", 2)
        if r is not None:
            rules.options = r
        r = span("key_points", 1)
        if r is not None:
            rules.key_points = r
        rules.explanation_words = span("explanation_words", 0)
        rules.question_kinds = values("question_kinds")
        rules.evidence_values = values("evidence_values")
        return rules

    def evidence_notes(self, value, where):
        """header.go findings.evidenceNotes."""
        if not isinstance(value, dict):
            self.errorf('%s: "evidence_notes" must be an object' % where)
            return
        for key in _sorted_keys(value):
            self.text(value, key, where, "evidence_notes." + key)


def read_header(root):
    """header.go readHeader: (info, findings). info.topics_dir stays "" when
    the header does not say where the topic files are."""
    f = Findings()
    where = HEADER_FILE
    info = Info(root=root, has_header=True)

    raw, finding = read_file(os.path.join(root, HEADER_FILE))
    if finding:
        f.errorf("%s: %s" % (where, finding))
        return info, f
    value, ok = f.parse(where, raw)
    if not ok:
        return info, f
    if not isinstance(value, dict):
        f.errorf("%s: top level must be an object" % where)
        return info, f
    obj = value

    version = obj.get("format_version")
    n, is_int = integer(version)
    if version is None:
        f.errorf('%s: field "format_version" is missing' % where)
    elif not is_int or n < FORMAT_VERSION:
        f.errorf('%s: "format_version" must be the integer %d' % (where, FORMAT_VERSION))
    elif n > FORMAT_VERSION:
        # A newer format may give the other fields another meaning.
        f.errorf('%s: "format_version" is %d, this checker reads only version %d; '
                 'use a newer version of the plugin' % (where, n, FORMAT_VERSION))
        return info, f
    f.unknown(obj, where, "", HEADER_KEYS)

    info.id = f.text(obj, "id", where, "id")
    if info.id != "" and not HEADER_ID_PATTERN.fullmatch(info.id):
        f.errorf('%s: "id" may contain only lowercase letters a-z, digits and hyphens, found: "%s"'
                 % (where, info.id))
    info.title = f.text(obj, "title", where, "title")
    for key in ("description", "language", "version", "license", "subject"):
        f.opt_text(obj, key, where, key)
    f.texts(obj, "authors", where, "authors", False)

    directory, dir_ok = DEFAULT_TOPICS_DIR, True
    if "topics_dir" in obj:
        value = obj["topics_dir"]
        is_text = isinstance(value, str)
        directory, dir_ok = clean_topics_dir(value if is_text else "")
        if not is_text or not dir_ok:
            dir_ok = False
            f.errorf('%s: "topics_dir" must be a subdirectory relative to the header file '
                     '(not an absolute path, no "..", not ".")' % where)
    if dir_ok:
        info.topics_dir = os.path.join(root, directory)

    if "rules" in obj:
        info.rules = f.rules(obj["rules"], where)
    if "evidence_notes" in obj:
        f.evidence_notes(obj["evidence_notes"], where)
    return info, f


def resolve(path):
    """resolve.go resolveWith (without an overlay): (info, findings)."""
    f = Findings()
    absolute = os.path.abspath(path)

    # Case a: not a readable directory.
    msg = _unreadable_dir(absolute)
    if msg:
        f.wholef(msg)
        return Info(), f

    # Case b: the directory holds the header file.
    if _is_file(os.path.join(absolute, HEADER_FILE)):
        return read_header(absolute)

    # Case c: the header file in the parent directory names this directory.
    parent = os.path.dirname(absolute)
    if parent != absolute and _is_file(os.path.join(parent, HEADER_FILE)):
        info, pf = read_header(parent)
        if info.topics_dir != "" and _same_dir(info.topics_dir, absolute):
            return info, pf

    # Case d: no header file; the id is derived from where the directory lies.
    try:
        canonical = canonical_path(absolute)
    except OSError as err:
        f.wholef("the knowledge base directory cannot be read: %s (%s)" % (absolute, err.strerror or err))
        return Info(), f
    info = Info(root=absolute, topics_dir=absolute)
    digest = hashlib.sha256(os.fsencode(canonical)).hexdigest()
    info.id = HEADERLESS_PREFIX + digest[:12]
    info.title = os.path.basename(absolute)
    return info, f


class Checker(Findings):
    """check.go checker."""

    def __init__(self, info, found):
        Findings.__init__(self)
        self.errors, self.warnings = found.errors, found.warnings
        self.info = info
        self.rules = info.rules
        self.topics = []  # registered (unique) topic ids
        self.concepts = []  # every concept read, duplicates included
        self.questions = []
        self.open_questions = []
        self.topic_ids = {}
        self.concept_ids = {}
        self.question_ids = {}  # one namespace for MC and open questions
        self.related = []  # (where, target), resolved in finish

    def topic_files(self):
        """load.go checker.topicFiles."""
        directory = self.info.topics_dir
        try:
            with os.scandir(directory) as it:
                entries = list(it)
        except OSError as err:
            reason = err.strerror or str(err)
            if self.info.has_header:
                self.wholef("%s: the topics directory cannot be read: %s (%s)" % (HEADER_FILE, directory, reason))
            else:
                self.wholef("the knowledge base directory cannot be read: %s (%s)" % (directory, reason))
            return
        names = []
        for entry in entries:
            # A symbolic link to a directory is no directory here, as in Go's
            # DirEntry.IsDir, and fails later as an unreadable file.
            if entry.is_dir(follow_symlinks=False) or not is_topic_file_name(entry.name):
                continue
            names.append(entry.name)
        names.sort(key=os.fsencode)
        for name in names:
            raw, finding = read_file(os.path.join(directory, name))
            self.file(name, raw, finding)
        if not names:
            self.wholef("the directory %s holds no .json file with learning content" % directory)

    def finish(self, strict):
        """check.go checker.finish."""
        for where, target in self.related:
            if target in self.concept_ids:
                continue
            self.add(not strict, '%s: "related" names the concept "%s", which the knowledge base does not have'
                     % (where, target))
        # Reported only for an otherwise clean knowledge base.
        if not self.errors and len(self.questions) + len(self.open_questions) == 0:
            self.wholef("the files in %s contain no question at all" % self.info.topics_dir)

    def file(self, name, raw, finding):
        """check.go checker.file."""
        if finding:
            self.errorf("%s: %s" % (name, finding))
            return
        value, ok = self.parse(name, raw)
        if not ok:
            return
        if not isinstance(value, dict):
            self.errorf("%s: top level must be an object" % name)
            return
        obj = value
        n, is_int = integer(obj.get("schema_version"))
        if not is_int or n != 1:
            # Another schema may give the other fields another meaning.
            self.errorf('%s: "schema_version" must be the integer 1' % name)
            return
        self.unknown(obj, name, "", TOPIC_FILE_KEYS)

        tobj = obj.get("topic")
        if not isinstance(tobj, dict):
            self.errorf('%s: object "topic" is missing' % name)
        else:
            self.unknown(tobj, name, "topic.", TOPIC_KEYS)
            self.text(tobj, "title", name, "topic.title")
            topic_id, fresh = self.register_id(self.topic_ids, name, "topic", tobj.get("id"))
            if fresh:
                self.topics.append(topic_id)

        concepts = obj.get("concepts")
        if not isinstance(concepts, list):
            self.errorf('%s: list "concepts" is missing' % name)
            concepts = []
        for i, item in enumerate(concepts):
            where = "%s, concept no. %d" % (name, i + 1)
            if isinstance(item, dict):
                self.concept(where, name, item)
            else:
                self.errorf("%s: entry must be an object" % where)

    def concept(self, where, file_name, obj):
        """check.go checker.concept."""
        cid = obj.get("id")
        if isinstance(cid, str) and go_trim_space(cid) != "":
            where = '%s, concept "%s"' % (file_name, cid)
            if not CONCEPT_ID_PATTERN.fullmatch(cid):
                self.errorf("%s: a concept id may contain only lowercase letters a-z, digits "
                            "and single hyphens between them" % where)
        self.unknown(obj, where, "", CONCEPT_KEYS)

        con = Concept()
        con.id, fresh = self.register_id(self.concept_ids, where, "concept", obj.get("id"))
        self.text(obj, "term", where, "term")
        con.short = self.text(obj, "short", where, "short")
        con.explanation = self.text(obj, "explanation", where, "explanation")
        self.texts(obj, "aliases", where, "aliases", False)
        con.related = self.texts(obj, "related", where, "related", False)
        con.evidence = self.opt_text(obj, "evidence", where, "evidence")
        for target in con.related:
            self.related.append((where, target))

        sources = self.objects(obj, "sources", where, False)
        if not sources:
            self.errorf('%s: at least one source is needed (list "sources")' % where)
        for sobj in sources:
            self.source(where, sobj)
        for qobj in self.objects(obj, "questions", where, False):
            con.questions.append(self.question(where, qobj))
        for oobj in self.objects(obj, "open_questions", where, False):
            con.open_questions.append(self.open_question(where, oobj))
        self.editorial(where, con)

        self.concepts.append(con)
        self.questions.extend(con.questions)
        self.open_questions.extend(con.open_questions)

    def editorial(self, where, con):
        """check.go checker.editorial."""
        r = self.rules
        n = len(con.questions)
        if n < r.min_mc_questions:
            self.editorialf("%s: at least %d multiple-choice questions are needed, found: %d"
                            % (where, r.min_mc_questions, n))
        n = len(con.open_questions)
        if n < r.min_open_questions:
            self.editorialf("%s: at least %d open questions are needed, found: %d"
                            % (where, r.min_open_questions, n))
        n = len(con.short)  # code points, as utf8.RuneCountInString
        if r.short_max_chars > 0 and n > r.short_max_chars:
            self.editorialf('%s: "short" may have at most %d characters, found: %d'
                            % (where, r.short_max_chars, n))
        n = len(go_fields(con.explanation))
        if r.explanation_words is not None and con.explanation != "" and not r.explanation_words.holds(n):
            self.editorialf('%s: "explanation" must have %d to %d words, found: %d'
                            % (where, r.explanation_words.min, r.explanation_words.max, n))
        if r.evidence_values is not None and con.evidence not in r.evidence_values:
            self.editorialf('%s: "evidence" must be one of these values: %s; found: "%s"'
                            % (where, ", ".join(r.evidence_values), con.evidence))

    def source(self, where, obj):
        """check.go checker.source."""
        self.unknown(obj, where, "sources.", SOURCE_KEYS)
        self.text(obj, "title", where, "sources.title")
        self.text(obj, "locator", where, "sources.locator")
        if "url" in obj:
            self.text(obj, "url", where, "sources.url")
        if "accessed" in obj:
            accessed = obj["accessed"]
            if not isinstance(accessed, str):
                accessed = ""
            if not is_date(accessed):
                self.errorf('%s: "sources.accessed" must be a valid date of the form YYYY-MM-DD' % where)

    def question(self, where, obj):
        """check.go checker.question."""
        qid = obj.get("id")
        if isinstance(qid, str) and go_trim_space(qid) != "":
            where = '%s, question "%s"' % (where, qid)
        self.unknown(obj, where, "", QUESTION_KEYS)

        q = Question()
        q.id, _ = self.register_id(self.question_ids, where, "question", obj.get("id"))
        self.text(obj, "stem", where, "stem")
        q.kind = self.opt_text(obj, "kind", where, "kind")
        kinds = self.rules.question_kinds
        if kinds is not None and q.kind not in kinds:
            self.editorialf('%s: "kind" must be one of these values: %s; found: "%s"'
                            % (where, ", ".join(kinds), q.kind))

        options = self.objects(obj, "options", where, True)
        if "options" in obj and not self.rules.options.holds(len(options)):
            self.editorialf("%s: %s options are needed, found: %d"
                            % (where, span_text(self.rules.options), len(options)))
        correct = 0
        seen = set()
        for oobj in options:
            self.unknown(oobj, where, "options.", OPTION_KEYS)
            text = self.text(oobj, "text", where, "options.text")
            # Compared without surrounding whitespace: the interface shows
            # both texts the same.
            key = go_trim_space(text)
            if key != "":
                if key in seen:
                    self.errorf("%s: two options have the same text" % where)
                seen.add(key)
            is_correct = False
            value = oobj.get("correct")
            if isinstance(value, bool):
                is_correct = value
            elif "correct" in oobj:
                self.errorf('%s: "correct" must be true or false' % where)
            else:
                self.errorf('%s: an option lacks "correct"' % where)
            if is_correct:
                correct += 1
            q.options.append((text, is_correct))
        if correct != 1:
            self.errorf("%s: exactly one option must be correct, found: %d" % (where, correct))
        return q

    def open_question(self, where, obj):
        """check.go checker.openQuestion."""
        qid = obj.get("id")
        if isinstance(qid, str) and go_trim_space(qid) != "":
            where = '%s, open question "%s"' % (where, qid)
        self.unknown(obj, where, "", OPEN_KEYS)

        q = OpenQuestion()
        q.id, _ = self.register_id(self.question_ids, where, "question", obj.get("id"))
        q.prompt = self.text(obj, "prompt", where, "prompt")
        self.text(obj, "reference_answer", where, "reference_answer")
        key_points = self.texts(obj, "key_points", where, "key_points", True)
        if isinstance(obj.get("key_points"), list) and not self.rules.key_points.holds(len(key_points)):
            self.editorialf("%s: %s key points are needed, found: %d"
                            % (where, span_text(self.rules.key_points), len(key_points)))
        return q

    def register_id(self, seen, where, what, value):
        """check.go checker.registerID: (id, fresh)."""
        ident = value if isinstance(value, str) else ""
        if go_trim_space(ident) == "":
            self.errorf('%s: %s id is missing or blank (field "id")' % (where, what))
            return ident, False
        if ident in seen:
            self.errorf('%s: %s id "%s" is used twice (first in %s)' % (where, what, ident, seen[ident]))
            return ident, False
        seen[ident] = where
        return ident, True


def load(path, strict):
    """load.go check (Load without overlay). Returns the finished checker."""
    info, found = resolve(path)
    c = Checker(info, found)
    if info.topics_dir != "":
        c.topic_files()
    c.finish(strict)
    return c


# --- This plugin's own layers. Nothing below changes lmtutor's lines. ---

def _holds_json(directory):
    try:
        with os.scandir(directory) as it:
            return any(not e.is_dir(follow_symlinks=False) and e.name.lower().endswith(".json") for e in it)
    except OSError:
        return False


def _scan(directory):
    try:
        with os.scandir(directory) as it:
            return sorted(it, key=lambda e: os.fsencode(e.name))
    except OSError:
        return []


def _expected_companion(name):
    """Files lmtutor names as expected and skips (load.go topicFiles): the
    "._" AppleDouble companions macOS writes on foreign volumes, and Finder's
    .DS_Store. No author writes them, so they are no slip."""
    return name.startswith("._") or name == ".DS_Store"


def notices(info):
    """Content lmtutor ignores without a word, which may be an authoring
    slip: a topic file it will not read, or a file in the root that ships to
    learners with the knowledge base. Advice only: a notice does not fail
    the verdict, because the same entries can be files the owner keeps
    there on purpose (a LICENSE, a README)."""
    out = []
    if info.topics_dir == "":
        return out
    rel = os.path.relpath(info.topics_dir, info.root)
    for entry in _scan(info.topics_dir):
        name = entry.name
        shown = name if rel == "." else os.path.join(rel, name)
        if _expected_companion(name):
            continue
        if entry.is_dir(follow_symlinks=False):
            if _holds_json(entry.path):
                out.append("%s: subdirectory with .json files; lmtutor does not read subdirectories "
                           "of the topics directory" % shown)
            continue
        if name.startswith("."):
            if name.lower().endswith(".json"):
                out.append("%s: hidden file; lmtutor skips names that start with a dot" % shown)
            continue
        if not name.endswith(".json") and name.lower().endswith(".json"):
            out.append('%s: lmtutor reads only names ending in lowercase ".json"' % shown)
    if info.has_header and rel != ".":
        first = rel.split(os.sep)[0]
        for entry in _scan(info.root):
            name = entry.name
            if name in (HEADER_FILE, first) or _expected_companion(name):
                continue
            if name == "eval" and entry.is_dir():
                continue
            out.append("%s: not part of the format; lmtutor ignores it, but it ships with the "
                       "knowledge base. Keep work files outside the knowledge base folder" % name)
    return out


def _anchor_key(anchor):
    """audit/compare.go anchorKey."""
    return " ".join(go_fields(anchor))


def _signatures(c):
    """audit/compare.go Signatures: (id, open, anchor), MC first."""
    out = []
    for q in c.questions:
        i = q.correct_index()
        out.append((q.id, False, q.options[i][0] if i >= 0 else ""))
    for o in c.open_questions:
        out.append((o.id, True, o.prompt))
    return out


def compare_previous(previous_path, current_path):
    """Id stability against an earlier copy: ID-CHANGED for the header id,
    and ID-REMOVED / ID-REUSED as lmtutor audit's Compare defines them.
    Returns (lines, verdict_counts or None when skipped)."""
    prev = load(previous_path, False)
    cur = load(current_path, False)
    if prev.errors or cur.errors:
        return ["previous: skipped, both knowledge bases must load without errors "
                "(previous: %d errors, current: %d errors)" % (len(prev.errors), len(cur.errors))]
    lines = []
    changed = reused = removed = 0
    if not prev.info.has_header and not cur.info.has_header:
        # Both ids derive from where each copy lies (resolve.go case d), and
        # an earlier copy always lies elsewhere: comparing them says nothing.
        # -registry checks the id of the knowledge base in its own place.
        lines.append("previous: header id not compared, both knowledge bases are headerless "
                     "and their ids derive from their paths")
    elif prev.info.id != cur.info.id:
        changed = 1
        lines.append("previous: ID-CHANGED header %s -> %s" % (prev.info.id, cur.info.id))
    current = {}
    for sig in _signatures(cur):
        current[sig[0]] = sig
    for ident, is_open, anchor in _signatures(prev):
        now = current.get(ident)
        if now is None:
            removed += 1
            lines.append("previous: ID-REMOVED %s" % ident)
        elif now[1] != is_open or _anchor_key(now[2]) != _anchor_key(anchor):
            reused += 1
            lines.append("previous: ID-REUSED %s" % ident)
    lines.append("id-stability: %d changed, %d reused, %d removed" % (changed, reused, removed))
    return lines


# --- The id registry: every id the knowledge base ever carried. ---
#
# A tab-separated file outside the knowledge base (kb-work/ids.tsv), written
# only by scripts/kbwork.py and read here. One row per id and content, oldest
# first; the last row of an id is its content now. Rows are never removed, so
# an id that left the knowledge base stays known, and lmtutor's rule that an
# id is never reused for something else (FORMAT.md, "Stability of ids") can
# be checked across every earlier version, not just the last snapshot.

REGISTRY_COLUMNS = ("kind", "id", "anchor", "recorded")
REGISTRY_KINDS = ("header", "mc", "open")


class RegistryError(Exception):
    pass


def read_registry(path):
    """The rows of a registry file as (kind, id, anchor, recorded) tuples.
    Raises RegistryError when it cannot be read or is malformed."""
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            lines = handle.read().split("\n")
    except (OSError, UnicodeDecodeError) as err:
        raise RegistryError("cannot read %s (%s)" % (path, getattr(err, "strerror", None) or err))
    if lines and lines[-1] == "":
        lines.pop()
    if not lines or tuple(lines[0].split("\t")) != REGISTRY_COLUMNS:
        raise RegistryError("%s: the first line must be the column names %s"
                            % (path, "\\t".join(REGISTRY_COLUMNS)))
    rows = []
    for number, line in enumerate(lines[1:], 2):
        fields = tuple(line.split("\t"))
        if len(fields) != len(REGISTRY_COLUMNS) or fields[0] not in REGISTRY_KINDS or fields[1] == "":
            raise RegistryError("%s: line %d is not a row of %s" % (path, number, "\\t".join(REGISTRY_COLUMNS)))
        rows.append(fields)
    return rows


def registry_entries(c):
    """What the knowledge base carries now, as registry (kind, id, anchor)
    triples: the header id first, then every question with its anchor."""
    out = [("header", c.info.id, "")]
    for ident, is_open, anchor in _signatures(c):
        out.append(("open" if is_open else "mc", ident, _anchor_key(anchor)))
    return out


def registry_diff(rows, c):
    """Compare a loaded knowledge base with the registry rows. Returns a
    dict: "header" (old, new) when the header id differs from the last one
    recorded, else None; "reused" the ids whose kind or anchor differs from
    their last row; "new" the entries the registry lacks; "retired" the
    recorded question ids the knowledge base no longer carries."""
    last = {}
    header = None
    for kind, ident, anchor, _ in rows:
        if kind == "header":
            header = ident
        else:
            last[ident] = (kind, anchor)
    out = {"header": None, "reused": [], "new": [], "retired": []}
    current = set()
    for entry in registry_entries(c):
        kind, ident, anchor = entry
        if kind == "header":
            if header is None:
                out["new"].append(entry)
            elif header != ident:
                out["header"] = (header, ident)
            continue
        current.add(ident)
        known = last.get(ident)
        if known is None:
            out["new"].append(entry)
        elif known != (kind, anchor):
            out["reused"].append(ident)
    out["retired"] = [ident for ident in last if ident not in current]
    return out


def compare_registry(registry_path, current_path):
    """The -registry lines: ID-CHANGED for the header id and ID-REUSED for a
    question id whose content differs from what the registry recorded for
    it, retired ids included."""
    cur = load(current_path, False)
    if cur.errors:
        return ["registry: skipped, the knowledge base must load without errors (current: %d errors)"
                % len(cur.errors)]
    try:
        rows = read_registry(registry_path)
    except RegistryError as err:
        return ["registry: skipped, %s" % err]
    diff = registry_diff(rows, cur)
    lines = []
    if diff["header"] is not None:
        lines.append("registry: ID-CHANGED header %s -> %s" % diff["header"])
    for ident in diff["reused"]:
        lines.append("registry: ID-REUSED %s" % ident)
    new_questions = [e for e in diff["new"] if e[0] != "header"]
    lines.append("id-registry: %d changed, %d reused, %d new, %d retired"
                 % (1 if diff["header"] else 0, len(diff["reused"]), len(new_questions), len(diff["retired"])))
    return lines


def _parse_bool(text):
    if text in ("1", "t", "T", "true", "TRUE", "True"):
        return True
    if text in ("0", "f", "F", "false", "FALSE", "False"):
        return False
    return None


def parse_args(args):
    """Go's flag package rules: flags before the path, one or two dashes,
    `-flag=value` allowed, `--` ends the flags. Returns None on wrong usage."""
    opts = {"strict": False, "layout": False, "previous": None, "registry": None}
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            i += 1
            break
        if not arg.startswith("-") or arg == "-":
            break
        name = arg[2:] if arg.startswith("--") else arg[1:]
        if name == "" or name.startswith("-") or name.startswith("="):
            return None
        value = None
        if "=" in name:
            name, value = name.split("=", 1)
        if name in ("strict", "layout"):
            if value is None:
                opts[name] = True
            else:
                parsed = _parse_bool(value)
                if parsed is None:
                    return None
                opts[name] = parsed
        elif name in ("previous", "registry"):
            if value is None:
                i += 1
                if i >= len(args):
                    return None
                value = args[i]
            opts[name] = value
        else:
            return None  # includes -h and -help
        i += 1
    rest = args[i:]
    if len(rest) != 1:
        return None
    opts["path"] = rest[0]
    return opts


def main(argv):
    opts = parse_args(argv)
    if opts is None:
        sys.stderr.write(USAGE + "\n")
        return 2
    c = load(opts["path"], opts["strict"])
    out = []
    for finding in c.warnings:
        out.append("WARNING: " + finding)
    for finding in c.errors:
        out.append("ERROR: " + finding)
    out.append("knowledge base %s: %d topics, %d concepts, %d questions, %d open questions"
               % (go_quote(c.info.id), len(c.topics), len(c.concepts), len(c.questions), len(c.open_questions)))
    out.append("errors: %d, warnings: %d" % (len(c.errors), len(c.warnings)))
    found = notices(c.info)
    out.append("notices: %d" % len(found))
    out.extend("NOTICE: " + n for n in found)
    if opts["previous"] is not None:
        out.extend(compare_previous(opts["previous"], opts["path"]))
    if opts["registry"] is not None:
        out.extend(compare_registry(opts["registry"], opts["path"]))
    if not c.errors and opts["layout"]:
        info = c.info
        out.append("layout root: %s" % info.root)
        out.append("layout topics: %s" % os.path.relpath(info.topics_dir, info.root))
        out.append("layout header: %s" % ("yes" if info.has_header else "no"))
    passed = not c.errors and not c.warnings
    out.append("verdict: %s" % ("pass" if passed else "fail"))
    # UTF-8 whatever the locale says; a file name that is not UTF-8 is
    # written back as the bytes it came from.
    data = ("\n".join(out) + "\n").encode("utf-8", "surrogateescape")
    sys.stdout.flush()
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    if c.errors:
        sys.stderr.write("kbcheck: the knowledge base has %d error(s) and cannot be opened\n" % len(c.errors))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
