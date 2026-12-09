# -*- coding: utf-8 -*-
"""批量模拟与群体统计。"""
from __future__ import annotations

import statistics
import uuid
from typing import Dict, List, Optional

from .cities import CityLibrary
from .engine import Life, RulePolicy, create_person


def _pct(vals: List[float], q: float) -> Optional[float]:
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 2)


def aggregate_rows(rows: List[dict]) -> dict:
    """对已存储的人生行做聚合，字段与 lives 表一致。"""
    n = len(rows)
    if n == 0:
        return {"n": 0}
    ages = [r["death_age"] for r in rows if r.get("death_age") is not None]
    peak = [r["peak_income"] for r in rows if r.get("peak_income") is not None]
    life_inc = [r["lifetime_income"] for r in rows if r.get("lifetime_income") is not None]
    edu = {}
    for r in rows:
        k = str(r.get("education_level"))
        edu[k] = edu.get(k, 0) + 1
    mbti = {}
    for r in rows:
        k = r.get("mbti_type") or "未知"
        mbti[k] = mbti.get(k, 0) + 1
    cities = {}
    for r in rows:
        k = r.get("city_name") or "未知"
        cities[k] = cities.get(k, 0) + 1
    return {
        "n": n,
        "death_age": {
            "mean": round(statistics.mean(ages), 2) if ages else None,
            "median": round(statistics.median(ages), 2) if ages else None,
            "p10": _pct(ages, 0.10), "p90": _pct(ages, 0.90),
            "min": min(ages) if ages else None, "max": max(ages) if ages else None,
        },
        "married_rate": round(sum(1 for r in rows if r.get("married")) / n, 4),
        "mean_children": round(sum(r.get("children") or 0 for r in rows) / n, 3),
        "peak_income": {"median": _pct(peak, 0.5), "p10": _pct(peak, 0.1), "p90": _pct(peak, 0.9)},
        "lifetime_income": {"median": _pct(life_inc, 0.5)},
        "education_distribution": {k: round(v / n, 4) for k, v in sorted(edu.items())},
        "mbti_distribution": dict(sorted(mbti.items(), key=lambda kv: -kv[1])),
        "city_distribution": dict(sorted(cities.items(), key=lambda kv: -kv[1])[:20]),
    }


def run_batch(lib: CityLibrary, n: int, city_code: Optional[str] = None,
              seed: Optional[int] = None, sex: Optional[str] = None,
              policy=None, store=None, progress=None, chaos: float = 1.0) -> dict:
    """跑 n 条人生，返回统计结果。可选把每条人生写入 store。"""
    batch_id = uuid.uuid4().hex[:12]
    rows: List[dict] = []
    for i in range(n):
        s = None if seed is None else seed + i
        person, _ = create_person(lib, city_code=city_code, sex=sex, seed=s)
        life = Life(person, lib, policy or RulePolicy(), s, chaos)
        life.run(auto=True)
        summary = life.summary()
        if store is not None:
            store.save_life(life, summary, batch_id)
        rows.append({
            "death_age": summary["death_age"],
            "education_level": summary["education_level"],
            "married": int(summary["married"]),
            "has_partner": int(summary["final_state"].get("partner", False)),
            "children": summary["children"],
            "peak_income": summary["peak_income"],
            "lifetime_income": summary["lifetime_income"],
            "final_savings": summary["final_savings"],
            "mbti_type": summary["mbti"]["type"],
            "city_name": summary["city"]["name"],
        })
        if progress:
            progress(i + 1, n)
    stats = aggregate_rows(rows)
    stats["batch_id"] = batch_id
    stats["params"] = {"n": n, "city_code": city_code, "seed": seed, "sex": sex,
                       "chaos": chaos}
    if store is not None:
        store.save_batch(batch_id, n, stats["params"], stats)
    return stats
