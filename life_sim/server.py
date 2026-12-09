# -*- coding: utf-8 -*-
"""零依赖 HTTP 服务：静态前端 + JSON API。

启动：
    python -m life_sim.server --port 8765
可选接入 LLM 决策（OpenAI 兼容接口）：
    set LLM_BASE_URL=https://api.example.com/v1
    set LLM_API_KEY=sk-...
    set LLM_MODEL=gpt-4o-mini
未配置时自动使用规则型人格决策。
"""
from __future__ import annotations

import json
import os
import threading
import traceback
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import research
from .batch import run_batch
from .ending import ending_text
from .cities import CityLibrary
from .engine import (Life, LLMPolicy, ManualPolicy, RulePolicy, create_person)
from .persona import build_research_prompt, build_role_prompt, persona_dict
from .store import Store

WEB_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")

LIB = CityLibrary()
STORE = Store()
SESSIONS = {}
LOCK = threading.Lock()


def make_policy(mode: str):
    if mode == "manual":
        return ManualPolicy()
    if mode == "llm":
        base = os.environ.get("LLM_BASE_URL")
        key = os.environ.get("LLM_API_KEY")
        model = os.environ.get("LLM_MODEL")
        if base and key and model:
            return LLMPolicy(base, key, model)
    return RulePolicy()


def _json(obj, status=200):
    return status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"


class Handler(BaseHTTPRequestHandler):
    server_version = "life_sim/0.1"

    def log_message(self, fmt, *args):
        pass

    # ------------------------------------------------------------ 基础
    def _send(self, status, body, ctype):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    def do_OPTIONS(self):
        self._send(204, b"", "text/plain")

    # ------------------------------------------------------------ 路由
    def do_GET(self):
        u = urlparse(self.path)
        p, q = u.path, parse_qs(u.query)
        try:
            if p.startswith("/api/"):
                return self._api_get(p, q)
            return self._static(p)
        except Exception as exc:
            traceback.print_exc()
            return self._send(*_json({"error": str(exc)}, 500))

    def do_POST(self):
        u = urlparse(self.path)
        try:
            body = self._read_json()
            return self._api_post(u.path, body)
        except Exception as exc:
            traceback.print_exc()
            return self._send(*_json({"error": str(exc)}, 500))

    def _static(self, path):
        if path in ("/", "/index.html"):
            path = "/index.html"
        rel = path.lstrip("/")
        full = os.path.normpath(os.path.join(WEB_DIR, rel))
        if not full.startswith(os.path.normpath(WEB_DIR)) or not os.path.isfile(full):
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        ctype = {"html": "text/html; charset=utf-8", "js": "application/javascript",
                 "css": "text/css", "json": "application/json"}.get(full.rsplit(".", 1)[-1],
                                                                   "application/octet-stream")
        with open(full, "rb") as f:
            return self._send(200, f.read(), ctype)

    def _api_get(self, p, q):
        one = lambda k, d="": (q.get(k) or [d])[0]
        if p == "/api/health":
            return self._send(*_json({"ok": True, "data": LIB.data_health(),
                                      "db": STORE.count()}))
        if p == "/api/cities":
            limit = int(one("limit", "60"))
            items = LIB.search(one("q"), one("province"), limit)
            return self._send(*_json({"total": len(LIB), "items": [
                {"code": c.code, "name": c.name, "province": c.province, "level": c.level,
                 "has_data": any(v is not None for v in c.values.values())}
                for c in items]}))
        if p.startswith("/api/cities/"):
            code = p.rsplit("/", 1)[-1]
            c = LIB.get(code)
            if not c:
                return self._send(*_json({"error": "城市不存在"}, 404))
            return self._send(*_json({"city": c.to_dict(), "profile": LIB.profile(c)}))
        if p.startswith("/api/life/") and p.endswith("/export"):
            life_id = p.split("/")[3]
            fmt = one("format", "json")
            if fmt == "csv":
                data = STORE.export_csv(life_id)
                if not data:
                    return self._send(*_json({"error": "未找到该人生"}, 404))
                return self._send(200, data.encode("utf-8-sig"),
                                  "text/csv; charset=utf-8")
            data = STORE.export_json(life_id)
            if not data:
                return self._send(*_json({"error": "未找到该人生"}, 404))
            return self._send(200, data.encode("utf-8"), "application/json; charset=utf-8")
        if p.startswith("/api/life/") and p.endswith("/prompt"):
            life_id = p.split("/")[3]
            with LOCK:
                life = SESSIONS.get(life_id)
            if life is None:
                return self._send(*_json({"error": "会话已结束，请用 /api/life/<id> 重新读取"}, 404))
            product = {"name": one("name"), "category": one("category"), "price": one("price"),
                       "selling_points": one("selling_points"), "channel": one("channel")}
            recent = [e["text"] for r in life.records[-6:] for e in r["events"]]
            if product["name"]:
                text = build_research_prompt(life.person, product, recent)
            else:
                text = build_role_prompt(life.person, recent)
            return self._send(*_json({"prompt": text}))
        if p.startswith("/api/life/") and p.endswith("/ending.txt"):
            life_id = p.split("/")[3]
            data = STORE.get_life(life_id)
            if not data:
                return self._send(*_json({"error": "未找到该人生"}, 404))
            text = ending_text(data)
            if not text:
                return self._send(*_json({"error": "一生尚未结束"}, 404))
            return self._send(200, text.encode("utf-8"), "text/plain; charset=utf-8")
        if p.startswith("/api/life/"):
            life_id = p.rsplit("/", 1)[-1]
            data = STORE.get_life(life_id)
            if not data:
                return self._send(*_json({"error": "未找到该人生"}, 404))
            return self._send(*_json(data))
        if p == "/api/research/files":
            return self._send(*_json({"items": research.list_files()}))
        if p == "/api/research/download":
            name = one("name")
            data = research.read_file(name)
            if data is None:
                return self._send(*_json({"error": "文件不存在"}, 404))
            ctype = ("application/json; charset=utf-8" if name.endswith(".json")
                     else "text/csv; charset=utf-8")
            return self._send(200, data, ctype)
        if p == "/api/lives":
            return self._send(*_json({"items": STORE.list_lives(
                int(one("limit", "50")), one("city_code"), one("batch_id"))}))
        if p == "/api/stats":
            return self._send(*_json(STORE.stats(one("city_code"), one("batch_id"))))
        return self._send(*_json({"error": "未知接口"}, 404))

    def _api_post(self, p, body):
        if p == "/api/life/start":
            city_code = (body.get("city_code") or "").strip() or None
            sex = body.get("sex") or None
            birth = body.get("birth")
            birth_dt = None
            if birth:
                try:
                    birth_dt = datetime.fromisoformat(birth)
                except ValueError:
                    return self._send(*_json({"error": "birth 格式应为 YYYY-MM-DDTHH:MM"}, 400))
            family = body.get("family") or None
            if family is not None:
                family = {k: family[k] for k in
                          ("income_pct", "urban", "parent_edu", "siblings") if k in family}
            seed = body.get("seed")
            seed = int(seed) if seed not in (None, "") else None
            person, _ = create_person(LIB, city_code, sex, birth_dt, family, seed,
                                      body.get("name") or None)
            life = Life(person, LIB, make_policy(body.get("mode", "auto")), seed,
                       float(body.get("chaos") or 1.0))
            with LOCK:
                SESSIONS[person.pid] = life
            return self._send(*_json({
                "life_id": person.pid,
                "persona": persona_dict(person),
                "state": person.snapshot(),
                "city_profile": LIB.profile(LIB.get(person.city.get("code"))),
            }))

        if p.startswith("/api/life/") and p.endswith("/step"):
            life_id = p.split("/")[3]
            with LOCK:
                life = SESSIONS.get(life_id)
            if life is None:
                return self._send(*_json({"error": "会话不存在或已归档"}, 404))
            out = []
            steps = max(1, min(int(body.get("steps") or 1), 200))
            auto = bool(body.get("auto"))
            answer = body.get("answer")
            done = False
            for _ in range(steps):
                if answer:
                    r = life.step(answer)
                    answer = None
                elif auto and life.pending is not None:
                    r = life.step("__auto__")
                else:
                    r = life.step()
                if r.get("record"):
                    out.append(r["record"])
                if r.get("done"):
                    done = True
                    break
                if life.pending is not None and not auto:
                    break
            resp = {"records": out, "pending": life.pending, "done": done,
                    "state": life.person.snapshot()}
            if done:
                summary = life.summary()
                STORE.save_life(life, summary)
                resp["summary"] = summary
                with LOCK:
                    if len(SESSIONS) > 200:      # 只保留最近 200 个会话，防止内存增长
                        for k in list(SESSIONS)[:100]:
                            SESSIONS.pop(k, None)
            return self._send(*_json(resp))

        if p == "/api/batch":
            n = max(1, min(int(body.get("n") or 50), 2000))
            city_code = (body.get("city_code") or "").strip() or None
            seed = body.get("seed")
            seed = int(seed) if seed not in (None, "") else None
            stats = run_batch(LIB, n, city_code, seed, body.get("sex") or None,
                              RulePolicy(), STORE, None,
                              float(body.get("chaos") or 1.0))
            return self._send(*_json(stats))
        if p == "/api/research/batch":
            n = max(1, min(int(body.get("n") or 50), 500))
            raw = body.get("product") or {}
            product = {k: str(raw.get(k) or "") for k in
                       ("name", "category", "price", "selling_points", "channel")}
            cities = body.get("cities") or body.get("city_codes") or []
            if isinstance(cities, str):
                cities = [x for x in cities.replace("，", ",").replace(" ", ",").split(",") if x]
            codes = []
            for c in cities:
                c = str(c).strip()
                if not c:
                    continue
                if c.isdigit() and len(c) == 6 and LIB.get(c):
                    codes.append(c)
                else:
                    hits = LIB.search(c, limit=1)
                    if hits:
                        codes.append(hits[0].code)
            names = body.get("names") or []
            if isinstance(names, str):
                names = [x for x in names.replace("，", ",").replace(" ", ",").split(",") if x]
            names = [str(x).strip() for x in names if str(x).strip()]
            seed = body.get("seed")
            seed = int(seed) if seed not in (None, "") else None
            res = research.run_batch(LIB, n, product, city_codes=codes, names=names,
                                     sex=body.get("sex") or None, seed=seed,
                                     chaos=float(body.get("chaos") or 1.0),
                                     use_llm=bool(body.get("use_llm", True)))
            return self._send(*_json(res))
        return self._send(*_json({"error": "未知接口"}, 404))


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    n = STORE.sync_cities(LIB)
    print("城市库已同步: %d 条；数据健康: %s" % (n, json.dumps(LIB.data_health(), ensure_ascii=False)))
    print("访问 http://%s:%d/" % (args.host, args.port))
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
