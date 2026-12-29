# 输入素材数据字典（全部为固定种子合成数据）

生成脚本：`generate_seed.py`（Python 3 标准库，固定 `random.Random(202612162)`，可 100% 复现）。

## `dataset_meta.json`
- `seed`: 202612162
- `reference_time`: `2026-12-28T23:59:59+08:00`（模拟数据截止时间锚点）
- `reference_time_unix_ms`: `1798550399000`

## `channels.json`（6 条）
字段：`id`（ocean/tencent/xiaohongshu/baidu/google/meta）、`name`、`color`（专属图表色）、`alpha`（参考自报转化率/校准系数，仅作展示参考）、`base_daily`（基准日消耗）、`cvr_bias`。

## `campaigns.json`（12 条）
字段：`id`、`channel`、`name`、`type`、`status`（running/paused）、`daily_budget`。

## `creatives.json`（36 条，12 个 campaign × 3 条素材）
- `id`（CR001..CR036）、`campaign_id`、`channel`、`title`、`format`
- `series`：14 个元素，`day_ago` 从 14 到 1（时间从早到晚排列），每项含 `day_ago`, `ctr`（点击率，小数如 0.025 = 2.5%）, `freq`（人均曝光频次）, `spend`, `clicks`, `conv`, `cvr`。

## `hourly_metrics.json`（6 渠道 × 7 天 × 24 小时 = 1008 条）
- `channel`, `day_ago`（0..6，0 表示最近一天）、`hour`（0..23）、`spend`, `clicks`, `conv`, `revenue`。
- 热力图用 `ROAS = revenue / spend`、`CVR = conv / clicks`（多行聚合时先求和再相除）。

## `daily_metrics.json`（6 渠道 × 30 天 = 180 条）
- `channel`, `day_ago`（0..29，0 为最新一天）、`spend`, `clicks`, `conv`, `revenue`。

## `touchpoint_journeys.json`（1800 条多触点旅程）
- `id`（J00001..J01800）
- `converted`：`true`（约 34%）或 `false`
- `revenue`：该转化队列的归集收入（每个旅程样本代表一组购买队列，客单队列金额已放大 60 倍以便与渠道日消耗同量级对比；未转化为 0）
- `conv_hours_ago`：转化发生时刻距基准时刻的小时数（若 `converted=true`，`conv_hours_ago` 略小于最后一次触点 `hours_ago`，即最后一次触点在转化之前发生；未转化为 `null`）
- `touches`：按 `hours_ago` 从大到小排列（最旧在前、最新在最后），每项 `{ ch: 渠道id, cid: campaign id, hours_ago: 距基准时刻小时数 }`
