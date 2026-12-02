"""Unit tests for scripts/kbwork.py and kbcheck.py's -registry comparison.

The id registry (kb-work/ids.tsv) keeps every id a knowledge base ever
carried, so an id retired in an earlier update cannot come back with other
content unnoticed. These tests run both scripts as subprocesses, the way the
skills call them, over versions of the invented fixture knowledge base.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kbfixtures  # noqa: E402
from test_kbcheck import REPO, run_kbcheck  # noqa: E402

KBWORK = os.path.join(REPO, "scripts", "kbwork.py")


def run_kbwork(cwd, *args):
    proc = subprocess.run([sys.executable, "-I", KBWORK] + list(args), cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")


def with_q2(files):
    kbfixtures._add_question_q2(files)


def q2_retired(files):
    pass  # the base: vinegar-q2 is gone


def q2_reused(files):
    kbfixtures._concept(files, "vinegar")["questions"].append(
        kbfixtures._mc("vinegar-q2", "Which acid is not in vinegar?", "Citric acid",
                       ["Acetic acid", "Water", "Ethanol"]))


def write_kb(root, mutate):
    """Replace root/kb by the base knowledge base changed by mutate."""
    kb = os.path.join(root, "kb")
    shutil.rmtree(kb, ignore_errors=True)
    files = kbfixtures.base_files()
    mutate(files)
    kbfixtures.write_files(files, kb)
    return kb


def registry_lines(out):
    return [line for line in out.splitlines() if line.startswith(("registry:", "id-registry:"))]


class RetiredIdReuse(unittest.TestCase):
    """Issue: a question id removed in one update and reused in a later one
    passed every gate, because -previous sees only the last snapshot."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.registry = os.path.join(self.root, "kb-work", "ids.tsv")

    def tearDown(self):
        self.tmp.cleanup()

    def update(self, mutate):
        """One update-kb run: snapshot and register before, then the edit."""
        code, out, _ = run_kbwork(self.root, "snapshot", self.root)
        self.assertEqual(code, 0, out)
        snapshot = out.strip().split("snapshot: ", 1)[1]
        code, out, _ = run_kbwork(self.root, "register", self.root)
        self.assertEqual(code, 0, out)
        return snapshot, write_kb(self.root, mutate)

    def test_reuse_of_an_id_retired_in_an_earlier_run_is_caught(self):
        kb = write_kb(self.root, with_q2)
        self.assertEqual(run_kbwork(self.root, "register", self.root)[0], 0)  # create-kb's last step
        self.update(q2_retired)  # run A removes vinegar-q2
        self.assertEqual(run_kbwork(self.root, "register", self.root)[0], 0)
        snapshot, kb = self.update(q2_reused)  # run B takes vinegar-q2 again

        # The pairwise comparison cannot see it: vinegar-q2 is not in run B's snapshot.
        _, out, _ = run_kbcheck("-strict", "-previous", snapshot, kb)
        self.assertEqual(kbfixtures.parse_frame(out)["id_stability"], (0, 0, 0), out)

        code, out, _ = run_kbcheck("-strict", "-previous", snapshot, "-registry", self.registry, kb)
        self.assertEqual(code, 0, out)  # the exit status stays lmtutor's
        self.assertEqual(registry_lines(out), ["registry: ID-REUSED vinegar-q2",
                                               "id-registry: 0 changed, 1 reused, 0 new, 0 retired"], out)

        with open(self.registry, encoding="utf-8") as handle:
            before = handle.read()
        code, out, _ = run_kbwork(self.root, "register", self.root)
        self.assertEqual(code, 1, out)
        self.assertIn("register: ID-REUSED vinegar-q2", out)
        with open(self.registry, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), before, "a refused register must write nothing")

        # Only a change the user confirmed is recorded, and then it is known.
        code, out, _ = run_kbwork(self.root, "register", "-accept", "vinegar-q2", self.root)
        self.assertEqual(code, 0, out)
        _, out, _ = run_kbcheck("-registry", self.registry, kb)
        self.assertEqual(registry_lines(out), ["id-registry: 0 changed, 0 reused, 0 new, 0 retired"], out)

    def test_registry_is_seeded_from_snapshots_taken_before_it_existed(self):
        # Two update runs of release 0.1.0 left snapshots but no registry.
        snapshots = os.path.join(self.root, "kb-work", "snapshots")
        files = kbfixtures.base_files()
        with_q2(files)
        kbfixtures.write_files(files, os.path.join(snapshots, "261101-0900", "kb"))
        kbfixtures.write_files(kbfixtures.base_files(), os.path.join(snapshots, "261115-0900", "kb"))
        kb = write_kb(self.root, q2_reused)
        code, out, _ = run_kbwork(self.root, "register", self.root)
        self.assertEqual(code, 1, out)
        self.assertIn("register: ID-REUSED vinegar-q2", out)
        self.assertFalse(os.path.exists(self.registry), out)

        write_kb(self.root, q2_retired)
        code, out, _ = run_kbwork(self.root, "register", self.root)
        self.assertEqual(code, 0, out)
        kb = write_kb(self.root, q2_reused)
        _, out, _ = run_kbcheck("-registry", self.registry, kb)
        self.assertIn("registry: ID-REUSED vinegar-q2", out)

    def test_switch_between_multiple_choice_and_open_is_reuse(self):
        write_kb(self.root, lambda files: None)
        self.assertEqual(run_kbwork(self.root, "register", self.root)[0], 0)
        kb = write_kb(self.root, kbfixtures._mc_to_open)  # also adds vinegar-q2
        _, out, _ = run_kbcheck("-registry", self.registry, kb)
        self.assertEqual(registry_lines(out), ["registry: ID-REUSED vinegar-q1",
                                               "id-registry: 0 changed, 1 reused, 1 new, 0 retired"], out)

    def test_new_and_retired_ids_are_counted_not_flagged(self):
        write_kb(self.root, with_q2)
        self.assertEqual(run_kbwork(self.root, "register", self.root)[0], 0)
        kb = write_kb(self.root, kbfixtures._clean_update)  # q2 gone, caramelisation-o2 new
        _, out, _ = run_kbcheck("-registry", self.registry, kb)
        self.assertEqual(registry_lines(out), ["id-registry: 0 changed, 0 reused, 1 new, 1 retired"], out)

    def test_registry_problems_skip_the_comparison_and_keep_the_exit_status(self):
        kb = write_kb(self.root, lambda files: None)
        code, out, _ = run_kbcheck("-registry", self.registry, kb)
        self.assertEqual(code, 0)
        self.assertTrue(registry_lines(out)[0].startswith("registry: skipped, cannot read"), out)
        os.makedirs(os.path.dirname(self.registry))
        with open(self.registry, "w", encoding="utf-8") as handle:
            handle.write("id\tanchor\n")
        code, out, _ = run_kbcheck("-registry", self.registry, kb)
        self.assertEqual(code, 0)
        self.assertNotIn("id-registry:", out)
        self.assertIn("registry: skipped", out)


class HeaderlessIds(unittest.TestCase):
    """Issue: a headerless knowledge base derives its id from its path, so
    every snapshot reported ID-CHANGED and update-kb could not finish."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.registry = os.path.join(self.root, "kb-work", "ids.tsv")

    def tearDown(self):
        self.tmp.cleanup()

    def test_snapshot_comparison_does_not_compare_derived_ids(self):
        kb = write_kb(self.root, kbfixtures._headerless)
        code, out, _ = run_kbwork(self.root, "snapshot", self.root)
        snapshot = out.strip().split("snapshot: ", 1)[1]
        _, out, _ = run_kbcheck("-strict", "-previous", snapshot, kb)
        self.assertNotIn("ID-CHANGED", out)
        self.assertIn("previous: header id not compared, both knowledge bases are headerless", out)
        self.assertEqual(kbfixtures.parse_frame(out)["id_stability"], (0, 0, 0), out)

    def test_adding_a_header_is_still_an_id_change(self):
        kb = write_kb(self.root, kbfixtures._headerless)
        code, out, _ = run_kbwork(self.root, "snapshot", self.root)
        snapshot = out.strip().split("snapshot: ", 1)[1]
        self.assertEqual(run_kbwork(self.root, "register", self.root)[0], 0)
        kb = write_kb(self.root, lambda files: None)  # the same topics, now with a header
        _, out, _ = run_kbcheck("-previous", snapshot, "-registry", self.registry, kb)
        self.assertIn("previous: ID-CHANGED header lokal-", out)
        self.assertIn("registry: ID-CHANGED header lokal-", out)
        self.assertIn("-> kitchen-chemistry", out)

    def test_registry_checks_the_derived_id_in_place(self):
        kb = write_kb(self.root, kbfixtures._headerless)
        self.assertEqual(run_kbwork(self.root, "register", self.root)[0], 0)
        _, out, _ = run_kbcheck("-registry", self.registry, kb)
        self.assertEqual(registry_lines(out), ["id-registry: 0 changed, 0 reused, 0 new, 0 retired"], out)


class Snapshot(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        write_kb(self.root, lambda files: None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_snapshot_copies_and_never_overwrites(self):
        first = run_kbwork(self.root, "snapshot", self.root)
        second = run_kbwork(self.root, "snapshot", self.root)
        self.assertEqual((first[0], second[0]), (0, 0), first[1] + second[1])
        a = first[1].strip().split("snapshot: ", 1)[1]
        b = second[1].strip().split("snapshot: ", 1)[1]
        self.assertNotEqual(a, b)
        for path in (a, b):
            self.assertTrue(path.startswith(os.path.join(self.root, "kb-work", "snapshots") + os.sep), path)
            _, out, _ = run_kbcheck("-strict", path)
            self.assertIn("verdict: pass", out)

    def test_refuses_a_directory_other_than_the_current_one(self):
        with tempfile.TemporaryDirectory() as elsewhere:
            for command in ("snapshot", "register"):
                code, out, _ = run_kbwork(elsewhere, command, self.root)
                self.assertEqual(code, 1, out)
                self.assertIn("is not the current directory", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, "kb-work")))

    def test_refuses_a_kb_work_link_that_leads_elsewhere(self):
        with tempfile.TemporaryDirectory() as elsewhere:
            os.symlink(elsewhere, os.path.join(self.root, "kb-work"))
            code, out, _ = run_kbwork(self.root, "snapshot", self.root)
            self.assertEqual(code, 1, out)
            self.assertIn("must be a plain folder", out)
            self.assertEqual(os.listdir(elsewhere), [])

    def test_usage(self):
        for args in ((), ("copy", self.root), ("snapshot",), ("register", "-accept", self.root),
                     ("snapshot", "-accept-header", self.root)):
            self.assertEqual(run_kbwork(self.root, *args)[0], 2, args)


if __name__ == "__main__":
    unittest.main()
