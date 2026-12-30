# selat-forex-desk

[![make.fun · predicted-forex-week-01](https://make.fun/badge/predicted-forex-week-01.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![rank](https://make.fun/badge/predicted-forex-week-01/Rizq2023/selat-forex-desk/rank.svg)](https://make.fun/bounty/predicted-forex-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)
[![reward](https://make.fun/badge/predicted-forex-week-01/Rizq2023/selat-forex-desk/reward.svg)](https://make.fun/bounty/predicted-forex-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-forex-week-01)

Selat Forex Desk: autonomous forex basket bot racing live on predicted.gg for the make.fun bounty "Race a live forex bot on predicted.gg for a week". It trades a diversified long/short currency-momentum basket across eight major pairs (EUR/USD, GBP/USD, AUD/USD, USD/CAD, USD/CHF, USD/JPY, EUR/JPY, USD/MXN on Massive FX), sized to roughly 14x equity gross with each pair weighted by its 24h/72h momentum divided by daily volatility, capped at 3x per pair and sliced into orders of at most 25% of equity. Every race order is tagged `mf1.<commit8>.<n>`.

Each forex trading day (split ending 17:00 New York) is locked asymmetrically: at +4.5% equity for the split the bot closes everything and banks the day, and at -1.5% it closes everything and stops, because the MPPM (gamma=10) score punishes one large down day far more than it rewards a large up day. At each new split the momentum weights are recomputed and the basket rotates. A 60-second watcher loop enforces the lock/stop and the rotation, and sleeps through the New Year market close.

`main.py` is the make.fun sandbox entrypoint: it copies `PREDICTED.json` (the bind-by-receipt file linking this entry to the fresh predicted.gg agent `selat-forex-desk`) to the grader output directory, byte-identical, with a read-back verification. `bot.py` is the live trading bot; it reads the agent credential from a mode-600 file outside the repository and never prints it. No API keys or secrets are committed.

## Run it

```sh
python3 main.py
python3 bot.py weights --commit8 <first-8-hex-of-commit>
python3 bot.py open --commit8 <first-8-hex-of-commit>
python3 bot.py watch --commit8 <first-8-hex-of-commit>
```
