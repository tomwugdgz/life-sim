# -*- coding: utf-8 -*-
"""演示：跑一条人生并打印可读报告，再跑一批人看群体分布。

用法：
    python scripts/demo_run.py --city 北京 --seed 42 --chaos 1.5
    python scripts/demo_run.py --batch 500 --seed 1
"""
from __future__ import annotations

import argparse
import os
import statistics
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from life_sim.cities import CityLibrary
from life_sim.engine import Life, RulePolicy, create_person

SIGNIFICANT = ("结婚", "离婚", "生子", "孩子", "失业", "创业", "破产", "中奖", "彩票",
               "病", "住院", "意外", "灾", "疫情", "退休", "毕业", "升学", "复读",
               "工作", "晋升", "降薪", "买房", "搬家", "贷款", "去世", "离世", "车祸",
               "考试", "中考", "高考")


def bar(v, vmax, width=28):
    if vmax <= 0:
        return ""
    return "█" * max(1, int(round(v / vmax * width)))


def print_life(lib, city, seed, chaos):
    person, _ = create_person(lib, city_code=city, seed=seed)
    life = Life(person, lib, RulePolicy(), seed, chaos)
    life.run(auto=True)
    s = life.summary()
    b = s["bazi"]
    m = s["mbti"]

    print("=" * 72)
    print("一、人物")
    print("=" * 72)
    print("姓名：%s　性别：%s　出生：%s" % (s["name"], "男" if s["sex"] == "male" else "女", s["birth"]))
    print("出生地：%s（%s）" % (s["city"]["name"], s["city"]["province"]))
    print("家庭：%s" % person.family.get("desc", ""))
    print("MBTI：%s（%s）%s" % (m["type"], m.get("name", ""), m.get("desc", "")))
    print("八字：%s年 %s月 %s日 %s时　日主：%s（%s）　%s" % (
        b["year_pillar"]["name"], b["month_pillar"]["name"], b["day_pillar"]["name"],
        b["hour_pillar"]["name"], b["day_master"], b["day_master_wuxing"], b["strength"]))
    print("喜用：%s　忌神：%s　起运：%d 岁（%s）" % (
        "".join(b["favorable"]), "".join(b["unfavorable"]),
        b["luck_start_age"], b["luck_direction"]))
    print("随机性系数：%.2f　城市数据质量：%s" % (
        s["chaos"], "；".join("%s=%s" % (k, v) for k, v in sorted(s["data_quality"].items()))[:160]))
    print("说明：八字与 MBTI 属文化建模与启发式映射，不构成预测。")

    print()
    print("=" * 72)
    print("二、考试（按城市比例录取）")
    print("=" * 72)
    for e in s["exams"]:
        print("%2d 岁 %-8s 分数 %5.1f　线 %5.1f　城市比例 %.1f%%　%s" % (
            e["age"], e["exam"], e["score"], e["threshold"], e["rate"] * 100,
            "录取" if e["admitted"] else "未录取"))
    if not s["exams"]:
        print("（未参加中考或高考）")

    print()
    print("=" * 72)
    print("三、五年轨迹（收入用条形表示）")
    print("=" * 72)
    rows = [r for r in life.records if r["age"] % 5 == 0 or r is life.records[-1]]
    vmax = max((r["state"]["income"] for r in rows), default=0)
    print("年龄  年份  学历    职业              收入        健康  幸福  运势  流年")
    for r in rows:
        st = r["state"]
        f = r.get("fortune") or {}
        print("%3d  %4d  %-6s %-14s %9s  %5.1f %5.1f  %-4s %s" % (
            r["age"], r["year"], st.get("education") or "", (st.get("job") or "")[:14],
            "%.0f" % st["income"], st["health"], st["happiness"],
            f.get("label", ""), f.get("liunian", "")))
    print()
    print("收入曲线：")
    for r in rows:
        st = r["state"]
        if st["income"] > 0:
            print("%3d 岁 %9.0f 元 %s" % (r["age"], st["income"], bar(st["income"], vmax)))

    print()
    print("=" * 72)
    print("四、决策点")
    print("=" * 72)
    for d in s["decisions"]:
        print("%2d 岁 %s%s" % (d.get("age", 0), d.get("text", ""),
                               "（%s）" % d["reason"] if d.get("reason") else ""))

    print()
    print("=" * 72)
    print("五、大事记")
    print("=" * 72)
    n_all = 0
    for r in life.records:
        for e in r["events"]:
            n_all += 1
            if any(k in e["text"] for k in SIGNIFICANT):
                print("%3d 岁 %s" % (r["age"], e["text"]))
    print("（共 %d 条年度事件，上面只列出关键项）" % n_all)

    print()
    print("=" * 72)
    print("六、结局与运势对比")
    print("=" * 72)
    print("去世：%d 岁（%s年），原因：%s" % (s["death_age"], s["death_year"], s["death_cause"]))
    print("学历：%s　婚姻：%s　子女：%d" % (
        s["education"], "已婚" if s["married"] else "未婚", s["children"]))
    print("峰值收入：%.0f 元　终身收入：%.0f 元　最终存款：%.0f 元" % (
        s["peak_income"], s["lifetime_income"], s["final_savings"]))
    fo = s["fortune"]
    print("运势年份分布：" + "　".join("%s %d" % (k, v) for k, v in fo["label_counts"].items()))
    c = fo["comparison"]
    print("运势与收入变化相关：%s　与健康变化：%s　与幸福变化：%s" % (
        c.get("fortune_vs_income_growth"), c.get("fortune_vs_health_change"),
        c.get("fortune_vs_happiness_change")))
    print("各运势标签下的年均收入增长：" + "　".join(
        "%s %+.3f" % (k, v) for k, v in sorted((c.get("avg_income_growth_by_label") or {}).items())))
    print(s["disclaimer"])
    return s


def print_batch(lib, n, seed, chaos, city=None):
    ages, peaks, lifes, edu = [], [], [], Counter()
    married = children = 0
    labels = Counter()
    exam = defaultdict(lambda: [0, 0])
    corr = []
    for i in range(n):
        sd = None if seed is None else seed + i
        person, _ = create_person(lib, city_code=city, seed=sd)
        life = Life(person, lib, RulePolicy(), sd, chaos)
        life.run(auto=True)
        s = life.summary()
        ages.append(s["death_age"])
        peaks.append(s["peak_income"])
        lifes.append(s["lifetime_income"])
        edu[s["education"]] += 1
        married += 1 if s["married"] else 0
        children += s["children"]
        for k, v in s["fortune"]["label_counts"].items():
            labels[k] += v
        cc = s["fortune"]["comparison"].get("fortune_vs_income_growth")
        if cc is not None:
            corr.append(cc)
        seen = set()
        for e in s["exams"]:
            if e["exam"] in seen:
                continue
            seen.add(e["exam"])
            exam[e["exam"]][0] += 1
            exam[e["exam"]][1] += 1 if e["admitted"] else 0

    def q(vals, p):
        srt = sorted(vals)
        k = (len(srt) - 1) * p
        lo, hi = int(k), min(int(k) + 1, len(srt) - 1)
        return srt[lo] + (srt[hi] - srt[lo]) * (k - lo)

    print()
    print("=" * 72)
    print("七、批量模拟（%d 人，随机性 %.2f）" % (n, chaos))
    print("=" * 72)
    print("寿命：均值 %.1f　中位 %.1f　P10 %.1f　P90 %.1f　最短 %d　最长 %d" % (
        statistics.mean(ages), statistics.median(ages), q(ages, .1), q(ages, .9),
        min(ages), max(ages)))
    print("已婚率：%.3f　平均子女：%.2f" % (married / n, children / n))
    print("峰值收入：中位 %.0f　P10 %.0f　P90 %.0f" % (q(peaks, .5), q(peaks, .1), q(peaks, .9)))
    print("终身收入：中位 %.0f" % q(lifes, .5))
    print("学历分布：" + "　".join("%s %.1f%%" % (k, v / n * 100) for k, v in edu.most_common()))
    tot = sum(labels.values()) or 1
    print("运势年份占比：" + "　".join("%s %.1f%%" % (k, v / tot * 100) for k, v in sorted(labels.items())))
    print("首次考试录取率：")
    for name, (t, ok) in sorted(exam.items()):
        print("　%-8s 考生 %4d　录取率 %.3f" % (name, t, ok / t if t else 0))
    if corr:
        print("运势与收入变化相关（人均）：%.3f" % statistics.mean(corr))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", help="城市代码或名称片段")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--chaos", type=float, default=1.0)
    ap.add_argument("--batch", type=int, default=0)
    args = ap.parse_args()

    lib = CityLibrary()
    code = None
    if args.city:
        hits = lib.search(args.city, limit=1)
        code = hits[0].code if hits else args.city
        print("城市：%s（%s）" % (hits[0].name, hits[0].code) if hits else "城市：%s" % args.city)

    if args.batch:
        print_batch(lib, args.batch, args.seed, args.chaos, code)
    else:
        print_life(lib, code, args.seed, args.chaos)


if __name__ == "__main__":
    main()
