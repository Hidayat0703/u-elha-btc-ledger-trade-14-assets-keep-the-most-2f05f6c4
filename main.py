"""Selective EMA trend rider for the BTC Ledger line protocol."""

import json
import sys


ASSETS = ("ETH", "SOL", "RAY")
STEP_MS = 900_000
FAST_PERIOD = 8
SLOW_PERIOD = 24
ENTRY_GAP = 1.006
ENTRY_PCT = 33
EXIT_PCT = 100
HOLD = {"action": "hold"}


def new_state():
    return {
        "closes": [],
        "fast": None,
        "slow": None,
        "up_streak": 0,
        "held": False,
        "pending": None,
        "entry": None,
        "peak": None,
        "last_exit_step": -10**9,
        "last_t": None,
    }


states = {asset: new_state() for asset in ASSETS}
step_index = -1
current_t = None


def parse_candle(raw):
    try:
        candle = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(candle, dict):
        return None
    asset = candle.get("asset")
    t = candle.get("t")
    close_text = candle.get("close")
    if not isinstance(asset, str) or asset not in states or type(t) is not int or t < 0:
        return None
    if not isinstance(close_text, str) or not close_text.isascii() or not close_text.isdigit():
        return None
    if len(close_text) > 20 or int(close_text) > 18_446_744_073_709_551_615:
        return None
    return asset, t, int(close_text)


def update_ema(previous, value, period):
    if previous is None:
        return float(value)
    alpha = 2.0 / (period + 1)
    return previous + alpha * (value - previous)


def other_asset_confirms(asset):
    for other in ASSETS:
        if other == asset:
            continue
        state = states[other]
        if state["fast"] is not None and state["slow"] is not None:
            if state["fast"] > state["slow"] and len(state["closes"]) >= SLOW_PERIOD:
                return True
    return False


def on_candle(raw):
    global step_index, current_t
    parsed = parse_candle(raw)
    if parsed is None:
        return HOLD

    asset, t, close = parsed
    state = states[asset]

    # The feed is grouped by step. A duplicate asset line for the same candle is
    # malformed protocol input; do not mutate history or issue another order.
    if state["last_t"] == t:
        return HOLD
    if current_t != t:
        current_t = t
        step_index += 1

    pending = state["pending"]
    if pending is not None:
        if t == pending["t"] + STEP_MS:
            state["held"] = pending["side"] == "buy"
            if state["held"]:
                state["entry"] = close
                state["peak"] = close
            else:
                state["entry"] = None
                state["peak"] = None
                state["last_exit_step"] = step_index
        state["pending"] = None

    state["last_t"] = t
    state["closes"].append(close)
    state["fast"] = update_ema(state["fast"], close, FAST_PERIOD)
    state["slow"] = update_ema(state["slow"], close, SLOW_PERIOD)

    fast = state["fast"]
    slow = state["slow"]
    if fast > slow * ENTRY_GAP and close > fast:
        state["up_streak"] += 1
    else:
        state["up_streak"] = 0

    if len(state["closes"]) < SLOW_PERIOD + 2:
        return HOLD

    if state["held"]:
        state["peak"] = max(state["peak"], close)
        if (
            close < state["peak"] * 0.95
            or close < state["entry"] * 0.985
            or fast < slow
        ):
            state["pending"] = {"side": "sell", "t": t}
            return {"action": "sell", "pct": EXIT_PCT}
        return HOLD

    if (
        state["pending"] is None
        and state["up_streak"] >= 2
        and other_asset_confirms(asset)
        and step_index - state["last_exit_step"] >= 8
    ):
        state["pending"] = {"side": "buy", "t": t}
        return {"action": "buy", "pct": ENTRY_PCT}
    return HOLD


def main():
    source = sys.stdin.buffer
    output = sys.stdout
    while True:
        raw = source.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        output.write(json.dumps(on_candle(line), separators=(",", ":")) + "\n")
        output.flush()


if __name__ == "__main__":
    main()
