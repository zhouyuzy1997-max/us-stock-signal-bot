"""美股信号核心脚本：拉数据 + 算 5 指标投票 + 算 方法论信号 → 输出 JSON。

数据源：Twelve Data（免费档，key 存于同目录 .env）。
指标计算：ta 库。
本脚本只负责"数据 → 数字信号"，不碰新闻、不发消息（纯逻辑，可测试）。

用法：
  python3 fetch_and_analyze.py          # 拉全名单、算信号、存档到 reports/
"""
import os
import json
import time
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta

import pandas as pd
from ta.trend import EMAIndicator
from ta.momentum import RSIIndicator, StochasticOscillator
from ta.volatility import BollingerBands
from ta.volume import MFIIndicator, OnBalanceVolumeIndicator

BASE = os.path.dirname(os.path.abspath(__file__))


def _load_key():
    """从 .env 读 Twelve Data API key。"""
    env = os.path.join(BASE, ".env")
    for line in open(env):
        if line.startswith("TWELVEDATA_API_KEY="):
            return line.strip().split("=", 1)[1]
    raise RuntimeError("未找到 TWELVEDATA_API_KEY，请检查 .env 文件")


def fetch_history(symbol: str, key: str, outputsize: int = 260) -> pd.DataFrame:
    """从 Twelve Data 拉日线，返回带 Open/High/Low/Close/Volume 的 DataFrame（按时间升序）。"""
    q = urllib.parse.urlencode({
        "symbol": symbol, "interval": "1day",
        "outputsize": outputsize, "apikey": key,
    })
    url = "https://api.twelvedata.com/time_series?" + q
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode())
    if data.get("status") != "ok":
        raise RuntimeError(data.get("message", "未知错误"))
    rows = data["values"]  # 最新在前
    df = pd.DataFrame([{
        "Open": float(v["open"]), "High": float(v["high"]),
        "Low": float(v["low"]), "Close": float(v["close"]),
        "Volume": float(v.get("volume", 0) or 0),
        "Date": v["datetime"],
    } for v in rows])
    df = df.iloc[::-1].reset_index(drop=True)  # 反转成时间升序
    df.index = pd.to_datetime(df["Date"])
    return df


def compute_votes(df: pd.DataFrame, rules: dict) -> dict:
    """对单只股票的历史数据算 5 指标投票，返回 signal / buy_count / sell_count / 详情。

    5 个指标各投一票（buy / sell / neutral）：
      - 50 日均线：价格站上=buy，跌破=sell
      - 200 日均线：同上
      - 布林带：贴近下轨=buy，贴近上轨=sell，中间=neutral
      - RSI：在自身均线上方=buy，下方=sell
      - 随机指标：超卖<20=buy，超买>80=sell，中间=neutral
    ≥threshold 票买→buy；≥threshold 票卖→sell；否则 hold。
    """
    close, high, low = df["Close"], df["High"], df["Low"]
    price = close.iloc[-1]
    votes = {}

    ema_s = EMAIndicator(close, window=rules["ema_short"]).ema_indicator().iloc[-1]
    ema_l = EMAIndicator(close, window=rules["ema_long"]).ema_indicator().iloc[-1]
    votes["ema_short"] = "buy" if price > ema_s else "sell"
    votes["ema_long"] = "buy" if price > ema_l else "sell"

    bb = BollingerBands(close, window=rules["bollinger_window"], window_dev=rules["bollinger_std"])
    hi, lo = bb.bollinger_hband().iloc[-1], bb.bollinger_lband().iloc[-1]
    if price <= lo + (hi - lo) * 0.25:
        votes["bollinger"] = "buy"
    elif price >= hi - (hi - lo) * 0.25:
        votes["bollinger"] = "sell"
    else:
        votes["bollinger"] = "neutral"

    rsi_series = RSIIndicator(close, window=rules["rsi_window"]).rsi()
    rsi = rsi_series.iloc[-1]
    rsi_ma = rsi_series.rolling(rules["rsi_window"]).mean().iloc[-1]
    votes["rsi"] = "buy" if rsi > rsi_ma else "sell"

    stoch = StochasticOscillator(high, low, close, window=rules["stoch_window"], smooth_window=rules["stoch_smooth"])
    k = stoch.stoch().iloc[-1]
    if k < 20:
        votes["stoch"] = "buy"
    elif k > 80:
        votes["stoch"] = "sell"
    else:
        votes["stoch"] = "neutral"

    buy_count = sum(1 for v in votes.values() if v == "buy")
    sell_count = sum(1 for v in votes.values() if v == "sell")
    th = rules.get("vote_threshold", 3)
    signal = "buy" if buy_count >= th else "sell" if sell_count >= th else "hold"

    flow = compute_money_flow(df)

    return {
        "signal": signal,
        "buy_count": buy_count,
        "sell_count": sell_count,
        "votes": votes,
        "price": round(float(price), 2),
        "rsi": round(float(rsi), 1),
        "flow": flow["label"],
        "mfi": flow["mfi"],
    }


def compute_money_flow(df: pd.DataFrame) -> dict:
    """用 MFI(资金流量)+ OBV(能量潮)推断资金流入/流出。

    美股没有 A 股式的"主力资金"真实数据，这里用量价指标推断方向：
      - MFI > 60 且 OBV 近 10 日上行 → 流入
      - MFI < 40 且 OBV 近 10 日下行 → 流出
      - 其余 → 中性
    """
    close, high, low, vol = df["Close"], df["High"], df["Low"], df["Volume"]

    # 成交量缺失（个别指数/ETF Volume 为 0）时无法判断
    if vol.tail(20).sum() == 0:
        return {"label": "n/a", "mfi": None}

    mfi = MFIIndicator(high, low, close, vol, window=14).money_flow_index().iloc[-1]
    obv = OnBalanceVolumeIndicator(close, vol).on_balance_volume()
    obv_now, obv_prev = obv.iloc[-1], obv.iloc[-11]  # 近 10 日 OBV 变化
    obv_rising = obv_now > obv_prev

    if mfi >= 60 and obv_rising:
        label = "流入"
    elif mfi <= 40 and not obv_rising:
        label = "流出"
    else:
        label = "中性"

    return {"label": label, "mfi": round(float(mfi), 1)}


def compute_leto_signals(vixy_change_pct, leaders_info: dict, leto_rules: dict) -> list:
    """根据 投资方法论生成提醒文字列表。

    - VIXY（VIX 代理 ETF）单日跳升：≥surge%→该上保险；≥jump%→警惕。
    - 龙头回撤到加仓区：自高点回撤≥阈值且信号转多。
    - DITM 时机：龙头处上升趋势且信号买。
    """
    out = []

    if vixy_change_pct is not None:
        if vixy_change_pct >= leto_rules["vixy_surge_pct"]:
            out.append(
                f"🛡️ 该上保险了：恐慌指标(VIXY)单日飙升 {vixy_change_pct:.0f}%，"
                f"考虑买 QQQ Put 对冲"
            )
        elif vixy_change_pct >= leto_rules["vixy_jump_pct"]:
            out.append(
                f"🛡️ 警惕：恐慌指标(VIXY)单日跳升 {vixy_change_pct:.0f}%，"
                f"恐慌升温，留意是否需对冲"
            )

    for sym, info in leaders_info.items():
        if info.get("pullback_pct", 0) >= leto_rules["leader_pullback_pct"] and info.get("signal") == "buy":
            out.append(
                f"📥 龙头加仓区：{sym} 自高点回撤 {info['pullback_pct']:.0f}% 且信号转多，"
                f"回调到位、趋势转多的加仓时机"
            )
        if info.get("signal") == "buy" and info.get("uptrend"):
            out.append(
                f"📈 DITM 时机：{sym} 处上升趋势，适合开 DITM Call（深度实值看涨期权，低成本高追踪）"
            )

    return out


def analyze_all() -> dict:
    """拉全名单数据、算所有信号，返回结构化报告 dict。"""
    key = _load_key()
    watchlist = json.load(open(os.path.join(BASE, "watchlist.json")))
    rules = json.load(open(os.path.join(BASE, "signal_rules.json")))
    vix_proxy = watchlist.get("vix_proxy", "VIXY")

    all_symbols = [s for g in watchlist["groups"].values() for s in g]
    results = {}
    vixy_change = None

    # Twelve Data 免费档限每分钟 8 次调用，分批+间隔避免限流
    for i, sym in enumerate(all_symbols):
        try:
            df = fetch_history(sym, key)
            if len(df) < rules["ema_long"]:
                results[sym] = {"error": f"数据不足({len(df)}天)"}
            elif sym == vix_proxy:
                price = float(df["Close"].iloc[-1])
                change = round((df["Close"].iloc[-1] / df["Close"].iloc[-2] - 1) * 100, 1)
                vixy_change = change
                results[sym] = {"price": round(price, 2), "change_pct": change, "is_vix_proxy": True}
            else:
                r = compute_votes(df, rules)
                high_1y = float(df["Close"].max())
                r["pullback_pct"] = round((high_1y - r["price"]) / high_1y * 100, 1)
                r["change_pct"] = round((df["Close"].iloc[-1] / df["Close"].iloc[-2] - 1) * 100, 1)
                r["uptrend"] = r["votes"].get("ema_short") == "buy" and r["votes"].get("ema_long") == "buy"
                results[sym] = r
        except Exception as e:
            results[sym] = {"error": str(e)[:120]}
        # 每 7 个停一下，避开每分钟限流
        if (i + 1) % 7 == 0 and i + 1 < len(all_symbols):
            time.sleep(60)

    leaders_info = {
        s: {
            "pullback_pct": results[s].get("pullback_pct", 0),
            "signal": results[s].get("signal"),
            "uptrend": results[s].get("uptrend"),
        }
        for s in watchlist["leaders"]
        if s in results and "error" not in results[s]
    }
    leto = compute_leto_signals(vixy_change, leaders_info, rules["leto"])

    bj = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    return {
        "generated_bj": bj,
        "vix_proxy": {"symbol": vix_proxy, "change_pct": vixy_change},
        "results": results,
        "leto_signals": leto,
        "groups": watchlist["groups"],
    }


if __name__ == "__main__":
    rep = analyze_all()
    os.makedirs(os.path.join(BASE, "reports"), exist_ok=True)
    stamp = rep["generated_bj"].replace(" ", "_").replace(":", "")
    path = os.path.join(BASE, "reports", f"report_{stamp}.json")
    json.dump(rep, open(path, "w"), ensure_ascii=False, indent=2)
    print(f"报告已生成: {path}")
    print(f"恐慌代理 {rep['vix_proxy']['symbol']}: 单日 {rep['vix_proxy']['change_pct']}%")
    buys = [s for s, r in rep["results"].items() if r.get("signal") == "buy"]
    sells = [s for s, r in rep["results"].items() if r.get("signal") == "sell"]
    errs = [s for s, r in rep["results"].items() if "error" in r]
    print(f"🟢 买入信号: {buys}")
    print(f"🔴 卖出信号: {sells}")
    print(f"⚪ 其余观望")
    if errs:
        print(f"⚠️ 拉取失败: {errs}")
    print(f"⚠️ 方法论提醒: {rep['leto_signals'] or '无'}")
