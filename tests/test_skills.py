"""The skills, the routing table and the flow table must agree; these checks keep them in step."""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from ocd.store import KINDS

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
SHARED = ROOT / "shared"
CONFIG = json.loads((ROOT / "config" / "dispatch.json").read_text(encoding="utf-8"))


def docs() -> list[Path]:
    return sorted([*SKILLS.glob("*/SKILL.md"), *SKILLS.glob("*/references/*.md"), *SHARED.glob("*.md")])


class SkillsTest(unittest.TestCase):
    def test_every_kind_has_its_skill_and_every_skill_shares_the_conventions(self) -> None:
        names = {p.name for p in SKILLS.iterdir() if p.is_dir()}
        self.assertEqual(names, {f"orca-dispatch-{k}" for k in KINDS} | {"orca-dispatch-topic"})
        for d in SKILLS.iterdir():
            link = d / "shared"
            self.assertTrue(link.is_symlink() and (link / "dispatch.md").exists(),
                            f"{d.name}/shared must link to ../../shared so SKILL.md can read shared/dispatch.md")
            front = (d / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
            self.assertIn(f"name: {d.name}", front)

    def test_roles_used_in_skills_are_in_their_kinds_table(self) -> None:
        tasks = CONFIG["tasks"]
        for skill in SKILLS.iterdir():
            kind = skill.name.removeprefix("orca-dispatch-")
            for path in [skill / "SKILL.md", *(skill / "references").glob("*.md")]:
                for role in re.findall(r"--role ([a-z-]+)", path.read_text(encoding="utf-8")):
                    self.assertIn(role, tasks.get(kind, {}).get("workers", {}),
                                  f"{path.relative_to(ROOT)} uses role {role}; add it to tasks.{kind}.workers in config/dispatch.json")
        # shared/survey.md is followed by design, dev and fix: each needs the role it uses.
        for role in re.findall(r"--role ([a-z-]+)", (SHARED / "survey.md").read_text(encoding="utf-8")):
            for kind in ("design", "dev", "fix"):
                self.assertIn(role, tasks[kind]["workers"], f"shared/survey.md uses role {role}; add it to tasks.{kind}.workers")

    def test_referenced_files_exist(self) -> None:
        for skill in SKILLS.iterdir():
            for path in [skill / "SKILL.md", *(skill / "references").glob("*.md")]:
                text = path.read_text(encoding="utf-8")
                for ref in re.findall(r"references/([\w.-]+\.(?:md|json))", text):
                    self.assertTrue((skill / "references" / ref).exists(), f"{path.relative_to(ROOT)} points at missing references/{ref}")
                for ref in re.findall(r"shared/([\w.-]+\.(?:md|json))", text):
                    self.assertTrue((SHARED / ref).exists(), f"{path.relative_to(ROOT)} points at missing shared/{ref}")

    def test_schemas_are_valid_json(self) -> None:
        for path in [*SKILLS.glob("*/references/*.json"), *SHARED.glob("*.json"), ROOT / "config" / "dispatch.json"]:
            json.loads(path.read_text(encoding="utf-8"))

    def test_no_herdr_leftovers(self) -> None:
        stale = re.compile(r"herdr|hd_dispatch|\$HD\b|cc-herdr|HC_TERMINAL_ID|\.cc-dispatch")
        for path in docs():
            hit = stale.search(path.read_text(encoding="utf-8"))
            self.assertIsNone(hit, f"{path.relative_to(ROOT)} still says {hit.group(0) if hit else ''}; use ocd / orca instead")

    def test_every_agent_owner_and_gate_in_the_table_is_known(self) -> None:
        agents = set(CONFIG["agents"])
        bots = set(CONFIG["bots"])
        self.assertIn(CONFIG["topic"]["owner"], bots)
        self.assertEqual(set(CONFIG["tasks"]), set(KINDS))
        for kind, task in CONFIG["tasks"].items():
            self.assertIn(task["owner"], bots, kind)
            self.assertIn(task["gate"], ("auto", "ask"), kind)
            for role, spec in task["workers"].items():
                self.assertIn(spec["agent"], agents, f"{kind}.{role}")
                self.assertIn(spec.get("fallback", "ask"), agents | {"ask", "skip"}, f"{kind}.{role}")
            for nxt in task["next"]:
                self.assertIn(nxt["kind"], KINDS, kind)


if __name__ == "__main__":
    unittest.main()
