from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from ocd import bots
from tests.fakes import FakeRunner, text


class BotsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        home = self.root / "cc"
        home.mkdir()
        (home / "bot.json").write_text(json.dumps({"name": "CC", "agent": "claude"}), encoding="utf-8")
        self.soul = self.root / "soul.md"
        self.soul.write_text("# CC", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_slim_settings_keep_our_skills_and_hide_the_rest_by_name(self) -> None:
        data = bots.slim_settings(["orca-dispatch-dev", "lark-doc", "cc-herdr-dispatch-dev", "synced__x__docs"],
                                  Path("/u/.claude/CLAUDE.md"))
        self.assertEqual(data["skillOverrides"], {"orca-dispatch-dev": "on", "lark-doc": "name-only",
                                                  "cc-herdr-dispatch-dev": "off", "synced__x__docs": "off"})
        self.assertTrue(data["disableBundledSkills"])
        self.assertEqual(data["claudeMdExcludes"], ["/u/.claude/CLAUDE.md"])

    def test_setup_writes_soul_and_settings_into_the_named_bots_home(self) -> None:
        r = FakeRunner()
        init = {"type": "system", "subtype": "init", "skills": ["orca-dispatch-topic", "lark-doc"]}
        r.on(["claude", "-p"], text('{"type":"system","subtype":"hook_started"}\n' + json.dumps(init)))
        bots.setup(r, "CC", "claude", self.soul, root=self.root)
        home = self.root / "cc"
        self.assertEqual((home / "SOUL.md").read_text(encoding="utf-8"), "# CC")
        settings = json.loads((home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["skillOverrides"]["lark-doc"], "name-only")

    def test_unknown_bot_is_refused(self) -> None:
        with self.assertRaises(bots.BotError):
            bots.find_home("Neon", self.root)


if __name__ == "__main__":
    unittest.main()
