# -*- coding: utf-8 -*-
"""每日数据管道（演示版）：扫描导出目录 → 合并进事实表 → 计算指标 → 产出面板数据包。

用法：
    python pipeline/run_daily.py                       # 用 mock/sample_downloads 跑一遍
    python pipeline/run_daily.py --dir D:\\Downloads    # 指向真实导出目录
    python pipeline/run_daily.py --dry-run             # 只识别、不写盘

设计要点（与真实内部版一致）：
  1. 按文件名关键词 + 修改时间取最新一份，不要求用户改文件名 / 挪文件；
  2. 事实表按 (日期, 油站, 渠道) 合并，只填空不覆盖 —— 毛利表和销量表可以分两次导；
  3. 价差只认 92# + 高德；
  4. 所有产物都是静态文件，面板用 <script> 加载，file:// 直接能开，不需要后端。
"""
from __future__ import annotations

import argparse
import calendar
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rules import Config, TIER_LABEL, analyze_station  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FACT_COLS = ["date", "station", "channel", "orders", "profit", "liters"]

HEADER_ALIASES = {
    "date": ["日期", "date"],
    "station": ["油站", "站点", "油站名称", "station"],
    "channel": ["渠道", "channel"],
    "orders": ["订单数", "订单量", "订单", "orders"],
    "profit": ["毛利(元)", "毛利（元）", "毛利", "profit"],
    "liters": ["升数", "销量", "升", "liters"],
}

KIND_RULES = [
    ("profit", "油品汇总情况", {".xlsx", ".xlsm"}),
    ("liters", "油站销量数据", {".xlsx", ".xlsm"}),
    ("spread", "价差", {".csv"}),
]


# ---------------------------------------------------------------- 读取与识别
def norm_header(cell) -> str:
    return str(cell or "").strip().replace("\n", "").replace(" ", "")


def map_headers(header_row: list) -> dict[str, int]:
    cells = [norm_header(c) for c in header_row]
    mapping: dict[str, int] = {}
    for key, aliases in HEADER_ALIASES.items():
        for i, c in enumerate(cells):
            if c in aliases:
                mapping[key] = i
                break
    return mapping


def pick_latest(folder: Path) -> dict[str, Path]:
    """按关键词找到每类文件的最新一份（按修改时间）。"""
    picked: dict[str, Path] = {}
    for p in sorted(folder.iterdir()):
        if not p.is_file():
            continue
        for kind, keyword, suffixes in KIND_RULES:
            if keyword in p.name and p.suffix.lower() in suffixes:
                if kind not in picked or p.stat().st_mtime > picked[kind].stat().st_mtime:
                    picked[kind] = p
    return picked


def read_xlsx_rows(path: Path) -> tuple[list[str], list[dict]]:
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    it = ws.iter_rows(values_only=True)
    header = list(next(it))
    mapping = map_headers(header)
    rows = []
    for raw in it:
        if raw is None or all(v is None for v in raw):
            continue
        rec = {}
        for key, idx in mapping.items():
            v = raw[idx] if idx < len(raw) else None
            rec[key] = v
        rows.append(rec)
    wb.close()
    return header, rows


def read_spread_csv(path: Path) -> tuple[list[dict], int]:
    """读价差表，只保留 92# + 高德；返回 (有效行, 被过滤行数)。"""
    rows, skipped = [], 0
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            oil = str(r.get("油品", "")).strip()
            src = str(r.get("来源", "")).strip()
            if oil != "92#" or src != "高德":
                skipped += 1
                continue
            rows.append({
                "date": str(r["日期"]).strip()[:10],
                "station": str(r["油站"]).strip(),
                "spread": float(r["价差"]),
            })
    return rows, skipped


# ---------------------------------------------------------------- 事实表合并
def load_fact(path: Path) -> dict[str, dict]:
    fact: dict[str, dict] = {}
    if not path.exists():
        return fact
    with open(path, "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            key = f"{r['date']}|{r['station']}|{r['channel']}"
            fact[key] = {c: r.get(c, "") for c in FACT_COLS}
    return fact


def save_fact(path: Path, fact: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FACT_COLS)
        w.writeheader()
        for key in sorted(fact):
            w.writerow(fact[key])


def merge_fact(fact: dict[str, dict], records: list[dict], fields: list[str]) -> dict:
    """只填空不覆盖：已有值保持不动，缺的字段才补上。"""
    stats = {"added": 0, "filled": 0, "skipped": 0}
    for rec in records:
        key = f"{rec['date']}|{rec['station']}|{rec['channel']}"
        if key not in fact:
            fact[key] = {c: "" for c in FACT_COLS}
            fact[key].update({"date": rec["date"], "station": rec["station"], "channel": rec["channel"]})
            stats["added"] += 1
        for fld in fields:
            v = rec.get(fld)
            if v is None or v == "":
                continue
            if fact[key].get(fld, "") == "":
                fact[key][fld] = v
                stats["filled"] += 1
            else:
                stats["skipped"] += 1
    return stats


def load_spread(path: Path) -> dict[str, float]:
    out: dict[str, float] = {}
    if not path.exists():
        return out
    with open(path, "r", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            out[f"{r['date']}|{r['station']}"] = float(r["spread"])
    return out


def save_spread(path: Path, spread: dict[str, float]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "station", "spread"])
        for k in sorted(spread):
            d, s = k.split("|", 1)
            w.writerow([d, s, round(spread[k], 4)])


def load_baseline(path: Path) -> dict[str, dict]:
    out = {}
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            out[r["油站"].strip()] = {
                "region": r["区域"].strip(), "owner": r["商务"].strip(),
                "lastOrders": int(float(r["上月订单"])), "lastProfit": float(r["上月毛利"]),
                "lastAvg": float(r["上月单均"]), "lastSpread": float(r["上月价差"]),
            }
    return out


# ---------------------------------------------------------------- 指标与数据包
def build_packet(fact: dict[str, dict], spread: dict[str, float], baseline: dict[str, dict],
                 cfg: Config) -> dict:
    dated = [r["date"] for r in fact.values() if r.get("date")]
    if not dated:
        raise SystemExit("事实表为空：没有可用的数据行")
    period_end = max(dated)
    month = period_end[:7]
    y, m, d = (int(x) for x in period_end.split("-"))
    days_elapsed = d
    days_in_month = calendar.monthrange(y, m)[1]

    agg: dict[str, dict] = defaultdict(lambda: {"orders": 0.0, "profit": 0.0, "liters": 0.0})
    daily: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
    spread_acc: dict[str, list[float]] = defaultdict(list)

    for r in fact.values():
        if not r["date"].startswith(month):
            continue
        s = r["station"]
        o = float(r["orders"]) if r["orders"] not in ("", None) else 0.0
        p = float(r["profit"]) if r["profit"] not in ("", None) else 0.0
        l = float(r["liters"]) if r["liters"] not in ("", None) else 0.0
        agg[s]["orders"] += o
        agg[s]["profit"] += p
        agg[s]["liters"] += l
        daily[s][r["date"]][0] += o
        daily[s][r["date"]][1] += p

    for k, v in spread.items():
        dte, s = k.split("|", 1)
        if dte.startswith(month):
            spread_acc[s].append(v)

    trend_days = sorted({r["date"] for r in fact.values() if r["date"].startswith(month)})[-14:]
    stations = []
    for name, base in baseline.items():
        a = agg.get(name)
        if not a or a["orders"] <= 0:
            continue
        sdays = spread_acc.get(name)
        spread_days = sum(sdays) / len(sdays) if sdays else None
        rec = analyze_station(
            name=name, region=base["region"], owner=base["owner"],
            orders=int(round(a["orders"])), profit=a["profit"], liters=a["liters"],
            spread_days=spread_days,
            last_orders=base["lastOrders"], last_profit=base["lastProfit"],
            last_avg=base["lastAvg"], last_spread=base["lastSpread"],
            days_elapsed=days_elapsed, days_in_month=days_in_month, cfg=cfg,
        )
        rec["trend"] = [round(daily[name][dd][1] / daily[name][dd][0], 3)
                        if daily[name].get(dd) and daily[name][dd][0] else None for dd in trend_days]
        stations.append(rec)

    order = {"red": 0, "yellow": 1, "blue": 2, "ok": 3}
    stations.sort(key=lambda x: (order[x["tier"]], x["gap"], x["devPct"]))

    tot_orders = sum(s["orders"] for s in stations)
    tot_profit = sum(s["profit"] for s in stations)
    exp_profit = sum(s["expected"] * s["orders"] for s in stations)
    counts = {t: sum(1 for s in stations if s["tier"] == t) for t in ("red", "yellow", "blue", "ok")}

    groups: dict[str, dict] = {}
    for s in stations:
        g = groups.setdefault(s["owner"], {"owner": s["owner"], "stations": 0, "pending": 0,
                                          "gap": 0.0, "monthImpact": 0.0, "ok": 0})
        g["stations"] += 1
        if s["tier"] in ("red", "yellow"):
            g["pending"] += 1
        if s["tier"] == "ok":
            g["ok"] += 1
        g["gap"] += s["gap"]
        g["monthImpact"] += s["monthImpact"]

    kpis = {
        "stations": len(stations),
        "pending": counts["red"] + counts["yellow"],
        "counts": counts,
        "gapTotal": round(sum(s["gap"] for s in stations), 2),
        "monthImpactTotal": round(sum(s["monthImpact"] for s in stations), 2),
        "avg": round(tot_profit / tot_orders, 4) if tot_orders else 0,
        "expectedAvg": round(exp_profit / tot_orders, 4) if tot_orders else 0,
        "orders": int(tot_orders),
    }

    return {
        "meta": {
            "generatedAt": date.today().isoformat(),
            "periodStart": f"{month}-01",
            "periodEnd": period_end,
            "daysElapsed": days_elapsed,
            "daysInMonth": days_in_month,
            "trendDays": trend_days,
            "b": cfg.b,
            "opsShare": cfg.ops_share,
            "thresholds": {"redDev": cfg.red_dev, "yellowDev": cfg.yellow_dev,
                           "structuralBand": cfg.structural_band},
            "tierLabel": TIER_LABEL,
            "notice": "演示数据由 mock/make_mock.py 伪随机生成，不含任何真实站点、姓名或金额。",
        },
        "kpis": kpis,
        "groups": sorted(groups.values(), key=lambda g: g["owner"]),
        "stations": stations,
    }


def write_data_packet(packet: dict, out_js: Path) -> None:
    out_js.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(packet, ensure_ascii=False, separators=(",", ":"))
    out_js.write_text("/* 由 pipeline/run_daily.py 自动生成，请勿手改 */\nwindow.DJ_DEMO = " + body + ";\n",
                      encoding="utf-8")


# ---------------------------------------------------------------- 主流程
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="单均监控 · 每日数据管道（演示版）")
    ap.add_argument("--dir", default=str(ROOT / "mock" / "sample_downloads"), help="导出文件所在目录")
    ap.add_argument("--data", default=str(ROOT / "data"), help="事实表/中间产物目录")
    ap.add_argument("--out", default=str(ROOT / "demo" / "data" / "mock-data.js"), help="面板数据包输出路径")
    ap.add_argument("--baseline", default=None, help="上月基线快照 CSV（默认取 --dir 里的 基线 文件）")
    ap.add_argument("--date", default=None, help="价差表无日期时手工指定截止日 YYYY-MM-DD（演示版未使用）")
    ap.add_argument("--dry-run", action="store_true", help="只识别文件，不写盘")
    args = ap.parse_args(argv)

    src_dir = Path(args.dir)
    if not src_dir.exists():
        raise SystemExit(f"目录不存在: {src_dir}")
    picked = pick_latest(src_dir)
    baseline_path = Path(args.baseline) if args.baseline else None
    if baseline_path is None:
        cands = [p for p in src_dir.iterdir() if "基线" in p.name and p.suffix.lower() == ".csv"]
        baseline_path = cands[0] if cands else None
    if baseline_path is None:
        raise SystemExit("找不到上月基线快照（文件名含「基线」的 csv）")
    if "profit" not in picked and "liters" not in picked:
        raise SystemExit("目录里没有找到「油品汇总情况」或「油站销量数据」xlsx")

    print("== 识别到的文件 ==")
    for k, p in picked.items():
        print(f"  {k:7s} {p.name}")
    print(f"  baseline {baseline_path.name}")
    if args.dry_run:
        print("(dry-run：不写盘)")
        return 0

    data_dir = Path(args.data)
    fact = load_fact(data_dir / "fact_daily.csv")
    report = {"profit": {"added": 0, "filled": 0, "skipped": 0}, "liters": {"added": 0, "filled": 0, "skipped": 0}}

    if "profit" in picked:
        _, rows = read_xlsx_rows(picked["profit"])
        recs = []
        for r in rows:
            if not r.get("date") or not r.get("station"):
                continue
            recs.append({
                "date": str(r["date"])[:10], "station": str(r["station"]).strip(),
                "channel": str(r.get("channel") or "默认").strip(),
                "orders": r.get("orders"), "profit": r.get("profit"),
            })
        report["profit"] = merge_fact(fact, recs, ["orders", "profit"])
    if "liters" in picked:
        _, rows = read_xlsx_rows(picked["liters"])
        recs = []
        for r in rows:
            if not r.get("date") or not r.get("station"):
                continue
            recs.append({
                "date": str(r["date"])[:10], "station": str(r["station"]).strip(),
                "channel": str(r.get("channel") or "默认").strip(),
                "liters": r.get("liters"),
            })
        report["liters"] = merge_fact(fact, recs, ["liters"])

    save_fact(data_dir / "fact_daily.csv", fact)
    print("== 事实表合并（只填空不覆盖）==")
    print(f"  毛利表: 新增 {report['profit']['added']} 行 / 填值 {report['profit']['filled']} / 保留原值 {report['profit']['skipped']}")
    print(f"  销量表: 新增 {report['liters']['added']} 行 / 填值 {report['liters']['filled']} / 保留原值 {report['liters']['skipped']}")

    spread = load_spread(data_dir / "spread_daily.csv")
    if "spread" in picked:
        rows, skipped = read_spread_csv(picked["spread"])
        for r in rows:
            spread[f"{r['date']}|{r['station']}"] = r["spread"]
        save_spread(data_dir / "spread_daily.csv", spread)
        print(f"== 价差表 ==\n  有效 92#+高德 {len(rows)} 行，过滤掉 95#/其他来源 {skipped} 行")

    cfg = Config()
    packet = build_packet(fact, spread, load_baseline(baseline_path), cfg)
    write_data_packet(packet, Path(args.out))
    k = packet["kpis"]
    print("== 面板数据包 ==")
    print(f"  {Path(args.out)}")
    print(f"  截止 {packet['meta']['periodEnd']} · {k['stations']} 站 · 待处理 {k['pending']}（红 {k['counts']['red']} / 黄 {k['counts']['yellow']}）· 缺口 {k['gapTotal']:,.0f} 元")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
