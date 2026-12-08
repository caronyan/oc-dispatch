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
ROUTING = json.loads((SHARED / "routing.json").read_text(encoding="utf-8"))
FLOW = json.loads((SHARED / "flow.json").read_text(encoding="utf-8"))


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

    def test_roles_used_in_skills_are_in_the_routing_table(self) -> None:
        roles = set(ROUTING["roles"])
        for path in docs():
            for role in re.findall(r"--role ([a-z-]+)", path.read_text(encoding="utf-8")):
                self.assertIn(role, roles, f"{path.relative_to(ROOT)} uses role {role}; add it to shared/routing.json")

    def test_referenced_files_exist(self) -> None:
        for skill in SKILLS.iterdir():
            for path in [skill / "SKILL.md", *(skill / "references").glob("*.md")]:
                text = path.read_text(encoding="utf-8")
                for ref in re.findall(r"references/([\w.-]+\.(?:md|json))", text):
                    self.assertTrue((skill / "references" / ref).exists(), f"{path.relative_to(ROOT)} points at missing references/{ref}")
                for ref in re.findall(r"shared/([\w.-]+\.(?:md|json))", text):
                    self.assertTrue((SHARED / ref).exists(), f"{path.relative_to(ROOT)} points at missing shared/{ref}")

    def test_schemas_are_valid_json(self) -> None:
        for path in [*SKILLS.glob("*/references/*.json"), *SHARED.glob("*.json")]:
            json.loads(path.read_text(encoding="utf-8"))

    def test_no_herdr_leftovers(self) -> None:
        stale = re.compile(r"herdr|hd_dispatch|\$HD\b|cc-herdr|HC_TERMINAL_ID|\.cc-dispatch")
        for path in docs():
            hit = stale.search(path.read_text(encoding="utf-8"))
            self.assertIsNone(hit, f"{path.relative_to(ROOT)} still says {hit.group(0) if hit else ''}; use ocd / orca instead")

    def test_every_role_agent_and_gate_is_known(self) -> None:
        agents = set(ROUTING["agents"])
        for name, spec in ROUTING["roles"].items():
            self.assertIn(spec["agent"], agents, name)
            self.assertIn(spec.get("fallback", "ask"), agents | {"ask", "skip"}, name)
        self.assertTrue(set(FLOW["gate"].values()) <= {"auto", "ask"})


if __name__ == "__main__":
    unittest.main()
