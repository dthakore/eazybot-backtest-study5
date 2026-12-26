import numpy as np
import pytest

from app.engine.indicators import supertrend
from app.engine.runner import RunError, run_backtest
from app.engine.strategies.base import resolve_settings
from app.engine.strategies.jump_short import SCHEMA
from tests.synth import make_coin


def test_supertrend_flips_on_trend_change():
    up = np.linspace(100, 150, 80)
    down = np.linspace(150, 90, 80)
    c = np.r_[up, down]
    d = supertrend(c * 1.002, c * 0.998, c)
    assert d[60] == -1          # rising market: green
    assert d[-1] == 1           # falling market: red
    assert (d[:9] == 0).all()   # not ready before ATR exists


def test_take_profit_trade(tmp_path):
    make_coin(str(tmp_path))
    r = run_backtest(str(tmp_path), "jump_short", ["TEST"])
    s = r["summary"]
    assert s["trades"] == 1 and s["take_profits"] == 1 and s["stops"] == 0
    t = r["trades"][0]
    assert t["net"] > 0 and t["lowest_fall_pct"] >= 10
    assert t["exit_price"] < t["entry_price"]
    # fee is 0.05% on both orders
    assert t["fees"] == pytest.approx((7 + 7 / t["entry_price"] * t["exit_price"]) * 0.0005, rel=1e-3)
    # short receives positive funding
    assert t["funding"] > 0


def test_stop_trade(tmp_path):
    make_coin(str(tmp_path), stop_case=True)
    r = run_backtest(str(tmp_path), "jump_short", None)
    t = r["trades"][0]
    assert t["exit_reason"] == "stop"
    assert t["exit_price"] == pytest.approx(t["entry_price"] * 1.2)
    assert t["net"] < 0 and t["net"] > -2.0


def test_time_exit(tmp_path):
    make_coin(str(tmp_path), hold_flat=True)
    r = run_backtest(str(tmp_path), "jump_short", None, settings={"take_profit_level_pct": 50})
    t = r["trades"][0]
    assert t["exit_reason"] == "time"
    assert 167 <= t["hours_open"] <= 169


def test_no_jump_no_trade(tmp_path):
    make_coin(str(tmp_path), jump=0.10)
    r = run_backtest(str(tmp_path), "jump_short", None)
    assert r["summary"]["trades"] == 0


def test_busy_base_is_excluded(tmp_path):
    make_coin(str(tmp_path))
    r = run_backtest(str(tmp_path), "jump_short", None, settings={"max_base_range_pct": 3})
    assert r["summary"]["trades"] == 1          # base is 0.3%: passes even a strict filter
    r = run_backtest(str(tmp_path), "jump_short", None, settings={"min_measured_jump_pct": 60})
    assert r["summary"]["trades"] == 0


def test_settings_are_clamped_and_unknown_rejected():
    out, notes = resolve_settings(SCHEMA, {"stop_pct": 5000})
    assert out["stop_pct"] == 100 and notes
    with pytest.raises(ValueError):
        resolve_settings(SCHEMA, {"leverage": 10})
    with pytest.raises(ValueError):
        resolve_settings(SCHEMA, {"stop_pct": "abc"})


def test_unknown_coin_and_same_run_same_id(tmp_path):
    make_coin(str(tmp_path))
    with pytest.raises(RunError):
        run_backtest(str(tmp_path), "jump_short", ["NOPE"])
    a = run_backtest(str(tmp_path), "jump_short", None)
    b = run_backtest(str(tmp_path), "jump_short", None)
    assert a["run_id"] == b["run_id"]
    c = run_backtest(str(tmp_path), "jump_short", None, settings={"stop_pct": 15})
    assert c["run_id"] != a["run_id"]
