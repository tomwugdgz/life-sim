# -*- coding: utf-8 -*-
"""终结画面与邮件正文接口冒烟：需要先启动服务。

    python -m life_sim.server --port 8765
    python scripts/smoke_ending.py
"""
import json
import sys
import urllib.request

BASE = "http://127.0.0.1:8765"


def post(path, body):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def get(path, raw=False):
    with urllib.request.urlopen(BASE + path, timeout=60) as r:
        data = r.read()
        return data.decode("utf-8") if raw else json.loads(data.decode("utf-8"))


def main():
    start = post("/api/life/start", {"city_code": "110000", "seed": 42, "mode": "manual"})
    life_id = start["life_id"]
    focus_seen = 0
    steps = 0
    while steps < 400:
        steps += 1
        r = post("/api/life/%s/step" % life_id, {"steps": 1})
        p = r.get("pending")
        if p:
            if p["key"] == "focus":
                focus_seen += 1
                print("重心选择：%s，%d 个选项" % (p["title"], len(p["options"])))
            r = post("/api/life/%s/step" % life_id,
                     {"steps": 1, "answer": p["options"][0]["key"]})
        if r.get("done"):
            break
    summary = r["summary"]
    ending = summary["ending"]
    print("一生结束：%s，享年 %d 岁" % (ending["title"], summary["death_age"]))
    print("寄语：「%s」—— %s %s" % (ending["quote"]["text"], ending["quote"]["author"],
                              ending["quote"]["source"]))
    print("墓志铭：%s" % ending["epitaph"])
    print("节点 %d 条，重心 %d 次" % (len(ending["milestones"]), focus_seen))
    text = get("/api/life/%s/ending.txt" % life_id, raw=True)
    print("邮件正文 %d 字，前 80 字：%s" % (len(text), text[:80].replace("\n", " ")))
    assert len(text) <= 1800
    assert "享年" in text
    print("OK")


if __name__ == "__main__":
    sys.exit(main())
