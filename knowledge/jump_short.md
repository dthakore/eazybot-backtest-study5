# Strategy card: Sudden jump short (Study 5)

**Idea.** Some coins that have been quiet for a day jump 25%+ in a single 5-minute candle. Often the jump fades. The strategy shorts after the jump, but only once the 5-minute SuperTrend(10, 3) turns red.

**Case.** One 5-minute candle closes 25%+ above the previous close (or +40% over three candles). The 24 hours before it were flat (range up to 10%) or slightly flat (10-25%). Coins with a busier base are skipped. The coin must have 7+ days of history. One case per coin per 3 days.

**Entry.** Short at the close of the first 5-minute candle after the jump where SuperTrend turns red, within 48 hours. If it never turns red in that window, no trade.

**Exit.** Nothing happens until price has fallen 10% below the entry (15% was also studied). From then on the bot follows the lowest price and closes at market when a candle closes 2% of the entry price above that low.

**Stop and time limit.** Before the 10% level is reached, a price 20% above the entry closes the trade. Any trade is closed after 7 days.

**Costs.** 0.05% taker fee on entry and exit, funding included, no slippage.

**Reference results from the earlier research (178 trades, all coins, entry size $7).** 10% level: 140 winners, +$49.3, 35 stops. 15% level: 121 winners, +$50.7, 48 stops. Worst single trade about -$1.65.

**Honest limits.**
- Small sample. A few dozen trades can look good or bad by luck.
- The settings were chosen while looking at the same data they were tested on, so the results are flattering.
- Thin coins can move through the entry or stop price. Slippage is not modelled.
- The engine in this tool was rewritten from the written rules because the original code was lost. Totals can differ slightly from the research.
- Past results, not a forecast. This is research, not a trading service.

**Settings people usually change.** take_profit_level_pct (10 or 15), stop_pct, jump_pct, max_base_range_pct (10 = flat only), min_measured_jump_pct (for example 40 or 60 for bigger jumps only).
