"""Tests for the agentic-pipeline agy plugin content (task 0007). Run: python3 -m unittest discover -s tests

Checks file structure and content only; the end-to-end agy runs are manual.
The rules file name is not fixed (rules/AGENTS.md or rules/orchestrator.md): any rules/*.md is accepted.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "gemini" / "plugins" / "agentic-pipeline"
SHARED = ROOT / "shared" / "pipeline"
CLAUDE = ROOT / "claude" / "skills"
SKILLS = ["design", "new-task", "run-task", "handoff"]


def read(p):
    return p.read_text() if p.is_file() else ""


def plugin_skill(name):
    return read(PLUGIN / "skills" / name / "SKILL.md")


def claude_resolved(name):
    """Claude skill text plus any shared/pipeline body it points to."""
    text = read(CLAUDE / name / "SKILL.md")
    extra = "".join(read(p) for p in sorted(SHARED.glob("*")) if p.is_file() and p.stem in text) if SHARED.is_dir() else ""
    return text + extra


class PluginStructure(unittest.TestCase):
    def test_ac1_plugin_skills_exist_with_frontmatter(self):
        for n in SKILLS:
            t = plugin_skill(n)
            self.assertTrue(t, f"missing plugin skill {n}")
            self.assertRegex(t, rf"(?s)\A---\n.*?name:\s*{re.escape(n)}\b.*?description:.*?\n---", n)

    def test_ac1_plugin_manifest_and_rules(self):
        self.assertTrue((PLUGIN / "plugin.json").is_file())
        self.assertTrue(list((PLUGIN / "rules").glob("*.md")), "no rules/*.md")

    def test_ac1_shared_paths_match_claude_skills(self):
        # design/new-task/handoff produce and consume the same files as the Claude skills.
        for n, needles in {
            "design": ["specs/<slug>/design.md", "check_task.py", "status: approved"],
            "new-task": ["tasks/<id>-<slug>.md", "check_task.py", "templates/task.md"],
            "handoff": ["tasks/", "HANDOFF.md", "## Handoff"],
            "run-task": ["tasks/"],
        }.items():
            t = plugin_skill(n)
            for s in needles:
                self.assertIn(s, t, f"{n} lacks {s}")

    def test_ac1_templates_use_absolute_workspace_path(self):
        for n in ("design", "new-task"):
            self.assertRegex(plugin_skill(n), r"/shared/templates/(design|task)\.md", n)

    def test_ac1_no_claude_home_paths(self):
        for n in SKILLS:
            self.assertNotIn("~/.claude/", plugin_skill(n), n)
        for p in (PLUGIN / "rules").glob("*.md"):
            self.assertNotIn("~/.claude/", read(p), p.name)
        if SHARED.is_dir():
            for p in SHARED.glob("*"):
                self.assertNotIn("~/.claude/", read(p), p.name)


class AgyRunTask(unittest.TestCase):
    def setUp(self):
        self.t = plugin_skill("run-task")

    def test_ac2_uses_invoke_subagent_with_inherit_workspace(self):
        self.assertIn("invoke_subagent", self.t)
        self.assertIn("TypeName", self.t)
        self.assertIn('Workspace: "inherit"', self.t)
        for role in ("tester", "writer", "reviewer"):
            self.assertIn(role, self.t)

    def test_ac2_names_task_path_and_worktree(self):
        self.assertIn("worktree", self.t)
        self.assertRegex(self.t, r"absolute")

    def test_ac2_claude_delegate_only_for_claude_models(self):
        self.assertIn("claude-delegate.sh", self.t)
        # Every line naming the script must also tie it to a Claude model value.
        lines = [l for l in self.t.splitlines() if "claude-delegate.sh" in l]
        self.assertTrue(lines)
        self.assertTrue(any(re.search(r"(?i)claude|sonnet|opus|haiku", l) for l in lines))
        self.assertRegex(self.t, r"(?is)(only|when|if)[^.\n]*(claude|sonnet|opus|haiku)[^.\n]*(writer|reviewer)"
                         r"|(writer|reviewer)[^.\n]*(claude|sonnet|opus|haiku)")

    def test_0007_ladder_flash_pro_inherit(self):
        t = self.t
        self.assertRegex(t, r"agy-pro[^\n]*`?writer-pro`?[^\n]*|agy-pro[^\n]*`?reviewer-pro`?")
        self.assertIn("writer-pro", t)
        self.assertIn("reviewer-pro", t)
        # agy-pro must no longer map to the inherit agents; inherit comes after pro.
        pro_line = next(l for l in t.splitlines() if l.lstrip("- ").startswith("`agy-pro`"))
        self.assertIn("-pro", pro_line)
        self.assertNotIn("inherit", pro_line)
        self.assertRegex(t, r"(?is)agy-pro[^.\n]*(then|to)[^.\n]*inherit")

    def test_0007_ac8_commit_discipline(self):
        t = self.t
        self.assertRegex(t, r"(?i)(do not|don't|never|must not)[^.\n]*commit")
        self.assertRegex(t, r"(?i)commit[^.\n]*(after (each|every) step|each step)|after (each|every) step[^.\n]*commit")
        self.assertRegex(t, r"(?is)ready-for-human[^.\n]*(uncommitted|clean|dirty)|(uncommitted|dirty)[^.\n]*ready-for-human")
        self.assertRegex(t, r"(?i)read-only[^.\n]*\.git|\.git[^.\n]*read-only")
        self.assertRegex(t, r"(?i)delegate[^.\n]*commit|commit[^.\n]*delegate")
        self.assertRegex(t, r"(?i)\blog")

    def test_0007_review_commits_section_delegate_conditional(self):
        m = re.search(r"(?s)## Commits\n(.*?)(\n## |\Z)", self.t)
        self.assertTrue(m, "no Commits section")
        c = m.group(1)
        self.assertRegex(c, r"(?i)agy-delegate\.sh[^.\n]*(start|launch|run)|(start|launch)[^.\n]*agy-delegate\.sh")
        self.assertRegex(c, r"(?i)(tell|report|warn|inform|say)[^.\n]*user[^.\n]*uncommitted|uncommitted[^.\n]*(tell|report|warn|inform)[^.\n]*user")

    def test_ac2_escalation_ladder(self):
        for s in ("agy-flash", "agy-pro", "inherit", "ESCALATE", "opus"):
            self.assertIn(s, self.t)


class AgyNewTask(unittest.TestCase):
    def test_ac3_defaults_agy_models(self):
        t = plugin_skill("new-task")
        self.assertRegex(t, r"writer:\s*`?agy-flash")
        self.assertRegex(t, r"reviewer:\s*`?agy-flash")

    def test_ac3_claude_values_only_on_request(self):
        t = plugin_skill("new-task")
        self.assertRegex(t, r"(?i)only (when|if) the user (asks|requests|names)[^.\n]*claude|claude[^.\n]*only (when|if) the user (asks|requests)")
        # Claude-skill defaults must not leak in as the default.
        self.assertNotRegex(t, r"writer:\s*`?claude-sonnet`?\s*(by default|\()")


class ClaudeSkillsUnchanged(unittest.TestCase):
    def test_ac4_claude_skills_still_resolve_same_content(self):
        needs = {
            "design": ["specs/<slug>/design.md", "EARS", "R1", "status: draft", "status: approved",
                       "check_task.py", "design.md", "/new-task", "SHALL CONTINUE TO"],
            "new-task": ["tasks/<id>-<slug>.md", "NNNN", "task/<id>-<slug>", "../wt/<repo-name>-<id>",
                         "claude-haiku", "claude-sonnet", "reviewer: opus", "check_task.py", "task.md"],
            "handoff": ["tasks/*.md", "HANDOFF.md", "## Handoff", "15 lines", "/clear",
                        "`tests`, `writing`, `review`, or `blocked`"],
        }
        for n, ss in needs.items():
            t = claude_resolved(n)
            self.assertRegex(read(CLAUDE / n / "SKILL.md"), rf"(?s)\A---\nname: {n}\n", n)
            for s in ss:
                self.assertIn(s, t, f"claude {n} lost: {s}")


if __name__ == "__main__":
    unittest.main()
