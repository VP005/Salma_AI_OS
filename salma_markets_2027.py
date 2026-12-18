import json, math, pathlib, time, uuid

ROOT = pathlib.Path(r"E:\Salma_AI_OS")
EXPORTS = ROOT / "exports_2027"
LEDGER = EXPORTS / "markets_paper_ledger.json"

def _load_json(p: pathlib.Path, default):
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except Exception:
        return default

def _save_json(p: pathlib.Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

def synthetic_series(symbol: str = "EURUSD", points: int = 120, start: float = 100.0) -> list[float]:
    seed = sum(ord(ch) for ch in symbol.upper())
    prices = [start]
    for i in range(1, points):
        wave = math.sin(i * 0.14 + seed * 0.03) * 1.4 + math.cos(i * 0.05) * 0.6
        nxt = max(1.0, prices[-1] * (1.0 + wave * 0.004))
        prices.append(round(nxt, 4))
    return prices

def run_backtest(symbol: str = "EURUSD", capital: float = 10000.0, fast: int = 5, slow: int = 15, prices: list[float] | None = None) -> dict:
    series = prices or synthetic_series(symbol)
    fast = max(2, int(fast))
    slow = max(fast + 1, int(slow))

    cash = float(capital)
    qty = 0.0
    peak = cash
    max_dd = 0.0
    trades = []

    for i in range(slow, len(series)):
        px = series[i]
        sma_f = sum(series[i - fast:i]) / fast
        sma_s = sum(series[i - slow:i]) / slow

        if sma_f > sma_s and qty == 0.0:
            qty = (cash * 0.95) / px
            cash -= qty * px
            trades.append({"step": i, "side": "PAPER_BUY", "price": px, "qty": round(qty, 4)})
        elif sma_f < sma_s and qty > 0.0:
            cash += qty * px
            trades.append({"step": i, "side": "PAPER_SELL", "price": px, "qty": round(qty, 4)})
            qty = 0.0

        equity = cash + qty * px
        if equity > peak:
            peak = equity
        dd = (peak - equity) / peak if peak > 0 else 0.0
        if dd > max_dd:
            max_dd = dd

    final_equity = round(cash + qty * series[-1], 2)
    ret_pct = round(((final_equity - capital) / capital) * 100.0, 2) if capital else 0.0

    report = {
        "run_id": f"bt_{int(time.time())}_{uuid.uuid4().hex[:6]}",
        "mode": "PAPER_BACKTEST_ONLY",
        "live_trading_enabled": False,
        "publish_policy": "manual_confirmation_required",
        "symbol": symbol.upper(),
        "capital": capital,
        "final_equity": final_equity,
        "return_pct": ret_pct,
        "max_drawdown_pct": round(max_dd * 100.0, 2),
        "trades_count": len(trades),
        "last_trades": trades[-8:],
    }

    ledger = _load_json(LEDGER, [])
    ledger.append(report)
    _save_json(LEDGER, ledger[-200:])
    out_file = EXPORTS / f"{report['run_id']}.json"
    _save_json(out_file, report)
    report["report_path"] = str(out_file)
    return report
