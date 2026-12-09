# -*- coding: utf-8 -*-
"""端到端冒烟测试：走一遍 HTTP 接口全流程。

用法：
    python -m life_sim.server --port 8765   # 先启动服务
    python scripts/smoke_api.py            # 再跑本脚本
"""
from __future__ import annotations

import json
import sys
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8765"


def get(path, **params):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60) as r:
        raw = r.read()
        ct = r.headers.get("Content-Type", "")
    if "json" in ct:
        return json.loads(raw.decode("utf-8"))
    return raw.decode("utf-8-sig", errors="replace")


def post(path, body):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    out = {}

    h = get("/api/health")
    out["health"] = {"ok": h["ok"], "cities": h["data"]["city_count"],
                     "db": h["db"]}

    # 1. 单人：自动模式 + 高随机性
    s = post("/api/life/start", {"city_code": "110000", "mode": "auto",
                                 "seed": 2026, "chaos": 1.5})
    lid = s["life_id"]
    p = s["persona"]
    out["persona"] = {k: p.get(k) for k in
                      ("name", "sex", "birth", "city", "mbti", "bazi") if k in p}
    out["state0"] = {k: s["state"].get(k) for k in ("age", "income", "health", "happy")
                     if k in s["state"]}

    r = post("/api/life/%s/step" % lid, {"steps": 200, "auto": True})
    out["steps"] = {"records": len(r["records"]), "done": r["done"]}
    summ = r.get("summary") or {}
    out["summary_keys"] = sorted(summ.keys())
    out["life"] = {k: summ.get(k) for k in
                   ("death_age", "final_age", "years", "income_peak", "married",
                    "children", "education", "job") if k in summ}

    # 收入曲线：抽 6 个年龄点，证明不是单调上升
    inc = [(x.get("age"), x.get("income")) for x in r["records"]
           if x.get("income") is not None]
    if inc:
        step = max(1, len(inc) // 6)
        out["income_curve"] = inc[::step][:7] + [inc[-1]]

    # 考试与运势
    ex = summ.get("exams") or {}
    out["exams"] = ex if not isinstance(ex, dict) else {
        k: ex[k] for k in list(ex)[:8]}
    fo = summ.get("fortune") or {}
    if isinstance(fo, dict):
        curve = fo.get("curve") or []
        out["fortune"] = {
            "label_counts": fo.get("label_counts"),
            "curve_sample": curve[::max(1, len(curve) // 6)][:7] if curve else None,
            "comparison": fo.get("comparison"),
        }

    # 决策次数
    dec = [x for x in r["records"] if x.get("decision") or x.get("choice")]
    out["decision_records"] = len(dec)
    three = [x for x in r["records"] if (x.get("decision") or {}).get("key") == "triennial"]
    out["triennial_count"] = len(three)

    # 2. 导出
    csv = get("/api/life/%s/export" % lid, format="csv")
    lines = csv.splitlines()
    out["export_csv"] = {"lines": len(lines), "header": lines[0] if lines else "",
                         "row1": lines[1] if len(lines) > 1 else ""}
    js = get("/api/life/%s/export" % lid, format="json")
    out["export_json_keys"] = sorted(js.keys()) if isinstance(js, dict) else type(js).__name__

    # 3. 调研提示词
    pr = get("/api/life/%s/prompt" % lid, name="社区团购生鲜包", category="生鲜",
             price="39.9", channel="社区电梯屏+团长", selling_points="当日达,产地直采")
    out["prompt_len"] = len(pr["prompt"])
    out["prompt_head"] = pr["prompt"][:500]

    # 3b. 手动模式：逐步推进，遇到决策点停下，由调用方给答案
    m = post("/api/life/start", {"city_code": "510100", "mode": "manual", "seed": 99})
    mid = m["life_id"]
    pending_seen, answers = 0, 0
    for _ in range(300):
        st = post("/api/life/%s/step" % mid, {"steps": 1})
        if st.get("done"):
            break
        if st.get("pending"):
            pending_seen += 1
            opt = st["pending"]["options"][0]["key"]
            post("/api/life/%s/step" % mid, {"answer": opt})
            answers += 1
    out["manual"] = {"pending_seen": pending_seen, "answers": answers}

    # 4. 批量
    b = post("/api/batch", {"n": 120, "seed": 7, "chaos": 1.0})
    out["batch_keys"] = sorted(b.keys())
    out["batch"] = {k: b[k] for k in b
                    if k in ("n", "count", "median_age", "mean_age", "married_rate",
                             "avg_children", "exams", "fortune", "income",
                             "education", "summary", "batch_id")}

    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    sys.exit(main())
