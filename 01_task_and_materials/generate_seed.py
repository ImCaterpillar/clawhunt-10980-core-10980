# -*- coding: utf-8 -*-
"""Deterministic synthetic data generator for AdPulse order #10980 (scenario #02162).
All data are synthetic, generated locally from fixed seed 202612162; no real production data.
"""
import json
import math
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent / "inputs"
OUT.mkdir(parents=True, exist_ok=True)
rng = random.Random(202612162)

CHANNELS = [
    {"id": "ocean", "name": "巨量千川", "color": "#22D3EE", "alpha": 0.76, "base_daily": 42000, "cvr_bias": 1.15},
    {"id": "tencent", "name": "腾讯广告", "color": "#818CF8", "alpha": 0.81, "base_daily": 31000, "cvr_bias": 0.95},
    {"id": "xiaohongshu", "name": "小红书", "color": "#FB7185", "alpha": 0.84, "base_daily": 22000, "cvr_bias": 1.08},
    {"id": "baidu", "name": "百度营销", "color": "#38BDF8", "alpha": 0.72, "base_daily": 26000, "cvr_bias": 1.22},
    {"id": "google", "name": "Google Ads", "color": "#34D399", "alpha": 0.79, "base_daily": 28000, "cvr_bias": 1.02},
    {"id": "meta", "name": "Meta Ads", "color": "#FBBF24", "alpha": 0.78, "base_daily": 24000, "cvr_bias": 0.97},
]
CH_MAP = {c["id"]: c for c in CHANNELS}

CAMPAIGNS = [
    ("C101", "ocean", "千川·双十二返场爆品直播间", "直播带货", "running", 18500),
    ("C102", "ocean", "千川·新品精华短视频种草", "短视频引流", "running", 23500),
    ("C201", "tencent", "腾讯·朋友圈高净值人群定向", "朋友圈信息流", "running", 16500),
    ("C202", "tencent", "腾讯·视频号原生达人联投", "视频号加热", "running", 14500),
    ("C301", "xiaohongshu", "小红书·抗老成分测评合集", "笔记种草", "running", 12000),
    ("C302", "xiaohongshu", "小红书·搜索词拦截计划", "搜索推广", "running", 10000),
    ("C401", "baidu", "百度·品牌专区核心词守护", "品牌搜索", "running", 14000),
    ("C402", "baidu", "百度·功效词信息流拓展", "信息流拓展", "paused", 12000),
    ("C501", "google", "Google·PMax 智能效果最大化", "Performance Max", "running", 15500),
    ("C502", "google", "Google·品牌词精确匹配", "品牌搜索", "running", 12500),
    ("C601", "meta", "Meta·Reels 欧美黑五再营销", "再营销", "running", 13000),
    ("C602", "meta", "Meta·Lookalike 3% 拓新", "相似人群拓新", "running", 11000),
]
CAMPAIGN_LIST = [
    {"id": cid, "channel": ch, "name": name, "type": ctype, "status": st, "daily_budget": bud}
    for cid, ch, name, ctype, st, bud in CAMPAIGNS
]

creative_themes = {
    "C101": ["主播临门一脚倒计时", "爆品专场机制拆解", "老客回购专享价"],
    "C102": ["实验室成分实测对比", "28天肤感打卡日记", "油皮夏季清爽挑战"],
    "C201": ["高知女性通勤护肤vlog", "朋友圈限定礼盒开箱", "会员日三倍积分"],
    "C202": ["达人凌晨护肤routine", "闺蜜互测盲盒挑战", "创始人谈研发初心"],
    "C301": ["早C晚A成分党功课", "空瓶记：回购第五瓶", "敏肌换季修护清单"],
    "C302": ["成分表红黑榜速查", "百元预算抗老方案", "皮肤科博士答疑"],
    "C401": ["官网正品防伪查询", "官方旗舰店周年庆", "会员专属礼盒预约"],
    "C402": ["熬夜肌急救指南", "干纹细纹克星实测", "秋冬精华选购避坑"],
    "C501": ["跨境套组限时免邮", "黑五返场最后48小时", "明星单品买赠礼遇"],
    "C502": ["品牌官方直邮保障", "新客首单立减券", "官网套装独享价"],
    "C601": ["Before/After 14天对比", "欧美博主梳妆台揭秘", "回购用户真实评价墙"],
    "C602": ["极简成分控必入", "旅行便携装上新", "闺蜜拼单第二件半价"],
}
CREATIVES = []
cid_num = 1
for camp in CAMPAIGN_LIST:
    for idx, title in enumerate(creative_themes[camp["id"]]):
        fatigue_mode = (cid_num % 5 == 0) or (cid_num in (3, 11, 17))
        mild_mode = (not fatigue_mode) and (cid_num % 3 == 0)
        drop_coef = 0.46 if fatigue_mode else (0.28 if mild_mode else 0.0)
        base_ctr = rng.uniform(0.018, 0.036)
        series = []
        for d in range(14, 0, -1):  # d = days ago (14..1)
            if drop_coef > 0:
                progress = (14 - d) / 13.0
                ctr = base_ctr * (1.0 - drop_coef * progress) * rng.uniform(0.95, 1.05)
                freq = 1.6 + 2.6 * progress + rng.uniform(-0.1, 0.1)
            else:
                ctr = base_ctr * rng.uniform(0.92, 1.08)
                freq = rng.uniform(1.4, 2.5)
            spend = round(rng.uniform(1800, 5200) * (1.0 if camp["status"] == "running" else 0.35), 2)
            clicks = int(spend / rng.uniform(2.8, 5.2))
            conv = int(clicks * rng.uniform(0.028, 0.058))
            cvr = conv / clicks if clicks else 0
            series.append({
                "day_ago": d,
                "ctr": round(ctr, 5),
                "freq": round(freq, 3),
                "spend": spend,
                "clicks": clicks,
                "conv": conv,
                "cvr": round(cvr, 5),
            })
        CREATIVES.append({
            "id": f"CR{cid_num:03d}",
            "campaign_id": camp["id"],
            "channel": camp["channel"],
            "title": title,
            "format": ["竖版短视频", "图文卡片", "直播切片"][idx % 3],
            "series": series,
        })
        cid_num += 1

# Hourly metrics: 7 days x 24 hours per channel (day_ago 0..6, hour 0..23)
HOURLY = []
for ch in CHANNELS:
    for day_ago in range(7):
        for hour in range(24):
            # daypart curve: peaks at 12-13 and 20-22, trough 3-6
            peak = (
                1.35 * math.exp(-((hour - 20.5) ** 2) / 7.0)
                + 0.85 * math.exp(-((hour - 12.0) ** 2) / 6.0)
                + 0.45 * math.exp(-((hour - 16.0) ** 2) / 9.0)
                + 0.25
            )
            weekend_factor = 1.12 if day_ago in (0, 6) else 1.0
            spend = round(ch["base_daily"] / 18.0 * peak * weekend_factor * rng.uniform(0.88, 1.12), 2)
            clicks = int(spend / rng.uniform(3.2, 5.8))
            cvr = 0.032 * ch["cvr_bias"] * (1.18 if 19 <= hour <= 22 else (0.82 if 1 <= hour <= 6 else 1.0))
            conv = max(0, int(clicks * cvr * rng.uniform(0.8, 1.2)))
            revenue = round(conv * rng.uniform(310, 460), 2)
            HOURLY.append({
                "channel": ch["id"],
                "day_ago": day_ago,
                "hour": hour,
                "spend": spend,
                "clicks": clicks,
                "conv": conv,
                "revenue": revenue,
            })

# 30-day channel daily summary
DAILY = []
for ch in CHANNELS:
    for day_ago in range(30):
        trend = 1.0 + 0.0035 * (29 - day_ago)  # slight growth toward present
        wk = 1.15 if day_ago % 7 in (0, 6) else 1.0
        spend = round(ch["base_daily"] * trend * wk * rng.uniform(0.86, 1.14), 2)
        clicks = int(spend / rng.uniform(3.6, 5.0))
        conv = int(clicks * 0.033 * ch["cvr_bias"] * rng.uniform(0.85, 1.15))
        revenue = round(conv * rng.uniform(320, 450), 2)
        DAILY.append({
            "channel": ch["id"],
            "day_ago": day_ago,
            "spend": spend,
            "clicks": clicks,
            "conv": conv,
            "revenue": revenue,
        })

# Multi-touch journeys (synthetic): non-converting paths for Markov + converted paths for revenue
# Transition tendencies: xiaohongshu/ocean often assist early, baidu/google often close.
channels_ids = [c["id"] for c in CHANNELS]
assist_weights = {
    "ocean": 0.26, "tencent": 0.18, "xiaohongshu": 0.24,
    "baidu": 0.10, "google": 0.12, "meta": 0.10,
}
close_weights = {
    "ocean": 0.22, "tencent": 0.14, "xiaohongshu": 0.10,
    "baidu": 0.24, "google": 0.20, "meta": 0.10,
}


def pick_weighted(wmap):
    r = rng.random() * sum(wmap.values())
    acc = 0.0
    for k, v in wmap.items():
        acc += v
        if acc >= r:
            return k
    return channels_ids[-1]


JOURNEYS = []
N_JOURNEYS = 1800
for i in range(N_JOURNEYS):
    conv_flag = 1 if rng.random() < 0.34 else 0
    length = rng.choice([1, 2, 2, 3, 3, 4, 5])
    touches = []
    cur_h = rng.uniform(2.0, 720.0)  # last touch hours ago within 30d
    conv_h = cur_h
    prev_ch = None
    for t_idx in range(length):
        if t_idx == length - 1 and conv_flag:
            ch_id = pick_weighted(close_weights)
        elif prev_ch is None:
            ch_id = pick_weighted(assist_weights)
        else:
            # repeat exposure probability ~30% else next from mix
            ch_id = prev_ch if rng.random() < 0.28 else pick_weighted(assist_weights)
        # ensure chronological spacing >= 1.5h
        if touches:
            cur_h = touches[-1]["hours_ago"] + rng.uniform(1.5, 42.0)
        else:
            cur_h = conv_h if conv_flag else rng.uniform(1.0, 720.0)
        camp_candidates = [c for c in CAMPAIGN_LIST if c["channel"] == ch_id]
        cid = rng.choice(camp_candidates)["id"]
        touches.append({"ch": ch_id, "cid": cid, "hours_ago": round(cur_h, 2)})
        prev_ch = ch_id
    touches.sort(key=lambda x: -x["hours_ago"])
    if conv_flag:
        last_touch_h = touches[-1]["hours_ago"]
        conv_hours_ago = round(last_touch_h - rng.uniform(0.05, 3.0), 2)
        # Each journey record represents a cohort of purchasers (average order cohort value scaled by 60)
        revenue = round(rng.choice([199, 299, 399, 499, 699, 899]) * rng.uniform(0.95, 1.08) * 60, 2)
    else:
        conv_hours_ago = None
        revenue = 0.0
    JOURNEYS.append({
        "id": f"J{i+1:05d}",
        "converted": conv_flag,
        "revenue": revenue,
        "conv_hours_ago": conv_hours_ago,
        "touches": touches,
    })

(OUT / "channels.json").write_text(json.dumps(CHANNELS, ensure_ascii=False, indent=2), encoding="utf-8")
(OUT / "campaigns.json").write_text(json.dumps(CAMPAIGN_LIST, ensure_ascii=False, indent=2), encoding="utf-8")
(OUT / "creatives.json").write_text(json.dumps(CREATIVES, ensure_ascii=False, indent=2), encoding="utf-8")
(OUT / "hourly_metrics.json").write_text(json.dumps(HOURLY, ensure_ascii=False, indent=2), encoding="utf-8")
(OUT / "daily_metrics.json").write_text(json.dumps(DAILY, ensure_ascii=False, indent=2), encoding="utf-8")
(OUT / "touchpoint_journeys.json").write_text(json.dumps(JOURNEYS, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

meta = {
    "seed": 202612162,
    "reference_time": "2026-12-28T23:59:59+08:00",
    "reference_time_unix_ms": 1798550399000,
    "note": "Synthetic dataset generated deterministically by generate_seed.py; all channel/campaign/creative metrics and customer journeys are fictional.",
}
(OUT / "dataset_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
print("Generated:", {p.name: p.stat().st_size for p in OUT.glob("*.json")})
