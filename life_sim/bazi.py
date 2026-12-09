# -*- coding: utf-8 -*-
"""四柱八字排盘（简化口径，零第三方依赖）。

口径说明
--------
1. 年柱以立春为界，月柱以十二节为界，均按太阳视黄经计算，不依赖农历库。
2. 太阳视黄经采用 Meeus《Astronomical Algorithms》第 25 章低精度算法，
   误差约 0.01 度（对应时间约 15 分钟）。出生时刻落在节气交界 ±15 分钟内时，
   月柱可能与权威万年历不一致，排盘结果需标注 borderline=True。
3. 日柱用儒略日推算，锚点：1949-10-01 为甲子日（与 2000-01-01 戊午日互相印证）。
4. 夜子时（23:00-24:00）按次日日柱计算时柱。
5. 喜用神只做身强身弱的简化取用，不做格局成败判定。
6. 本模块用于人物建模与文化研究，不构成任何预测或建议。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

GAN = "甲乙丙丁戊己庚辛壬癸"
ZHI = "子丑寅卯辰巳午未申酉戌亥"
WUXING = ("木", "火", "土", "金", "水")

GAN_WUXING = {"甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土",
              "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水"}
ZHI_WUXING = {"子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土",
              "巳": "火", "午": "火", "未": "土", "申": "金", "酉": "金",
              "戌": "土", "亥": "水"}
YANG_GAN = set("甲丙戊庚壬")
YANG_ZHI = set("子寅辰午申戌")

# 地支藏干：本气 / 中气 / 余气 及权重
ZANGGAN: Dict[str, List[Tuple[str, float]]] = {
    "子": [("癸", 1.0)],
    "丑": [("己", 0.6), ("癸", 0.3), ("辛", 0.1)],
    "寅": [("甲", 0.6), ("丙", 0.3), ("戊", 0.1)],
    "卯": [("乙", 1.0)],
    "辰": [("戊", 0.6), ("乙", 0.3), ("癸", 0.1)],
    "巳": [("丙", 0.6), ("庚", 0.3), ("戊", 0.1)],
    "午": [("丁", 0.6), ("己", 0.3)],
    "未": [("己", 0.6), ("丁", 0.3), ("乙", 0.1)],
    "申": [("庚", 0.6), ("壬", 0.3), ("戊", 0.1)],
    "酉": [("辛", 1.0)],
    "戌": [("戊", 0.6), ("辛", 0.3), ("丁", 0.1)],
    "亥": [("壬", 0.6), ("甲", 0.3)],
}

SHENG = {"木": "火", "火": "土", "土": "金", "金": "水", "水": "木"}  # 我生
KE = {"木": "土", "土": "水", "水": "火", "火": "金", "金": "木"}     # 我克

# 十二节（月份起点）名称，顺序自寅月起
JIE_NAMES = ["立春", "惊蛰", "清明", "立夏", "芒种", "小暑",
             "立秋", "白露", "寒露", "立冬", "大雪", "小寒"]
# 节对应的太阳视黄经：315 + 30k
JIE_LONGITUDE = [315.0 + 30.0 * k for k in range(12)]

SHICHEN_NAMES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

CN_TZ = timedelta(hours=8)  # 排盘按北京时间


# ---------------------------------------------------------------- 天文部分
def to_jd(dt: datetime) -> float:
    """北京时间 naive datetime -> 儒略日。"""
    u = dt - CN_TZ
    y, m = u.year, u.month
    d = u.day + (u.hour + u.minute / 60.0 + u.second / 3600.0) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return (math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1))
            + d + b - 1524.5)


def from_jd(jd: float) -> datetime:
    """儒略日 -> 北京时间 naive datetime。"""
    z = jd + 0.5
    zi = math.floor(z)
    f = z - zi
    if zi < 2299161:
        a = zi
    else:
        alpha = math.floor((zi - 1867216.25) / 36524.25)
        a = zi + 1 + alpha - math.floor(alpha / 4)
    b = a + 1524
    c = math.floor((b - 122.1) / 365.25)
    d = math.floor(365.25 * c)
    e = math.floor((b - d) / 30.6001)
    day = b - d - math.floor(30.6001 * e) + f
    month = e - 1 if e < 14 else e - 13
    year = c - 4716 if month > 2 else c - 4715
    dayi = math.floor(day)
    frac = day - dayi
    secs = round(frac * 86400)
    base = datetime(int(year), int(month), int(dayi)) + timedelta(seconds=secs)
    return base + CN_TZ


def sun_apparent_longitude(jd: float) -> float:
    """太阳视黄经（度，0-360）。Meeus 低精度算法。"""
    t = (jd - 2451545.0) / 36525.0
    l0 = 280.46646 + 36000.76983 * t + 0.0003032 * t * t
    m = 357.52911 + 35999.05029 * t - 0.0001537 * t * t
    mr = math.radians(m % 360.0)
    c = ((1.914602 - 0.004817 * t - 0.000014 * t * t) * math.sin(mr)
         + (0.019993 - 0.000101 * t) * math.sin(2 * mr)
         + 0.000289 * math.sin(3 * mr))
    true_long = l0 + c
    omega = math.radians((125.04 - 1934.136 * t) % 360.0)
    lam = true_long - 0.00569 - 0.00478 * math.sin(omega)
    return lam % 360.0


def _ang_diff(a: float, b: float) -> float:
    """a-b 归一到 (-180, 180]。"""
    return (a - b + 180.0) % 360.0 - 180.0


def time_at_longitude(target: float, guess_jd: float, iters: int = 40) -> float:
    """求太阳视黄经等于 target 的儒略日（牛顿式迭代）。"""
    jd = guess_jd
    for _ in range(iters):
        d = _ang_diff(sun_apparent_longitude(jd), target)
        if abs(d) < 1e-7:
            break
        jd -= d / 0.9856473
    return jd


def jie_time(year: int, k: int) -> datetime:
    """第 year 年（公历）的第 k 个节（0=立春 ... 11=小寒）北京时间。

    小寒（k=11）落在 year+1 年 1 月。
    """
    guess_month = [2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 1][k]
    guess_year = year + 1 if k == 11 else year
    guess = to_jd(datetime(guess_year, guess_month, 6, 12, 0))
    return from_jd(time_at_longitude(JIE_LONGITUDE[k] % 360.0, guess))


def next_jie(dt: datetime) -> Tuple[datetime, str, int]:
    """出生时刻之后的下一个节：返回 (时间, 节名, 节序号k)。"""
    lam = sun_apparent_longitude(to_jd(dt))
    step = 30.0
    off = (lam - 15.0) % step  # 距离上一个节的黄经差
    target = (lam + (step - off)) % 360.0
    jd = to_jd(dt) + (step - off) / 0.9856473
    t = from_jd(time_at_longitude(target, jd))
    k = int(round(((target - 315.0) % 360.0) / 30.0)) % 12
    return t, JIE_NAMES[k], k


def prev_jie(dt: datetime) -> Tuple[datetime, str, int]:
    lam = sun_apparent_longitude(to_jd(dt))
    off = (lam - 15.0) % 30.0
    target = (lam - off) % 360.0
    jd = to_jd(dt) - off / 0.9856473
    t = from_jd(time_at_longitude(target, jd))
    k = int(round(((target - 315.0) % 360.0) / 30.0)) % 12
    return t, JIE_NAMES[k], k


# ---------------------------------------------------------------- 干支工具
def jiazi_index(gan: str, zhi: str) -> int:
    for i in range(60):
        if GAN[i % 10] == gan and ZHI[i % 12] == zhi:
            return i
    raise ValueError("非法干支组合: %s%s" % (gan, zhi))


def jiazi(idx: int) -> str:
    i = idx % 60
    return GAN[i % 10] + ZHI[i % 12]


def year_ganzhi(year: int) -> str:
    """公历年对应的流年干支（以立春为界的问题由调用方处理）。"""
    return jiazi(year - 4)


def month_index_from_longitude(lam: float) -> int:
    """由太阳视黄经求月支序号，0=寅月。"""
    return int(((lam - 315.0) % 360.0) // 30.0) % 12


def month_gan(year_gan: str, month_idx: int) -> str:
    """五虎遁：年上起月。寅月天干由年干决定。"""
    start = {"甲": "丙", "己": "丙", "乙": "戊", "庚": "戊", "丙": "庚",
             "辛": "庚", "丁": "壬", "壬": "壬", "戊": "甲", "癸": "甲"}[year_gan]
    return GAN[(GAN.index(start) + month_idx) % 10]


def hour_gan(day_gan: str, hour_idx: int) -> str:
    """五鼠遁：日上起时。hour_idx 0=子时。"""
    start = {"甲": "甲", "己": "甲", "乙": "丙", "庚": "丙", "丙": "戊",
             "辛": "戊", "丁": "庚", "壬": "庚", "戊": "壬", "癸": "壬"}[day_gan]
    return GAN[(GAN.index(start) + hour_idx) % 10]


def day_index(dt: datetime) -> int:
    """日柱在六十甲子中的序号。锚点 1949-10-01 = 甲子 = 0。"""
    jdn = int(math.floor(to_jd(datetime(dt.year, dt.month, dt.day, 12, 0)) + 0.5))
    return (jdn - 2433191) % 60


def hour_index(hour: int) -> int:
    """时辰序号，0=子时（23:00-01:00）。"""
    return ((hour + 1) // 2) % 12


def ten_god(day_gan: str, other_gan: str) -> str:
    dw, ow = GAN_WUXING[day_gan], GAN_WUXING[other_gan]
    same = (day_gan in YANG_GAN) == (other_gan in YANG_GAN)
    if ow == dw:
        return "比肩" if same else "劫财"
    if SHENG[ow] == dw:
        return "偏印" if same else "正印"
    if SHENG[dw] == ow:
        return "食神" if same else "伤官"
    if KE[ow] == dw:
        return "七杀" if same else "正官"
    return "偏财" if same else "正财"


# ---------------------------------------------------------------- 排盘结果
@dataclass
class Pillar:
    gan: str
    zhi: str

    @property
    def name(self) -> str:
        return self.gan + self.zhi

    def to_dict(self) -> dict:
        return {"gan": self.gan, "zhi": self.zhi, "name": self.name}


@dataclass
class BaziChart:
    birth: str                       # ISO 北京时间
    sex: str                         # "male" / "female"
    year_pillar: Pillar
    month_pillar: Pillar
    day_pillar: Pillar
    hour_pillar: Optional[Pillar]    # 时辰未知时为 None
    hour_unknown: bool
    day_master: str                  # 日干
    day_master_wuxing: str
    ten_gods: Dict[str, str]         # 年干/月干/时干 的十神
    wuxing_power: Dict[str, float]   # 五行力量占比，和为 1
    strength: str                    # 身旺 / 中和 / 身弱
    strength_score: float            # 0-1，越大越旺
    favorable: List[str]             # 喜用五行
    unfavorable: List[str]           # 忌神五行
    luck_start_age: int              # 起运岁
    luck_direction: str              # 顺排 / 逆排
    luck_pillars: List[dict]         # 大运列表
    borderline: bool                 # 是否临近节气交界
    note: str = "排盘为简化口径，仅用于人物建模，不构成预测。"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["year_pillar"] = self.year_pillar.to_dict()
        d["month_pillar"] = self.month_pillar.to_dict()
        d["day_pillar"] = self.day_pillar.to_dict()
        d["hour_pillar"] = self.hour_pillar.to_dict() if self.hour_pillar else None
        return d

    def luck_at(self, age: int) -> str:
        """返回某年龄所行大运干支；起运前返回月柱。"""
        if age < self.luck_start_age:
            return self.month_pillar.name
        step = (age - self.luck_start_age) // 10
        if step >= len(self.luck_pillars):
            step = len(self.luck_pillars) - 1
        return self.luck_pillars[step]["ganzhi"]


def _wuxing_power(pillars: List[Pillar]) -> Dict[str, float]:
    acc = {w: 0.0 for w in WUXING}
    for p in pillars:
        acc[GAN_WUXING[p.gan]] += 1.0
        for g, w in ZANGGAN[p.zhi]:
            acc[GAN_WUXING[g]] += w
    total = sum(acc.values()) or 1.0
    return {w: round(acc[w] / total, 4) for w in WUXING}


def _strength(day_gan: str, pillars: List[Pillar]) -> Tuple[float, str]:
    dw = GAN_WUXING[day_gan]
    resource = SHENG  # 生我者
    reverse_sheng = {v: k for k, v in SHENG.items()}
    mother = reverse_sheng[dw]      # 生我
    self_w = 0.0
    support = 0.0
    total = 0.0
    for i, p in enumerate(pillars):
        gw = GAN_WUXING[p.gan]
        w = 1.0
        total += w
        if gw == dw:
            self_w += w
        elif gw == mother:
            support += w
        for g, wt in ZANGGAN[p.zhi]:
            zw = GAN_WUXING[g]
            total += wt
            if zw == dw:
                self_w += wt
            elif zw == mother:
                support += wt
    # 月令加权：月支本气额外计 0.5
    month = pillars[1]
    for g, wt in ZANGGAN[month.zhi]:
        zw = GAN_WUXING[g]
        if zw == dw:
            self_w += 0.5 * wt
            total += 0.5 * wt
        elif zw == mother:
            support += 0.5 * wt
            total += 0.5 * wt
    score = (self_w + 0.7 * support) / (total or 1.0)
    if score >= 0.5:
        label = "身旺"
    elif score <= 0.34:
        label = "身弱"
    else:
        label = "中和"
    return round(min(max(score, 0.0), 1.0), 4), label


def build_chart(birth: datetime, sex: str, hour_unknown: bool = False) -> BaziChart:
    if sex not in ("male", "female"):
        raise ValueError("sex 必须是 male 或 female")
    lam = sun_apparent_longitude(to_jd(birth))
    lichun = jie_time(birth.year, 0)
    gz_year = birth.year if birth >= lichun else birth.year - 1
    year_gan = GAN[(gz_year - 4) % 10]
    year_zhi = ZHI[(gz_year - 4) % 12]
    year_pillar = Pillar(year_gan, year_zhi)

    mi = month_index_from_longitude(lam)
    month_zhi = ZHI[(2 + mi) % 12]           # 寅=索引2
    month_pillar = Pillar(month_gan(year_gan, mi), month_zhi)

    di = day_index(birth)
    if not hour_unknown and birth.hour >= 23:
        di = (di + 1) % 60                    # 夜子时按次日日柱
    day_pillar = Pillar(GAN[di % 10], ZHI[di % 12])

    if hour_unknown:
        hour_pillar = None
    else:
        hi = hour_index(birth.hour)
        hour_pillar = Pillar(hour_gan(day_pillar.gan, hi), ZHI[hi])

    pillars = [year_pillar, month_pillar, day_pillar]
    if hour_pillar:
        pillars.append(hour_pillar)

    dm = day_pillar.gan
    dmw = GAN_WUXING[dm]
    ten = {"year": ten_god(dm, year_pillar.gan), "month": ten_god(dm, month_pillar.gan)}
    if hour_pillar:
        ten["hour"] = ten_god(dm, hour_pillar.gan)

    power = _wuxing_power(pillars)
    score, label = _strength(dm, pillars)

    mother = {v: k for k, v in SHENG.items()}[dmw]      # 生我
    child = SHENG[dmw]                                   # 我生
    wealth = KE[dmw]                                     # 我克
    official = {v: k for k, v in KE.items()}[dmw]        # 克我
    if label == "身弱":
        favorable, unfavorable = [mother, dmw], [official, wealth, child]
    elif label == "身旺":
        favorable, unfavorable = [official, wealth, child], [mother, dmw]
    else:
        favorable, unfavorable = [child, wealth], [official]

    # 大运
    yang_year = year_gan in YANG_GAN
    forward = (yang_year and sex == "male") or ((not yang_year) and sex == "female")
    nxt_t, _, _ = next_jie(birth)
    prv_t, _, _ = prev_jie(birth)
    if forward:
        days = (nxt_t - birth).total_seconds() / 86400.0
    else:
        days = (birth - prv_t).total_seconds() / 86400.0
    start_age = max(1, int(round(days / 3.0)))
    base = jiazi_index(month_pillar.gan, month_pillar.zhi)
    step = 1 if forward else -1
    luck = []
    for i in range(8):
        gz = jiazi(base + step * (i + 1))
        luck.append({
            "order": i + 1,
            "ganzhi": gz,
            "start_age": start_age + i * 10,
            "end_age": start_age + i * 10 + 9,
            "gan_wuxing": GAN_WUXING[gz[0]],
            "zhi_wuxing": ZHI_WUXING[gz[1]],
        })

    borderline = min(abs((nxt_t - birth).total_seconds()), abs((birth - prv_t).total_seconds())) < 900

    return BaziChart(
        birth=birth.isoformat(timespec="minutes"),
        sex=sex,
        year_pillar=year_pillar,
        month_pillar=month_pillar,
        day_pillar=day_pillar,
        hour_pillar=hour_pillar,
        hour_unknown=hour_unknown,
        day_master=dm,
        day_master_wuxing=dmw,
        ten_gods=ten,
        wuxing_power=power,
        strength=label,
        strength_score=score,
        favorable=favorable,
        unfavorable=unfavorable,
        luck_start_age=start_age,
        luck_direction="顺排" if forward else "逆排",
        luck_pillars=luck,
        borderline=borderline,
    )
