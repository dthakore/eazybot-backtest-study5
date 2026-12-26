from types import SimpleNamespace as NS

from app.agent.agent import run_turn
from app.agent.tools import Toolbox
from app.engine.runner import ResultStore
from tests.synth import make_coin


class FakeClient:
    """Scripted model: first asks to run a backtest, then writes a reply from the tool result."""
    def __init__(self):
        self.messages = self
        self.calls = 0
        self.seen_results = []

    def create(self, **kw):
        self.calls += 1
        last = kw["messages"][-1]
        if self.calls == 1:
            return NS(stop_reason="tool_use", content=[NS(type="tool_use", id="t1", name="run_backtest",
                      input={"strategy": "jump_short", "settings": {"stop_pct": 5000, "bogus": 1}})])
        self.seen_results.append(last["content"][0]["content"])
        return NS(stop_reason="end_turn", content=[NS(type="text", text="done")])


def test_agent_loop_runs_tools_and_reports_errors(tmp_path):
    make_coin(str(tmp_path / "d"))
    tb = Toolbox(str(tmp_path / "d"), ResultStore(str(tmp_path / "r")))
    fc = FakeClient()
    text, ids = run_turn(fc, tb, [], "run it")
    assert text == "done"
    assert "Unknown setting" in fc.seen_results[0]       # bogus setting is refused, not ignored
    # retry without the bogus name: clamped, runs
    out = tb.call("run_backtest", {"strategy": "jump_short", "settings": {"stop_pct": 5000}})
    assert out["summary"]["trades"] == 1 and out["settings"]["stop_pct"] == 100 and out["settings_notes"]
    again = tb.call("get_run", {"run_id": out["run_id"], "include_trades": True})
    assert again["trades_total"] == 1
    cmp_ = tb.call("compare_runs", {"run_ids": [out["run_id"], out["run_id"]]})
    assert "runs" in cmp_
    assert "error" in tb.call("get_run", {"run_id": "nope"})
