# -*- coding: utf-8 -*-
"""城市与行业宏观波动。

同一个城市、同一年份的宏观值是确定的（由代码与年份哈希得到），
因此同一城市同一年出生的所有人受到同样的外部环境，
不同城市之间则不同步——这样批量模拟时城市间差异不会被个人随机性抹平。
"""
from __future__ import annotations

import hashlib
import math
from typing import Optional


def _u(*keys) -> float:
    h = hashlib.md5("|".join(str(k) for k in keys).encode("utf-8")).hexdigest()
    return int(h[:8], 16) / 0xFFFFFFFF


def _cycle(seed: str, year: int, period: int) -> float:
    phase = _u("phase", seed) * 2 * math.pi
    return math.sin(2 * math.pi * (year % period) / period + phase)


def city_macro(code: Optional[str], year: int) -> float:
    """城市年度宏观景气，范围约 -1..1。含周期项、随机项与偶发冲击。"""
    seed = "city:" + (code or "unknown")
    v = 0.45 * _cycle(seed, year, 7) + 0.35 * _cycle(seed, year, 3)
    v += 0.30 * (_u("noise", seed, year) - 0.5) * 2
    if _u("shock", seed, year) < 0.08:
        v += 0.9 if _u("dir", seed, year) > 0.45 else -0.9
    return round(max(-1.0, min(1.0, v)), 3)


def industry_cycle(industry: Optional[str], year: int) -> float:
    seed = "ind:" + (industry or "none")
    v = 0.5 * _cycle(seed, year, 5) + 0.35 * (_u("noise", seed, year) - 0.5) * 2
    if _u("shock", seed, year) < 0.06:
        v += 0.8 if _u("dir", seed, year) > 0.5 else -0.8
    return round(max(-1.0, min(1.0, v)), 3)


def macro_label(v: float) -> str:
    if v >= 0.35:
        return "景气"
    if v <= -0.35:
        return "萧条"
    return "平稳"
