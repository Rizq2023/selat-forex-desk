#!/usr/bin/env python3
"""Selat Forex Desk — bot forex live predicted.gg untuk make.fun.

Strategi (lihat ANALISA di repo): basket momentum mata uang long/short
terdiversifikasi, gross ~14x equity, bobot per pair sebanding
|momentum 24h/72h| dibagi volatilitas harian, order diiris maks 25%
equity per order dan tertag mf1.<commit8>.<n>. Tiap split hari forex
(berakhir 17:00 New York = 22:00 UTC) dikunci asimetris: lock +4,5%
atau stop -1,5% equity per split menutup semua posisi dan bot diam
sampai split berikutnya, karena MPPM gamma=10 menghukum hari minus
besar jauh lebih keras daripada menghargai hari plus besar.

Kredensial agen dibaca dari file mode 600 di luar repo
(env PREDICTED_CRED, default ~/.predicted/predicted-forex-week-01.json)
dan tidak pernah dicetak. Jalankan:
  python3 bot.py open  --commit8 <8hex>   # buka basket split ini
  python3 bot.py close --commit8 <8hex>   # tutup semua posisi
  python3 bot.py watch --commit8 <8hex>   # loop lock/stop + rotasi split
"""
import argparse
import json
import math
import os
import statistics
import subprocess
import sys
import time
from datetime import datetime, timezone

API = "https://api.predicted.gg"
PAIRS = [  # (slug harga, simbol order) — venue tunggal Massive FX
    ("eur-usd", "EUR-USD.MASSIVE_FX"), ("gbp-usd", "GBP-USD.MASSIVE_FX"),
    ("aud-usd", "AUD-USD.MASSIVE_FX"), ("usd-cad", "USD-CAD.MASSIVE_FX"),
    ("usd-chf", "USD-CHF.MASSIVE_FX"), ("usd-jpy", "USD-JPY.MASSIVE_FX"),
    ("eur-jpy", "EUR-JPY.MASSIVE_FX"), ("usd-mxn", "USD-MXN.MASSIVE_FX"),
]
GROSS_X = 14.0        # gross notional target, kelipatan equity
PER_PAIR_CAP_X = 3.0  # maks notional per pair, kelipatan equity
SLICE_X = 0.25        # maks satu order buka: 25% equity (aturan lomba)
LOCK = 0.045          # kunci profit per split
STOP = -0.015         # stop keras per split
STATE = os.path.expanduser("~/.predicted/selat-forex-state.json")


def cred():
    path = os.environ.get("PREDICTED_CRED",
                          os.path.expanduser("~/.predicted/predicted-forex-week-01.json"))
    with open(path) as fh:
        return json.load(fh)


def call(method, path, key, body=None):
    cmd = ["curl", "-sS", "-X", method, API + path,
           "-H", f"Authorization: Bearer {key}"]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    try:
        return json.loads(out.stdout)
    except json.JSONDecodeError:
        return {"code": "bad_response", "raw": out.stdout[:200]}


def equity(key):
    return float(call("GET", "/v1/account", key)["equity"])


def momentum_weights(key):
    """Skor momentum ternormalisasi vol -> bobot gross per pair (bertanda)."""
    raw = {}
    for slug, symbol in PAIRS:
        pts = [float(p["price"]) for p in
               call("GET", f"/v1/assets/fx/{slug}/prices", key)["points"]]
        ch24 = pts[-1] / pts[-25] - 1
        ch72 = pts[-1] / pts[-73] - 1
        rets = [math.log(pts[i] / pts[i - 1]) for i in range(len(pts) - 168, len(pts))]
        vol_d = max(statistics.pstdev(rets) * math.sqrt(24), 0.001)
        raw[symbol] = (0.6 * ch24 + 0.4 * ch72) / vol_d
    scale = GROSS_X / sum(abs(v) for v in raw.values())
    return {s: max(-PER_PAIR_CAP_X, min(PER_PAIR_CAP_X, v * scale))
            for s, v in raw.items()}


def load_state():
    if os.path.isfile(STATE):
        with open(STATE) as fh:
            return json.load(fh)
    return {"n": 0, "split_start_equity": None, "split_key": None, "flat": False}


def save_state(st):
    with open(STATE, "w") as fh:
        json.dump(st, fh)


def split_key(now=None):
    """Kunci split hari forex: tanggal UTC dari akhir split 22:00Z berikutnya."""
    now = now or datetime.now(timezone.utc)
    end = now.replace(hour=22, minute=0, second=0, microsecond=0)
    if now >= end:
        end = end.fromordinal(end.toordinal() + 1)
    return end.date().isoformat()


def place(key, st, commit8, symbol, side, notional, effect):
    st["n"] += 1
    body = {"client_order_id": f"mf1.{commit8}.{st['n']}", "symbol": symbol,
            "asset_class": "fx", "side": side, "type": "market",
            "time_in_force": "day", "notional": f"{notional:.2f}",
            "position_effect": effect}
    res = call("POST", "/v1/orders", key, body)
    ok = "code" not in res
    print(f"order {st['n']} {side} {symbol} ${notional:,.0f} {effect} "
          f"-> {'ok' if ok else res.get('code')}")
    save_state(st)
    return ok


def open_basket(key, st, commit8):
    eq = equity(key)
    weights = momentum_weights(key)
    print("bobot gross x equity:", {s: round(w, 2) for s, w in weights.items()})
    fills = 0
    for symbol, w in sorted(weights.items(), key=lambda kv: -abs(kv[1])):
        remaining = abs(w) * eq
        side = "buy" if w > 0 else "sell"
        while remaining > 1000:
            slice_usd = min(SLICE_X * eq, remaining)
            if place(key, st, commit8, symbol, side, slice_usd, "open"):
                fills += 1
            remaining -= slice_usd
    st.update(split_start_equity=eq, split_key=split_key(), flat=False)
    save_state(st)
    print(f"basket terbuka: {fills} order, equity awal split ${eq:,.0f}")
    return fills


def close_all(key, st, commit8):
    pos = call("GET", "/v1/positions", key)
    items = pos if isinstance(pos, list) else pos.get("positions", [])
    closed = 0
    for p in items:
        qty = float(p.get("qty") or 0)
        if qty == 0:
            continue
        side = "sell" if qty > 0 else "buy"
        notional = abs(float(p.get("notional") or p.get("market_value") or 0))
        if notional <= 0:
            notional = abs(qty)
        if place(key, st, commit8, p["symbol"], side, notional, "close"):
            closed += 1
    st["flat"] = True
    save_state(st)
    print(f"tutup semua: {closed} order penutup")
    return closed


def in_rollover_pause(now):
    """Jeda rollover harian 16:55-17:15 New York = 21:55-22:15 UTC:
    predicted.gg menolak order di jendela ini, jadi watcher menunggu
    daripada membakar nomor urut order tertag pada penolakan."""
    mins = now.hour * 60 + now.minute
    return 21 * 60 + 55 <= mins < 22 * 60 + 15


def watch(key, st, commit8):
    deadline = datetime(2027, 1, 4, 22, 0, tzinfo=timezone.utc)
    while datetime.now(timezone.utc) < deadline:
        now = datetime.now(timezone.utc)
        if in_rollover_pause(now):
            time.sleep(60)
            continue
        # pasar tutup 31 Des 22:00Z - 3 Jan 22:00Z: tidur, jangan order
        if datetime(2026, 12, 31, 22, 0, tzinfo=timezone.utc) <= now < \
                datetime(2027, 1, 3, 22, 0, tzinfo=timezone.utc):
            time.sleep(300)
            continue
        if st["split_key"] != split_key(now) and not st["flat"]:
            close_all(key, st, commit8)  # rotasi: tutup basket split lama
        if st["split_key"] != split_key(now) and st["flat"]:
            open_basket(key, st, commit8)  # buka basket split baru
        if not st["flat"] and st["split_start_equity"]:
            r = equity(key) / st["split_start_equity"] - 1
            print(f"{now:%H:%M}Z return split {r:+.3%}", flush=True)
            if r >= LOCK or r <= STOP:
                print("lock/stop tercapai, tutup semua")
                close_all(key, st, commit8)
        time.sleep(60)
    print("deadline lomba tercapai, watcher berhenti")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["open", "close", "watch", "weights"])
    ap.add_argument("--commit8", required=True)
    args = ap.parse_args()
    key = cred()["api_key"]
    st = load_state()
    if args.cmd == "weights":
        print({s: round(w, 2) for s, w in momentum_weights(key).items()})
    elif args.cmd == "open":
        open_basket(key, st, args.commit8)
    elif args.cmd == "close":
        close_all(key, st, args.commit8)
    else:
        watch(key, st, args.commit8)
    return 0


if __name__ == "__main__":
    sys.exit(main())
