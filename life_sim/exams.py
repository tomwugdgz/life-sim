# -*- coding: utf-8 -*-
"""按城市比例录取的考试模型。

做法：考生分数来自能力、家庭、城市教育水平、运势与随机扰动；
录取线由"城市录取率"反推——把分数视为近似正态分布，
录取率对应分布的上分位点。这样录取结果严格跟随城市比例，
而不是给每个人一个固定概率。
"""
from __future__ import annotations

import hashlib
import random
from statistics import NormalDist
from typing import List, Optional

_ND = NormalDist(60.0, 15.0)   # 参考分数分布：均值 60，标准差 15

# 运势分的经验标准差（60 人 × 79 年实测，均值约 0）
_FORTUNE_SD = 0.37
_CALIB_CACHE = {}


def senior_rate(avg_school_years: float) -> float:
    """由平均受教育年限反推高中阶段入学率。"""
    return max(0.35, min(0.95, 0.45 + (avg_school_years - 6.0) * 0.09))


def undergrad_rate(tertiary_enroll_pct: float) -> float:
    """由高等教育毛入学率拆分出本科录取率。"""
    return max(0.05, min(0.90, tertiary_enroll_pct / 100.0 * 0.65))


def college_rate(tertiary_enroll_pct: float) -> float:
    """专科录取率（本科之外的名额）。"""
    return max(0.05, min(0.60, tertiary_enroll_pct / 100.0 * 0.35))


def college_line_rate(tertiary_enroll_pct: float) -> float:
    """专科线对应的累计录取率：本科 + 专科。

    专科线只在本科落榜者中比较，因此必须用累计口径，
    否则专科线会高于本科线，专科名额永远无人可达。
    """
    return min(0.95, undergrad_rate(tertiary_enroll_pct) + college_rate(tertiary_enroll_pct))


def threshold(rate: float) -> float:
    """录取率对应的录取线分数（固定参考分布，仅作对照）。"""
    rate = max(0.001, min(0.999, rate))
    return _ND.inv_cdf(1.0 - rate)


def _calib_scores(city_edu: float, chaos: float, n: int = 4000) -> List[float]:
    """按人物生成的同一分布抽样分数，用于校准录取线。

    抽样口径与 engine.create_person 的能力分布、exams.score 的算式保持一致，
    结果按 (城市教育指数, 随机性系数) 缓存，同城同年同环境。
    """
    key = (round(float(city_edu), 1), round(float(chaos), 2))
    cached = _CALIB_CACHE.get(key)
    if cached is not None:
        return cached
    rng = random.Random(int(hashlib.md5(repr(key).encode("utf-8")).hexdigest()[:8], 16))
    vals: List[float] = []
    for _ in range(n):
        pct = rng.randint(5, 95)
        base = 50 + (pct - 50) * 0.15
        intel = min(100.0, max(0.0, rng.gauss(base + 5, 15)))
        grit = min(100.0, max(0.0, rng.gauss(50, 15)))
        emo = min(100.0, max(0.0, rng.gauss(50, 14)))
        fortune = rng.gauss(0.0, _FORTUNE_SD)
        s = (0.50 * intel + 0.20 * grit + 0.15 * emo + 0.15 * pct) * 0.75
        s += city_edu * 0.25 + fortune * 8.0 + rng.gauss(0, 12.0 * chaos)
        vals.append(min(100.0, max(0.0, s)))
    vals.sort()
    _CALIB_CACHE[key] = vals
    return vals


def calibrated_threshold(rate: float, city_edu: float = 60.0, chaos: float = 1.0) -> float:
    """按该城、该随机性下的实际分数分布取分位点，使录取率贴合城市比例。"""
    rate = max(0.001, min(0.999, float(rate)))
    vals = _calib_scores(city_edu, chaos)
    k = (len(vals) - 1) * (1.0 - rate)
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    return vals[lo] + (vals[hi] - vals[lo]) * (k - lo)


def score(person, city_edu: float, fortune: float, rng: random.Random,
          chaos: float = 1.0) -> float:
    ab = person.abilities
    base = (0.50 * ab["intelligence"] + 0.20 * ab["grit"] + 0.15 * ab["emotional"]
            + 0.15 * person.family.get("income_pct", 50))
    s = base * 0.75 + city_edu * 0.25
    s += fortune * 8.0
    s += rng.gauss(0, 12.0 * chaos)
    return max(0.0, min(100.0, s))


def run_exam(person, rate: float, rng: random.Random, fortune: float, label: str,
             chaos: float = 1.0, city_edu: float = 60.0,
             line: Optional[float] = None) -> dict:
    sc = score(person, city_edu, fortune, rng, chaos)
    th = float(line) if line is not None else calibrated_threshold(rate, city_edu, chaos)
    return {"exam": label, "age": person.age, "score": round(sc, 1),
            "threshold": round(th, 1), "rate": round(rate, 4),
            "admitted": sc >= th}


def city_edu_index(avg_school_years: float, urban_rate_pct: float) -> float:
    """城市教育质量指数（0-100），用于给分数加城市底色。"""
    v = 40.0 + (avg_school_years - 6.0) * 4.0 + urban_rate_pct * 0.25
    return max(20.0, min(95.0, v))
