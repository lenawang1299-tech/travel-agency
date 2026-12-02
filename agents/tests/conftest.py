import shutil
import sys
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "agents"))
sys.path.insert(0, str(ROOT / "price_service"))

from feiwise_agents import config  # noqa: E402


@pytest.fixture(autouse=True)
def tmp_team(tmp_path, monkeypatch):
    """Records and combo logs go to a temp copy, never to the committed team folder."""
    team = tmp_path / "team"
    shutil.copytree(ROOT / "agents" / "team", team)
    for f in team.glob("*/record.jsonl"):
        f.write_text("")
    monkeypatch.setattr(config, "TEAM_DIR", team)
    monkeypatch.setattr(config, "LOG_DIR", tmp_path / "logs")
    return team


@pytest.fixture
def prices():
    """The real price service in sample mode, in-process (no keys, no quota)."""
    from fastapi.testclient import TestClient
    from feiwise_prices import api
    from feiwise_prices.config import Settings
    from feiwise_prices.service import PriceService
    from feiwise_prices.store import Store
    from feiwise_agents.price_client import PriceClient
    api.set_service(PriceService(Settings(mode="sample"), store=Store(":memory:")))
    return PriceClient(client=TestClient(api.app))


def usage():
    return NS(input_tokens=100, output_tokens=20, cache_creation_input_tokens=0, cache_read_input_tokens=0)


def tool_use(name, inp, i=[0]):
    i[0] += 1
    return NS(type="tool_use", name=name, input=inp, id=f"tu_{i[0]}")


def text(t):
    return NS(type="text", text=t)


class FakeClient:
    """Scripted stand-in for anthropic.Anthropic(). Scripts are keyed by the agent's core.md title."""

    def __init__(self, create: dict, parse: dict | None = None):
        self.create_q, self.parse_q = create, parse or {}
        self.messages = self
        self.calls = []

    @staticmethod
    def _who(kw):
        return kw["system"].splitlines()[0]

    def create(self, **kw):
        who = self._who(kw)
        self.calls.append(("create", who, kw.get("model")))
        content = self.create_q[who].pop(0)
        stop = "tool_use" if any(c.type == "tool_use" for c in content) else "end_turn"
        return NS(content=content, stop_reason=stop, usage=usage())

    def parse(self, **kw):
        who = self._who(kw)
        self.calls.append(("parse", who, kw.get("model")))
        return NS(parsed_output=self.parse_q[who].pop(0), stop_reason="end_turn", usage=usage())
