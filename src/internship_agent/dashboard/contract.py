"""Writes the API description that the frontend's types are generated from.

python -m internship_agent.dashboard.contract
"""

import json
from pathlib import Path

from ..settings import demo_settings
from .api import create_app

CONTRACT = Path("frontend/src/api/openapi.json")


def contract() -> str:
    schema = create_app(demo_settings(Path("unused"))).openapi()
    schema["info"]["version"] = "v1"  # A new release does not change the contract by itself.
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    CONTRACT.write_text(contract(), encoding="utf-8", newline="\n")
