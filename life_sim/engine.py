# -*- coding: utf-8 -*-
"""人生模拟引擎。

设计口径
--------
1. 逐年推进：每年先判定死亡，再处理阶段转换、随机事件、经济结算，最后记录快照。
2. 死亡风险用 Gompertz-Makeham 模型，按所在城市的预期寿命校准，
   叠加 5 岁以下死亡率、性别与健康修正。参数是建模近似，不是官方生命表。
3. 收入以城市居民人均可支配收入为基准，按学历、职级、能力与随机扰动缩放。
4. 所有来自统计的输入都带 quality 标记；quality=assumption 表示占位假设值，
   不是统计数据，对外使用时必须标注。
5. 人物为合成数据，不对应真实个人。
"""
from __future__ import annotations

import math
import random
import threading
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from . import bazi as bazi_mod
from .cities import CityLibrary, City
from .choices import build_decisions_v2, build_focuses, build_triennial
from .ending import build_ending
from .events import HELP_HINT, Decision, Option, build_events
from .exams import (calibrated_threshold, city_edu_index, college_line_rate,
                     college_rate, run_exam, senior_rate, threshold, undergrad_rate)
from .fortune import fortune_label, year_fortune
from .macro import city_macro, industry_cycle
from .mbti import build_profile
from .persona import DISCLAIMER

SURNAMES = list("王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾萧田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤")
GIVEN = list("伟芳娜秀英敏静丽强磊军洋勇艳杰娟涛明超秀霞平刚桂英华玉兰云飞建国文博宇轩浩然子涵梓萱欣怡梓涵雨泽思远诗琪嘉怡晨曦若曦一鸣天佑俊杰志远")

EDU_LABELS = {0: "未入学", 1: "小学", 2: "初中", 3: "高中", 4: "本科", 5: "研究生"}


def edu_label(person) -> str:
    """学历显示名。专科与职高用 degree 区分，否则会被显示成本科和高中。"""
    if getattr(person, "degree", "") in ("专科", "职高"):
        return person.degree
    return EDU_LABELS.get(person.education, "")
EDU_MULT = {0: 0.55, 1: 0.65, 2: 0.80, 3: 1.00, 4: 1.40, 5: 1.80}
LEVEL_MULT = [0.75, 1.00, 1.30, 1.75, 2.40]
LEVEL_LABELS = ["初级", "中级", "高级", "资深", "专家"]
INDUSTRIES = ["制造业", "建筑业", "批发零售", "交通运输", "住宿餐饮", "信息技术",
              "金融", "教育", "医疗", "公共管理", "农林牧渔", "文化传媒"]

# 运势加权用的事件分类：顺境年多出正面事件，逆境年多出负面事件
POSITIVE_EVENTS = {"exam_up", "class_leader", "contest", "part_time", "first_love",
                   "promotion", "raise", "training", "side_project", "family_trip",
                   "checkup_ok", "exercise", "invest_gain", "grandchild", "old_friend",
                   "hobby", "vacation", "dorm", "recovery", "windfall", "lottery"}
NEGATIVE_EVENTS = {"exam_down", "isolated", "parents_fight", "child_ill", "grandpa",
                   "layoff", "illness", "accident", "invest_loss", "debt_pressure",
                   "divorce", "parent_ill", "parent_pass", "chronic", "spouse_pass",
                   "bankrupt", "epidemic", "disaster"}
# 稀有事件：权重随随机性系数 chaos 放大
RARE_EVENTS = {"windfall", "bankrupt", "epidemic", "disaster", "lottery"}


def _corr(xs, ys):
    """皮尔逊相关系数；样本不足或无方差时返回 None。"""
    n = len(xs)
    if n < 5:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    sxx = sum((a - mx) ** 2 for a in xs)
    syy = sum((b - my) ** 2 for b in ys)
    if sxx <= 0 or syy <= 0:
        return None
    return round(sxy / math.sqrt(sxx * syy), 3)

A0 = 0.0006      # Makeham 常数风险
GOMPERTZ_C = 0.085
# 随机事件（疾病、意外、慢性病）带来的额外死亡负担的经验修正系数，
# 由 200 条基线模拟标定，使模型中位寿命贴近城市预期寿命。
EVENT_BURDEN = 1.0
# 健康修正的基准值：取模拟人群的典型健康水平，避免把基线人群整体判为不健康。
REF_HEALTH = 45.0


def _clamp(x, lo=0.0, hi=100.0):
    return max(lo, min(hi, x))


def _median_age(b: float, c: float = GOMPERTZ_C, a0: float = A0, max_age: int = 120) -> int:
    """参考轨迹下的死亡年龄中位数。

    参考轨迹：健康值取 REF_HEALTH（健康修正因子为 1），性别因子取 1.0。
    这样校准出来的 B 能让模拟结果的中位寿命贴近城市预期寿命。
    """
    s = 1.0
    for a in range(max_age):
        mu = a0 + b * math.exp(c * a)
        s *= math.exp(-mu * EVENT_BURDEN)
        if s <= 0.5:
            return a
    return max_age


_B_CACHE: Dict[float, float] = {}


def calibrate_b(life_exp: float) -> float:
    """求 Gompertz 参数 B，使死亡年龄中位数等于给定预期寿命。"""
    key = round(life_exp, 2)
    if key in _B_CACHE:
        return _B_CACHE[key]
    lo, hi = 1e-8, 1e-2
    for _ in range(80):
        mid = (lo + hi) / 2
        if _median_age(mid) < life_exp:
            hi = mid          # 死亡过早：风险过高，下调 B
        else:
            lo = mid          # 死亡过晚：风险过低，上调 B
    _B_CACHE[key] = (lo + hi) / 2
    return _B_CACHE[key]


def make_name(rng: random.Random, sex: str) -> str:
    s = rng.choice(SURNAMES)
    n = rng.choice(GIVEN)
    if rng.random() < 0.6:
        n += rng.choice(GIVEN)
    return s + n


class Person:
    def __init__(self, pid: str, name: str, sex: str, birth_dt: datetime,
                 city: dict, family: dict, chart, mbti, abilities: dict):
        self.pid = pid
        self.name = name
        self.sex = sex
        self.birth_dt = birth_dt
        self.birth_year = birth_dt.year
        self.city = city
        self.family = family
        self.chart = chart
        self.mbti = mbti
        self.abilities = abilities

        self.age = 0
        self.alive = True
        self.health = float(abilities.get("health", 70))
        self.happiness = 60.0
        self.education = 0
        self.in_school = False
        self.job: Optional[dict] = None
        self.income = 0.0
        self.savings = float(family.get("savings", 0.0))
        self.partner: Optional[str] = None
        self.married = False
        self.degree = ""          # 专科 / 本科 / 研究生 / 职高
        self.retakes = 0
        self.job_track = ""        # civil 表示体制内
        self.children: List[dict] = []
        self.retired = False
        self.residence = city.get("code")
        self.peak_income = 0.0
        self.lifetime_income = 0.0
        self.job_history: List[dict] = []
        self.decided: set = set()
        self.death_cause = ""

    # ---------------------------------------------------------- 事件用接口
    def adjust(self, key: str, delta: float) -> None:
        if key == "health":
            self.health = _clamp(self.health + delta)
        elif key == "happiness":
            self.happiness = _clamp(self.happiness + delta)
        elif key.startswith("ability_"):
            k = key.replace("ability_", "")
            if k in self.abilities:
                self.abilities[k] = round(_clamp(self.abilities[k] + delta), 1)

    def savings_add(self, x: float) -> None:
        self.savings += x

    def income_mul(self, f: float) -> None:
        if self.job is not None:
            self.job["income"] = max(0.0, self.job["income"] * f)

    def promote(self) -> None:
        if self.job is None:
            return
        lv = min(self.job["level"] + 1, 5)
        if lv != self.job["level"]:
            self.job["level"] = lv
            self.job["title_level"] = LEVEL_LABELS[lv - 1]
            self.income_mul(1.25)

    def change_job(self, rng: Optional[random.Random] = None) -> None:
        if self.job is None:
            return
        f = 1.0 if rng is None else rng.uniform(0.9, 1.3)
        self.job["industry"] = (rng.choice(INDUSTRIES) if rng else self.job["industry"])
        self.income_mul(f)
        self.job_history.append({"age": self.age, "event": "换工作", "industry": self.job["industry"]})

    def lose_job(self) -> None:
        if self.job is not None:
            self.job_history.append({"age": self.age, "event": "失业", "industry": self.job["industry"]})
        self.job = None
        self.income = 0.0

    def set_partner(self, name: Optional[str] = None, clear: bool = False) -> None:
        if clear:
            self.partner = None
            self.married = False
            return
        if self.partner is None:
            self.partner = name or "伴侣"

    def add_child(self) -> None:
        self.children.append({"born_age": self.age})

    def children_count(self) -> int:
        return len(self.children)

    def divorce(self) -> None:
        self.partner = None
        self.married = False
        self.savings *= 0.6

    def illness(self, rng: Optional[random.Random] = None) -> None:
        d = 9.0 if rng is None else rng.uniform(4, 14)
        self.adjust("health", -d)
        self.savings_add(-(8000.0 if rng is None else rng.uniform(2000, 60000)))

    def retire(self) -> None:
        if self.job is not None:
            self.job["pension"] = self.job["income"] * 0.45
            self.job_history.append({"age": self.age, "event": "退休", "industry": self.job["industry"]})
            self.job["retired"] = True
        self.retired = True

    # ---------------------------------------------------------- 状态快照
    def snapshot(self) -> dict:
        return {
            "age": self.age,
            "health": round(self.health, 1),
            "happiness": round(self.happiness, 1),
            "education": edu_label(self),
            "education_level": self.education,
            "in_school": self.in_school,
            "job": (self.job["industry"] + "·" + self.job["title_level"]) if self.job else None,
            "income": round(self.income, 0),
            "savings": round(self.savings, 0),
            "partner": self.partner is not None,
            "married": self.married,
            "children": self.children_count(),
            "retired": self.retired,
            "residence": self.residence,
        }


# ------------------------------------------------------------------ 人物生成
def create_person(lib: CityLibrary, city_code: Optional[str] = None,
                  sex: Optional[str] = None, birth_dt: Optional[datetime] = None,
                  family: Optional[dict] = None, seed: Optional[int] = None,
                  name: Optional[str] = None) -> Tuple[Person, random.Random]:
    rng = random.Random(seed)
    if sex not in ("male", "female"):
        sex = rng.choice(["male", "female"])
    if birth_dt is None:
        birth_dt = datetime(rng.randint(1960, 2026), rng.randint(1, 12), rng.randint(1, 28),
                            rng.randint(0, 23), rng.choice([0, 15, 30, 45]))
    city: Optional[City] = lib.get(city_code) if city_code else None
    if city is None and len(lib) > 0:
        city = rng.choice(list(lib.cities.values()))
    inds = lib.profile(city)
    city_dict = city.to_dict() if city else {"code": "unknown", "name": "未知城市", "province": ""}

    if family is None:
        pct = rng.randint(5, 95)
        family = {
            "income_pct": pct,
            "urban": rng.random() < inds["urban_rate_pct"]["value"] / 100.0,
            "parent_edu": rng.choice([1, 2, 2, 3, 3, 4]),
            "siblings": rng.choice([0, 0, 1, 1, 2]),
            "savings": 0.0,
        }
    family.setdefault("savings", 0.0)
    family["savings"] = float(inds["disp_income_yuan"]["value"]) * 1.5 * (family.get("income_pct", 50) / 50.0)
    family["desc"] = "家庭收入处于当地第 %d 分位，%s，父母最高学历%s，兄弟姐妹 %d 人" % (
        family.get("income_pct", 50), "城镇" if family.get("urban") else "农村",
        EDU_LABELS.get(family.get("parent_edu", 2), "初中"), family.get("siblings", 0))

    chart = bazi_mod.build_chart(birth_dt, sex)
    prof = build_profile(chart, rng)
    base = 50 + (family.get("income_pct", 50) - 50) * 0.15
    abilities = {
        "health": round(_clamp(rng.gauss(base + 8, 12)), 1),
        "intelligence": round(_clamp(rng.gauss(base + 5, 15)), 1),
        "emotional": round(_clamp(rng.gauss(50, 14)), 1),
        "grit": round(_clamp(rng.gauss(50, 15)), 1),
        "appearance": round(_clamp(rng.gauss(50, 15)), 1),
    }
    if seed is not None:
        import hashlib
        pid = hashlib.md5(("%s|%s|%s" % (seed, name or "", birth_dt.isoformat())).encode("utf-8")).hexdigest()[:12]
    else:
        pid = uuid.uuid4().hex[:12]
    person = Person(pid, name or make_name(rng, sex), sex, birth_dt,
                    city_dict, family, chart, prof, abilities)
    person.inds = inds
    return person, rng


# ------------------------------------------------------------------ 决策策略
class RulePolicy:
    """规则型人格决策：按 MBTI 行为倾向对选项打分，取最高分。"""

    name = "rule"

    def choose(self, person: Person, decision, rng: Optional[random.Random] = None) -> Tuple[str, str]:
        rng = rng or random.Random(0)
        best, best_score, best_reason = None, -1e9, ""
        for opt in decision.options:
            score = getattr(opt, "bias", 0.0)
            reason_parts = []
            for trait, w in opt.affinity.items():
                tv = person.mbti.traits.get(trait, 0.5)
                score += w * (tv - 0.5) * 2.0
                if abs(w) >= 0.5 and abs(tv - 0.5) >= 0.1:
                    reason_parts.append("%s %.2f" % (trait, tv))
            score += rng.gauss(0, 0.35)
            if score > best_score:
                best, best_score = best, score
                best = opt.key
                best_reason = "、".join(reason_parts[:3]) or "综合倾向"
        return best, "依据行为倾向（%s）" % best_reason


class ManualPolicy:
    """手动决策：引擎暂停，等待外部传入选项。"""

    name = "manual"

    def choose(self, person: Person, decision, rng=None):
        return None, ""


class LLMPolicy:
    """可选接入 OpenAI 兼容接口；失败时回退到规则策略。"""

    name = "llm"

    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 40):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.fallback = RulePolicy()

    def choose(self, person: Person, decision, rng=None):
        import json
        import urllib.request
        from .persona import build_role_prompt
        opts = "\n".join("%d. %s：%s" % (i + 1, o.label, o.desc)
                         for i, o in enumerate(decision.options))
        prompt = (build_role_prompt(person) + "\n\n【需要你做的决定】\n" + decision.title +
                  "\n" + decision.context + "\n" + opts +
                  "\n\n只回答一行 JSON：{\"choice\": 序号, \"reason\": \"一句话理由\"}")
        body = json.dumps({"model": self.model,
                           "messages": [{"role": "user", "content": prompt}],
                           "temperature": 0.7}).encode("utf-8")
        req = urllib.request.Request(self.base_url + "/chat/completions", data=body,
                                     headers={"Content-Type": "application/json",
                                              "Authorization": "Bearer " + self.api_key})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            txt = data["choices"][0]["message"]["content"]
            s = txt[txt.index("{"):txt.rindex("}") + 1]
            obj = json.loads(s)
            idx = int(obj.get("choice", 1)) - 1
            if 0 <= idx < len(decision.options):
                return decision.options[idx].key, "LLM 决策：" + str(obj.get("reason", ""))
        except Exception as exc:  # 回退
            key, reason = self.fallback.choose(person, decision, rng)
            return key, reason + "（LLM 调用失败，已回退规则：%s）" % type(exc).__name__
        key, reason = self.fallback.choose(person, decision, rng)
        return key, reason + "（LLM 输出无法解析，已回退规则）"


# ------------------------------------------------------------------ 录取线经验校准
_CALIB_CACHE: Dict[Tuple[str, float], dict] = {}
_CALIB_LOCK = threading.Lock()
_CALIB_STATE = threading.local()
CALIB_N = 120


def _quantile(vals: List[float], admitted_share: float) -> Optional[float]:
    """返回使 admitted_share 比例的人过线的分数。"""
    if not vals:
        return None
    s = sorted(vals)
    k = (len(s) - 1) * (1.0 - max(0.001, min(0.999, admitted_share)))
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def calibrate_city_lines(lib: CityLibrary, city_code: str, chaos: float,
                         n: int = CALIB_N) -> dict:
    """用同一套规则跑 n 条人生，取各考试首次成绩的经验分位点作为录取线。

    实际参加考试的人是经过中考、选高中等环节筛选过的，
    他们的成绩分布不等于全体人口。用经验分位点作线，
    录取率才会跟随"真正去考的人"的城市比例。
    结果按 (城市代码, 随机性系数) 缓存，同城同参数只算一次。
    """
    key = (city_code, round(float(chaos), 2))
    with _CALIB_LOCK:
        hit = _CALIB_CACHE.get(key)
        if hit is not None:
            return hit
        prev = getattr(_CALIB_STATE, "on", False)
        _CALIB_STATE.on = True
        scores: Dict[str, List[float]] = {"中考": [], "高考": []}
        try:
            for i in range(n):
                person, _ = create_person(lib, city_code=city_code, seed=910000 + i)
                life = Life(person, lib, RulePolicy(), 910000 + i, chaos)
                # 只跑到 20 岁：中考在 15/16 岁，高考在 18/19 岁，之后的年份与录取线无关
                while life.person.alive and life.person.age < 20:
                    life.step("__auto__")
                seen = set()
                for e in life.exam_records:
                    name = e["exam"]
                    if name in scores and name not in seen:
                        seen.add(name)
                        scores[name].append(e["score"])
        finally:
            _CALIB_STATE.on = prev
        inds = lib.profile(lib.get(city_code))
        sy = float(inds["avg_school_years"]["value"])
        ter = float(inds["tertiary_enroll_pct"]["value"])
        tab = {
            "中考": _quantile(scores["中考"], senior_rate(sy)),
            "高考": _quantile(scores["高考"], undergrad_rate(ter)),
            "高考专科线": _quantile(scores["高考"], college_line_rate(ter)),
            "n": n,
            "samples": {k: len(v) for k, v in scores.items()},
        }
        _CALIB_CACHE[key] = tab
        return tab


# ------------------------------------------------------------------ 模拟主循环
class Life:
    def __init__(self, person: Person, lib: CityLibrary, policy=None,
                 seed: Optional[int] = None, chaos: float = 1.0):
        self.person = person
        self.lib = lib
        self.rng = random.Random(seed)
        self.policy = policy or RulePolicy()
        self.chaos = max(0.2, min(3.0, float(chaos)))
        self.decisions = build_decisions_v2()
        self.events = build_events()
        self.triennial = build_triennial()
        self.focuses = build_focuses()
        self.focus: Optional[dict] = None
        self.focus_log: List[dict] = []
        self._focus_opts: Dict[str, dict] = {}
        self.exam_records: List[dict] = []
        self.fortune_curve: List[dict] = []
        self._fortune = 0.0
        self._fortune_detail: dict = {}
        self._macro = 0.0
        self._pending_decision = None
        self._triennial_opts: Dict[str, dict] = {}
        self._notes: List[dict] = []
        self.records: List[dict] = []
        self.pending: Optional[dict] = None
        self.decision_log: List[dict] = []
        self._last_ask: Dict[str, int] = {}
        self.inds = getattr(person, "inds", lib.profile(None))
        self.city_income = float(self.inds["disp_income_yuan"]["value"])
        self.life_exp = float(self.inds["life_exp_years"]["value"])
        self.unemployment = float(self.inds.get("unemployment_pct", {}).get("value", 5.5))
        self.fertility = float(self.inds.get("tfr", {}).get("value", 1.1))
        self.u5mr = float(self.inds.get("u5mr_permil", {}).get("value", 7.0))
        self._b = calibrate_b(self.life_exp)
        self.max_age = 115

    # ---------------------------------------------------------- 录取线
    def _exam_line(self, stage: str, rate: float, edu_idx: float) -> float:
        """取录取线：优先用同城经验校准值，否则用合成分布分位点。"""
        if getattr(_CALIB_STATE, "on", False):
            return calibrated_threshold(rate, edu_idx, self.chaos)
        code = (self.person.city or {}).get("code")
        if code and code != "unknown":
            v = calibrate_city_lines(self.lib, code, self.chaos).get(stage)
            if v is not None:
                return float(v)
        return calibrated_threshold(rate, edu_idx, self.chaos)

    # ---------------------------------------------------------- 风险
    def mortality(self) -> float:
        p = self.person
        mu = A0 + self._b * math.exp(GOMPERTZ_C * p.age)
        if p.age < 5:
            mu += (self.u5mr / 1000.0) * (0.7 if p.age == 0 else 0.075)
        factor = 1.10 if p.sex == "male" else 0.92
        factor *= 1.0 - 0.12 * self._fortune
        factor *= 1.0 + max(0.0, REF_HEALTH - p.health) / REF_HEALTH * 1.5
        return 1.0 - math.exp(-mu * factor)

    # ---------------------------------------------------------- 阶段
    def _stage(self) -> List[dict]:
        p, rng = self.person, self.rng
        evs: List[dict] = []
        sy = float(self.inds["avg_school_years"]["value"])
        ter = float(self.inds["tertiary_enroll_pct"]["value"])

        edu_idx = city_edu_index(sy, float(self.inds["urban_rate_pct"]["value"]))

        if p.age == 6 and not p.in_school and p.education == 0:
            if rng.random() < 0.99:
                p.in_school = True
                p.education = 1
                evs.append({"key": "primary", "text": "你上小学了。"})
        if p.age == 12 and p.in_school and p.education == 1:
            p.education = 2
            evs.append({"key": "junior", "text": "你升入初中（免试就近入学）。"})

        # 中考：按城市高中入学率录取
        if p.age in (15, 16) and p.education == 2 and "senior" not in p.decided:
            sr = senior_rate(sy)
            res = run_exam(p, sr, rng, self._fortune, "中考", self.chaos, edu_idx,
                           self._exam_line("中考", sr, edu_idx))
            self.exam_records.append(res)
            opts = ["highschool", "vocational"] if res["admitted"] else []
            if p.retakes < 1:
                opts.append("retake")
            opts += ["skill", "work"]
            self._ask_custom("senior", "中考之后怎么走",
                             "中考 %.0f 分，录取线 %.0f 分（城市录取率 %.0f%%）。" % (
                                 res["score"], res["threshold"], res["rate"] * 100), opts)

        # 高考：按城市本科与专科录取率录取
        if p.age in (18, 19) and p.education == 3 and "college" not in p.decided:
            ur = undergrad_rate(ter)
            r1 = run_exam(p, ur, rng, self._fortune, "高考", self.chaos, edu_idx,
                          self._exam_line("高考", ur, edu_idx))
            self.exam_records.append(r1)
            opts = ["undergrad"] if r1["admitted"] else []
            if not r1["admitted"]:
                # 同一次高考分数对两条线：本科线没过，再看专科线
                cum = college_line_rate(ter)
                th2 = self._exam_line("高考专科线", cum, edu_idx)
                r2 = {"exam": "高考专科线", "age": r1["age"], "score": r1["score"],
                      "rate": round(cum, 4),
                      "marginal_rate": round(college_rate(ter), 4),
                      "threshold": round(th2, 1)}
                r2["admitted"] = r1["score"] >= th2
                self.exam_records.append(r2)
                if r2["admitted"]:
                    opts.append("college")
            if p.retakes < 1:
                opts.append("retake")
            opts += ["job", "business"]
            ctx = "高考 %.0f 分，本科线 %.0f 分（城市本科录取率 %.0f%%）。" % (
                r1["score"], r1["threshold"], r1["rate"] * 100)
            if not r1["admitted"]:
                ctx += "专科线 %.0f 分（本科加专科累计 %.0f%%），%s。" % (
                    r2["threshold"], r2["rate"] * 100,
                    "已过专科线" if r2["admitted"] else "未过专科线")
            self._ask_custom("college", "高考之后怎么走", ctx, opts)

        if p.age == 22 and p.education == 4 and p.degree == "本科" and p.in_school \
                and "grad" not in p.decided:
            self._ask("grad")
        if p.in_school and p.education == 4 and p.age >= 23 \
                and ("grad" in p.decided or p.degree == "专科"):
            p.in_school = False
        if p.in_school and p.education == 5 and p.age >= 25:
            p.in_school = False
            evs.append({"key": "graduate", "text": "你研究生毕业了。"})

        # 伴侣结识：22-45 岁按年度概率建模，替代纯随机事件
        if p.partner is None and 22 <= p.age <= 45:
            age_factor = 1.0 if p.age <= 32 else max(0.4, 1.0 - (p.age - 32) / 22.0)
            pr = 0.10 * (0.6 + 0.8 * p.mbti.traits["sociability"]) * age_factor
            if rng.random() < pr:
                p.set_partner("伴侣")
                evs.append({"key": "meet_partner", "text": "你遇到了一个合得来的人。"})

        # 成年后的决策点：每年最多触发一个，未触发则顺延
        if self.pending is None:
            if (p.partner is not None and not p.married and 27 <= p.age <= 45
                    and p.age - self._last_ask.get("marriage", -99) >= 3):
                self._ask("marriage")
                self._last_ask["marriage"] = p.age
            elif p.age >= 30 and "move" not in p.decided:
                self._ask("move")
            elif p.age >= 35 and "house" not in p.decided:
                self._ask("house")
            elif p.age >= 42 and p.job is not None and "career" not in p.decided:
                self._ask("career")
            elif p.age >= 55 and p.job is not None and "retire" not in p.decided:
                self._ask("retire")
            elif p.age >= 20 + 10 * len(self.focus_log) and p.age <= 80:
                self._ask_focus()
            elif p.age % 3 == 0 and 9 <= p.age <= 60:
                self._ask_triennial()

        if not p.in_school and p.job is None and not p.retired and p.age >= 16:
            if p.age >= 60:
                p.retire()
                evs.append({"key": "retire_auto", "text": "你到了退休年龄，办理了退休。"})
            elif rng.random() < max(0.05, 1.0 - self.unemployment / 100.0 * 1.6):
                self._hire()
                evs.append({"key": "hired", "text": "你找到了一份%s的工作。" % p.job["industry"]})
        if p.job is not None and p.age >= 65 and not p.retired:
            p.retire()
            evs.append({"key": "retire_auto", "text": "你到了退休年龄，办理了退休。"})
        return evs

    def _hire(self) -> None:
        p, rng = self.person, self.rng
        ab = 0.5 * p.abilities["intelligence"] + 0.3 * p.abilities["emotional"] + 0.2 * p.abilities["grit"]
        level = 1
        if p.education >= 4:
            level = 2 if rng.random() < 0.7 else 1
        if p.education >= 5:
            level = 3 if rng.random() < 0.5 else 2
        if p.education <= 2 and rng.random() < 0.3:
            level = 1
        mult = EDU_MULT.get(p.education, 0.8)
        if p.degree == "专科":
            mult = 1.15
        base = self.city_income * mult * LEVEL_MULT[level - 1]
        base *= 0.8 + 0.4 * ab / 100.0
        income = base * math.exp(rng.gauss(0, 0.25 * self.chaos))
        industry = rng.choice(INDUSTRIES)
        if p.job_track == "civil":
            industry = "公共管理"
            level = min(level, 3)
            income *= 0.9
        p.job = {"industry": industry, "level": level, "title_level": LEVEL_LABELS[level - 1],
                 "income": income}
        p.job_history.append({"age": p.age, "event": "入职", "industry": industry})

    def _ask(self, key: str) -> None:
        if self.pending is not None:
            return
        d = self.decisions[key]
        self._set_pending(d)

    def _set_pending(self, d) -> None:
        self._pending_decision = d
        self.pending = {"key": d.key, "title": d.title, "context": d.context,
                        "options": [{"key": o.key, "label": o.label, "desc": o.desc}
                                    for o in d.options]}

    def _ask_custom(self, key: str, title: str, context: str, option_keys: List[str]) -> None:
        if self.pending is not None:
            return
        base = self.decisions[key]
        opts = [o for o in base.options if o.key in option_keys]
        if not opts:
            return
        self._set_pending(Decision(key, base.age, title, context, opts))

    def _ask_triennial(self) -> None:
        if self.pending is not None:
            return
        pool = [o for o in self.triennial if o["key"] != "keep"]
        picks = self.rng.sample(pool, min(3, len(pool)))
        opts = [Option(o["key"], o["label"], o["desc"], o["affinity"]) for o in picks]
        opts.append(Option("keep", "维持现状", "这三年不做特别改变。", {}))
        self._triennial_opts = {o["key"]: o for o in picks}
        self._set_pending(Decision("triennial", self.person.age, "这三年把精力放在哪",
                                   "三年一个节点，你可以主动调整方向。", opts))

    def _ask_focus(self) -> None:
        """十年重心：20 岁起每十年问一次，重心每年影响收入、健康、幸福与储蓄。"""
        if self.pending is not None:
            return
        self._focus_opts = {f["key"]: f for f in self.focuses}
        opts = [Option(f["key"], f["label"], f["desc"], f["affinity"], f["bias"])
                for f in self.focuses]
        self._set_pending(Decision(
            "focus", self.person.age, "未来十年，你把重心放在哪",
            "重心决定这十年的取舍：收入、健康、幸福和储蓄会按重心每年调整。", opts))

    # ---------------------------------------------------------- 决策结算
    def _apply_decision(self, key: str, option_key: str, reason: str = "") -> None:
        p, rng = self.person, self.rng
        p.decided.add(key)
        text = ""
        if key == "senior":
            if option_key == "highschool":
                p.education = 3
                p.in_school = True
                text = "你继续读高中。"
            elif option_key == "skill":
                p.in_school = False
                p.abilities["grit"] = round(_clamp(p.abilities["grit"] + 6), 1)
                text = "你去学了一门手艺。"
            else:
                p.in_school = False
                text = "你外出打工。"
        elif key == "college":
            ter = float(self.inds["tertiary_enroll_pct"]["value"])
            pr = _clamp(ter / 100.0 * (0.6 + 0.6 * p.abilities["intelligence"] / 100.0)
                        * (0.85 + 0.3 * p.family.get("income_pct", 50) / 100.0), 0.05, 0.95)
            if option_key == "university":
                if rng.random() < pr:
                    p.education = 4
                    p.in_school = True
                    text = "你考上了大学。"
                else:
                    p.in_school = False
                    text = "你没能考上大学。"
            elif option_key == "business":
                p.in_school = False
                gain = rng.choice([-1, 1]) * rng.uniform(5000, 60000)
                p.savings_add(gain)
                text = "你开始创业，第一年%s。" % ("小有收获" if gain > 0 else "亏了一些钱")
            else:
                p.in_school = False
                text = "你直接就业。"
        elif key == "grad":
            if option_key == "master":
                pr = 0.15 + 0.2 * p.abilities["intelligence"] / 100.0
                if rng.random() < pr:
                    p.education = 5
                    p.in_school = True
                    text = "你考上了研究生。"
                else:
                    p.in_school = False
                    text = "你没能考上研究生，转而求职。"
            elif option_key == "abroad":
                p.in_school = False
                p.residence = "overseas"
                text = "你去了国外工作。"
            else:
                p.in_school = False
                text = "你进入职场。"
        elif key == "marriage":
            if option_key == "marry" and p.partner is not None:
                p.married = True
                text = "你结婚了。"
                p.adjust("happiness", 8)
            else:
                text = "你决定暂不结婚。"
        elif key == "move":
            if option_key == "move":
                richer = [c for c in self.lib.cities.values()
                          if (c.values.get("disp_income_yuan") or 0) > self.city_income * 1.3]
                if richer:
                    tgt = rng.choice(richer)
                    p.residence = tgt.code
                    p.city = tgt.to_dict()
                    self.inds = self.lib.profile(tgt)
                    self.city_income = float(self.inds["disp_income_yuan"]["value"])
                    self.life_exp = float(self.inds["life_exp_years"]["value"])
                    self._b = calibrate_b(self.life_exp)
                    if p.job is not None:
                        p.income_mul(rng.uniform(1.1, 1.5))
                    text = "你迁往%s。" % tgt.name
                else:
                    text = "你想迁往大城市，但城市库里没有更合适的城市。"
            else:
                text = "你留在了本地。"
        elif key == "house":
            if option_key == "buy":
                price = self.city_income * rng.uniform(8, 14)
                p.savings_add(-price * 0.3)
                p.adjust("happiness", 6)
                text = "你买下了一套房，背上了房贷。"
                p.house = True
            else:
                text = "你决定继续租房。"
        elif key == "career":
            if option_key == "startup":
                if rng.random() < 0.35 + 0.3 * p.mbti.traits["risk_taking"]:
                    p.income_mul(1.8)
                    p.savings_add(p.savings * 0.5)
                    text = "你的创业有了起色。"
                else:
                    p.savings_add(-p.savings * 0.5)
                    p.adjust("happiness", -8)
                    text = "创业失败，你赔掉了不少积蓄。"
            else:
                p.income_mul(1.05)
                text = "你继续在岗位上深耕。"
        elif key == "retire":
            if option_key == "early":
                p.retire()
                text = "你提前退休了。"
            else:
                text = "你决定继续工作。"
        self.decision_log.append({"age": p.age, "key": key, "choice": option_key,
                                  "text": text, "reason": reason})

    def _apply_decision2(self, key: str, option_key: str, reason: str = "") -> None:
        p, rng = self.person, self.rng
        if option_key != "retake":
            p.decided.add(key)
        text = ""
        if key == "senior":
            if option_key == "highschool":
                p.education, p.in_school = 3, True
                text = "你进入普通高中。"
            elif option_key == "vocational":
                p.education, p.in_school, p.degree = 3, True, "职高"
                p.adjust("ability_grit", 4)
                text = "你进入职业高中。"
            elif option_key == "retake":
                p.retakes += 1
                p.in_school = True
                p.adjust("ability_grit", 5)
                text = "你决定复读一年。"
            elif option_key == "skill":
                p.in_school = False
                p.adjust("ability_grit", 6)
                text = "你去学了一门手艺。"
            else:
                p.in_school = False
                text = "你外出打工。"
        elif key == "college":
            if option_key == "undergrad":
                p.education, p.degree, p.in_school = 4, "本科", True
                text = "你考上了本科。"
            elif option_key == "college":
                p.education, p.degree, p.in_school = 4, "专科", True
                text = "你读了专科。"
            elif option_key == "retake":
                p.retakes += 1
                p.in_school = True
                p.adjust("ability_grit", 5)
                text = "你决定复读一年。"
            elif option_key == "business":
                p.in_school = False
                gain = rng.choice([-1, 1]) * rng.uniform(5000, 60000) * self.chaos
                p.savings_add(gain)
                text = "你开始创业，第一年%s。" % ("小有收获" if gain > 0 else "亏了一些钱")
            else:
                p.in_school = False
                text = "你直接就业。"
        elif key == "grad":
            if option_key == "master":
                if rng.random() < 0.15 + 0.2 * p.abilities["intelligence"] / 100.0:
                    p.education, p.degree, p.in_school = 5, "研究生", True
                    text = "你考上了研究生。"
                else:
                    p.in_school = False
                    text = "你没能考上研究生，转而求职。"
            elif option_key == "civil":
                p.in_school = False
                p.job_track = "civil"
                text = "你考公上岸，进入体制内。"
            elif option_key == "abroad":
                p.in_school = False
                p.residence = "overseas"
                text = "你去了国外工作。"
            else:
                p.in_school = False
                text = "你进入职场。"
        elif key == "marriage":
            if option_key == "blind" and p.partner is None:
                p.set_partner("伴侣")
            if option_key in ("marry", "blind") and p.partner is not None:
                p.married = True
                p.adjust("happiness", 8 if option_key == "marry" else 4)
                text = "你结婚了。" if option_key == "marry" else "你通过相亲结了婚。"
            else:
                text = "你决定暂不结婚。"
        elif key == "move":
            if option_key in ("move", "province"):
                richer = [c for c in self.lib.cities.values()
                          if (c.values.get("disp_income_yuan") or 0) > self.city_income
                          * (1.3 if option_key == "move" else 1.1)]
                if richer:
                    tgt = rng.choice(richer)
                    p.residence = tgt.code
                    p.city = tgt.to_dict()
                    self.inds = self.lib.profile(tgt)
                    self.city_income = float(self.inds["disp_income_yuan"]["value"])
                    self.life_exp = float(self.inds["life_exp_years"]["value"])
                    self._b = calibrate_b(self.life_exp)
                    if p.job is not None:
                        p.income_mul(rng.uniform(1.1, 1.5) if option_key == "move"
                                     else rng.uniform(1.05, 1.25))
                    text = "你迁往%s。" % tgt.name
                else:
                    text = "你想迁往更大的城市，但城市库里没有更合适的城市。"
            else:
                text = "你留在了本地。"
        elif key == "house":
            if option_key == "buy":
                price = self.city_income * rng.uniform(9, 15)
                p.savings_add(-price * 0.3)
                p.adjust("happiness", 6)
                p.house = True
                text = "你买下了一套大房，背上了较重的房贷。"
            elif option_key == "small":
                price = self.city_income * rng.uniform(5, 9)
                p.savings_add(-price * 0.3)
                p.adjust("happiness", 4)
                p.house = True
                text = "你买了一套小户型。"
            else:
                text = "你决定继续租房。"
        elif key == "career":
            if option_key == "startup":
                if rng.random() < 0.35 + 0.3 * p.mbti.traits["risk_taking"]:
                    p.income_mul(1.8)
                    p.savings_add(p.savings * 0.5)
                    text = "你的创业有了起色。"
                else:
                    p.savings_add(-p.savings * 0.5)
                    p.adjust("happiness", -8)
                    text = "创业失败，你赔掉了不少积蓄。"
            elif option_key == "switch":
                if p.job is not None:
                    p.change_job(rng)
                p.adjust("ability_grit", 3)
                text = "你转行到了新的领域。"
            elif option_key == "civil":
                p.job_track = "civil"
                if p.job is not None:
                    p.job["industry"] = "公共管理"
                    p.income_mul(0.9)
                text = "你考公或进了体制内。"
            else:
                p.income_mul(1.05)
                text = "你继续在岗位上深耕。"
        elif key == "retire":
            if option_key == "early":
                p.retire()
                text = "你提前退休了。"
            elif option_key == "half":
                if p.job is not None:
                    p.job["income"] *= 0.6
                p.adjust("health", 5)
                text = "你改为半退休，做点兼职。"
            else:
                text = "你决定继续工作。"
        elif key == "focus":
            f = self._focus_opts.get(option_key)
            if f is not None:
                self.focus = f
                self.focus_log.append({"age": p.age, "key": f["key"], "label": f["label"]})
                text = "你把未来十年的重心放在%s上。" % f["label"]
            else:
                text = "你没有调整重心。"
        elif key == "triennial":
            opt = self._triennial_opts.get(option_key)
            if opt is not None:
                opt["apply"](p, rng)
                text = "这三年你把精力放在%s上。" % opt["label"]
            else:
                text = "这三年你维持现状。"
        self.decision_log.append({"age": p.age, "key": key, "choice": option_key,
                                  "text": text, "reason": reason})

    # ---------------------------------------------------------- 随机事件
    def _event_weight(self, ev, p: Person) -> float:
        w = ev.weight
        if ev.key == "child_born":
            w *= (self.fertility / 1.1) * (1.0 if p.children_count() == 0 else 0.55)
        elif ev.key == "meet_partner":
            w *= max(0.3, 1.0 - (p.age - 22) / 25.0)
        elif ev.key == "illness":
            w *= 1.0 + max(0, p.age - 30) / 30.0
        elif ev.key == "chronic":
            w *= 1.0 + max(0, p.age - 55) / 25.0
        elif ev.key == "recovery":
            w *= 1.0 + (70 - p.health) / 40.0
        elif ev.key == "layoff":
            w *= self.unemployment / 5.0
        elif ev.key == "promotion":
            w *= 0.6 + 1.2 * p.mbti.traits["career_ambition"]
        if ev.key in POSITIVE_EVENTS:
            w *= 1.0 + 0.45 * self._fortune
        elif ev.key in NEGATIVE_EVENTS:
            w *= 1.0 - 0.45 * self._fortune
        if ev.key in RARE_EVENTS:
            w *= self.chaos
        if p.job_track == "civil" and ev.key in ("layoff", "job_change", "overtime", "side_project"):
            w *= 0.15
        return max(w, 0.0)

    def _random_events(self) -> List[dict]:
        p, rng = self.person, self.rng
        n = rng.choices([0, 1, 2, 3, 4], weights=[25, 40, 22, 10, 3 * self.chaos])[0]
        pool = [e for e in self.events if e.age_min <= p.age <= e.age_max
                and (e.cond is None or e.cond(p))]
        if not pool or n == 0:
            return []
        out, used = [], set()
        for _ in range(n):
            cands = [e for e in pool if e.key not in used]
            if not cands:
                break
            weights = [self._event_weight(e, p) for e in cands]
            if sum(weights) <= 0:
                break
            ev = rng.choices(cands, weights=weights)[0]
            used.add(ev.key)
            if ev.effect is not None:
                try:
                    ev.effect(p, rng)
                except TypeError:
                    ev.effect(p)
            item = {"key": ev.key, "text": ev.text}
            if ev.sensitive:
                item["sensitive"] = True
                item["help"] = HELP_HINT
            out.append(item)
        return out

    # ---------------------------------------------------------- 经济与状态
    def _economy(self) -> List[dict]:
        p, rng = self.person, self.rng
        evs: List[dict] = []
        f, macro = self._fortune, self._macro
        year = p.birth_year + p.age
        ind = industry_cycle(p.job["industry"] if p.job else None, year)
        if p.job is not None:
            growth = (1.02 + 0.05 * f + 0.04 * macro + 0.03 * ind
                      + rng.gauss(0, 0.03 * self.chaos))
            growth = max(0.55, min(1.6, growth))
            p.job["income"] *= growth
            if rng.random() < 0.06 * self.chaos:
                up = rng.random() < 0.5 + 0.2 * f
                p.job["income"] *= rng.uniform(1.1, 1.4) if up else rng.uniform(0.6, 0.9)
                evs.append({"key": "income_shock",
                            "text": "收入出现了明显起伏（%s）。" % ("上升" if up else "下滑")})
            p.income = p.job["income"]
        elif p.retired and p.job is not None and "pension" in p.job:
            p.income = p.job["pension"]
        elif p.retired:
            p.income = self.city_income * 0.35
        else:
            p.income = 0.0
        p.peak_income = max(p.peak_income, p.income)
        p.lifetime_income += p.income

        consume = 0.62 + 0.06 * p.children_count()
        if p.age >= 18 and not p.in_school:
            p.savings += p.income * (1 - consume)
        elif p.in_school:
            p.savings -= self.city_income * 0.08
        if p.savings > 0:
            p.savings *= 1.0 + rng.gauss(0.02, 0.04)

        if p.age > 40:
            p.health -= 0.4 + max(0, p.age - 60) * 0.03
        p.health += 1.5 * f - 0.3 * abs(macro)
        p.health = _clamp(p.health)

        ratio = min(p.income / self.city_income, 3.0) if self.city_income > 0 else 1.0
        target = (45 + 0.25 * (p.health - 50) + 12 * (ratio - 1) + 8 * f + 4 * macro
                  + (8 if p.partner else 0) + 3 * p.children_count()
                  - (8 if (p.job is None and not p.retired and not p.in_school and p.age >= 18) else 0))
        p.happiness = _clamp(p.happiness + (target - p.happiness) * 0.3)
        if self.focus is not None and p.age >= 20:
            self.focus["yearly"](p, rng)
        return evs

    # ---------------------------------------------------------- 推进
    def _record(self, year: int, events: List[dict]) -> dict:
        rec = {"age": self.person.age, "year": year, "events": events,
               "state": self.person.snapshot(),
               "fortune": self._fortune_detail, "macro": self._macro,
               "decision": self.pending}
        self.records.append(rec)
        return rec

    def step(self, answer: Optional[str] = None) -> dict:
        p = self.person
        if not p.alive:
            return {"done": True, "record": self.records[-1] if self.records else None}
        if self.pending is not None:
            if answer is None:
                return {"done": False, "pending": self.pending,
                        "record": self.records[-1] if self.records else None}
            key = self.pending["key"]
            reason = ""
            if answer == "__auto__":
                dec = self._pending_decision or self.decisions.get(key)
                answer, reason = self.policy.choose(p, dec, self.rng) or ("", "")
                if not answer:
                    answer = dec.options[0].key
            self._apply_decision2(key, answer, reason)
            self.pending = None
        if p.age >= self.max_age:
            p.alive = False
            p.death_cause = "自然"
            return {"done": True, "record": self._record(p.birth_year + p.age, [])}

        p.age += 1
        year = p.birth_year + p.age
        self._fortune_detail = year_fortune(p.chart, p.age, year)
        self._fortune = float(self._fortune_detail["score"])
        self._macro = city_macro(p.city.get("code"), year)
        self._fortune_detail["label"] = fortune_label(self._fortune)
        self.fortune_curve.append({"age": p.age, "year": year,
                                   "liunian": self._fortune_detail["liunian"],
                                   "dayun": self._fortune_detail["dayun"],
                                   "score": self._fortune,
                                   "label": self._fortune_detail["label"],
                                   "macro": self._macro})
        if self.rng.random() < self.mortality():
            p.alive = False
            p.death_cause = "疾病或自然"
            return {"done": True, "record": self._record(year, [
                {"key": "death", "text": "你走完了这一生。", "sensitive": True,
                 "help": HELP_HINT}])}
        evs = self._stage()
        evs += self._random_events()
        evs += self._economy()
        return {"done": not p.alive, "record": self._record(year, evs),
                "pending": self.pending}

    def run(self, auto: bool = True) -> List[dict]:
        """跑到生命结束。auto=True 时遇到决策用策略自动选。"""
        while self.person.alive:
            self.step("__auto__" if (auto and self.pending is not None) else None)
            if self.pending is not None and not auto:
                break
        return self.records

    def _fortune_comparison(self) -> dict:
        """把每年的运势分与实际变化做对比，用于检验起伏是否真的体现在结果里。"""
        recs = self.records
        if len(recs) < 6:
            return {}
        f, inc, hlth, hap = [], [], [], []
        f_inc = []
        by_label: Dict[str, List[float]] = {}
        by_label_h: Dict[str, List[float]] = {}
        for i in range(1, len(recs)):
            cur, prev = recs[i]["state"], recs[i - 1]["state"]
            score = recs[i].get("fortune", {}).get("score", 0.0)
            label = recs[i].get("fortune", {}).get("label", "平")
            dh = cur["health"] - prev["health"]
            f.append(score)
            hlth.append(dh)
            hap.append(cur["happiness"] - prev["happiness"])
            by_label_h.setdefault(label, []).append(dh)
            if prev["income"] > 0 and cur["income"] > 0:
                g = max(-0.5, min(0.5, (cur["income"] - prev["income"]) / prev["income"]))
                inc.append(g)
                f_inc.append(score)
                by_label.setdefault(label, []).append(g)
        avg = lambda xs: round(sum(xs) / len(xs), 4) if xs else None
        return {
            "fortune_vs_income_growth": _corr(f_inc, inc),
            "fortune_vs_health_change": _corr(f, hlth),
            "fortune_vs_happiness_change": _corr(f, hap),
            "avg_income_growth_by_label": {k: avg(v) for k, v in by_label.items()},
            "avg_health_change_by_label": {k: avg(v) for k, v in by_label_h.items()},
            "sample_years": len(f),
            "income_years": len(inc),
        }

    # ---------------------------------------------------------- 汇总
    def summary(self) -> dict:
        p = self.person
        last = self.records[-1]["state"] if self.records else p.snapshot()
        quality = {k: v["quality"] for k, v in self.inds.items()}
        return {
            "id": p.pid,
            "name": p.name,
            "sex": p.sex,
            "birth": p.chart.birth,
            "city": {"code": p.city.get("code"), "name": p.city.get("name"),
                     "province": p.city.get("province")},
            "residence": p.residence,
            "death_age": p.age,
            "death_year": p.birth_year + p.age,
            "death_cause": p.death_cause,
            "education": edu_label(p),
            "education_level": p.education,
            "job_history": p.job_history,
            "married": p.married,
            "has_partner": p.partner is not None,
            "children": p.children_count(),
            "peak_income": round(p.peak_income, 0),
            "lifetime_income": round(p.lifetime_income, 0),
            "final_savings": round(p.savings, 0),
            "city_income": round(self.city_income, 0),
            "city_life_exp": round(self.life_exp, 1),
            "final_state": last,
            "bazi": p.chart.to_dict(),
            "mbti": p.mbti.to_dict(),
            "decisions": self.decision_log,
            "focus": {"current": self.focus["label"] if self.focus else "",
                      "log": self.focus_log},
            "ending": build_ending(self),
            "data_quality": quality,
            "chaos": self.chaos,
            "exams": self.exam_records,
            "fortune": {
                "curve": self.fortune_curve,
                "label_counts": {k: sum(1 for f in self.fortune_curve if f["label"] == k)
                                 for k in ("顺", "偏顺", "平", "偏逆", "逆")},
                "comparison": self._fortune_comparison(),
                "note": "运势分由流年、大运与原局关系计算，属建模假设，不是预测。",
            },
            "disclaimer": DISCLAIMER,
        }


def simulate_one(lib: CityLibrary, city_code: Optional[str] = None,
                 sex: Optional[str] = None, birth_dt: Optional[datetime] = None,
                 family: Optional[dict] = None, seed: Optional[int] = None,
                 policy=None, chaos: float = 1.0) -> Tuple[Life, dict]:
    person, _ = create_person(lib, city_code, sex, birth_dt, family, seed)
    life = Life(person, lib, policy, seed, chaos)
    life.run(auto=True)
    return life, life.summary()
