"""Tests for the skills' pre-approved tools.

Both skills read untrusted sources (fetched pages, documents), so their
`allowed-tools` must not pre-approve a program that runs arbitrary code or
writes anywhere: no `python3` beyond the two bundled scripts, no `pandoc`.
And every bundled-script command a skill tells the model to run must match
one of its rules, or an unattended run stops at a permission prompt.

The matching below follows Claude Code's Bash rules as measured with
`claude -p` (release 2.1): `${CLAUDE_PLUGIN_ROOT}` is substituted in the rule
and in the skill text alike, a rule `X *` or `X:*` matches the command `X`
followed by anything, and the match is on the command text, so a quoted
path needs a rule with the same quotes.
"""

import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SKILLS = ("create-kb", "update-kb")
PLUGIN_ROOT = "/opt/plugins/lmtutor"  # any path: both sides are substituted alike
_ENTRY = re.compile(r'\s*("(?:[^"\\]|\\.)*"|[^,\]]+)\s*(?:,|$)')


def read_skill(name):
    with open(os.path.join(REPO, "skills", name, "SKILL.md"), encoding="utf-8") as handle:
        text = handle.read()
    front, body = text.split("\n---\n", 1)
    return front, body


def allowed_tools(front):
    line = re.search(r"^allowed-tools: \[(.*)\]$", front, re.M).group(1)
    out = []
    for match in _ENTRY.finditer(line):
        item = match.group(1).strip()
        if item:
            out.append(json.loads(item) if item.startswith('"') else item)
    return out


def bash_rules(tools):
    return [t[len("Bash("):-1].replace("${CLAUDE_PLUGIN_ROOT}", PLUGIN_ROOT)
            for t in tools if t.startswith("Bash(")]


def matches(rule, command):
    for suffix in (":*", " *"):
        if rule.endswith(suffix):
            prefix = rule[:-len(suffix)]
            return command == prefix or command.startswith(prefix + " ")
    return command == rule


def python_commands(body):
    """Every python3 command line in the skill's code blocks."""
    out, inside = [], False
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("```"):
            inside = not inside
        elif inside and line.startswith("python3"):
            out.append(line.replace("${CLAUDE_PLUGIN_ROOT}", PLUGIN_ROOT))
    return out


class SkillPermissions(unittest.TestCase):
    def test_no_broad_grant(self):
        for name in SKILLS:
            rules = bash_rules(allowed_tools(read_skill(name)[0]))
            for rule in rules:
                program = rule.split()[0].split(":")[0]
                self.assertNotEqual(program, "pandoc", (name, rule))
                if program.startswith("python"):
                    self.assertRegex(rule, r'^python3 -I "?%s/scripts/(kbcheck|kbwork)\.py"? \*$'
                                     % re.escape(PLUGIN_ROOT), (name, rule))

    def test_python_reaches_only_the_bundled_scripts(self):
        for name in SKILLS:
            rules = bash_rules(allowed_tools(read_skill(name)[0]))
            for command in ('python3 -I -c "import shutil"', "python3 -c pass", "python3 evil.py",
                            "python3 -I %s/scripts/../../evil.py" % PLUGIN_ROOT[:-len("/lmtutor")]):
                self.assertFalse(any(matches(r, command) for r in rules), (name, command))

    def test_every_script_command_of_a_skill_is_pre_approved(self):
        for name in SKILLS:
            front, body = read_skill(name)
            rules = bash_rules(allowed_tools(front))
            commands = python_commands(body)
            self.assertTrue(commands, name)
            for command in commands:
                self.assertTrue(any(matches(r, command) for r in rules), (name, command))
                # The unquoted spelling a model may use is covered as well.
                self.assertTrue(any(matches(r, command.replace('"%s' % PLUGIN_ROOT, PLUGIN_ROOT, 1)
                                                    .replace('.py"', ".py", 1)) for r in rules), (name, command))

    def test_update_kb_needs_no_copy_or_diff_tool(self):
        rules = bash_rules(allowed_tools(read_skill("update-kb")[0]))
        for program in ("cp", "ditto", "diff", "mv", "rm"):
            self.assertFalse(any(r.split()[0].split(":")[0] == program for r in rules), program)


if __name__ == "__main__":
    unittest.main()
