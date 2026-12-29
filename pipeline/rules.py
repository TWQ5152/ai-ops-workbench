# -*- coding: utf-8 -*-
"""单均监控的核心口径（演示版，纯函数，无 IO，便于测试）。

术语：
  单均       = 毛利 ÷ 订单数（元/单）
  价差       = 本站相对竞对的 92# 价差（元/升），只用 92# + 高德，且两边同为期间日均
  预期单均   = 上月单均 + b × (本月价差 − 上月价差)          b 默认 3.0
  偏差率     = (本月单均 − 预期单均) ÷ 预期单均
  月影响     = 全月预估毛利 − 上月毛利（"钱"，可正可负）
  责任缺口   = min(0, (预期单均 − 本月单均) × 全月预估订单)（只算负向，不与超额站相抵）
  价差需提   = (预期单均 − 本月单均) × (1 − 运营可消化占比) ÷ b
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    b: float = 3.0                # 价差→单均 弹性
    structural_band: float = 0.05  # |Δ价差| 小于该值视为「价差持平」，不计算达标率
    red_dev: float = -0.15        # 偏差率 ≤ 该值 → 红
    yellow_dev: float = -0.08     # 偏差率 ≤ 该值 → 黄；< 0 → 蓝（观察）；≥ 0 → 达标
    ops_share: float = 0.30       # 缺口里运营手段（优惠/渠道）可消化的比例
    spread_easy: float = 0.10     # 价差需提 ≤ 0.10 元/升 → 容易
    spread_feasible: float = 0.20 # ≤ 0.20 → 可行；> 0.20 → 偏难


TIER_LABEL = {"red": "红", "yellow": "黄", "blue": "蓝", "ok": "达标"}
SPREAD_LEVEL = {"easy": "容易", "ok": "可行", "hard": "偏难", "none": "—"}


def expected_avg(last_avg: float, last_spread: float, cur_spread: float, cfg: Config) -> float:
    """预期单均：上月单均 + b × 价差变化。"""
    return last_avg + cfg.b * (cur_spread - last_spread)


def tier_of(dev_pct: float, cfg: Config) -> str:
    if dev_pct <= cfg.red_dev:
        return "red"
    if dev_pct <= cfg.yellow_dev:
        return "yellow"
    if dev_pct < 0:
        return "blue"
    return "ok"


def rho_of(actual_change: float, d_spread: float, cfg: Config) -> float | None:
    """价差扩大组的「达标率」：实际单均提升 ÷ 模型预期提升。

    护栏：|Δ价差| < structural_band 视为价差没动，不计算（返回 None），
    避免分母接近 0 时算出 300%、1000% 这类无意义数字。
    """
    if abs(d_spread) < cfg.structural_band:
        return None
    return actual_change / (cfg.b * d_spread)


def spread_need(expected: float, avg: float, cfg: Config) -> tuple[float, str]:
    """追平到预期单均所需提的价差，及可行性分档。"""
    gap_per_order = expected - avg
    if gap_per_order <= 0:
        return 0.0, "none"
    need = gap_per_order * (1 - cfg.ops_share) / cfg.b
    if need <= cfg.spread_easy:
        return need, "easy"
    if need <= cfg.spread_feasible:
        return need, "ok"
    return need, "hard"


def month_projection(
    *, avg: float, orders: int, profit: float, days_elapsed: int, days_in_month: int,
    last_profit: float,
) -> dict:
    """全月预估：按本月日均外推剩余天数。"""
    safe_days = max(1, days_elapsed)
    daily_orders = orders / safe_days
    projected_orders = daily_orders * days_in_month
    projected_profit = profit + avg * daily_orders * (days_in_month - safe_days)
    month_impact = projected_profit - last_profit
    return {
        "projected_orders": round(projected_orders, 0),
        "projected_profit": round(projected_profit, 2),
        "month_impact": round(month_impact, 2),
    }


def analyze_station(
    *, name: str, region: str, owner: str,
    orders: int, profit: float, liters: float, spread_days: float | None,
    last_orders: int, last_profit: float, last_avg: float, last_spread: float,
    days_elapsed: int, days_in_month: int, cfg: Config,
) -> dict:
    avg = profit / orders if orders else 0.0
    cur_spread = spread_days if spread_days is not None else last_spread
    exp = expected_avg(last_avg, last_spread, cur_spread, cfg)
    dev = avg - exp
    dev_pct = dev / exp if exp else 0.0
    actual_change = avg - last_avg
    d_spread = cur_spread - last_spread
    rho = rho_of(actual_change, d_spread, cfg)
    proj = month_projection(avg=avg, orders=orders, profit=profit, days_elapsed=days_elapsed,
                            days_in_month=days_in_month, last_profit=last_profit)
    gap = min(0.0, (avg - exp) * proj["projected_orders"])
    need, need_level = spread_need(exp, avg, cfg)

    return {
        "name": name, "region": region, "owner": owner,
        "orders": orders, "profit": round(profit, 2), "liters": round(liters, 1),
        "avg": round(avg, 4), "lastAvg": round(last_avg, 4),
        "spread": round(cur_spread, 4), "lastSpread": round(last_spread, 4),
        "dSpread": round(d_spread, 4), "expected": round(exp, 4),
        "dev": round(dev, 4), "devPct": round(dev_pct, 4),
        "rho": None if rho is None else round(rho, 3),
        "tier": tier_of(dev_pct, cfg),
        "monthImpact": proj["month_impact"], "gap": round(gap, 2),
        "needSpread": round(need, 4), "needLevel": need_level,
    }
