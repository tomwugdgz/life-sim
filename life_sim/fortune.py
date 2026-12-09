# -*- coding: utf-8 -*-
"""流年与大运起伏。

口径说明
--------
把八字结构转成每年一个 -1..1 的"运势分"，用于在模拟中制造起伏：
1. 流年天干与日主的十神关系给分（正印、正官、正财、食神偏吉，七杀、伤官、劫财偏凶）。
2. 流年干支五行落在喜用给正分，落在忌神给负分。
3. 流年地支与日支、年支的冲、合、刑、害关系给分。
4. 大运按同样规则计算，权重减半。

**这是建模假设，不是命理预测。** 分数只影响模拟里的概率与涨跌幅度，
让人生轨迹出现有结构的起伏，而不是单调上升。
"""
from __future__ import annotations

import math
from typing import Dict, List

from .bazi import (GAN_WUXING, ZHI_WUXING, BaziChart, ten_god, year_ganzhi)

TEN_GOD_WEIGHT = {
    "正印": 0.25, "偏印": -0.05, "正官": 0.20, "七杀": -0.20,
    "正财": 0.20, "偏财": 0.05, "食神": 0.20, "伤官": -0.15,
    "比肩": 0.05, "劫财": -0.20,
}

LIU_CHONG = {("子", "午"), ("丑", "未"), ("寅", "申"), ("卯", "酉"), ("辰", "戌"), ("巳", "亥")}
LIU_HE = {("子", "丑"), ("寅", "亥"), ("卯", "戌"), ("辰", "酉"), ("巳", "申"), ("午", "未")}
XIANG_HAI = {("子", "未"), ("丑", "午"), ("寅", "巳"), ("卯", "辰"), ("申", "亥"), ("酉", "戌")}
XING_GROUPS = [set("寅巳申"), set("丑戌未"), {"子", "卯"}]
ZI_XING = {"辰", "午", "酉", "亥"}


def _pair(a: str, b: str) -> tuple:
    return (a, b) if (a, b) in LIU_CHONG or (a, b) in LIU_HE or (a, b) in XIANG_HAI else (b, a)


def branch_relations(a: str, b: str) -> List[tuple]:
    """返回 [(关系名, 分值)]。"""
    out = []
    if a == b:
        if a in ZI_XING:
            out.append(("自刑", -0.20))
        return out
    p = (a, b)
    q = (b, a)
    if p in LIU_CHONG or q in LIU_CHONG:
        out.append(("六冲", -0.30))
    if p in LIU_HE or q in LIU_HE:
        out.append(("六合", 0.25))
    if p in XIANG_HAI or q in XIANG_HAI:
        out.append(("相害", -0.15))
    for g in XING_GROUPS:
        if a in g and b in g:
            out.append(("相刑", -0.20))
            break
    return out


def _score_ganzhi(chart: BaziChart, gz: str, weight: float, factors: List[str], label: str) -> float:
    gan, zhi = gz[0], gz[1]
    s = 0.0
    god = ten_god(chart.day_master, gan)
    s += TEN_GOD_WEIGHT.get(god, 0.0) * weight
    factors.append("%s天干%s为%s(%+.2f)" % (label, gan, god, TEN_GOD_WEIGHT.get(god, 0.0) * weight))
    for ch, wx in ((gan, GAN_WUXING[gan]), (zhi, ZHI_WUXING[zhi])):
        if wx in chart.favorable:
            s += 0.25 * weight
            factors.append("%s%s属喜用%s(%+.2f)" % (label, ch, wx, 0.25 * weight))
        elif wx in chart.unfavorable:
            s -= 0.25 * weight
            factors.append("%s%s属忌神%s(%+.2f)" % (label, ch, wx, -0.25 * weight))
    for target, tname in ((chart.day_pillar.zhi, "日支"), (chart.year_pillar.zhi, "年支")):
        for name, val in branch_relations(zhi, target):
            s += val * weight
            factors.append("%s地支%s与%s%s(%+.2f)" % (label, zhi, tname, name, val * weight))
    return s


def _raw(chart: BaziChart, age: int, year: int):
    liunian = year_ganzhi(year)
    dayun = chart.luck_at(age)
    factors: List[str] = []
    raw = _score_ganzhi(chart, liunian, 1.0, factors, "流年")
    if dayun != chart.month_pillar.name or age >= chart.luck_start_age:
        raw += _score_ganzhi(chart, dayun, 0.5, factors, "大运")
    return liunian, dayun, raw, factors


def chart_baseline(chart: BaziChart) -> float:
    """这个人一生的平均原始分，用来把运势分居中。

    不居中的话，某些命局会长期偏负或偏正，起伏就变成了单向趋势。
    """
    cached = getattr(chart, "_fortune_baseline", None)
    if cached is None:
        y0 = int(chart.birth[:4])
        vals = [_raw(chart, a, y0 + a)[2] for a in range(0, 81)]
        cached = sum(vals) / len(vals)
        setattr(chart, "_fortune_baseline", cached)
    return cached


def year_fortune(chart: BaziChart, age: int, year: int) -> dict:
    """某年龄、某公历年的运势分与依据。分数以个人一生均值为中心。"""
    liunian, dayun, raw, factors = _raw(chart, age, year)
    base = chart_baseline(chart)
    score = math.tanh((raw - base) * 0.9)
    return {"liunian": liunian, "dayun": dayun, "raw": round(raw, 3),
            "baseline": round(base, 3), "score": round(score, 3), "factors": factors}


def fortune_label(score: float) -> str:
    if score >= 0.35:
        return "顺"
    if score >= 0.12:
        return "偏顺"
    if score <= -0.35:
        return "逆"
    if score <= -0.12:
        return "偏逆"
    return "平"
