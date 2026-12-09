# 数据目录说明

## 目录结构

| 路径 | 内容 | 产生方式 |
|---|---|---|
| raw/national_baseline.csv | 全国基线指标 | 人工核验录入，每行带来源 URL |
| raw/admin_divisions.csv | 地级行政区划代码表 | 人工核验录入 |
| raw/cities_seed.csv | 重点城市实测指标 | 人工核验录入，每行带来源 URL |
| provinces.csv | 省级基线（可选） | 人工核验录入 |
| cities.csv | 城市库主表 | 运行 scripts/build_cities.py 合并生成 |

## 硬性规则

1. 任何数字必须能追溯到 source_url。查不到就留空，不许估算。
2. cities.csv 里留空的指标，引擎按“城市 → 省 → 全国 → 占位假设”回退，
   并在结果里写入 quality 标记（city / province / national / assumption）。
3. quality=assumption 的数字是代码里的占位常量，不是统计数据。
   对外报告、投放结论、对外分享的页面里必须显示该标记。
4. 数据年份写在 note 或对应 *_year 列。口径差异（全市/城镇、名义/实际）必须写明。

## 新增城市数据

1. 在 raw/cities_seed.csv 追加一行，填 code、name、province 与已核验的指标。
2. 运行 python scripts/build_cities.py，脚本会与行政区划表合并并重算完整度。
3. 运行 python -m unittest discover -s tests，确认数据加载与回退逻辑未被破坏。
