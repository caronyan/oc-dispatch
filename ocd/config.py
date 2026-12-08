"""The dispatch table in config/dispatch.json: who coordinates each kind of Task, which agents
its workers run on, whether it starts on its own, and what to suggest after it. ocd reads the
file on every run, so editing it takes effect at once."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

CONFIG = Path(os.environ.get("OCD_CONFIG", str(Path(__file__).resolve().parent.parent / "config" / "dispatch.json")))


def load(path: Path | None = None) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((path or CONFIG).read_text(encoding="utf-8"))
    return data
