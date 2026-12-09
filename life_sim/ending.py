# -*- coding: utf-8 -*-
"""人生终结画面：把一生压缩成一份可以回味的摘要。

只使用本项目自己的记录与文案。敏感事件（疾病、失业、离世等）不进入终结画面，
画面只呈现中性的节点与数字。人物为合成数据，摘要不构成对任何真人的判断。
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .quotes import pick_quote

# 事件键 -> 节点标签
MILESTONE_KEYS = {
    "primary": "上学",
    "junior": "升学",
    "graduate": "毕业",
    "meet_partner": "相识",
    "hired": "入职",
    "promotion": "晋升",
    "child_born": "子女",
    "grandchild": "孙辈",
    "retire_auto": "退休",
    "retire_event": "退休",
}

# 决策键 -> 节点标签
DECISION_TAGS = {
    "senior": "升学",
    "college": "升学",
    "grad": "去向",
    "marriage": "婚姻",
    "move": "迁居",
    "house": "置业",
    "career": "事业",
    "retire": "退休",
    "focus": "重心",
}

MAX_MILESTONES = 40
TEXT_MILESTONES = 12
TEXT_MAX_CHARS = 1800


def _money(v) -> str:
    if v is None:
        return "—"
    v = float(v)
    if abs(v) >= 10000:
        return "%.1f 万元" % (v / 10000.0)
    return "%d 元" % round(v)


def _peak(recs: List[dict], key: str) -> Optional[dict]:
    best = None
    for r in recs:
        v = (r.get("state") or {}).get(key)
        if v is None:
            continue
        if best is None or v > best["value"]:
            best = {"age": r["age"], "year": r.get("year"), "value": v}
    return best


def _low(recs: List[dict], key: str) -> Optional[dict]:
    worst = None
    for r in recs:
        v = (r.get("state") or {}).get(key)
        if v is None:
            continue
        if worst is None or v < worst["value"]:
            worst = {"age": r["age"], "year": r.get("year"), "value": v}
    return worst


def _epitaph(p, recs: List[dict], numbers: dict) -> str:
    """按一生的事实挑一句墓志铭。规则固定，同一生得到同一句。"""
    age = p.age
    kids = p.children_count()
    married = p.married
    if age < 25:
        return "一生很短，但每一次选择都算数。"
    if age < 45:
        return "走到半路就停下了，故事留给后来的人。"
    if kids >= 2 and age >= 80:
        return "送走了父母，养大了孩子，也看到了孙辈。这一生是完整的。"
    if kids >= 1 and age >= 70:
        return "孩子长大了，你也慢慢老了。平常的日子最耐用。"
    if kids == 0 and age >= 75:
        return "一个人走完的长路，安静，也自有分量。"
    if married and age >= 60:
        return "有人陪你看过了大半辈子的风景。"
    if p.education >= 4:
        return "读过书，见过更大的世界，也回到了生活里。"
    return "没有惊天动地的事，但每一天都是自己选的。"


def _closing(numbers: dict, age: int) -> str:
    return "%d 年里，你做了 %d 个决定，遇上 %d 件事，换过 %d 次工作，搬过 %d 次家。" % (
        age, numbers["decisions"], numbers["events"], numbers["job_changes"], numbers["moves"])


def _quote_tags(p, numbers: dict) -> List[str]:
    """按一生的事实挑标签，用来选寄语。"""
    tags = ["general"]
    if p.age < 45:
        tags.append("short")
    if p.age >= 75:
        tags.append("long")
    if p.children_count() > 0:
        tags.append("family")
    if p.partner is None and not p.married:
        tags.append("alone")
    if p.job is not None or p.job_history:
        tags.append("work")
    if p.education >= 4:
        tags.append("learn")
    if numbers.get("hard_years", 0) > numbers.get("good_years", 0):
        tags.append("fate")
    return tags


def build_ending(life) -> dict:
    """生成终结画面数据。life 为已跑完的 Life 对象。"""
    p = life.person
    recs = list(life.records)
    birth_year = p.birth_year

    miles: List[dict] = []
    events_total = 0
    for r in recs:
        for e in r.get("events", []):
            events_total += 1
            if e.get("sensitive"):
                continue
            tag = MILESTONE_KEYS.get(e.get("key", ""))
            if tag:
                miles.append({"age": r["age"], "year": r.get("year"), "tag": tag,
                              "text": e.get("text", "")})
    for d in life.decision_log:
        if d.get("key") == "triennial" or not d.get("text"):
            continue
        miles.append({"age": d["age"], "year": birth_year + d["age"],
                      "tag": DECISION_TAGS.get(d.get("key", ""), "选择"),
                      "text": d["text"]})
    miles.sort(key=lambda m: (m["age"], m["tag"]))
    miles = miles[:MAX_MILESTONES]
    miles.append({"age": p.age, "year": birth_year + p.age, "tag": "终点",
                  "text": "你走完了这一生，享年 %d 岁。" % p.age})

    residences = [r["state"].get("residence") for r in recs if r.get("state")]
    moves = sum(1 for a, b in zip(residences, residences[1:]) if a != b)
    job_changes = sum(1 for j in p.job_history if j.get("event") == "换工作")

    labels = [ (r.get("fortune") or {}).get("label", "") for r in recs ]
    numbers = {
        "years": p.age,
        "decisions": len(life.decision_log),
        "events": events_total,
        "job_changes": job_changes,
        "moves": moves,
        "good_years": sum(1 for x in labels if x in ("顺", "偏顺")),
        "hard_years": sum(1 for x in labels if x in ("逆", "偏逆")),
    }

    highlights = {
        "peak_income": _peak(recs, "income"),
        "peak_savings": _peak(recs, "savings"),
        "peak_happiness": _peak(recs, "happiness"),
        "low_happiness": _low(recs, "happiness"),
        "peak_health": _peak(recs, "health"),
    }

    q = pick_quote("%s|%d" % (p.pid, birth_year), _quote_tags(p, numbers))
    quote = {"text": q["t"], "author": q["a"], "source": q["s"]}

    focus_log = getattr(life, "focus_log", []) or []
    return {
        "quote": quote,
        "title": "%s（%d–%d）" % (p.name, birth_year, birth_year + p.age),
        "subtitle": "%s · %s · MBTI %s" % (
            (p.city or {}).get("name", "未知城市"),
            _edu_text(p), p.mbti.type),
        "epitaph": _epitaph(p, recs, numbers),
        "closing": _closing(numbers, p.age),
        "milestones": miles,
        "highlights": highlights,
        "numbers": numbers,
        "focus_log": focus_log,
        "cards": [
            {"label": "享年", "value": "%d 岁" % p.age},
            {"label": "学历", "value": _edu_text(p)},
            {"label": "婚姻", "value": "已婚" if p.married else "未婚"},
            {"label": "子女", "value": "%d 人" % p.children_count()},
            {"label": "峰值年收入", "value": _money(p.peak_income)},
            {"label": "终身收入", "value": _money(p.lifetime_income)},
            {"label": "最终储蓄", "value": _money(p.savings)},
        ],
        "note": "人物为合成数据；八字与 MBTI 属文化建模，不是预测。",
    }


def _edu_text(p) -> str:
    if p.education >= 5:
        return "研究生"
    if p.education == 4:
        return p.degree or "本科"
    if p.education == 3:
        return p.degree or "高中"
    return {0: "未入学", 1: "小学", 2: "初中"}.get(p.education, "未知")


def ending_text(summary: dict) -> str:
    """把终结画面压成一段纯文本，用于邮件正文与 txt 下载。"""
    e = summary.get("ending") or {}
    if not e:
        return ""
    sex = "男" if summary.get("sex") == "male" else "女"
    city = (summary.get("city") or {}).get("name", "未知城市")
    try:
        birth_year = int(str(summary.get("birth") or "")[:4])
    except ValueError:
        birth_year = 0
    death_year = int(summary.get("death_year") or 0)
    lines = [
        "【人生模拟 · 一生回顾】",
        "%s（%s）· %s" % (summary.get("name", ""), sex, city),
        ("生卒：%d–%d 年，享年 %d 岁" % (birth_year, death_year, summary.get("death_age", 0))
         if birth_year else "享年 %d 岁（%d 年）" % (summary.get("death_age", 0), death_year)),
        "学历：%s　婚姻：%s　子女：%d 人" % (
            summary.get("education", ""), "已婚" if summary.get("married") else "未婚",
            summary.get("children", 0)),
        "峰值年收入：%s　终身收入：%s　最终储蓄：%s" % (
            _money(summary.get("peak_income")), _money(summary.get("lifetime_income")),
            _money(summary.get("final_savings"))),
        "",
        "寄语：「%s」—— %s %s" % (
            (e.get("quote") or {}).get("text", ""),
            (e.get("quote") or {}).get("author", ""),
            (e.get("quote") or {}).get("source", "")),
        "",
        e.get("epitaph", ""),
        "",
        "关键节点",
    ]
    for m in (e.get("milestones") or [])[:TEXT_MILESTONES]:
        lines.append("- %d 岁（%s 年）[%s] %s" % (m["age"], m.get("year", ""), m["tag"], m["text"]))
    lines.append("")
    lines.append(e.get("closing", ""))
    lines.append("")
    lines.append("说明：%s" % e.get("note", ""))
    text = "\n".join(lines)
    if len(text) > TEXT_MAX_CHARS:
        text = text[:TEXT_MAX_CHARS - 20].rstrip() + "\n…（完整版见网页）"
    return text
