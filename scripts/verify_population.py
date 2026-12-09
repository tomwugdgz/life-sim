# -*- coding: utf-8 -*-
"""群体级核验：录取率是否跟随城市比例、三年选择次数、运势分布与相关性。

用法：
    python scripts/verify_population.py            # 默认 4 城 × 200 人
    python scripts/verify_population.py 300        # 每城 300 人
"""
from __future__ import annotations

import json
import os
import statistics
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from life_sim.cities import CityLibrary
from life_sim.engine import Life, RulePolicy, create_person

CITIES = ["110000", "310000", "510100", "440300"]


def run_city(lib, code, n, seed0, chaos=1.0):
    first = defaultdict(lambda: {"n": 0, "ok": 0, "rate": []})
    tri = []
    dec_total = []
    labels = defaultdict(int)
    corr = []
    income_growth_by_label = defaultdict(list)
    for i in range(n):
        seed = seed0 + i
        person, _ = create_person(lib, city_code=code, seed=seed)
        life = Life(person, lib, RulePolicy(), seed, chaos)
        life.run(auto=True)
        s = life.summary()

        seen = set()
        for e in s["exams"]:
            name = e["exam"]
            if name in seen:          # 复读重考只算首次
                continue
            seen.add(name)
            d = first[name]
            d["n"] += 1
            d["ok"] += 1 if e["admitted"] else 0
            if name == "高考专科线":
                # 专科线只在本科落榜者中比较，期望值是条件概率
                m = e.get("marginal_rate", 0.0)
                d["rate"].append(m / (1.0 - e["rate"] + m))
            else:
                d["rate"].append(e["rate"])

        log = s["decisions"]
        dec_total.append(len(log))
        tri.append(sum(1 for d in log if d.get("key") == "triennial"))

        fo = s["fortune"]
        for k, v in fo["label_counts"].items():
            labels[k] += v
        c = fo["comparison"]
        if c.get("fortune_vs_income_growth") is not None:
            corr.append(c["fortune_vs_income_growth"])
        for k, v in (c.get("avg_income_growth_by_label") or {}).items():
            income_growth_by_label[k].append(v)

    exams = {}
    for name, d in first.items():
        exp = statistics.mean(d["rate"]) if d["rate"] else None
        got = d["ok"] / d["n"] if d["n"] else None
        exams[name] = {"n": d["n"], "admitted_rate": round(got, 4) if got is not None else None,
                       "expected_rate": round(exp, 4) if exp is not None else None,
                       "gap": round(got - exp, 4) if (got is not None and exp is not None) else None}
    tot = sum(labels.values()) or 1
    return {
        "city": lib.get(code).name if lib.get(code) else code,
        "n": n,
        "exams": exams,
        "decisions_per_life": round(statistics.mean(dec_total), 2),
        "triennial_per_life": round(statistics.mean(tri), 2),
        "triennial_min_max": [min(tri), max(tri)],
        "fortune_label_share": {k: round(v / tot, 4) for k, v in sorted(labels.items())},
        "fortune_income_corr_mean": round(statistics.mean(corr), 4) if corr else None,
        "income_growth_by_label": {k: round(statistics.mean(v), 4)
                                   for k, v in sorted(income_growth_by_label.items())},
    }


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    lib = CityLibrary()
    out = {"per_city": [run_city(lib, c, n, 1000 + 7919 * idx) for idx, c in enumerate(CITIES)]}
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
