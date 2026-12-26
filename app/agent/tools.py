"""The only things the model can do. Each tool is a thin wrapper over the deterministic engine."""
from ..engine.data import data_end, list_coins
from ..engine.runner import ResultStore, RunError, run_backtest
from ..engine.strategies import REGISTRY

TOOL_DEFS = [
    {"name": "list_strategies", "description": "List the strategies that can be backtested.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "describe_strategy",
     "description": "Describe one strategy: what it does, every setting with default and allowed range.",
     "input_schema": {"type": "object", "properties": {"strategy": {"type": "string"}}, "required": ["strategy"]}},
    {"name": "list_data", "description": "List the coins stored, their date ranges, and the date the data ends.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "run_backtest",
     "description": ("Run a backtest on stored candles. coins: list of names like ['ASTR','CYBER'] or omit for all stored coins. "
                     "start/end: YYYY-MM-DD, optional. settings: only the settings the person wants changed."),
     "input_schema": {"type": "object", "properties": {
         "strategy": {"type": "string"},
         "coins": {"type": "array", "items": {"type": "string"}},
         "start": {"type": "string"}, "end": {"type": "string"},
         "settings": {"type": "object", "additionalProperties": {"type": "number"}}},
         "required": ["strategy"]}},
    {"name": "get_run", "description": "Fetch a past run by run_id. Set include_trades true to get the trade list.",
     "input_schema": {"type": "object", "properties": {"run_id": {"type": "string"}, "include_trades": {"type": "boolean"}},
                      "required": ["run_id"]}},
    {"name": "compare_runs", "description": "Compare two or more runs side by side (summary and the settings that differ).",
     "input_schema": {"type": "object", "properties": {"run_ids": {"type": "array", "items": {"type": "string"}}},
                      "required": ["run_ids"]}},
]

MAX_TRADES_TO_MODEL = 25


def _compact(result, include_trades=False):
    out = {k: result[k] for k in ("run_id", "strategy_title", "period", "data_ends", "settings", "settings_notes",
                                  "summary", "by_base", "by_year", "caveats")}
    out["coins_scanned"] = len(result["coins"])
    top = sorted(result["by_coin"], key=lambda r: -abs(r["net"]))[:8]
    out["biggest_coins_by_net"] = top
    if include_trades:
        tr = sorted(result["trades"], key=lambda t: t["net"])
        keep = tr[:MAX_TRADES_TO_MODEL // 2] + tr[-(MAX_TRADES_TO_MODEL // 2):] if len(tr) > MAX_TRADES_TO_MODEL else tr
        out["trades_shown"] = [{k: t[k] for k in ("coin", "entry", "exit", "exit_reason", "jump_pct", "net", "net_pct")}
                               for t in keep]
        out["trades_total"] = len(tr)
    return out


class Toolbox:
    def __init__(self, data_dir, store: ResultStore):
        self.data_dir, self.store = data_dir, store
        self.last_run_ids = []

    def call(self, name, args):
        try:
            fn = getattr(self, "t_" + name, None)
            if fn is None:
                return {"error": f"Unknown tool {name}"}
            return fn(**(args or {}))
        except (RunError, ValueError, TypeError) as e:
            return {"error": str(e)}

    def t_list_strategies(self):
        return [{"strategy": k, "title": v["title"], "summary": v["summary"]} for k, v in REGISTRY.items()]

    def t_describe_strategy(self, strategy):
        if strategy not in REGISTRY:
            raise RunError(f"Unknown strategy {strategy!r}. Available: {', '.join(REGISTRY)}")
        v = REGISTRY[strategy]
        card = ""
        try:
            import os
            with open(os.path.join(os.path.dirname(__file__), "..", "..", "knowledge", strategy + ".md")) as f:
                card = f.read()
        except OSError:
            pass
        return {"strategy": strategy, "title": v["title"], "card": card,
                "settings": [{"name": s.name, "default": s.default, "min": s.min, "max": s.max, "unit": s.unit,
                              "meaning": s.description} for s in v["schema"]]}

    def t_list_data(self):
        coins = list_coins(self.data_dir)
        return {"data_ends": data_end(self.data_dir), "coins": coins, "count": len(coins)}

    def t_run_backtest(self, strategy, coins=None, start=None, end=None, settings=None):
        res = run_backtest(self.data_dir, strategy, coins, start, end, settings)
        self.store.save(res)
        self.last_run_ids.append(res["run_id"])
        return _compact(res)

    def t_get_run(self, run_id, include_trades=False):
        res = self.store.load(run_id)
        if not res:
            raise RunError("No saved run with that id.")
        return _compact(res, include_trades)

    def t_compare_runs(self, run_ids):
        if not 2 <= len(run_ids) <= 5:
            raise RunError("Give between 2 and 5 run ids.")
        runs = []
        for r in run_ids:
            res = self.store.load(r)
            if not res:
                raise RunError(f"No saved run {r}.")
            runs.append(res)
        keys = sorted({k for r in runs for k in r["settings"]})
        differing = [k for k in keys if len({r["settings"][k] for r in runs}) > 1]
        return {"settings_that_differ": differing,
                "runs": [{"run_id": r["run_id"], "settings": {k: r["settings"][k] for k in differing},
                          "coins_scanned": len(r["coins"]), "period": r["period"], "summary": r["summary"]} for r in runs],
                "note": "Settings were tuned on the same history they are tested on."}
