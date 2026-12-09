# -*- coding: utf-8 -*-
"""合并生成城市库主表 data/cities.csv。

输入：
  data/raw/admin_divisions.csv  地级行政区划代码表（民政部口径）
  data/raw/cities_seed.csv      已核验的实测指标（每行带来源 URL）
输出：
  data/cities.csv               城市库主表，未核验的指标留空

规则：
1. 行政区划表提供 code/name/province/level 骨架。
2. 种子表按 code 合并，同名指标以种子表为准。
3. 种子表里存在但行政区划表没有的代码（直辖市）单独补行，并标注 note。
4. 任何未核验的指标保持为空，由引擎按“城市 → 省 → 全国 → 占位假设”回退。
"""
from __future__ import annotations

import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
ADMIN = os.path.join(RAW, "admin_divisions.csv")
SEED = os.path.join(RAW, "cities_seed.csv")
OUT = os.path.join(ROOT, "data", "cities.csv")

INDICATOR_COLS = ["pop_wan", "gdp_per_capita_yuan", "disp_income_yuan", "urban_rate_pct",
                  "life_exp_years", "avg_school_years", "birth_rate_permil",
                  "death_rate_permil", "tertiary_enroll_pct", "unemployment_pct",
                  "tfr", "u5mr_permil", "imr_permil"]
EXTRA_COLS = ["pop_year", "gdp_year", "income_year", "source_urls", "note"]
HEADER = ["code", "name", "province", "level"] + INDICATOR_COLS + EXTRA_COLS


def read_csv(path):
    if not os.path.exists(path):
        print("缺少输入文件: %s" % path)
        sys.exit(1)
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    admin = read_csv(ADMIN)
    seed = read_csv(SEED)
    seed_by_code = {(r.get("code") or "").strip(): r for r in seed if (r.get("code") or "").strip()}

    rows = {}
    for r in admin:
        code = (r.get("code") or "").strip()
        if not code:
            continue
        rows[code] = {
            "code": code,
            "name": (r.get("name") or "").strip(),
            "province": (r.get("province") or "").strip(),
            "level": (r.get("level") or "prefecture").strip(),
            "note": (r.get("note") or "").strip(),
        }

    added = []
    for code, s in seed_by_code.items():
        if code not in rows:
            rows[code] = {"code": code, "name": (s.get("name") or "").strip(),
                          "province": (s.get("province") or "").strip(),
                          "level": "municipality",
                          "note": "行政区划表未收录（直辖市），由种子表补行"}
            added.append(code)
        row = rows[code]
        for col in INDICATOR_COLS + EXTRA_COLS:
            v = (s.get(col) or "").strip()
            if v:
                row[col] = v
        if s.get("name"):
            row["name"] = s["name"].strip()
        if s.get("province"):
            row["province"] = s["province"].strip()
        seed_note = (s.get("note") or "").strip()
        if seed_note:
            row["note"] = (row.get("note", "") + " | 实测口径：" + seed_note).strip(" |")

    out_rows = []
    for code in sorted(rows):
        r = rows[code]
        out_rows.append({h: r.get(h, "") for h in HEADER})

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        w.writerows(out_rows)

    total = len(out_rows)
    print("城市库主表: %s" % OUT)
    print("城市总数: %d（行政区划表 %d + 种子补行 %d）" % (total, len(admin), len(added)))
    if added:
        print("补行代码: %s" % ", ".join(added))
    print("指标填充率:")
    for col in INDICATOR_COLS:
        n = sum(1 for r in out_rows if r.get(col))
        print("  %-24s %3d/%d  %5.1f%%" % (col, n, total, 100.0 * n / total))


if __name__ == "__main__":
    main()
