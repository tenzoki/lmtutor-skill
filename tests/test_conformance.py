"""Conformance of scripts/kbcheck.py with the real `lmtutor check`.

Runs both tools over every fixture case of kbfixtures.CASES and over every
extra knowledge base configured on this machine, in `-strict -layout` and in
default mode, and compares: exit status, the `errors: N, warnings: N` line,
the `knowledge base "...": ...` line, and for a knowledge base without errors
the `layout topics` and `layout header` lines and the `layout root` after
realpath.

The binary comes from LMTUTOR_BIN, else `lmtutor` on PATH; without either,
every test here is skipped. Extra knowledge bases come from
LMTUTOR_CONFORMANCE_KBS (os.pathsep-separated), else from the lines of
tests/conformance.local (gitignored, never committed; blank lines and lines
starting with # are skipped). Extra knowledge bases are read in place:
nothing is copied or written, and a mismatch prints only frame lines.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kbfixtures  # noqa: E402
from test_kbcheck import SCRIPT  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL_LIST = os.path.join(HERE, "conformance.local")


def find_binary():
    configured = os.environ.get("LMTUTOR_BIN", "")
    if configured:
        return configured if os.access(configured, os.X_OK) else None
    return shutil.which("lmtutor")


def extra_kbs():
    configured = os.environ.get("LMTUTOR_CONFORMANCE_KBS", "")
    if configured:
        return [p for p in configured.split(os.pathsep) if p.strip()]
    try:
        with open(LOCAL_LIST, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return []
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


BINARY = find_binary()
SKIP_REASON = ("no lmtutor binary: set LMTUTOR_BIN to an executable lmtutor, "
               "or put lmtutor on PATH")


def run(command):
    proc = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode, proc.stdout.decode("utf-8", "surrogateescape")


def frames(path, strict):
    flags = (["-strict"] if strict else []) + ["-layout"]
    lm_code, lm_out = run([BINARY, "check"] + flags + [path])
    kb_code, kb_out = run([sys.executable, "-I", SCRIPT] + flags + [path])
    return (lm_code, kbfixtures.parse_frame(lm_out)), (kb_code, kbfixtures.parse_frame(kb_out))


def comparable(code, frame):
    """What both tools must agree on."""
    lines = frame["lines"]
    out = {
        "exit": code,
        "counts_line": frame.get("counts_line"),
        "summary_line": frame.get("summary_line"),
    }
    if frame.get("errors") == 0:
        root = lines.get("layout root")
        out["layout root"] = os.path.realpath(root) if root else None
        out["layout topics"] = lines.get("layout topics")
        out["layout header"] = lines.get("layout header")
    return out


@unittest.skipIf(BINARY is None, SKIP_REASON)
class ConformanceCases(unittest.TestCase):
    maxDiff = None

    def compare(self, path, label):
        for strict in (True, False):
            (lm_code, lm), (kb_code, kb) = frames(path, strict)
            mode = "strict" if strict else "default"
            self.assertIsNotNone(lm.get("counts_line"), "%s, %s: lmtutor printed no summary" % (label, mode))
            self.assertEqual(comparable(kb_code, kb), comparable(lm_code, lm),
                             "%s, %s mode: kbcheck (first) and lmtutor (second) disagree" % (label, mode))

    def compare_case(self, case):
        with tempfile.TemporaryDirectory() as dest:
            self.compare(kbfixtures.build(case, dest), "case " + case.name)

    def test_extra_knowledge_bases(self):
        paths = extra_kbs()
        if not paths:
            self.skipTest("no extra knowledge bases configured "
                          "(LMTUTOR_CONFORMANCE_KBS or tests/conformance.local)")
        for number, path in enumerate(paths, 1):
            with self.subTest(extra=number):
                if not os.path.isdir(path):
                    self.skipTest("extra knowledge base %d does not exist: %s" % (number, path))
                self.compare(path, "extra knowledge base %d" % number)


def _make_test(case):
    def test(self):
        self.compare_case(case)
    test.__doc__ = "conformance %s" % case.name
    return test


for _case in kbfixtures.CASES:
    setattr(ConformanceCases, "test_case_" + _case.name.replace("-", "_").replace(".", "_"), _make_test(_case))


if __name__ == "__main__":
    unittest.main()
