# EazyBot Strategy Helper (research)

A small AI agent that runs backtests of EazyBot futures strategies on stored 5-minute candles and explains the results.
The AI only picks settings and explains. A deterministic Python engine does every calculation.

First strategy: **Sudden jump short** (Study 5). See `knowledge/jump_short.md`.

## Layout
- `app/engine/` indicators (Pine-exact SuperTrend), data loader, strategies, runner. No AI here.
- `app/agent/` the tools the model may call and the tool loop.
- `app/server.py` FastAPI app. `app/web/index.html` the chat page.
- `prompts/system.md` the agent's rules. `knowledge/` strategy cards the agent reads.
- `scripts/run_backtest.py` run without AI. `scripts/fetch_data.py` pulls data at start-up.
- `tests/` run with `pytest`.

## Data (not in git)
```
data/candles/<SYMBOL>.parquet   columns: open_time (ms UTC), open, high, low, close, volume
data/funding/<SYMBOL>.parquet   columns: funding_time (ms UTC), rate
```
Build it from monthly klines files with:
`python scripts/build_data.py --src pump_folder/binance_5m --funding pump_folder/funding_rates.parquet pump_folder/funding_rates_2021_2023.parquet --out data --coins ASTR CYBER CYS`

## Run locally
```
pip install -r requirements.txt
pytest
python scripts/run_backtest.py --data data --coins ASTR CYBER CYS --trades
export ANTHROPIC_API_KEY=...        # chat only
uvicorn app.server:app --port 8000
```

## Deploy (Docker host such as Render, Railway, Fly.io, Hugging Face Spaces)
1. Push this repo to GitHub. 2. Create a web service from the Dockerfile.
3. Set env vars from `.env.example`: `ANTHROPIC_API_KEY`, and `DATA_URL` (a private or pre-signed link to the zipped data folder).
4. Open the URL. `/health` shows how many coins are loaded.
No login yet: spending is limited by `DAILY_REQUEST_CAP`, `PER_IP_PER_HOUR`, a 1000-character message limit and 20 turns per conversation. Add a login or basic auth before sharing widely.

## Improving it
- New strategy: add a file in `app/engine/strategies/`, register it in `__init__.py`, add `knowledge/<name>.md`, add tests.
- Changing the agent's behaviour: edit `prompts/system.md`.
- Results are saved to `results/` through `ResultStore`; swap it for an S3-backed class with the same `save`/`load` methods later.
- Hosts with a disk that resets lose `results/`; run links then expire. Use S3 when that matters.

## Known limits
- The engine was rewritten from the written Study 5 rules (the original code was lost). Verify it against the research trades before trusting totals.
- No slippage. Settings were tuned on the same history they are tested on. Small samples.
- Research tool: EazyBot Futures is not live, and this gives no advice.
