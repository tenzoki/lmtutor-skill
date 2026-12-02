#!/usr/bin/env python3
"""The work-folder steps of /lmtutor:create-kb and /lmtutor:update-kb.

The skills pre-approve exactly this script and kbcheck.py, and no other
Python, so every file operation they need beyond writing the knowledge base
lives here. Both commands write only below <dir>/kb-work/ and never
overwrite or delete anything.

Usage:
  python3 -I kbwork.py snapshot <dir>
  python3 -I kbwork.py register [-accept <question id>]... [-accept-header] <dir>

<dir> is the working folder that holds kb/ and kb-work/. It must be the
current directory, so that a command cannot be pointed at another place.

snapshot copies <dir>/kb to <dir>/kb-work/snapshots/<YYMMDD-HHMM>/kb (with
-2, -3 ... appended to the stamp when that folder exists), checks that the
copy holds the same files with the same bytes, and prints
`snapshot: <path of the copy>`.

register records every id the knowledge base carries in
<dir>/kb-work/ids.tsv (format: kbcheck.py, "The id registry"). When the file
does not exist yet, it is first seeded from every snapshot under
kb-work/snapshots/, oldest first, so ids retired before the registry existed
are known too. It refuses, and writes nothing, when the knowledge base has
errors or when a recorded id now carries other content (ID-REUSED) or the
header id differs from the recorded one (ID-CHANGED); -accept <id> and
-accept-header record such a change the user has confirmed. Last line:
`register: <path>: <n> row(s) added, <n> in all`, or on refusal
`register: refused, <reason>` after the ID-REUSED / ID-CHANGED lines.

Exit status: 0 done, 1 refused, 2 wrong usage.

Python standard library only, Python >= 3.8.
"""

import filecmp
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kbcheck  # noqa: E402

USAGE = ("usage: kbwork.py snapshot <dir>\n"
         "       kbwork.py register [-accept <question id>]... [-accept-header] <dir>")

KB = "kb"
WORK = "kb-work"
SNAPSHOTS = "snapshots"
REGISTRY = "ids.tsv"


class Refused(Exception):
    pass


def work_root(directory):
    """The working folder, checked: the current directory, holding kb/,
    with a kb-work/ that is no link to somewhere else."""
    root = os.path.realpath(directory)
    if root != os.path.realpath(os.getcwd()):
        raise Refused("%s is not the current directory; run this from the folder that holds kb/" % directory)
    if not os.path.isdir(os.path.join(root, KB)):
        raise Refused("%s holds no kb/ folder" % root)
    return root


def work_dir(root, *parts):
    """root/kb-work/<parts>, created as needed. Refused when any part
    exists as a symbolic link or as something other than a folder, so the
    path cannot lead out of root."""
    path = root
    for part in (WORK,) + parts:
        path = os.path.join(path, part)
        if os.path.islink(path) or (os.path.exists(path) and not os.path.isdir(path)):
            raise Refused("%s must be a plain folder" % path)
        if not os.path.exists(path):
            os.mkdir(path)
    return path


def _same_tree(a, b):
    cmp = filecmp.dircmp(a, b)
    if cmp.left_only or cmp.right_only or cmp.funny_files:
        return False
    _, mismatch, errors = filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)
    if mismatch or errors:
        return False
    return all(_same_tree(os.path.join(a, d), os.path.join(b, d)) for d in cmp.common_dirs)


def snapshot(root, out):
    snapshots = work_dir(root, SNAPSHOTS)
    stamp = time.strftime("%y%m%d-%H%M")
    for n in range(1, 100):
        target = os.path.join(snapshots, stamp if n == 1 else "%s-%d" % (stamp, n))
        try:
            os.mkdir(target)  # fails when it exists: a snapshot is never overwritten
            break
        except FileExistsError:
            continue
    else:
        raise Refused("no free snapshot folder for the stamp %s" % stamp)
    copy = os.path.join(target, KB)
    shutil.copytree(os.path.join(root, KB), copy)
    if not _same_tree(os.path.join(root, KB), copy):
        raise Refused("the copy at %s differs from kb/; do not use it" % copy)
    out.append("snapshot: %s" % copy)


def _loadable(path):
    c = kbcheck.load(path, False)
    return c if not c.errors else None


def _row(entry, today):
    kind, ident, anchor = entry
    if any(ch in ident for ch in "\t\r\n"):
        raise Refused("the id %r holds a tab or line break and cannot be recorded" % ident)
    return (kind, ident, anchor, today)


def _seed(root, today, out):
    """Rows from every loadable snapshot, oldest first. A change between
    snapshots is history that happened without a registry: it is recorded
    as such and named, not refused."""
    rows = []
    directory = os.path.join(root, WORK, SNAPSHOTS)
    names = sorted(os.listdir(directory)) if os.path.isdir(directory) else []
    for name in names:
        path = os.path.join(directory, name, KB)
        if not os.path.isdir(path):
            continue
        c = _loadable(path)
        if c is None:
            out.append("register: snapshot %s not read, it has errors" % name)
            continue
        diff = kbcheck.registry_diff(rows, c)
        for ident in diff["reused"]:
            out.append("register: note: %s carried other content before snapshot %s" % (ident, name))
        changed = set(diff["reused"])
        for entry in kbcheck.registry_entries(c):
            kind, ident, _ = entry
            if kind == "header":
                # A headerless id derives from the path, and a snapshot lies
                # elsewhere: only a written header id is history.
                if c.info.has_header and (diff["header"] is not None or entry in diff["new"]):
                    rows.append(_row(entry, today))
            elif ident in changed or entry in diff["new"]:
                rows.append(_row(entry, today))
    return rows


def _write_rows(path, rows, create):
    with open(path, "a" if not create else "x", encoding="utf-8", newline="\n") as handle:
        if create:
            handle.write("\t".join(kbcheck.REGISTRY_COLUMNS) + "\n")
        for row in rows:
            handle.write("\t".join(row) + "\n")


def register(root, accept, accept_header, out):
    today = time.strftime("%Y-%m-%d")
    c = _loadable(os.path.join(root, KB))
    if c is None:
        raise Refused("the knowledge base has errors; fix them, then register")
    path = os.path.join(work_dir(root), REGISTRY)
    create = not os.path.exists(path)
    if create:
        recorded, fresh = [], _seed(root, today, out)
    else:
        try:
            recorded, fresh = kbcheck.read_registry(path), []
        except kbcheck.RegistryError as err:
            raise Refused(str(err))
    diff = kbcheck.registry_diff(recorded + fresh, c)
    if diff["header"] is not None and not accept_header:
        out.append("register: ID-CHANGED header %s -> %s" % diff["header"])
    out.extend("register: ID-REUSED %s" % ident for ident in diff["reused"] if ident not in accept)
    if any(line.startswith(("register: ID-CHANGED", "register: ID-REUSED")) for line in out):
        raise Refused("nothing written: a recorded id would carry other content. Give the question a "
                      "new id, or pass -accept <id> (-accept-header for the header) only when the user "
                      "confirmed the change")
    for entry in kbcheck.registry_entries(c):
        kind, ident, _ = entry
        if (kind == "header" and diff["header"] is not None) or ident in diff["reused"] or entry in diff["new"]:
            fresh.append(_row(entry, today))
    _write_rows(path, fresh, create)
    out.append("register: %s: %d row(s) added, %d in all" % (path, len(fresh), len(recorded) + len(fresh)))
    return out


def parse_args(args):
    if not args or args[0] not in ("snapshot", "register"):
        return None
    command, rest = args[0], args[1:]
    accept, accept_header = set(), False
    while command == "register" and rest and rest[0].startswith("-"):
        if rest[0] == "-accept-header":
            accept_header = True
            rest = rest[1:]
        elif rest[0] == "-accept" and len(rest) > 1:
            accept.add(rest[1])
            rest = rest[2:]
        else:
            return None
    if len(rest) != 1:
        return None
    return command, rest[0], accept, accept_header


def main(argv):
    parsed = parse_args(argv)
    if parsed is None:
        sys.stderr.write(USAGE + "\n")
        return 2
    command, directory, accept, accept_header = parsed
    out = []
    try:
        root = work_root(directory)
        if command == "snapshot":
            snapshot(root, out)
        else:
            register(root, accept, accept_header, out)
    except Refused as err:
        out.append("%s: refused, %s" % (command, err))
        code = 1
    else:
        code = 0
    sys.stdout.write("\n".join(out) + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
