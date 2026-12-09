# -*- coding: utf-8 -*-
"""批量生成虚拟居民，并产出可导入 AI 的产品调研文件。

流程：
1. 按城市与姓名生成人物，八字与 MBTI 随机。
2. 跑完一生，得到学历、收入、婚姻、考试、决策等结局。
3. 可选调用大模型，让人物以自己的口吻回答产品调研问题。
4. 写出 JSON（完整档案 + 调研答案 + 提示词）和 CSV（每人一行的汇总）。

未配置大模型时，research.llm 为 false，答案留空，不生成假数据。

命令行：
    python -m life_sim.research --n 50 --cities 北京市,上海市 --product 社区团购生鲜包
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import random
import statistics
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional

from .cities import CityLibrary
from .engine import Life, RulePolicy, create_person
from .persona import DISCLAIMER, build_research_prompt, research_questions

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports")
FILE_PREFIX = "research_"

CSV_COLUMNS = [
    "id", "name", "sex", "birth", "city", "province", "mbti", "bazi_pillars",
    "day_master", "strength", "education", "death_age", "married", "children",
    "peak_income", "lifetime_income", "final_savings",
    "llm", "awareness", "intent", "top_factor", "preferred_channel", "error", "answers",
]


# ------------------------------------------------------------------ 模型
def llm_config() -> Optional[dict]:
    """从环境变量读取 OpenAI 兼容接口配置。没配齐就返回 None。"""
    base = os.environ.get("LLM_BASE_URL")
    key = os.environ.get("LLM_API_KEY")
    model = os.environ.get("LLM_MODEL")
    if base and key and model:
        return {"base_url": base.rstrip("/"), "api_key": key, "model": model}
    return None


def ask_model(prompt: str, cfg: dict, timeout: int = 60) -> str:
    """调用 OpenAI 兼容的 /chat/completions，返回回答文本。"""
    body = json.dumps({"model": cfg["model"],
                       "messages": [{"role": "user", "content": prompt}],
                       "temperature": 0.6}).encode("utf-8")
    req = urllib.request.Request(cfg["base_url"] + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + cfg["api_key"]})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def _to_int(v) -> Optional[int]:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def parse_answer(text: str) -> dict:
    """从模型输出里取出汇总 JSON 和逐条答案。解析失败就留空，不猜。"""
    summary = {}
    if text:
        i, j = text.rfind("{"), text.rfind("}")
        if i != -1 and j > i:
            try:
                obj = json.loads(text[i:j + 1])
                if isinstance(obj, dict):
                    summary = obj
            except Exception:
                summary = {}
    answers = []
    for line in (text or "").splitlines():
        s = line.strip()
        if len(s) > 2 and s[0].isdigit() and s[1] in ".、)":
            answers.append(s)
    return {"summary": summary, "answers": answers}


def research_one(person, product: dict, recent: List[str], cfg: Optional[dict]) -> dict:
    """让一个人物回答调研问题。没配模型或调用失败时，答案留空并写明原因。"""
    out = {"llm": False, "model": None, "error": None, "awareness": None,
           "intent": None, "top_factor": None, "preferred_channel": None,
           "answers": [], "raw": None}
    if not cfg:
        out["error"] = "未配置 LLM_BASE_URL / LLM_API_KEY / LLM_MODEL"
        return out
    prompt = build_research_prompt(person, product, recent)
    try:
        text = ask_model(prompt, cfg)
    except Exception as exc:
        out["error"] = "模型调用失败：%s" % type(exc).__name__
        return out
    parsed = parse_answer(text)
    s = parsed["summary"]
    out.update({"llm": True, "model": cfg["model"], "raw": text,
                "answers": parsed["answers"],
                "awareness": s.get("awareness"),
                "intent": _to_int(s.get("intent")),
                "top_factor": s.get("top_factor"),
                "preferred_channel": s.get("preferred_channel")})
    return out


# ------------------------------------------------------------------ 记录
def build_record(person, summary: dict, product: dict, research: dict, prompt: str) -> dict:
    """把人物、结局和调研答案整理成一条可导入 AI 的记录。"""
    b = summary["bazi"]
    m = person.mbti
    return {
        "id": summary["id"],
        "name": summary["name"],
        "sex": summary["sex"],
        "birth": summary["birth"],
        "city": summary["city"],
        "family": person.family,
        "bazi": {
            "pillars": "%s %s %s %s" % (b["year_pillar"]["name"], b["month_pillar"]["name"],
                                         b["day_pillar"]["name"], b["hour_pillar"]["name"]),
            "day_master": b["day_master"],
            "day_master_wuxing": b["day_master_wuxing"],
            "strength": b["strength"],
            "favorable": b["favorable"],
            "unfavorable": b["unfavorable"],
            "wuxing_power": b["wuxing_power"],
            "ten_gods": b["ten_gods"],
            "luck_start_age": b["luck_start_age"],
            "luck_direction": b["luck_direction"],
            "note": b.get("note", ""),
        },
        "mbti": {"type": m.type, "name": m.name, "desc": m.desc,
                 "scores": m.scores, "traits": m.traits},
        "life": {
            "death_age": summary["death_age"],
            "death_cause": summary["death_cause"],
            "education": summary["education"],
            "married": summary["married"],
            "children": summary["children"],
            "peak_income": summary["peak_income"],
            "lifetime_income": summary["lifetime_income"],
            "final_savings": summary["final_savings"],
            "job_history": summary["job_history"],
            "exams": summary["exams"],
            "decisions": summary["decisions"],
            "fortune_labels": summary["fortune"]["label_counts"],
            "fortune_comparison": summary["fortune"]["comparison"],
        },
        "data_quality": summary["data_quality"],
        "product": product,
        "questions": research_questions(product),
        "research": research,
        "prompt": prompt,
        "disclaimer": DISCLAIMER,
    }


def summarize(records: List[dict]) -> dict:
    """群体汇总：意愿、认知、首要因素、渠道，以及城市和学历分布。"""
    intents = [r["research"]["intent"] for r in records
               if isinstance(r["research"]["intent"], int)]
    return {
        "n": len(records),
        "llm_answered": sum(1 for r in records if r["research"]["llm"]),
        "intent_mean": round(statistics.mean(intents), 2) if intents else None,
        "intent_ge4_share": round(sum(1 for v in intents if v >= 4) / len(intents), 4) if intents else None,
        "awareness": dict(Counter(str(r["research"]["awareness"]) for r in records
                                  if r["research"]["awareness"])),
        "top_factor": dict(Counter(r["research"]["top_factor"] for r in records
                                   if r["research"]["top_factor"]).most_common(8)),
        "preferred_channel": dict(Counter(r["research"]["preferred_channel"] for r in records
                                          if r["research"]["preferred_channel"]).most_common(8)),
        "city_distribution": dict(Counter(r["city"]["name"] for r in records).most_common(10)),
        "education_distribution": dict(Counter(r["life"]["education"] for r in records)),
        "mbti_distribution": dict(Counter(r["mbti"]["type"] for r in records)),
    }


def to_csv(records: List[dict]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_COLUMNS)
    for r in records:
        rs = r["research"]
        w.writerow([
            r["id"], r["name"], r["sex"], r["birth"], r["city"]["name"], r["city"]["province"],
            r["mbti"]["type"], r["bazi"]["pillars"], r["bazi"]["day_master"], r["bazi"]["strength"],
            r["life"]["education"], r["life"]["death_age"], int(r["life"]["married"]),
            r["life"]["children"], r["life"]["peak_income"], r["life"]["lifetime_income"],
            r["life"]["final_savings"], int(rs["llm"]), rs["awareness"], rs["intent"],
            rs["top_factor"], rs["preferred_channel"], rs["error"], " | ".join(rs["answers"]),
        ])
    return buf.getvalue()


# ------------------------------------------------------------------ 批量
def run_batch(lib: CityLibrary, n: int, product: dict, city_code: Optional[str] = None,
              city_codes: Optional[List[str]] = None, names: Optional[List[str]] = None,
              sex: Optional[str] = None, seed: Optional[int] = None, chaos: float = 1.0,
              use_llm: bool = True, workers: int = 4, out_dir: Optional[str] = None,
              cfg: Optional[dict] = None) -> dict:
    """生成 n 个人物并写出调研文件。

    city_codes 给多个城市时，每个人物随机落在一个城市。
    names 按顺序分配，用完后的人物用随机姓名。
    cfg 显式传入时覆盖环境变量。
    """
    out_dir = out_dir or OUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    cfg = cfg if cfg is not None else (llm_config() if use_llm else None)
    rng = random.Random(seed)
    codes = [c for c in (city_codes or []) if c] or ([city_code] if city_code else [])

    people = []
    for i in range(n):
        sd = None if seed is None else seed + i
        code = rng.choice(codes) if codes else city_code
        name = names[i] if names and i < len(names) else None
        person, _ = create_person(lib, code, sex, None, None, sd, name)
        life = Life(person, lib, RulePolicy(), sd, chaos)
        life.run(auto=True)
        recent = [e["text"] for r in life.records[-6:] for e in r["events"]]
        people.append((person, life.summary(), recent))

    if cfg:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            results = list(ex.map(lambda x: research_one(x[0], product, x[2], cfg), people))
    else:
        results = [research_one(p, product, rec, None) for p, _, rec in people]

    records = []
    for (person, summary, recent), res in zip(people, results):
        records.append(build_record(person, summary, product, res,
                                    build_research_prompt(person, product, recent)))

    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = FILE_PREFIX + stamp
    path_json = os.path.join(out_dir, base + ".json")
    path_csv = os.path.join(out_dir, base + ".csv")
    stats = summarize(records)
    payload = {
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "n": n,
        "params": {"city_codes": codes, "names": names, "sex": sex, "seed": seed, "chaos": chaos},
        "product": product,
        "questions": research_questions(product),
        "llm_used": bool(cfg),
        "model": cfg["model"] if cfg else None,
        "stats": stats,
        "records": records,
        "disclaimer": DISCLAIMER,
    }
    with open(path_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)
    with open(path_csv, "w", encoding="utf-8-sig", newline="") as f:
        f.write(to_csv(records))

    return {
        "n": n,
        "llm_used": bool(cfg),
        "model": cfg["model"] if cfg else None,
        "file_json": os.path.basename(path_json),
        "file_csv": os.path.basename(path_csv),
        "stats": stats,
        "records": records[:50],
        "records_total": len(records),
        "disclaimer": DISCLAIMER,
    }


# ------------------------------------------------------------------ 文件
def list_files(out_dir: Optional[str] = None) -> List[dict]:
    d = out_dir or OUT_DIR
    if not os.path.isdir(d):
        return []
    items = []
    for name in sorted(os.listdir(d), reverse=True):
        if name.startswith(FILE_PREFIX) and name.endswith((".json", ".csv")):
            p = os.path.join(d, name)
            items.append({"name": name, "bytes": os.path.getsize(p),
                          "mtime": int(os.path.getmtime(p))})
    return items


def read_file(name: str, out_dir: Optional[str] = None) -> Optional[bytes]:
    """按文件名读取调研文件。只接受本目录下的 research_ 文件。"""
    d = out_dir or OUT_DIR
    if not name or os.path.basename(name) != name:
        return None
    if not (name.startswith(FILE_PREFIX) and name.endswith((".json", ".csv"))):
        return None
    p = os.path.join(d, name)
    if not os.path.isfile(p):
        return None
    with open(p, "rb") as f:
        return f.read()


# ------------------------------------------------------------------ 命令行
def main() -> None:
    ap = argparse.ArgumentParser(description="批量生成虚拟居民并导出产品调研文件")
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--cities", default="", help="城市代码或名称，逗号分隔")
    ap.add_argument("--names", default="", help="姓名，逗号分隔")
    ap.add_argument("--sex", choices=["male", "female"])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--chaos", type=float, default=1.0)
    ap.add_argument("--product", default="", help="产品名")
    ap.add_argument("--category", default="")
    ap.add_argument("--price", default="")
    ap.add_argument("--channel", default="")
    ap.add_argument("--points", default="", help="卖点")
    ap.add_argument("--no-llm", action="store_true", help="不调用大模型，只导出人物档案")
    args = ap.parse_args()

    lib = CityLibrary()
    codes = []
    for c in [x.strip() for x in args.cities.replace("，", ",").split(",") if x.strip()]:
        if c.isdigit() and len(c) == 6 and lib.get(c):
            codes.append(c)
        else:
            hits = lib.search(c, limit=1)
            if hits:
                codes.append(hits[0].code)
    names = [x.strip() for x in args.names.replace("，", ",").split(",") if x.strip()]
    product = {"name": args.product, "category": args.category, "price": args.price,
               "channel": args.channel, "selling_points": args.points}
    res = run_batch(lib, args.n, product, city_codes=codes, names=names, sex=args.sex,
                    seed=args.seed, chaos=args.chaos, use_llm=not args.no_llm)
    print(json.dumps({k: v for k, v in res.items() if k != "records"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
