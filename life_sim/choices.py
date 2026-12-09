# -*- coding: utf-8 -*-
"""扩展决策点与三年选择池。

在原有的人生阶段决策之外，增加更多选项，并提供每三年一次的自由选择。
选项的 affinity 表示与 MBTI 行为倾向的亲和度，bias 表示社会常态偏置。
"""
from __future__ import annotations

import random
from typing import Dict, List

from .events import Decision, Option


def build_decisions_v2() -> Dict[str, Decision]:
    d: Dict[str, Decision] = {}

    d["senior"] = Decision(
        key="senior", age=15, title="中考之后怎么走",
        context="中考成绩出来了。分数决定你能进哪类学校。",
        options=[
            Option("highschool", "读普通高中", "继续学业，争取考大学。",
                   {"learning_drive": 1.0, "planning": 0.4}, bias=0.3),
            Option("vocational", "读职业高中", "学一门技能，也能考大学。",
                   {"frugality": 0.4, "novelty_seeking": 0.2}, bias=0.1),
            Option("retake", "复读一年", "再考一次，赌一把。",
                   {"grit": 0.0, "risk_taking": 0.4, "learning_drive": 0.5}, bias=-0.1),
            Option("skill", "学一门手艺", "跟师傅学技术，尽早独立。",
                   {"risk_taking": 0.2, "frugality": 0.4}, bias=0.0),
            Option("work", "外出打工", "马上挣钱，减轻家里负担。",
                   {"family_orientation": 0.6, "price_sensitivity": 0.4,
                    "learning_drive": -0.6}, bias=0.0),
        ])

    d["college"] = Decision(
        key="college", age=18, title="高考之后怎么走",
        context="高考成绩出来了。",
        options=[
            Option("undergrad", "读本科", "接受高等教育，长期回报更高。",
                   {"learning_drive": 1.0, "planning": 0.5}, bias=0.5),
            Option("college", "读专科", "学制短，更早工作。",
                   {"frugality": 0.4, "price_sensitivity": 0.3}, bias=0.2),
            Option("retake", "复读一年", "再考一次。",
                   {"learning_drive": 0.5, "risk_taking": 0.3}, bias=-0.1),
            Option("job", "直接就业", "先工作积累经验。",
                   {"career_ambition": 0.4, "learning_drive": -0.4}, bias=0.0),
            Option("business", "创业", "自己做事，风险高。",
                   {"risk_taking": 1.0, "career_ambition": 0.6}, bias=-0.2),
        ])

    d["grad"] = Decision(
        key="grad", age=22, title="本科毕业后的去向",
        context="你本科毕业了。",
        options=[
            Option("master", "读研", "继续深造。", {"learning_drive": 1.0}, bias=0.0),
            Option("job", "就业", "进入职场。", {"career_ambition": 0.5}, bias=0.3),
            Option("civil", "考公或进体制", "稳定，但收入天花板低。",
                   {"planning": 0.8, "risk_taking": -0.6}, bias=0.2),
            Option("abroad", "出国工作", "去国外闯一闯。",
                   {"mobility": 1.0, "risk_taking": 0.6}, bias=-0.2),
        ])

    d["marriage"] = Decision(
        key="marriage", age=27, title="是否步入婚姻",
        context="你到了被催婚的年纪。",
        options=[
            Option("marry", "和恋人结婚", "和相处多年的人组建家庭。",
                   {"family_orientation": 1.0}, bias=0.6),
            Option("blind", "相亲结婚", "家里介绍，条件合适就定下来。",
                   {"planning": 0.5, "family_orientation": 0.6}, bias=0.3),
            Option("wait", "暂不结婚", "先忙自己的事。",
                   {"career_ambition": 0.6, "novelty_seeking": 0.4}, bias=0.0),
        ])

    d["move"] = Decision(
        key="move", age=30, title="要不要换个城市",
        context="你在本地已经站稳，但外面的机会更多。",
        options=[
            Option("move", "迁往大城市", "机会多，成本也高。",
                   {"mobility": 1.0, "career_ambition": 0.6, "risk_taking": 0.4}, bias=0.0),
            Option("province", "迁往省会", "折中方案。",
                   {"mobility": 0.6, "planning": 0.4}, bias=0.2),
            Option("stay", "留在本地", "生活成本低，人脉熟。",
                   {"family_orientation": 0.5, "frugality": 0.4, "mobility": -0.6}, bias=0.3),
        ])

    d["house"] = Decision(
        key="house", age=35, title="要不要买房",
        context="你攒了一些钱。",
        options=[
            Option("buy", "买大房", "背上较重房贷，换来稳定。",
                   {"planning": 0.8, "family_orientation": 0.6, "risk_taking": 0.3}, bias=0.2),
            Option("small", "买小户型", "压力小，留有余地。",
                   {"frugality": 0.6, "planning": 0.5}, bias=0.3),
            Option("rent", "继续租房", "保留现金流和流动性。",
                   {"mobility": 0.6, "risk_taking": 0.4, "planning": -0.4}, bias=0.0),
        ])

    d["career"] = Decision(
        key="career", age=42, title="事业方向",
        context="你在行业里干了十几年。",
        options=[
            Option("startup", "出来创业", "把积蓄投进去。",
                   {"risk_taking": 1.0, "career_ambition": 0.8}, bias=-0.2),
            Option("switch", "转行", "换个赛道重新开始。",
                   {"novelty_seeking": 1.0, "mobility": 0.4}, bias=-0.1),
            Option("steady", "稳守岗位", "继续在体系内发展。",
                   {"planning": 0.8, "risk_taking": -0.6}, bias=0.3),
            Option("civil", "考公或进体制", "换一条更稳的路。",
                   {"planning": 0.6, "risk_taking": -0.4}, bias=0.0),
        ])

    d["retire"] = Decision(
        key="retire", age=55, title="退休安排",
        context="你的身体和精力开始下降。",
        options=[
            Option("early", "提前退休", "早点休息，享受生活。",
                   {"family_orientation": 0.5, "novelty_seeking": 0.3}, bias=0.0),
            Option("half", "半退休", "做点兼职，减少工作量。",
                   {"planning": 0.5, "frugality": 0.3}, bias=0.2),
            Option("work", "继续工作", "多干几年，多攒点钱。",
                   {"career_ambition": 0.7, "frugality": 0.4}, bias=0.2),
        ])
    return d


FOCUS_AGES_NOTE = "从 20 岁起每十年可以调整一次重心。"


def build_focuses() -> List[dict]:
    """十年重心池：每个重心带一组取舍，每年结算一次。

    文案与数值均为本项目原创。yearly 在每年经济结算之后调用，
    只改人物状态，不产生事件。
    """
    def career(p, r):
        p.income_mul(1.015)
        p.adjust("health", -0.4)
        p.adjust("happiness", -0.2)

    def family(p, r):
        p.income_mul(0.995)
        p.adjust("happiness", 0.6)

    def health(p, r):
        p.income_mul(0.997)
        p.adjust("health", 0.8)
        p.savings_add(-p.income * 0.02)

    def wealth(p, r):
        p.savings_add(p.income * 0.05)
        p.adjust("happiness", -0.3)

    def learning(p, r):
        p.adjust("ability_intelligence", 0.4)
        p.adjust("ability_grit", 0.3)
        p.income_mul(1.006)

    def freedom(p, r):
        p.adjust("happiness", 0.5)
        p.savings_add(-p.income * 0.03)

    def balance(p, r):
        p.adjust("health", 0.3)
        p.adjust("happiness", 0.3)

    return [
        {"key": "career", "label": "事业优先", "desc": "收入每年多涨一点，身体和心情要付出代价。",
         "affinity": {"career_ambition": 1.0}, "bias": 0.1, "yearly": career},
        {"key": "family", "label": "家庭优先", "desc": "把时间留给家人，收入增长会慢一些。",
         "affinity": {"family_orientation": 1.0}, "bias": 0.2, "yearly": family},
        {"key": "health", "label": "身体优先", "desc": "花钱花时间保养身体，收入略降。",
         "affinity": {"planning": 0.8, "risk_taking": -0.4}, "bias": 0.1, "yearly": health},
        {"key": "wealth", "label": "攒钱优先", "desc": "压缩开支多存一点，日子会紧一些。",
         "affinity": {"frugality": 1.0, "price_sensitivity": 0.5}, "bias": 0.1, "yearly": wealth},
        {"key": "learning", "label": "自我提升", "desc": "持续学习，能力慢慢涨，收入小幅受益。",
         "affinity": {"learning_drive": 1.0}, "bias": 0.0, "yearly": learning},
        {"key": "freedom", "label": "体验优先", "desc": "花钱看世界，开心，存款变少。",
         "affinity": {"novelty_seeking": 1.0, "frugality": -0.5}, "bias": -0.1, "yearly": freedom},
        {"key": "balance", "label": "平衡生活", "desc": "不偏不倚，身体和心情都稳一点。",
         "affinity": {"planning": 0.4}, "bias": 0.15, "yearly": balance},
    ]


def build_triennial() -> List[dict]:
    """三年选择池：每项包含展示信息、倾向亲和度与效果函数。"""
    def study(p, r):
        p.adjust("ability_intelligence", r.uniform(2, 8))
        p.savings_add(-r.uniform(2000, 20000))

    def switch_job(p, r):
        if p.job is not None:
            p.change_job(r)

    def side(p, r):
        p.savings_add(r.uniform(-15000, 40000))
        p.adjust("happiness", r.uniform(-2, 6))

    def invest(p, r):
        p.savings_add(p.savings * r.uniform(-0.35, 0.45))

    def save(p, r):
        p.savings_add(p.income * r.uniform(0.1, 0.4))

    def health(p, r):
        p.adjust("health", r.uniform(3, 10))
        p.savings_add(-r.uniform(500, 8000))

    def family(p, r):
        p.adjust("happiness", r.uniform(4, 10))

    def social(p, r):
        p.adjust("ability_emotional", r.uniform(1, 6))
        p.adjust("happiness", r.uniform(1, 6))
        p.savings_add(-r.uniform(500, 6000))

    def relocate(p, r):
        p.residence = p.city.get("code")
        p.adjust("happiness", r.uniform(-6, 6))

    def rest(p, r):
        p.adjust("health", r.uniform(2, 6))
        p.adjust("happiness", r.uniform(3, 8))

    def startup(p, r):
        p.savings_add(p.savings * r.uniform(-0.6, 0.9))

    def skill(p, r):
        p.adjust("ability_grit", r.uniform(2, 7))

    def travel(p, r):
        p.adjust("happiness", r.uniform(4, 9))
        p.savings_add(-r.uniform(3000, 30000))

    def cert(p, r):
        p.adjust("ability_intelligence", r.uniform(1, 5))
        p.income_mul(r.uniform(1.02, 1.10))
        p.savings_add(-r.uniform(500, 6000))

    def pet(p, r):
        p.adjust("happiness", r.uniform(3, 8))
        p.savings_add(-r.uniform(1000, 9000))

    def volunteer(p, r):
        p.adjust("happiness", r.uniform(2, 6))
        p.adjust("ability_emotional", r.uniform(1, 5))
        p.savings_add(-r.uniform(200, 3000))

    def hobby(p, r):
        p.adjust("happiness", r.uniform(2, 7))
        p.savings_add(-r.uniform(500, 8000))

    def push(p, r):
        if p.job is not None and r.random() < 0.45:
            p.promote()
        p.adjust("health", -r.uniform(1, 5))
        p.adjust("happiness", r.uniform(-4, 2))

    def slow(p, r):
        p.income_mul(r.uniform(0.9, 0.97))
        p.adjust("health", r.uniform(2, 7))
        p.adjust("happiness", r.uniform(2, 6))

    def parent_care(p, r):
        p.adjust("happiness", r.uniform(-1, 5))
        p.adjust("ability_emotional", r.uniform(1, 4))
        p.savings_add(-r.uniform(1000, 20000))

    pool = [
        {"key": "study", "label": "进修学习", "desc": "花钱花时间提升自己。",
         "affinity": {"learning_drive": 1.0}, "apply": study},
        {"key": "switch_job", "label": "换工作", "desc": "换个环境，收入可能涨也可能降。",
         "affinity": {"mobility": 0.8, "novelty_seeking": 0.6}, "apply": switch_job},
        {"key": "side", "label": "做副业", "desc": "用业余时间多赚一份钱。",
         "affinity": {"career_ambition": 0.6, "risk_taking": 0.5}, "apply": side},
        {"key": "invest", "label": "投资理财", "desc": "让存款增值，也可能亏损。",
         "affinity": {"risk_taking": 1.0}, "apply": invest},
        {"key": "save", "label": "攒钱", "desc": "压缩开支，优先积累。",
         "affinity": {"frugality": 1.0, "planning": 0.4}, "apply": save},
        {"key": "health", "label": "健康管理", "desc": "体检、锻炼、调理身体。",
         "affinity": {"planning": 0.5}, "apply": health},
        {"key": "family", "label": "陪伴家人", "desc": "把时间留给家人。",
         "affinity": {"family_orientation": 1.0}, "apply": family},
        {"key": "social", "label": "拓展人脉", "desc": "社交、聚会、维护关系。",
         "affinity": {"sociability": 1.0}, "apply": social},
        {"key": "relocate", "label": "搬一次家", "desc": "换个住处，换个环境。",
         "affinity": {"mobility": 0.8}, "apply": relocate},
        {"key": "rest", "label": "休息调整", "desc": "放慢节奏，恢复状态。",
         "affinity": {"novelty_seeking": -0.2, "planning": 0.2}, "apply": rest},
        {"key": "startup", "label": "小规模创业", "desc": "拿积蓄试一次。",
         "affinity": {"risk_taking": 1.0, "career_ambition": 0.8}, "apply": startup},
        {"key": "skill", "label": "打磨技能", "desc": "在现有领域里更精进。",
         "affinity": {"career_ambition": 0.6, "planning": 0.4}, "apply": skill},
        {"key": "travel", "label": "出门看世界", "desc": "花一笔钱去远处走走。",
         "affinity": {"novelty_seeking": 0.8, "mobility": 0.4}, "apply": travel},
        {"key": "cert", "label": "考取证书", "desc": "花时间考证，收入可能小幅提高。",
         "affinity": {"learning_drive": 0.7, "planning": 0.5}, "apply": cert},
        {"key": "pet", "label": "养一只宠物", "desc": "多一个陪伴，也多一笔开销。",
         "affinity": {"family_orientation": 0.5, "sociability": 0.3}, "apply": pet},
        {"key": "volunteer", "label": "参与公益", "desc": "花时间帮助别人。",
         "affinity": {"sociability": 0.5, "family_orientation": 0.4}, "apply": volunteer},
        {"key": "hobby", "label": "培养爱好", "desc": "学一件与工作无关的事。",
         "affinity": {"novelty_seeking": 0.6}, "apply": hobby},
        {"key": "push", "label": "争取晋升", "desc": "加码投入工作，有机会升职，也更累。",
         "affinity": {"career_ambition": 1.0, "risk_taking": 0.3}, "apply": push},
        {"key": "slow", "label": "放慢节奏", "desc": "减少工作量，收入降一些，身体和心情好转。",
         "affinity": {"career_ambition": -0.6, "frugality": 0.2}, "apply": slow},
        {"key": "parent_care", "label": "照顾父母", "desc": "把时间和钱用在父母身上。",
         "affinity": {"family_orientation": 0.9}, "apply": parent_care},
    ]
    pool.append({"key": "keep", "label": "维持现状", "desc": "这三年不做特别改变。",
                 "affinity": {}, "apply": lambda p, r: None})
    return pool
