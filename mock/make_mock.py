# -*- coding: utf-8 -*-
"""生成演示用的 mock 数据（全部为程序伪造，不含任何真实站点/姓名/金额）。

产出到 mock/sample_downloads/：
  油品汇总情况 (1).xlsx   —— 订单数 + 毛利（模拟系统导出的「毛利表」）
  油站销量数据 (1).xlsx   —— 升数（模拟系统导出的「销量表」，与毛利表分开导出）
  高德日价差留存-示例.csv —— 逐日价差（含 95#/其他来源的干扰行，管道只认 92#+高德）
  上月基线-快照.csv       —— 上月均值快照（订单/毛利/单均/价差），用于算「预期单均」

用法：python mock/make_mock.py
"""
from __future__ import annotations

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook

SEED = 20261229
OUT = Path(__file__).resolve().parent / "sample_downloads"

PERIOD_START = date(2026, 12, 1)
PERIOD_END = date(2026, 12, 28)          # 数据截止日（模拟「昨天」）
DAYS = (PERIOD_END - PERIOD_START).days + 1
LAST_MONTH_DAYS = 30

N_STATIONS = 640
REGIONS = ["示例一区", "示例二区", "示例三区", "示例四区"]
OWNERS = ["商务A", "商务B", "商务C", "商务D", "商务E",
          "商务F", "商务G", "商务H", "商务I", "商务J"]
CHANNELS = [("到店", 0.62), ("线上", 0.38)]

B_TRUE = 3.0  # 价差→单均 的弹性（与 pipeline/rules.py 默认值一致）


def clip(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def build_stations(rng: random.Random) -> list[dict]:
    stations = []
    for i in range(1, N_STATIONS + 1):
        last_avg = clip(rng.gauss(1.85, 0.22), 1.10, 2.80)
        last_spread = clip(rng.gauss(0.65, 0.18), 0.20, 1.30)
        last_orders = rng.randint(500, 2600)
        stations.append({
            "id": f"S{i:03d}",
            "name": f"示例站-{i:03d}",
            "region": REGIONS[(i - 1) * len(REGIONS) // N_STATIONS],
            "owner": OWNERS[(i - 1) * len(OWNERS) // N_STATIONS],
            "last_avg": round(last_avg, 4),
            "last_spread": round(last_spread, 4),
            "last_orders": last_orders,
            "last_profit": round(last_avg * last_orders, 2),
        })
    return stations


def plan_current(rng: random.Random, s: dict) -> dict:
    """决定该站本月走势：价差变动 → 预期单均 → 实际单均（含一部分刻意掉队）。"""
    # 价差变化：多数小幅波动，少量明显扩大/缩小
    r = rng.random()
    if r < 0.08:
        d_spread = round(rng.uniform(0.08, 0.22), 4)      # 明显扩大
    elif r < 0.16:
        d_spread = round(-rng.uniform(0.08, 0.22), 4)     # 明显缩小
    else:
        d_spread = round(rng.gauss(0.0, 0.05), 4)
    if s["id"] in {"S011", "S077", "S123", "S208", "S356", "S440", "S512", "S599"}:
        d_spread = 0.0  # 少数站本月无价差数据（测试兜底逻辑）
        no_spread = True
    else:
        no_spread = False

    expected = s["last_avg"] + B_TRUE * d_spread

    # 约 20% 的站跑输预期（形成红/黄/蓝），其余达标
    u = rng.random()
    if u < 0.07:
        bias = rng.uniform(-0.30, -0.16)     # 红
    elif u < 0.17:
        bias = rng.uniform(-0.155, -0.085)   # 黄
    elif u < 0.30:
        bias = rng.uniform(-0.080, -0.005)   # 蓝（观察）
    else:
        bias = rng.gauss(0.015, 0.030)       # 达标
    cur_avg = max(0.6, expected * (1 + bias))

    orders = max(60, int(round(s["last_orders"] * rng.uniform(0.92, 1.08))))
    return {
        "avg": cur_avg,
        "spread": None if no_spread else round(clip(s["last_spread"] + d_spread, 0.15, 1.6), 4),
        "orders": orders,
        "no_spread": no_spread,
    }


def split_channels(rng: random.Random, total: int) -> list[tuple[str, int, int]]:
    online = int(round(total * CHANNELS[1][1]))
    offline = total - online
    # 让比例每天略有波动
    jitter = int(round(online * rng.uniform(-0.08, 0.08)))
    online = max(0, online + jitter)
    offline = total - online
    return [(CHANNELS[0][0], offline, total), (CHANNELS[1][0], online, total)]


def generate(rng: random.Random) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    stations = build_stations(rng)

    wb_profit = Workbook(write_only=True)
    ws_profit = wb_profit.create_sheet("油品汇总")
    ws_profit.append(["日期", "油站", "渠道", "订单数", "毛利(元)"])
    wb_liters = Workbook(write_only=True)
    ws_liters = wb_liters.create_sheet("油站销量")
    ws_liters.append(["日期", "油站", "渠道", "订单数", "升数"])

    spread_rows: list[list] = []
    spread_extra: list[list] = []

    for s in stations:
        plan = plan_current(rng, s)
        cur_avg = plan["avg"]
        days = [PERIOD_START + timedelta(days=k) for k in range(DAYS)]
        # 按天拆分订单（周末略高，带随机抖动）
        weights = []
        for k, d in enumerate(days):
            w = 1.0 + 0.10 * math.sin((k + rng.uniform(0, 0.1)) * 2 * math.pi / 7.0)
            w *= rng.uniform(0.90, 1.10)
            weights.append(w)
        wsum = sum(weights)
        day_orders = [max(1, int(round(plan["orders"] * w / wsum))) for w in weights]

        for k, d in enumerate(days):
            ds = d.isoformat()
            # 当日单均：围绕月目标波动，保证月度均值贴近目标
            avg_day = cur_avg * (1 + rng.uniform(-0.06, 0.06))
            profit_total = avg_day * day_orders[k]
            liters_per_order = rng.uniform(25.0, 29.5)
            liters_total = day_orders[k] * liters_per_order
            for ch, n, _ in split_channels(rng, day_orders[k]):
                if n <= 0:
                    continue
                ws_profit.append([ds, s["name"], ch, n, round(profit_total * n / day_orders[k], 2)])
                ws_liters.append([ds, s["name"], ch, n, round(liters_total * n / day_orders[k], 2)])

            # 价差：92# + 高德（有效行）
            if plan["spread"] is not None and rng.random() > 0.02:
                spread_rows.append([ds, s["name"], "92#", "高德",
                                    round(plan["spread"] + rng.uniform(-0.04, 0.04), 3)])
                # 干扰行：95# 与 其他来源（应被管道过滤）
                if rng.random() < 0.12:
                    spread_extra.append([ds, s["name"], "95#", "高德",
                                         round(plan["spread"] + rng.uniform(0.05, 0.25), 3)])
                if rng.random() < 0.10:
                    spread_extra.append([ds, s["name"], "92#", "油站公众号",
                                         round(plan["spread"] + rng.uniform(-0.1, 0.3), 3)])

    wb_profit.save(OUT / "油品汇总情况 (1).xlsx")
    wb_liters.save(OUT / "油站销量数据 (1).xlsx")

    with open(OUT / "高德日价差留存-示例.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["日期", "油站", "油品", "来源", "价差"])
        w.writerows(spread_rows + spread_extra)

    with open(OUT / "上月基线-快照.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["油站", "区域", "商务", "上月订单", "上月毛利", "上月单均", "上月价差"])
        for s in stations:
            w.writerow([s["name"], s["region"], s["owner"], s["last_orders"],
                        s["last_profit"], s["last_avg"], s["last_spread"]])

    print(f"mock 数据已生成 → {OUT}")
    for p in sorted(OUT.iterdir()):
        print(f"  {p.name}  {p.stat().st_size / 1024:.0f} KB")


def main() -> None:
    generate(random.Random(SEED))


if __name__ == "__main__":
    main()
