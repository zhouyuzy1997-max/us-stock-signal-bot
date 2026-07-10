import pandas as pd
import numpy as np
from fetch_and_analyze import compute_votes, compute_leto_signals

LETO_RULES = {"vixy_jump_pct": 10, "vixy_surge_pct": 20, "leader_pullback_pct": 15, "overheat_rsi": 75}

RULES = {"vote_threshold": 3, "rsi_window": 14, "ema_short": 50, "ema_long": 200,
         "bollinger_window": 20, "bollinger_std": 2, "stoch_window": 14, "stoch_smooth": 3}


def make_df(close_values):
    """造一段假的价格数据用于测试"""
    n = len(close_values)
    idx = pd.date_range("2025-01-01", periods=n, freq="D")
    return pd.DataFrame({
        "Open": close_values,
        "High": [c * 1.01 for c in close_values],
        "Low": [c * 0.99 for c in close_values],
        "Close": close_values,
        "Volume": [1_000_000] * n,
    }, index=idx)


def _trend_with_noise(start, end, n, noise=8, seed=1):
    """造一段有真实波动的趋势数据（不是直线，带正弦+随机噪声）。"""
    rng = np.random.default_rng(seed)
    base = np.linspace(start, end, n)
    wave = np.sin(np.linspace(0, 12, n)) * noise
    jitter = rng.normal(0, noise * 0.4, n)
    return list(base + wave + jitter)


def test_uptrend_recognized_by_trend_indicators():
    # 真实上涨形态：均线类指标应识别出 buy 方向（价格站上 50/200 均线）
    close = _trend_with_noise(100, 280, 260, seed=1)
    votes = compute_votes(make_df(close), RULES)
    # 趋势指标（均线）应判定多头
    assert votes["votes"]["ema_short"] == "buy"
    assert votes["votes"]["ema_long"] == "buy"


def test_downtrend_recognized_by_trend_indicators():
    # 真实下跌形态：均线类指标应识别出 sell 方向
    close = _trend_with_noise(280, 100, 260, seed=2)
    votes = compute_votes(make_df(close), RULES)
    assert votes["votes"]["ema_short"] == "sell"
    assert votes["votes"]["ema_long"] == "sell"


def test_pullback_in_uptrend_triggers_buy_signal():
    # 上涨趋势中的回调（贴近布林下轨 + 随机指标超卖）→ 多个买入指标共振
    close = _trend_with_noise(100, 280, 250, seed=3)
    close += [close[-1] * 0.90, close[-1] * 0.86, close[-1] * 0.84]  # 末尾急跌制造回调
    votes = compute_votes(make_df(close), RULES)
    # 回调到位时，应有买入指标触发（布林或随机指标转 buy）
    assert votes["buy_count"] >= 1


def test_result_has_required_fields():
    close = list(np.linspace(100, 300, 260))
    v = compute_votes(make_df(close), RULES)
    for field in ("signal", "buy_count", "sell_count", "votes", "price", "rsi"):
        assert field in v


# ---------------- 方法论逻辑信号测试 ----------------

def test_vixy_surge_triggers_insurance():
    # VIXY 单日大涨 25% > 20% → 触发"该上保险"
    signals = compute_leto_signals(vixy_change_pct=25, leaders_info={}, leto_rules=LETO_RULES)
    assert any("保险" in s for s in signals)


def test_vixy_moderate_jump_triggers_warning():
    # VIXY 涨 12%（10~20 之间）→ 触发"警惕"但非"上保险"
    signals = compute_leto_signals(vixy_change_pct=12, leaders_info={}, leto_rules=LETO_RULES)
    assert any("警惕" in s for s in signals)
    assert not any("保险" in s for s in signals)


def test_calm_vixy_no_signal():
    # VIXY 平静（涨 2%）→ 不触发任何 VIXY 相关提醒
    signals = compute_leto_signals(vixy_change_pct=2, leaders_info={}, leto_rules=LETO_RULES)
    assert not any("保险" in s or "警惕" in s for s in signals)


def test_leader_pullback_triggers_addzone():
    # NVDA 从高点回撤 20% > 15% 且信号转多 → 触发加仓区
    leaders = {"NVDA": {"pullback_pct": 20, "signal": "buy", "uptrend": False}}
    signals = compute_leto_signals(vixy_change_pct=2, leaders_info=leaders, leto_rules=LETO_RULES)
    assert any("加仓" in s and "NVDA" in s for s in signals)


def test_leader_uptrend_triggers_ditm():
    # MSFT 处上升趋势且信号买 → 触发 DITM 时机
    leaders = {"MSFT": {"pullback_pct": 3, "signal": "buy", "uptrend": True}}
    signals = compute_leto_signals(vixy_change_pct=2, leaders_info=leaders, leto_rules=LETO_RULES)
    assert any("DITM" in s and "MSFT" in s for s in signals)
