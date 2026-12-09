# -*- coding: utf-8 -*-
"""城市库与指标回退。

指标解析顺序：城市实测 -> 省级基线 -> 全国基线 -> 占位假设。
每个指标都带 quality 标记，模拟结果与导出数据里必须保留该标记，
避免把占位假设当成真实统计对外使用。
"""
from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CITY_CSV = os.path.join(ROOT, "data", "cities.csv")
NATIONAL_CSV = os.path.join(ROOT, "data", "raw", "national_baseline.csv")
PROVINCE_CSV = os.path.join(ROOT, "data", "provinces.csv")

# 指标键 -> (中文名, 单位)
INDICATORS: Dict[str, Tuple[str, str]] = {
    "pop_wan": ("常住人口", "万人"),
    "gdp_per_capita_yuan": ("人均GDP", "元"),
    "disp_income_yuan": ("居民人均可支配收入", "元"),
    "urban_rate_pct": ("城镇化率", "%"),
    "life_exp_years": ("人均预期寿命", "岁"),
    "avg_school_years": ("平均受教育年限", "年"),
    "birth_rate_permil": ("出生率", "‰"),
    "death_rate_permil": ("死亡率", "‰"),
    "tertiary_enroll_pct": ("高等教育毛入学率", "%"),
    "unemployment_pct": ("城镇调查失业率", "%"),
    "tfr": ("总和生育率", "个"),
    "u5mr_permil": ("5岁以下儿童死亡率", "‰"),
    "imr_permil": ("婴儿死亡率", "‰"),
}

# 占位假设：仅在没有任何实测数据时使用，quality 标记为 assumption。
# 这些数字不是统计数据，报告与导出中会显式标注为"假设值"。
PLACEHOLDER_ASSUMPTIONS: Dict[str, float] = {
    "pop_wan": 500.0,
    "gdp_per_capita_yuan": 80000.0,
    "disp_income_yuan": 40000.0,
    "urban_rate_pct": 65.0,
    "life_exp_years": 78.0,
    "avg_school_years": 10.0,
    "birth_rate_permil": 7.0,
    "death_rate_permil": 7.5,
    "tertiary_enroll_pct": 55.0,
    "unemployment_pct": 5.5,
    "tfr": 1.1,
    "u5mr_permil": 7.0,
    "imr_permil": 5.0,
}

NATIONAL_KEY_MAP = {
    "出生率": "birth_rate_permil",
    "死亡率": "death_rate_permil",
    "人均预期寿命": "life_exp_years",
    "常住人口城镇化率": "urban_rate_pct",
    "居民人均可支配收入": "disp_income_yuan",
    "平均受教育年限": "avg_school_years",
    "高等教育毛入学率": "tertiary_enroll_pct",
    "城镇调查失业率": "unemployment_pct",
    "总和生育率": "tfr",
    "5岁以下儿童死亡率": "u5mr_permil",
    "婴儿死亡率": "imr_permil",
}


def _to_float(v) -> Optional[float]:
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace("%", "")
    if s in ("", "-", "—", "NA", "null", "None"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


@dataclass
class City:
    code: str
    name: str
    province: str
    level: str = "prefecture"
    values: Dict[str, Optional[float]] = field(default_factory=dict)
    sources: str = ""
    note: str = ""

    def to_dict(self) -> dict:
        return {"code": self.code, "name": self.name, "province": self.province,
                "level": self.level, "values": self.values,
                "sources": self.sources, "note": self.note}


class CityLibrary:
    def __init__(self, city_csv: str = CITY_CSV, national_csv: str = NATIONAL_CSV,
                 province_csv: str = PROVINCE_CSV):
        self.city_csv = city_csv
        self.national_csv = national_csv
        self.province_csv = province_csv
        self.cities: Dict[str, City] = {}
        self.provinces: Dict[str, Dict[str, Optional[float]]] = {}
        self.national: Dict[str, float] = {}
        self.national_meta: Dict[str, dict] = {}
        self.loaded_from: List[str] = []
        self._load_national()
        self._load_provinces()
        self._load_cities()

    def _load_national(self) -> None:
        if not os.path.exists(self.national_csv):
            return
        with open(self.national_csv, "r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                key = NATIONAL_KEY_MAP.get((row.get("indicator") or "").strip())
                val = _to_float(row.get("value"))
                if key and val is not None:
                    self.national[key] = val
                    self.national_meta[key] = {"year": row.get("year"),
                                               "source_url": row.get("source_url"),
                                               "note": row.get("note")}
        self.loaded_from.append(self.national_csv)

    def _load_provinces(self) -> None:
        if not os.path.exists(self.province_csv):
            return
        with open(self.province_csv, "r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                name = (row.get("province") or "").strip()
                if not name:
                    continue
                self.provinces[name] = {k: _to_float(row.get(k)) for k in INDICATORS}
        self.loaded_from.append(self.province_csv)

    def _load_cities(self) -> None:
        if not os.path.exists(self.city_csv):
            return
        with open(self.city_csv, "r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                code = (row.get("code") or "").strip()
                if not code:
                    continue
                vals = {k: _to_float(row.get(k)) for k in INDICATORS}
                self.cities[code] = City(
                    code=code,
                    name=(row.get("name") or "").strip(),
                    province=(row.get("province") or "").strip(),
                    level=(row.get("level") or "prefecture").strip(),
                    values=vals,
                    sources=(row.get("source_urls") or row.get("source_url") or "").strip(),
                    note=(row.get("note") or "").strip(),
                )
        self.loaded_from.append(self.city_csv)

    def __len__(self) -> int:
        return len(self.cities)

    def get(self, code: str) -> Optional[City]:
        return self.cities.get(code)

    def search(self, q: str = "", province: str = "", limit: int = 50) -> List[City]:
        out = []
        for c in self.cities.values():
            if q and q not in c.name and q not in c.code:
                continue
            if province and province not in c.province:
                continue
            out.append(c)
            if len(out) >= limit:
                break
        return out

    def indicator(self, city: Optional[City], key: str) -> Tuple[float, str, dict]:
        """返回 (值, 质量标记, 元数据)。质量标记：city / province / national / assumption。"""
        if city is not None:
            v = city.values.get(key)
            if v is not None:
                return v, "city", {"source": city.sources}
            pv = self.provinces.get(city.province, {}).get(key)
            if pv is not None:
                return pv, "province", {"province": city.province}
        if key in self.national:
            return self.national[key], "national", self.national_meta.get(key, {})
        return PLACEHOLDER_ASSUMPTIONS[key], "assumption", {
            "warning": "占位假设值，非统计数据，须替换为实测数据后再对外使用"}

    def profile(self, city: Optional[City]) -> dict:
        out = {}
        for key, (label, unit) in INDICATORS.items():
            v, q, meta = self.indicator(city, key)
            out[key] = {"label": label, "unit": unit, "value": v, "quality": q, "meta": meta}
        return out

    def data_health(self) -> dict:
        total = len(self.cities) or 1
        filled = {k: 0 for k in INDICATORS}
        for c in self.cities.values():
            for k in INDICATORS:
                if c.values.get(k) is not None:
                    filled[k] += 1
        return {
            "city_count": len(self.cities),
            "province_count": len(self.provinces),
            "national_indicators": sorted(self.national.keys()),
            "city_fill_rate": {k: round(filled[k] / total, 4) for k in INDICATORS},
            "placeholder_keys": [k for k in INDICATORS if k not in self.national],
            "loaded_files": self.loaded_from,
        }
