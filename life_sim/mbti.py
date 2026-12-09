# -*- coding: utf-8 -*-
"""MBTI 人格生成与行为倾向。

口径说明
--------
本模块把八字五行分布与十神结构映射到 MBTI 四个维度，映射规则是**启发式建模假设**，
不是心理学或命理学的实证结论。用途是让虚拟人物在模拟中具备稳定且可解释的偏好结构，
并为 Agent prompt 提供人格描述。任何对外结论都必须标注"合成人物、启发式映射"。
"""
from __future__ import annotations

import random
from dataclasses import dataclass, asdict
from typing import Dict, List

from .bazi import BaziChart

DIMENSIONS = ("EI", "SN", "TF", "JP")
POLES = {"EI": ("E", "I"), "SN": ("S", "N"), "TF": ("T", "F"), "JP": ("J", "P")}

TYPE_INFO: Dict[str, Dict[str, str]] = {
    "ISTJ": {"name": "物流师", "desc": "重规则、重承诺，做事按部就班。"},
    "ISFJ": {"name": "守卫者", "desc": "细致体贴，优先照顾亲近的人。"},
    "INFJ": {"name": "提倡者", "desc": "关注长远意义，对人有信念。"},
    "INTJ": {"name": "建筑师", "desc": "擅长长期规划，喜欢系统性方案。"},
    "ISTP": {"name": "鉴赏家", "desc": "动手能力强，遇事先拆解再动手。"},
    "ISFP": {"name": "探险家", "desc": "重视当下体验，审美与感受敏感。"},
    "INFP": {"name": "调停者", "desc": "内在价值感强，厌恶强迫。"},
    "INTP": {"name": "逻辑学家", "desc": "喜欢追问原理，决策偏分析。"},
    "ESTP": {"name": "企业家", "desc": "行动快，敢冒风险，善抓机会。"},
    "ESFP": {"name": "表演者", "desc": "外向热情，容易被现场气氛带动。"},
    "ENFP": {"name": "竞选者", "desc": "点子多，热情高，兴趣转移快。"},
    "ENTP": {"name": "辩论家", "desc": "喜欢挑战常规，擅长快速试错。"},
    "ESTJ": {"name": "总经理", "desc": "讲效率讲秩序，习惯主导局面。"},
    "ESFJ": {"name": "执政官", "desc": "重视关系与和谐，乐于组织活动。"},
    "ENFJ": {"name": "主人公", "desc": "善于鼓舞他人，关注群体目标。"},
    "ENTJ": {"name": "指挥官", "desc": "目标导向，习惯统筹资源推进。"},
}


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


@dataclass
class MBTIProfile:
    type: str
    name: str
    desc: str
    scores: Dict[str, float]      # EI/SN/TF/JP，正值分别对应 E/S/T/J，范围 -100..100
    traits: Dict[str, float]      # 行为倾向，范围 0..1
    basis: Dict[str, str]         # 映射依据，便于审计

    def to_dict(self) -> dict:
        return asdict(self)


def derive_scores(chart: BaziChart, rng: random.Random, noise: float = 22.0) -> Dict[str, float]:
    p = chart.wuxing_power
    wood, fire, earth, metal, water = p["木"], p["火"], p["土"], p["金"], p["水"]
    gods: List[str] = list(chart.ten_gods.values())
    n = max(len(gods), 1)

    def god_share(names) -> float:
        return sum(1 for g in gods if g in names) / n

    expressive = god_share({"食神", "伤官", "比肩", "劫财"})    # 外放
    restrained = god_share({"正印", "偏印", "正官", "七杀"})    # 内敛
    structure = god_share({"正官", "七杀", "正印", "偏印"})     # 秩序
    free = god_share({"食神", "伤官", "偏财", "正财"})          # 发散

    base = {
        "EI": (fire + wood - water - metal) * 120 + (expressive - restrained) * 40,
        "SN": (earth + metal - wood - water) * 120,
        "TF": (metal + water - wood - fire) * 120,
        "JP": (structure - free) * 60 + (earth - water) * 40,
    }
    out = {}
    for k, v in base.items():
        s = v + rng.gauss(0, noise)
        out[k] = round(max(-100.0, min(100.0, s)), 1)
    return out


def build_traits(scores: Dict[str, float]) -> Dict[str, float]:
    e = (scores["EI"] + 100) / 200.0
    s = (scores["SN"] + 100) / 200.0
    t = (scores["TF"] + 100) / 200.0
    j = (scores["JP"] + 100) / 200.0
    return {
        "risk_taking": round(_clamp(0.30 + 0.20 * e + 0.25 * (1 - j) + 0.10 * (1 - t)), 3),
        "planning": round(_clamp(0.25 + 0.55 * j + 0.10 * t), 3),
        "sociability": round(_clamp(0.20 + 0.60 * e), 3),
        "learning_drive": round(_clamp(0.35 + 0.30 * (1 - s) + 0.15 * t), 3),
        "frugality": round(_clamp(0.30 + 0.35 * j + 0.15 * s), 3),
        "family_orientation": round(_clamp(0.35 + 0.25 * (1 - t) + 0.20 * j), 3),
        "career_ambition": round(_clamp(0.30 + 0.30 * e + 0.25 * t + 0.15 * j), 3),
        "mobility": round(_clamp(0.30 + 0.25 * e + 0.20 * (1 - s) + 0.15 * (1 - j)), 3),
        "novelty_seeking": round(_clamp(0.25 + 0.35 * (1 - s) + 0.25 * (1 - j)), 3),
        "price_sensitivity": round(_clamp(0.75 - 0.35 * (1 - t) - 0.20 * (1 - j)), 3),
    }


def build_profile(chart: BaziChart, rng: random.Random) -> MBTIProfile:
    scores = derive_scores(chart, rng)
    letters = "".join(POLES[d][0] if scores[d] >= 0 else POLES[d][1] for d in DIMENSIONS)
    info = TYPE_INFO[letters]
    p = chart.wuxing_power
    basis = {
        "五行分布": "木%.0f%% 火%.0f%% 土%.0f%% 金%.0f%% 水%.0f%%" % (
            p["木"] * 100, p["火"] * 100, p["土"] * 100, p["金"] * 100, p["水"] * 100),
        "十神": "、".join("%s%s" % (k, v) for k, v in chart.ten_gods.items()),
        "映射": "火木偏外放、水金偏内敛；土金偏具体、木水偏抽象；金水偏理性、木火偏情感；"
                "官印偏计划、食伤财偏灵活。",
        "噪声": "各维度叠加标准差 22 的随机扰动。",
    }
    return MBTIProfile(type=letters, name=info["name"], desc=info["desc"],
                        scores=scores, traits=build_traits(scores), basis=basis)
