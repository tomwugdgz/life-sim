# -*- coding: utf-8 -*-
"""SQLite 存储层：城市库、人生记录、决策、批次统计。

设计目标是本地单文件零依赖。所有人生记录按 life_id 分片索引，
批量模拟的样本量上去后仍可按城市、批次、寿命做聚合查询。
接口保持与数据库无关，后续迁移 PostgreSQL 只需替换本模块。
"""
from __future__ import annotations

import csv
import io
import json
import os
import sqlite3
from datetime import datetime
from typing import Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, "data", "lifebase.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS cities (
  code TEXT PRIMARY KEY, name TEXT, province TEXT, level TEXT,
  indicators TEXT, sources TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS lives (
  id TEXT PRIMARY KEY, created_at TEXT, name TEXT, sex TEXT, birth TEXT,
  city_code TEXT, city_name TEXT, province TEXT, residence TEXT,
  death_age INTEGER, death_year INTEGER, education_level INTEGER,
  married INTEGER, children INTEGER, peak_income REAL, lifetime_income REAL,
  final_savings REAL, mbti_type TEXT, bazi_pillars TEXT, summary TEXT, batch_id TEXT
);
CREATE TABLE IF NOT EXISTS life_records (
  life_id TEXT, age INTEGER, year INTEGER, events TEXT, state TEXT,
  PRIMARY KEY (life_id, age)
);
CREATE TABLE IF NOT EXISTS decisions (
  life_id TEXT, age INTEGER, key TEXT, choice TEXT, text TEXT, reason TEXT
);
CREATE TABLE IF NOT EXISTS batches (
  id TEXT PRIMARY KEY, created_at TEXT, n INTEGER, params TEXT, stats TEXT
);
CREATE INDEX IF NOT EXISTS idx_lives_city ON lives(city_code);
CREATE INDEX IF NOT EXISTS idx_lives_batch ON lives(batch_id);
CREATE INDEX IF NOT EXISTS idx_lives_death ON lives(death_age);
CREATE INDEX IF NOT EXISTS idx_records_life ON life_records(life_id);
"""


class Store:
    def __init__(self, path: str = DEFAULT_DB):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.path = path
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    # ------------------------------------------------------------ 城市
    def sync_cities(self, lib) -> int:
        n = 0
        cur = self.conn.cursor()
        for c in lib.cities.values():
            cur.execute(
                "INSERT INTO cities(code,name,province,level,indicators,sources,note) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET "
                "name=excluded.name, province=excluded.province, level=excluded.level, "
                "indicators=excluded.indicators, sources=excluded.sources, note=excluded.note",
                (c.code, c.name, c.province, c.level,
                 json.dumps(c.values, ensure_ascii=False), c.sources, c.note))
            n += 1
        self.conn.commit()
        return n

    # ------------------------------------------------------------ 人生
    def save_life(self, life, summary: dict, batch_id: Optional[str] = None) -> None:
        p = life.person
        c = p.chart
        pillars = " ".join(x.name for x in
                           [c.year_pillar, c.month_pillar, c.day_pillar] +
                           ([c.hour_pillar] if c.hour_pillar else []))
        cur = self.conn.cursor()
        cur.execute(
            "INSERT OR REPLACE INTO lives(id,created_at,name,sex,birth,city_code,city_name,"
            "province,residence,death_age,death_year,education_level,married,children,"
            "peak_income,lifetime_income,final_savings,mbti_type,bazi_pillars,summary,batch_id) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (summary["id"], datetime.now().isoformat(timespec="seconds"), summary["name"],
             summary["sex"], summary["birth"], summary["city"]["code"], summary["city"]["name"],
             summary["city"]["province"], summary["residence"], summary["death_age"],
             summary["death_year"], summary["education_level"], int(summary["married"]),
             summary["children"], summary["peak_income"], summary["lifetime_income"],
             summary["final_savings"], summary["mbti"]["type"], pillars,
             json.dumps(summary, ensure_ascii=False), batch_id))
        cur.execute("DELETE FROM life_records WHERE life_id=?", (summary["id"],))
        cur.executemany(
            "INSERT INTO life_records(life_id,age,year,events,state) VALUES(?,?,?,?,?)",
            [(summary["id"], r["age"], r["year"],
              json.dumps(r["events"], ensure_ascii=False),
              json.dumps(r["state"], ensure_ascii=False)) for r in life.records])
        cur.execute("DELETE FROM decisions WHERE life_id=?", (summary["id"],))
        cur.executemany(
            "INSERT INTO decisions(life_id,age,key,choice,text,reason) VALUES(?,?,?,?,?,?)",
            [(summary["id"], d["age"], d["key"], d["choice"], d["text"], d.get("reason", ""))
             for d in life.decision_log])
        self.conn.commit()

    def get_life(self, life_id: str) -> Optional[dict]:
        row = self.conn.execute("SELECT summary FROM lives WHERE id=?", (life_id,)).fetchone()
        if not row:
            return None
        summary = json.loads(row["summary"])
        recs = self.conn.execute(
            "SELECT age,year,events,state FROM life_records WHERE life_id=? ORDER BY age",
            (life_id,)).fetchall()
        summary["records"] = [{"age": r["age"], "year": r["year"],
                               "events": json.loads(r["events"]),
                               "state": json.loads(r["state"])} for r in recs]
        return summary

    def list_lives(self, limit: int = 50, city_code: str = "", batch_id: str = "") -> List[dict]:
        sql = ("SELECT id,created_at,name,sex,city_name,province,death_age,education_level,"
               "married,children,peak_income,mbti_type,batch_id FROM lives WHERE 1=1")
        args: List = []
        if city_code:
            sql += " AND city_code=?"
            args.append(city_code)
        if batch_id:
            sql += " AND batch_id=?"
            args.append(batch_id)
        sql += " ORDER BY created_at DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def export_json(self, life_id: str) -> Optional[str]:
        d = self.get_life(life_id)
        return json.dumps(d, ensure_ascii=False, indent=2) if d else None

    def export_csv(self, life_id: str) -> Optional[str]:
        d = self.get_life(life_id)
        if not d:
            return None
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["life_id", "name", "sex", "city", "age", "year", "events",
                    "health", "happiness", "education", "job", "income", "savings",
                    "partner", "children", "residence"])
        for r in d.get("records", []):
            s = r["state"]
            w.writerow([d["id"], d["name"], d["sex"], d["city"]["name"], r["age"], r["year"],
                        " | ".join(e["text"] for e in r["events"]), s["health"], s["happiness"],
                        s["education"], s["job"] or "", s["income"], s["savings"],
                        s["partner"], s["children"], s["residence"]])
        return buf.getvalue()

    # ------------------------------------------------------------ 批次与统计
    def save_batch(self, batch_id: str, n: int, params: dict, stats: dict) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO batches(id,created_at,n,params,stats) VALUES(?,?,?,?,?)",
            (batch_id, datetime.now().isoformat(timespec="seconds"), n,
             json.dumps(params, ensure_ascii=False), json.dumps(stats, ensure_ascii=False)))
        self.conn.commit()

    def stats(self, city_code: str = "", batch_id: str = "") -> dict:
        sql = ("SELECT death_age, education_level, married, children, peak_income, "
               "lifetime_income, final_savings, mbti_type, city_name FROM lives WHERE 1=1")
        args: List = []
        if city_code:
            sql += " AND city_code=?"
            args.append(city_code)
        if batch_id:
            sql += " AND batch_id=?"
            args.append(batch_id)
        rows = [dict(r) for r in self.conn.execute(sql, args).fetchall()]
        from .batch import aggregate_rows
        return aggregate_rows(rows)

    def count(self) -> dict:
        q = lambda t: self.conn.execute("SELECT COUNT(*) c FROM " + t).fetchone()["c"]
        return {"lives": q("lives"), "records": q("life_records"),
                "decisions": q("decisions"), "batches": q("batches"), "cities": q("cities")}
