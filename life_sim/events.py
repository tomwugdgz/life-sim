# -*- coding: utf-8 -*-
"""事件库与决策点。

所有文案为本项目原创，不取自任何第三方游戏。敏感事件（疾病、贫困、失业、
家庭暴力等）只用一句中性陈述，不描述细节，并附求助提示。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

HELP_HINT = "如遇困难，可联系当地社区服务中心或心理援助热线。"


@dataclass
class Option:
    key: str
    label: str
    desc: str
    # 与行为倾向的亲和度：正值表示该倾向越高越可能选它
    affinity: Dict[str, float] = field(default_factory=dict)
    # 社会常态偏置：正值表示该选项是多数人的默认选择，用于抵消人格分数的偏斜
    bias: float = 0.0


@dataclass
class Decision:
    key: str
    age: int
    title: str
    context: str
    options: List[Option]


@dataclass
class Event:
    key: str
    text: str
    weight: float = 1.0
    age_min: int = 0
    age_max: int = 120
    cond: Optional[Callable] = None       # (person) -> bool
    effect: Optional[Callable] = None     # (person, rng) -> None
    sensitive: bool = False


def build_decisions() -> Dict[str, Decision]:
    d = {}
    d["senior"] = Decision(
        key="senior", age=15, title="初中毕业后的去向",
        context="你初中毕业了。家里供你继续读书并不轻松。",
        options=[
            Option("highschool", "继续读高中", "继续学业，争取考大学。",
                   {"learning_drive": 1.0, "planning": 0.4}, bias=0.3),
            Option("skill", "学一门手艺", "进技校或跟师傅学技术，尽早独立。",
                   {"risk_taking": 0.2, "frugality": 0.4, "novelty_seeking": -0.3}),
            Option("work", "外出打工", "马上挣钱，减轻家里负担。",
                   {"family_orientation": 0.6, "price_sensitivity": 0.4, "learning_drive": -0.6}),
        ])
    d["college"] = Decision(
        key="college", age=18, title="高中毕业后的去向",
        context="你高中毕业了。",
        options=[
            Option("university", "读大学", "接受高等教育，长期回报更高。",
                   {"learning_drive": 1.0, "planning": 0.5}, bias=0.5),
            Option("job", "直接就业", "先工作积累经验。",
                   {"career_ambition": 0.4, "learning_drive": -0.4}),
            Option("business", "创业", "自己做事，风险高。",
                   {"risk_taking": 1.0, "career_ambition": 0.6}, bias=-0.2),
        ])
    d["grad"] = Decision(
        key="grad", age=22, title="本科毕业后的去向",
        context="你本科毕业了。",
        options=[
            Option("master", "读研", "继续深造。", {"learning_drive": 1.0}),
            Option("job", "就业", "进入职场。", {"career_ambition": 0.5}, bias=0.3),
            Option("abroad", "出国工作", "去国外闯一闯。",
                   {"mobility": 1.0, "risk_taking": 0.6}, bias=-0.2),
        ])
    d["marriage"] = Decision(
        key="marriage", age=27, title="是否步入婚姻",
        context="你到了被催婚的年纪。",
        options=[
            Option("marry", "结婚", "和相处多年的人组建家庭。",
                   {"family_orientation": 1.0}, bias=0.6),
            Option("wait", "暂不结婚", "先忙自己的事。",
                   {"career_ambition": 0.6, "novelty_seeking": 0.4}),
        ])
    d["move"] = Decision(
        key="move", age=30, title="是否迁往更大的城市",
        context="你在本地已经站稳，但更大的城市机会更多。",
        options=[
            Option("move", "迁往大城市", "机会多，成本也高。",
                   {"mobility": 1.0, "career_ambition": 0.6, "risk_taking": 0.4}),
            Option("stay", "留在本地", "生活成本低，人脉熟。",
                   {"family_orientation": 0.5, "frugality": 0.4, "mobility": -0.6}, bias=0.3),
        ])
    d["house"] = Decision(
        key="house", age=35, title="是否买房",
        context="你攒了一些钱，面临买房还是继续租房的选择。",
        options=[
            Option("buy", "买房", "背上房贷，换来稳定。",
                   {"planning": 0.8, "family_orientation": 0.6}, bias=0.3),
            Option("rent", "继续租房", "保留现金流和流动性。",
                   {"mobility": 0.6, "risk_taking": 0.4, "planning": -0.4}),
        ])
    d["career"] = Decision(
        key="career", age=42, title="事业方向",
        context="你在行业里干了十几年。",
        options=[
            Option("startup", "出来创业", "把积蓄投进去。",
                   {"risk_taking": 1.0, "career_ambition": 0.8}),
            Option("steady", "稳守岗位", "继续在体系内发展。",
                   {"planning": 0.8, "risk_taking": -0.6}, bias=0.3),
        ])
    d["retire"] = Decision(
        key="retire", age=55, title="退休安排",
        context="你的身体和精力开始下降。",
        options=[
            Option("early", "提前退休", "早点休息，享受生活。",
                   {"family_orientation": 0.5, "novelty_seeking": 0.3}),
            Option("work", "继续工作", "多干几年，多攒点钱。",
                   {"career_ambition": 0.7, "frugality": 0.4}, bias=0.2),
        ])
    return d


def build_events() -> List[Event]:
    """事件库。effect 里直接改 person 状态。"""
    E: List[Event] = []

    def add(key, text, weight=1.0, age_min=0, age_max=120, cond=None, effect=None,
            sensitive=False):
        E.append(Event(key, text, weight, age_min, age_max, cond, effect, sensitive))

    # ---------------- 童年
    add("walk", "你学会了自己走路。", 1.2, 1, 2)
    add("kinder", "你开始上幼儿园。", 1.2, 3, 4)
    add("sibling", "家里多了一个弟弟或妹妹。", 0.5, 1, 8,
        effect=lambda p, r: p.family.update({"siblings": p.family.get("siblings", 0) + 1}))
    add("move_house", "全家搬了一次家。", 0.4, 2, 14,
        effect=lambda p, r: p.adjust("happiness", r.uniform(-3, 3)))
    add("child_ill", "你生了一场需要住院的病，后来康复了。", 0.5, 0, 10,
        effect=lambda p, r: (p.adjust("health", -r.uniform(2, 8)),
                             p.adjust("happiness", -4)))
    add("grandpa", "一位长辈生了一场重病。", 0.35, 5, 16,
        effect=lambda p, r: p.adjust("happiness", -5))
    add("parents_fight", "家里气氛紧张了一阵子。", 0.4, 3, 16, sensitive=True,
        effect=lambda p, r: p.adjust("happiness", -6))
    add("vacation", "父母带你出门玩了一趟。", 0.6, 4, 14,
        effect=lambda p, r: p.adjust("happiness", 5))
    add("hobby", "你迷上了一个新爱好。", 0.7, 6, 16,
        effect=lambda p, r: p.adjust("happiness", 4))

    # ---------------- 求学
    add("exam_up", "一次重要考试你考得不错。", 0.9, 8, 21,
        cond=lambda p: p.in_school,
        effect=lambda p, r: (p.adjust("ability_intelligence", 2),
                             p.adjust("happiness", 4)))
    add("exam_down", "一次重要考试你没发挥好。", 0.7, 8, 21,
        cond=lambda p: p.in_school,
        effect=lambda p, r: p.adjust("happiness", -5))
    add("class_leader", "你在班里当上了干部。", 0.5, 9, 17,
        cond=lambda p: p.in_school,
        effect=lambda p, r: p.adjust("ability_emotional", 3))
    add("myopia", "你近视了，配了眼镜。", 0.7, 9, 18,
        effect=lambda p, r: p.adjust("health", -2))
    add("isolated", "有一段时间你和同学处不来。", 0.4, 10, 18, sensitive=True,
        effect=lambda p, r: p.adjust("happiness", -6))
    add("part_time", "你利用假期打了一份零工。", 0.6, 16, 22,
        effect=lambda p, r: (p.savings_add(r.uniform(800, 6000)),
                             p.adjust("ability_grit", 3)))
    add("first_love", "你谈了一次恋爱。", 0.7, 16, 24,
        effect=lambda p, r: p.adjust("happiness", r.uniform(-4, 8)))
    add("contest", "你参加了一次比赛并拿了奖。", 0.4, 12, 22,
        cond=lambda p: p.in_school,
        effect=lambda p, r: (p.adjust("ability_intelligence", 3),
                             p.adjust("happiness", 5)))
    add("dorm", "你开始了住校生活。", 0.7, 18, 21,
        cond=lambda p: p.in_school,
        effect=lambda p, r: p.adjust("ability_emotional", 2))

    # ---------------- 职场
    add("promotion", "你在工作中获得了一次晋升。", 0.6, 24, 58,
        cond=lambda p: p.job is not None,
        effect=lambda p, r: p.promote())
    add("raise", "公司给你加了一次薪。", 0.8, 23, 58,
        cond=lambda p: p.job is not None,
        effect=lambda p, r: p.income_mul(r.uniform(1.05, 1.15)))
    add("overtime", "你连续加班了几个月。", 0.9, 23, 55,
        cond=lambda p: p.job is not None,
        effect=lambda p, r: (p.adjust("health", -r.uniform(2, 6)),
                             p.income_mul(1.04)))
    add("job_change", "你换了一份工作。", 0.6, 23, 55,
        cond=lambda p: p.job is not None,
        effect=lambda p, r: p.change_job(r))
    add("colleague_leave", "一位要好的同事离职了。", 0.5, 24, 55,
        cond=lambda p: p.job is not None,
        effect=lambda p, r: p.adjust("happiness", -3))
    add("training", "你参加了一次职业培训。", 0.6, 22, 55,
        cond=lambda p: p.job is not None,
        effect=lambda p, r: p.adjust("ability_intelligence", 2))
    add("layoff", "你所在的公司裁员，你失去了工作。", 0.45, 23, 58,
        cond=lambda p: p.job is not None, sensitive=True,
        effect=lambda p, r: p.lose_job())
    add("side_project", "你在工作之余做了一个副业。", 0.5, 24, 50,
        cond=lambda p: p.job is not None,
        effect=lambda p, r: (p.savings_add(r.uniform(2000, 30000)),
                             p.adjust("happiness", 3)))

    # ---------------- 家庭
    # 伴侣结识已改为引擎内的年度概率模型（见 engine._stage），不再作为随机事件
    add("child_born", "家里添了一个孩子。", 1.0, 24, 45,
        cond=lambda p: p.partner is not None and p.children_count() < 3,
        effect=lambda p, r: p.add_child())
    add("parent_ill", "父母生了一场病，你花了不少精力照顾。", 0.6, 30, 65,
        effect=lambda p, r: (p.savings_add(-r.uniform(3000, 40000)),
                             p.adjust("happiness", -5)))
    add("parent_pass", "一位至亲离世。", 0.5, 35, 80, sensitive=True,
        effect=lambda p, r: p.adjust("happiness", -10))
    add("family_trip", "全家一起出门旅行。", 0.6, 28, 60,
        cond=lambda p: p.partner is not None,
        effect=lambda p, r: p.adjust("happiness", 6))
    add("child_exam", "孩子的一次重要考试让你跟着紧张。", 0.5, 40, 62,
        cond=lambda p: p.children_count() > 0,
        effect=lambda p, r: p.adjust("happiness", r.uniform(-3, 3)))
    add("divorce", "你的婚姻走到了尽头。", 0.04, 28, 65,
        cond=lambda p: p.partner is not None, sensitive=True,
        effect=lambda p, r: p.divorce())

    # ---------------- 健康与意外
    add("illness", "你查出一场需要治疗的疾病。", 0.15, 30, 100, sensitive=True,
        effect=lambda p, r: p.illness(r))
    add("recovery", "经过治疗和休养，你的身体慢慢恢复了。", 0.5, 30, 100,
        cond=lambda p: p.health < 70,
        effect=lambda p, r: p.adjust("health", r.uniform(4, 12)))
    add("accident", "你遇到一次意外事故，受了伤。", 0.12, 5, 90, sensitive=True,
        effect=lambda p, r: (p.adjust("health", -r.uniform(5, 20)),
                             p.savings_add(-r.uniform(2000, 50000))))
    add("checkup_ok", "年度体检结果基本正常。", 0.7, 30, 80,
        effect=lambda p, r: p.adjust("happiness", 3))
    add("exercise", "你开始坚持锻炼。", 0.6, 20, 75,
        effect=lambda p, r: p.adjust("health", r.uniform(3, 8)))

    # ---------------- 中年与老年
    add("invest_gain", "你的一笔投资有了回报。", 0.5, 28, 70,
        cond=lambda p: p.savings > 20000,
        effect=lambda p, r: p.savings_add(p.savings * r.uniform(0.03, 0.25)))
    add("invest_loss", "你的一笔投资亏了。", 0.45, 28, 70,
        cond=lambda p: p.savings > 20000,
        effect=lambda p, r: p.savings_add(-p.savings * r.uniform(0.05, 0.35)))
    add("debt_pressure", "一段时间里手头很紧，你借了钱周转。", 0.5, 24, 65,
        cond=lambda p: p.savings < 0, sensitive=True,
        effect=lambda p, r: p.adjust("happiness", -6))
    add("retire_event", "你办理了退休手续。", 2.0, 55, 70,
        cond=lambda p: p.job is not None and not p.retired,
        effect=lambda p, r: p.retire())
    add("grandchild", "你抱上了孙辈。", 0.6, 52, 85,
        cond=lambda p: p.children_count() > 0,
        effect=lambda p, r: p.adjust("happiness", 7))
    add("old_friend", "你和多年不见的老朋友重逢。", 0.6, 45, 95,
        effect=lambda p, r: p.adjust("happiness", 5))
    add("chronic", "你开始长期服用一种慢性病药物。", 0.3, 55, 100,
        effect=lambda p, r: (p.adjust("health", -4),
                             p.savings_add(-r.uniform(500, 6000))))
    add("spouse_pass", "相伴多年的人先你一步离开了。", 0.5, 60, 100,
        cond=lambda p: p.partner is not None, sensitive=True,
        effect=lambda p, r: (p.set_partner(clear=True), p.adjust("happiness", -12)))

    # ---------------- 稀有事件（权重随随机性系数放大）
    add("windfall", "你意外得到一笔钱。", 0.08, 20, 80,
        effect=lambda p, r: p.savings_add(r.uniform(20000, 300000)))
    add("lottery", "你中了奖。", 0.03, 18, 80,
        effect=lambda p, r: (p.savings_add(r.uniform(100000, 1000000)),
                             p.adjust("happiness", 12)))
    add("bankrupt", "你遭遇了一次重大财务损失。", 0.08, 25, 75, sensitive=True,
        effect=lambda p, r: (p.savings_add(-p.savings * r.uniform(0.5, 1.0)),
                             p.adjust("happiness", -12)))
    add("epidemic", "一场公共卫生事件打乱了你的生活。", 0.08, 5, 90, sensitive=True,
        effect=lambda p, r: (p.adjust("health", -r.uniform(3, 10)), p.income_mul(0.85),
                             p.adjust("happiness", -8)))
    add("disaster", "你所在的城市遭遇了一次自然灾害。", 0.06, 5, 90, sensitive=True,
        effect=lambda p, r: (p.adjust("health", -r.uniform(2, 12)),
                             p.savings_add(-r.uniform(5000, 80000))))

    return E
