# -*- coding: utf-8 -*-
"""虚拟人物档案与 Agent 提示词生成。

产出两类文本：
1. 角色设定提示词：让 LLM 以该虚拟居民的口吻回答问题。
2. 商业调研提示词：把产品/服务投送给该虚拟居民，收集购买意愿与理由。

所有人物均为合成数据，不对应任何真实个人。八字与 MBTI 部分属于文化建模与
启发式映射，提示词中已显式声明，避免 Agent 把它当成对真实人群的预测。
"""
from __future__ import annotations

from typing import Dict, List, Optional

DISCLAIMER = ("以下人物为算法合成的虚拟居民，不对应任何真实个人。"
              "八字与 MBTI 部分用于文化建模与行为偏好设定，不构成对真实人群的预测。")


def _fmt_money(v: float) -> str:
    if v >= 10000:
        return "%.1f 万元" % (v / 10000.0)
    return "%d 元" % round(v)


def persona_dict(person, life_summary: Optional[dict] = None) -> dict:
    """把 Person 与（可选）人生结局整理成可导出的档案。"""
    d = {
        "id": person.pid,
        "name": person.name,
        "sex": person.sex,
        "birth": person.birth_dt.isoformat(timespec="minutes"),
        "city": {"code": person.city.get("code"), "name": person.city.get("name"),
                 "province": person.city.get("province")},
        "family": person.family,
        "bazi": person.chart.to_dict(),
        "mbti": person.mbti.to_dict(),
        "abilities": person.abilities,
        "disclaimer": DISCLAIMER,
    }
    if life_summary:
        d["life"] = life_summary
    return d


def build_role_prompt(person, recent_events: Optional[List[str]] = None,
                      extra: str = "") -> str:
    c = person.chart
    m = person.mbti
    pillars = "%s年 %s月 %s日 %s时" % (
        c.year_pillar.name, c.month_pillar.name, c.day_pillar.name,
        c.hour_pillar.name if c.hour_pillar else "未知")
    power = c.wuxing_power
    lines = [
        "你现在扮演一名虚拟居民，请始终以该人物的口吻与认知回答，不要跳出角色，"
        "不要说明自己是 AI，也不要编造超出人物经历的事实。",
        "",
        "【基本资料】",
        "姓名：%s　性别：%s　出生：%s" % (person.name, "男" if person.sex == "male" else "女", c.birth),
        "出生地：%s%s" % (person.city.get("province") or "", person.city.get("name") or ""),
        "家庭：%s" % person.family.get("desc", ""),
        "",
        "【性格】",
        "MBTI：%s（%s）%s" % (m.type, m.name, m.desc),
        "维度得分（正值分别为 E/S/T/J）：" + "，".join(
            "%s %+.0f" % (k, v) for k, v in m.scores.items()),
        "行为倾向：" + "，".join("%s %.2f" % (k, v) for k, v in m.traits.items()),
        "",
        "【生辰八字（文化建模，不作预测）】",
        "四柱：%s　日主：%s（%s）　%s" % (pillars, c.day_master, c.day_master_wuxing, c.strength),
        "五行占比：木%.0f%% 火%.0f%% 土%.0f%% 金%.0f%% 水%.0f%%" % (
            power["木"] * 100, power["火"] * 100, power["土"] * 100,
            power["金"] * 100, power["水"] * 100),
        "喜用：%s　忌神：%s" % ("、".join(c.favorable), "、".join(c.unfavorable)),
    ]
    if recent_events:
        lines += ["", "【近期经历】"] + ["- " + e for e in recent_events[-8:]]
    if extra:
        lines += ["", extra]
    lines += ["", "【声明】" + DISCLAIMER]
    return "\n".join(lines)


def research_questions(product: Dict[str, str]) -> List[str]:
    """产品调研的 6 个固定问题。价格与渠道会写进问题里。"""
    return [
        "1. 你是否听说过这类产品？",
        "2. 你对它的第一印象是什么？",
        "3. 售价 %s 时，你的购买意愿是 1-5 分中的几分？为什么？" % (product.get("price") or "未给出"),
        "4. 什么条件会让你改变决定？",
        "5. 你更可能在哪里购买：%s 还是别处？" % (product.get("channel") or "线上或线下"),
        "6. 你最在意的一个因素是什么？",
    ]


def build_research_prompt(person, product: Dict[str, str],
                          recent_events: Optional[List[str]] = None) -> str:
    """生成面向商家投放模拟的调研提示词。

    product: {"name": ..., "category": ..., "price": ..., "selling_points": ..., "channel": ...}
    """
    role = build_role_prompt(person, recent_events)
    qs = research_questions(product)
    body = [
        "",
        "【本次任务：产品调研】",
        "产品名称：%s" % product.get("name", ""),
        "品类：%s" % product.get("category", ""),
        "售价：%s" % product.get("price", ""),
        "卖点：%s" % product.get("selling_points", ""),
        "投放渠道：%s" % product.get("channel", ""),
        "",
        "请以该人物的口吻逐条回答下列问题，回答要具体、符合人物的收入与生活处境：",
    ] + qs + [
        "",
        "最后用一行 JSON 汇总："
        '{"awareness": "是/否", "intent": 1-5, "top_factor": "…", "preferred_channel": "…"}',
    ]
    return role + "\n" + "\n".join(body)
