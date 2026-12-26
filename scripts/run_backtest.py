"""Run a backtest from the command line, no AI needed:
   python scripts/run_backtest.py --data data --coins ASTR CYBER CYS --set take_profit_level_pct=15"""
import argparse, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.engine.runner import run_backtest

ap = argparse.ArgumentParser()
ap.add_argument("--data", default=os.environ.get("DATA_DIR", "data"))
ap.add_argument("--strategy", default="jump_short")
ap.add_argument("--coins", nargs="*")
ap.add_argument("--start"); ap.add_argument("--end")
ap.add_argument("--set", nargs="*", default=[], help="name=value")
ap.add_argument("--trades", action="store_true", help="print every trade")
a = ap.parse_args()
settings = {k: float(v) for k, v in (x.split("=") for x in a.set)}
r = run_backtest(a.data, a.strategy, a.coins, a.start, a.end, settings)
print(json.dumps({k: r[k] for k in ("run_id", "period", "data_ends", "settings", "settings_notes", "summary", "by_base", "by_year")}, indent=1))
if a.trades:
    for t in r["trades"]:
        print(t["coin"], t["entry"], t["exit"], t["exit_reason"], t["net"])
