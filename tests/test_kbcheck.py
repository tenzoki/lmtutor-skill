"""Unit tests for scripts/kbcheck.py.

One test per fixture case in kbfixtures.CASES, each run in -strict and in
default mode. The script runs as a subprocess, exactly as the skills call
it; the frame lines are parsed and compared with the expectation, which is
derived from lmtutor's Go source, never from this script's output. No
network and no lmtutor needed.
"""

import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kbfixtures  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(REPO, "scripts", "kbcheck.py")


def run_kbcheck(*args):
    proc = subprocess.run([sys.executable, "-I", SCRIPT] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode, proc.stdout.decode("utf-8", "surrogateescape"), proc.stderr.decode("utf-8", "replace")


class KbcheckCases(unittest.TestCase):
    maxDiff = None

    def check_case(self, case):
        with tempfile.TemporaryDirectory() as dest:
            path = kbfixtures.build(case, dest)
            previous = kbfixtures.build_previous(case, dest) if case.id_stability is not None else None
            for mode in ("strict", "default"):
                want = dict(case.expect[mode])
                if callable(want["id"]):
                    want["id"] = want["id"](path)
                args = (["-strict"] if mode == "strict" else []) + ["-layout"]
                if previous is not None:
                    args += ["-previous", previous]
                code, out, err = run_kbcheck(*(args + [path]))
                frame = kbfixtures.parse_frame(out)
                got = {key: frame.get(key) for key in want if key != "exit"}
                got["exit"] = code
                self.assertEqual(got, want, "%s, %s mode\n%s%s" % (case.name, mode, out, err))
                # Notices are advice: they never fail the verdict.
                passed = want["errors"] == 0 and want["warnings"] == 0
                self.assertEqual(frame["lines"].get("verdict"), "pass" if passed else "fail", out)
                self.assertTrue(out.rstrip("\n").splitlines()[-1].startswith("verdict: "), out)
                if want["errors"] == 0:
                    self.assertIn("layout topics", frame["lines"], out)
                    self.assertIn(frame["lines"].get("layout header"), ("yes", "no"), out)
                else:
                    self.assertNotIn("layout root", frame["lines"], out)
                if case.id_stability is not None:
                    self.assertEqual(frame.get("id_stability"), case.id_stability, out)


def _make_test(case):
    def test(self):
        self.check_case(case)
    test.__doc__ = "case %s" % case.name
    return test


for _case in kbfixtures.CASES:
    setattr(KbcheckCases, "test_case_" + _case.name.replace("-", "_").replace(".", "_"), _make_test(_case))


class KbcheckUsage(unittest.TestCase):
    def test_no_arguments_is_usage_error(self):
        code, out, err = run_kbcheck()
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("usage: "), err)

    def test_two_paths_is_usage_error(self):
        self.assertEqual(run_kbcheck("a", "b")[0], 2)

    def test_unknown_flag_is_usage_error(self):
        self.assertEqual(run_kbcheck("-fast", "a")[0], 2)

    def test_flag_after_path_is_usage_error(self):
        # Go's flag package stops at the first non-flag argument.
        self.assertEqual(run_kbcheck("a", "-strict")[0], 2)

    def test_double_dash_aliases(self):
        case = kbfixtures.CASES_BY_NAME["related-unknown"]
        with tempfile.TemporaryDirectory() as dest:
            path = kbfixtures.build(case, dest)
            self.assertEqual(run_kbcheck("--strict", "--layout", path)[0], 1)
            self.assertEqual(run_kbcheck("-strict=false", path)[0], 0)

    def test_missing_path_is_an_error_not_usage(self):
        with tempfile.TemporaryDirectory() as dest:
            code, out, _ = run_kbcheck(os.path.join(dest, "absent"))
            frame = kbfixtures.parse_frame(out)
            self.assertEqual((code, frame["errors"], frame["id"]), (1, 1, ""))

    def test_previous_skipped_when_current_has_errors(self):
        case = kbfixtures.CASES_BY_NAME["one-option"]
        with tempfile.TemporaryDirectory() as dest:
            path = kbfixtures.build(case, dest)
            previous = kbfixtures.build_previous(case, dest)
            code, out, _ = run_kbcheck("-previous", previous, path)
            self.assertEqual(code, 1)
            self.assertIn("previous: skipped", out)
            self.assertNotIn("id-stability:", out)


if __name__ == "__main__":
    unittest.main()
