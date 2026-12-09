# -*- coding: utf-8 -*-
"""命令行入口：单条人生或批量模拟。"""
from __future__ import annotations

import argparse
import json

from .batch import run_batch
from .cities import CityLibrary
from .engine import Life, RulePolicy, create_person
from .store import Store


def main() -> None:
    ap = argparse.ArgumentParser(description="人生模拟命令行")
    ap.add_argument("--city", help="城市代码或名称片段")
    ap.add_argument("--sex", choices=["male", "female"])
    ap.add_argument("--seed", type=int)
    ap.add_argument("--batch", type=int, help="批量模拟样本量")
    ap.add_argument("--save", action="store_true", help="写入数据库")
    ap.add_argument("--show", action="store_true", help="打印逐年记录")
    args = ap.parse_args()

    lib = CityLibrary()
    code = None
    if args.city:
        hits = lib.search(args.city, limit=1)
        code = hits[0].code if hits else args.city

    if args.batch:
        store = Store() if args.save else None
        stats = run_batch(lib, args.batch, code, args.seed, args.sex, RulePolicy(), store)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return

    person, _ = create_person(lib, code, args.sex, None, None, args.seed)
    life = Life(person, lib, RulePolicy(), args.seed)
    life.run(auto=True)
    if args.show:
        for r in life.records:
            print("%3d 岁 %s %s" % (r["age"], r["year"],
                                    "；".join(e["text"] for e in r["events"])))
    print(json.dumps(life.summary(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
