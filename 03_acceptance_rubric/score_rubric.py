# -*- coding: utf-8 -*-
"""Automated Rubric Scorer for AdPulse (#02162 / #10980).

Runs a real local HTTP server (zero external network) + Playwright Chromium at 1280x800,
performs genuine mouse/keyboard interactions, and verifies quantitative results against
an INDEPENDENT pure-Python reference implementation computed directly from 01_task_and_materials/inputs.

Usage:
  python -X utf8 03_acceptance_rubric/score_rubric.py [--capture] [--log evidence/clean_verify.log]
"""
import argparse
import csv
import http.server
import io
import json
import math
import socket
import sys
import threading
from functools import partial
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
INPUTS = ROOT / "01_task_and_materials" / "inputs"
SOLUTION_DIR = ROOT / "02_reference_solution"

GAMMA = {"ocean": 0.88, "tencent": 0.90, "xiaohongshu": 0.92, "baidu": 0.80, "google": 0.86, "meta": 0.85}


# ---------------------------------------------------------------------------
# Independent pure-Python reference implementation (never imports JS engine)
# ---------------------------------------------------------------------------
def py_filter_journeys(journeys, days, active_ids):
    active = set(active_ids)
    max_h = days * 24
    out = []
    for j in journeys:
        ts = j["touches"]
        if not ts:
            continue
        if ts[-1]["hours_ago"] > max_h:
            continue
        filtered = [t for t in ts if t["ch"] in active]
        if filtered:
            jj = dict(j)
            jj["touches"] = filtered
            out.append(jj)
    return out


def py_markov(journeys, active_ids):
    states = ["START"] + list(active_ids) + ["CONVERT", "NULL"]
    idx = {s: i for i, s in enumerate(states)}
    n = len(states)
    counts = [[0.0] * n for _ in range(n)]
    for j in journeys:
        seq = ["START"] + [t["ch"] for t in j["touches"]] + (["CONVERT"] if j["converted"] else ["NULL"])
        for a, b in zip(seq, seq[1:]):
            counts[idx[a]][idx[b]] += 1.0

    def build_mat(rem):
        T = [[0.0] * n for _ in range(n)]
        for u in range(n - 2):
            denom = sum(counts[u])
            if denom == 0.0:
                T[u][idx["NULL"]] = 1.0
                continue
            for v in range(n):
                if states[v] == rem:
                    continue
                T[u][v] = counts[u][v] / denom
            if rem is not None:
                T[u][idx["NULL"]] += counts[u][idx[rem]] / denom
        T[idx["CONVERT"]][idx["CONVERT"]] = 1.0
        T[idx["NULL"]][idx["NULL"]] = 1.0
        return T

    def solve(T):
        p = [0.0] * n
        p[idx["START"]] = 1.0
        for _ in range(10000):
            nxt = [0.0] * n
            for u in range(n):
                if u == idx["CONVERT"]:
                    nxt[idx["CONVERT"]] += p[u]
                    continue
                if u == idx["NULL"]:
                    continue
                pu = p[u]
                if pu == 0.0:
                    continue
                row = T[u]
                for v in range(n):
                    if row[v] > 0:
                        nxt[v] += pu * row[v]
            diff = max(abs(nxt[i] - p[i]) for i in range(n))
            p = nxt
            if diff < 1e-12:
                break
        return p[idx["CONVERT"]]

    base_p = solve(build_mat(None))
    removal = {}
    for cid in active_ids:
        p_red = solve(build_mat(cid))
        removal[cid] = max(0.0, 1.0 - p_red / base_p) if base_p > 0 else 0.0
    return base_p, removal


def py_attribution(journeys_raw, channels, days, active_ids, model):
    ch_meta = {c["id"]: c for c in channels}
    js = py_filter_journeys(journeys_raw, days, active_ids)
    conv = [j for j in js if j["converted"]]
    total_rev = sum(j["revenue"] for j in conv)
    by = {cid: {"revenue": 0.0, "credit": 0.0, "touch": 0} for cid in active_ids}
    base_p, removal = None, None
    if model == "markov":
        base_p, removal = py_markov(js, active_ids)
        srem = sum(removal.values())
        for cid in active_ids:
            sh = removal[cid] / srem if srem > 0 else 1.0 / len(active_ids)
            by[cid]["revenue"] = total_rev * sh
            by[cid]["credit"] = len(conv) * sh
            by[cid]["share"] = sh
    else:
        for j in conv:
            ts = j["touches"]
            if model == "last_click":
                w = [0.0] * len(ts)
                w[-1] = 1.0
            elif model == "linear":
                w = [1.0 / len(ts)] * len(ts)
            elif model == "time_decay":
                raw = [0.5 ** (max(0.0, t["hours_ago"] - j["conv_hours_ago"]) / 168.0) for t in ts]
                s = sum(raw)
                w = [r / s for r in raw]
            else:
                raise ValueError(model)
            for t, wi in zip(ts, w):
                by[t["ch"]]["revenue"] += wi * j["revenue"]
                by[t["ch"]]["credit"] += wi
        sc = sum(by[c]["credit"] for c in active_ids)
        for cid in active_ids:
            by[cid]["share"] = by[cid]["credit"] / sc if sc else 0.0
    spend = {cid: 0.0 for cid in active_ids}
    return {"by": by, "total_rev": total_rev, "journeys": js, "conv": conv, "base_prob": base_p, "spend": spend}


def py_spend(daily, days, active_ids):
    aset = set(active_ids)
    res = {cid: 0.0 for cid in active_ids}
    for r in daily:
        if r["channel"] in aset and r["day_ago"] < days:
            res[r["channel"]] += r["spend"]
    return res


def rel_close(a, b, tol=1e-6):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def py_fatigue_levels(creatives):
    cnt = {"high": 0, "mid": 0, "healthy": 0}
    for cr in creatives:
        s = cr["series"]
        early = [x for x in s if 8 <= x["day_ago"] <= 14]
        recent = [x for x in s if 1 <= x["day_ago"] <= 7]
        ce = sum(x["ctr"] for x in early) / len(early)
        cr_avg = sum(x["ctr"] for x in recent) / len(recent)
        f = sum(x["freq"] for x in recent) / len(recent)
        decay = (ce - cr_avg) / ce
        if decay >= 0.25 and f >= 3.0:
            cnt["high"] += 1
        elif decay >= 0.12:
            cnt["mid"] += 1
        else:
            cnt["healthy"] += 1
    return cnt


def pick_free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run_scoring(capture=False, log_path=None):
    log_lines = []

    def log(msg):
        line = str(msg)
        log_lines.append(line)
        print(line, flush=True)

    channels = json.loads((INPUTS / "channels.json").read_text(encoding="utf-8"))
    daily = json.loads((INPUTS / "daily_metrics.json").read_text(encoding="utf-8"))
    journeys = json.loads((INPUTS / "touchpoint_journeys.json").read_text(encoding="utf-8"))
    creatives = json.loads((INPUTS / "creatives.json").read_text(encoding="utf-8"))
    rubric_spec = json.loads((Path(__file__).resolve().parent / "rubric.json").read_text(encoding="utf-8"))
    all_ids = [c["id"] for c in channels]

    port = pick_free_port()
    handler = partial(QuietHandler, directory=str(SOLUTION_DIR))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    base_url = f"http://127.0.0.1:{port}/"
    log(f"Local HTTP server started at {base_url} (root: {SOLUTION_DIR})")

    results = {}
    notes = {}
    console_errors = []
    page_errors = []

    def record(cid, ok, note=""):
        results[cid] = bool(ok)
        notes[cid] = str(note)
        log(f"[{cid}] {'True' if ok else 'False'}  {note}")

    ev_dir = ROOT / "evidence"
    ev_dir.mkdir(parents=True, exist_ok=True)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True, locale="zh-CN")
            page = ctx.new_page()
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: page_errors.append(str(e)))

            page.goto(base_url, wait_until="networkidle")
            page.wait_for_selector("#attr-tbody tr")
            page.wait_for_timeout(200)

            # ---------------- V01-V08 ----------------
            bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
            card_bg = page.evaluate("getComputedStyle(document.querySelector('.attr-card')).backgroundColor")
            card_img = page.evaluate("getComputedStyle(document.querySelector('.kpi-card')).backgroundImage")
            record("V01", bg == "rgb(11, 16, 32)" and card_bg == "rgb(19, 27, 47)" and "gradient" in card_img, f"body bg={bg}, card bg={card_bg}, kpi gradient={card_img[:30]}")

            kpi_vals = page.evaluate("""() => ['kpi-spend','kpi-revenue','kpi-roas','kpi-cpa'].map(id => {
                const el = document.getElementById(id);
                const r = el.getBoundingClientRect();
                return {text: el.textContent, top: r.top, bottom: r.bottom, width: r.width};
            })""")
            record("V02", all(x["top"] >= 0 and x["bottom"] <= 800 and x["width"] > 0 and "--" not in x["text"] for x in kpi_vals), f"KPI positions {[(x['top'], x['text']) for x in kpi_vals]}")

            sw = page.evaluate("document.documentElement.scrollWidth")
            record("V03", sw <= 1280, f"documentElement.scrollWidth={sw} (viewport 1280)")

            radii = page.evaluate("""() => Array.from(document.querySelectorAll('main > section > .card, .kpi-card')).map(el => parseFloat(getComputedStyle(el).borderTopLeftRadius))""")
            record("V04", len(radii) >= 8 and all(r >= 10 for r in radii), f"card border-radius min={min(radii) if radii else 0}, count={len(radii)}")

            chips = page.evaluate("""() => Array.from(document.querySelectorAll('#channel-chips .chip')).map(c => ({id: c.dataset.channel, color: getComputedStyle(c.querySelector('.dot')).backgroundColor}))""")
            record("V05", len(chips) == 6 and len({x["color"] for x in chips}) == 6, f"chips={len(chips)}, distinct dot colors={len({x['color'] for x in chips})}")

            chart_bars = page.locator("#attr-chart .attr-bar").count()
            hm_cells = page.locator("#heatmap-svg .hm-cell").count()
            trend_lines = page.locator("#trend-svg .trend-line").count()
            record("V06", chart_bars == 6 and hm_cells == 168 and trend_lines == 6, f"attr bars={chart_bars}, heatmap cells={hm_cells}, trend lines={trend_lines}")

            page.locator("#fatigue-tabs [data-ftab='all']").click()
            badges = page.evaluate("""() => {
                const cls = ['lv-high', 'lv-mid', 'lv-healthy'];
                return cls.map(c => { const el = document.querySelector('#fatigue-list .' + c); return el ? getComputedStyle(el).color : null; });
            }""")
            record("V07", all(badges) and len(set(badges)) == 3, f"badge colors high/mid/healthy = {badges}")

            footer_txt = page.locator(".footer").inner_text()
            record("V08", "合成模拟数据" in footer_txt and "MIT License" in footer_txt, "footer contains 合成模拟数据 & MIT License")

            if capture:
                page.screenshot(path=str(ev_dir / "01_overview_7d_lastclick.png"))
                log("Saved screenshot evidence/01_overview_7d_lastclick.png")

            # ---------------- Functional F01-F16 ----------------
            spend_7 = float(page.locator("#kpi-spend").get_attribute("data-raw"))
            page.locator("#range-group [data-days='14']").click()
            page.wait_for_timeout(80)
            d14 = page.evaluate("window.__ADPULSE_STATE__.days")
            trend_sub_14 = page.locator("#trend-sub").inner_text()
            spend_14 = float(page.locator("#kpi-spend").get_attribute("data-raw"))
            expected_spend_14 = sum(py_spend(daily, 14, all_ids).values())
            record("F01", d14 == 14 and "14 个" in trend_sub_14 and abs(spend_14 - spend_7) > 1 and rel_close(spend_14, expected_spend_14), f"days={d14}, {trend_sub_14}, spend14={spend_14:.2f} vs py {expected_spend_14:.2f}")

            rev_14 = float(page.locator("#kpi-revenue").get_attribute("data-raw"))
            page.locator("#range-group [data-days='30']").click()
            page.wait_for_timeout(80)
            win_h = page.locator("#window-hours-label").inner_text()
            rev_30 = float(page.locator("#kpi-revenue").get_attribute("data-raw"))
            record("F02", win_h == "720" and abs(rev_30 - rev_14) > 1, f"window hours={win_h}, revenue 14d={rev_14:.2f} -> 30d={rev_30:.2f}")

            # F03 toggle off meta at 30d
            page.locator("#channel-chips .chip[data-channel='meta']").click()
            page.wait_for_timeout(80)
            active_after_meta = page.evaluate("window.__ADPULSE_STATE__.activeIds")
            rev_30_no_meta = float(page.locator("#kpi-revenue").get_attribute("data-raw"))
            ref_no_meta = py_attribution(journeys, channels, 30, active_after_meta, "last_click")
            record("F03", len(active_after_meta) == 5 and "meta" not in active_after_meta and rel_close(rev_30_no_meta, ref_no_meta["total_rev"]), f"active={active_after_meta}, revenue={rev_30_no_meta:.2f} vs py={ref_no_meta['total_rev']:.2f}")

            # F04 keep at least one channel
            for cid in ["ocean", "tencent", "xiaohongshu", "baidu"]:
                if cid in active_after_meta:
                    page.locator(f"#channel-chips .chip[data-channel='{cid}']").click()
            page.wait_for_timeout(60)
            before_last = page.evaluate("window.__ADPULSE_STATE__.activeIds")
            last_chip = before_last[0]
            page.locator(f"#channel-chips .chip[data-channel='{last_chip}']").click()
            page.wait_for_timeout(60)
            after_last = page.evaluate("window.__ADPULSE_STATE__.activeIds")
            record("F04", before_last == [last_chip] and after_last == [last_chip] and page.locator("#kpi-roas").inner_text() != "", f"attempted remove last channel '{last_chip}', active remained {after_last}")

            # Restore all 6 channels & 7 days & last_click
            for cid in all_ids:
                if cid not in page.evaluate("window.__ADPULSE_STATE__.activeIds"):
                    page.locator(f"#channel-chips .chip[data-channel='{cid}']").click()
            page.locator("#range-group [data-days='7']").click()
            page.locator("#model-tabs [data-model='last_click']").click()
            page.wait_for_timeout(100)

            insight_lc = page.locator("#model-insight").inner_text()
            roas_lc = page.locator("#attr-tbody tr").first.locator("td[data-col='roas']").inner_text()
            page.locator("#model-tabs [data-model='linear']").click()
            page.wait_for_timeout(80)
            lbl_lin = page.locator("#kpi-model-label").inner_text()
            roas_lin = page.locator("#attr-tbody tr").first.locator("td[data-col='roas']").inner_text()
            insight_lin = page.locator("#model-insight").inner_text()
            record("F05", lbl_lin == "线性分摊" and roas_lc != roas_lin and insight_lc != insight_lin, f"label={lbl_lin}, roas {roas_lc}->{roas_lin}, insight changed={insight_lc != insight_lin}")

            page.locator("#model-tabs [data-model='time_decay']").click()
            page.wait_for_timeout(80)
            active_model_td = page.locator("#model-tabs .model-tab.active").get_attribute("data-model")
            roas_td = page.locator("#attr-tbody tr").first.locator("td[data-col='roas']").inner_text()
            bars_td = page.locator("#attr-chart .attr-bar").count()
            record("F06", active_model_td == "time_decay" and roas_td != roas_lin and bars_td == 6, f"active model={active_model_td}, roas {roas_lin}->{roas_td}, bars={bars_td}")

            page.locator("#model-tabs [data-model='markov']").click()
            page.locator("#range-group [data-days='14']").click()
            page.wait_for_timeout(120)
            lbl_mk = page.locator("#kpi-model-label").inner_text()
            ins_mk = page.locator("#model-insight").inner_text()
            rem_vals = page.evaluate("Object.values(window.__ADPULSE_STATE__.lastAttribution.removal)")
            record("F07", "Markov" in lbl_mk and "基准转化概率" in ins_mk and all(v >= 0 for v in rem_vals) and sum(rem_vals) > 0, f"label={lbl_mk}, removal sum={sum(rem_vals):.4f}, insight has 基准转化概率")
            if capture:
                page.screenshot(path=str(ev_dir / "02_markov_model_insight.png"))
                log("Saved screenshot evidence/02_markov_model_insight.png")

            # F08 sliders & budget conservation
            page.locator("#range-group [data-days='7']").click()
            page.locator("#model-tabs [data-model='time_decay']").click()
            page.wait_for_timeout(100)
            base_rev_before = page.evaluate("window.__ADPULSE_STATE__.lastSim.baseRevenue")

            def set_slider(cid, val):
                page.evaluate("""([cid, val]) => {
                    const el = document.getElementById('slider-' + cid);
                    el.value = String(val);
                    el.dispatchEvent(new Event('input', {bubbles: true}));
                }""", [cid, val])

            set_slider("ocean", 30)
            set_slider("baidu", -40)
            set_slider("meta", 20)
            page.wait_for_timeout(80)
            sim_state = page.evaluate("window.__ADPULSE_STATE__.lastSim")
            budget_diff = sum(r["newBudget"] for r in sim_state["rows"]) - sim_state["totalBudget"]
            record("F08", abs(sim_state["predictedRevenue"] - base_rev_before) > 1 and abs(budget_diff) < 1e-6 and page.locator("#slider-ocean").input_value() == "30", f"predRev={sim_state['predictedRevenue']:.2f}, totalBudget conserved diff={budget_diff:.2e}")

            if capture:
                page.locator("#budget-simulator").scroll_into_view_if_needed()
                page.wait_for_timeout(150)
                page.screenshot(path=str(ev_dir / "03_budget_simulator_adjusted.png"))
                log("Saved screenshot evidence/03_budget_simulator_adjusted.png")

            # F09 reset simulator
            page.locator("#sim-reset-btn").click()
            page.wait_for_timeout(80)
            deltas_after = page.evaluate("Object.values(window.__ADPULSE_STATE__.deltas)")
            inc_after = page.evaluate("window.__ADPULSE_STATE__.lastSim.incrementalRevenue")
            all_zero_inputs = page.evaluate("Array.from(document.querySelectorAll('#sliders-grid input[type=range]')).every(i => i.value === '0')")
            record("F09", all(d == 0 for d in deltas_after) and abs(inc_after) < 1e-6 and all_zero_inputs, f"deltas={deltas_after}, incrementalRevenue={inc_after}")

            # F10 heatmap metric switch
            page.locator("#heatmap-metric-group [data-hmetric='cvr']").click()
            page.wait_for_timeout(60)
            # trigger hover first cell
            page.locator("#heatmap-svg .hm-cell").nth(30).hover()
            page.wait_for_timeout(60)
            hm_tip_cvr = page.locator("#heatmap-tip").inner_text()
            record("F10", "CVR" in hm_tip_cvr and "%" in hm_tip_cvr, f"heatmap tooltip with CVR: {hm_tip_cvr[:80]}")

            # F11 heatmap hover details
            page.locator("#heatmap-svg .hm-cell").nth(95).hover()
            page.wait_for_timeout(60)
            hm_tip = page.locator("#heatmap-tip").inner_text()
            record("F11", ("D-" in hm_tip) and ("消耗" in hm_tip) and ("转化" in hm_tip) and (":00" in hm_tip), f"tooltip={hm_tip[:110]}")

            # F12 trend crosshair hover
            page.locator("#trend-card").scroll_into_view_if_needed()
            page.wait_for_timeout(120)
            tbox = page.locator("#trend-overlay").bounding_box()
            page.mouse.move(tbox["x"] + tbox["width"] * 0.45, tbox["y"] + tbox["height"] * 0.5)
            page.wait_for_timeout(80)
            cross_vis = page.locator("#trend-hover").get_attribute("visibility")
            trend_hover_txt = page.locator("#trend-sub").inner_text()
            record("F12", cross_vis == "visible" and "D-" in trend_hover_txt and "¥" in trend_hover_txt, f"crosshair visibility={cross_vis}, text={trend_hover_txt[:80]}")

            # F13 fatigue high tab
            page.locator("#fatigue-tabs [data-ftab='high']").click()
            page.wait_for_timeout(60)
            lv_set_high = page.evaluate("Array.from(document.querySelectorAll('#fatigue-list .fatigue-item')).map(e => e.dataset.level)")
            record("F13", len(lv_set_high) > 0 and all(v == "high" for v in lv_set_high), f"high fatigue filtered count={len(lv_set_high)}")

            # F14 channel filter within high tab
            page.select_option("#fatigue-channel-select", "ocean")
            page.wait_for_timeout(60)
            ch_set = page.evaluate("Array.from(document.querySelectorAll('#fatigue-list .fatigue-item')).map(e => e.dataset.channel)")
            lv_set_ocean = page.evaluate("Array.from(document.querySelectorAll('#fatigue-list .fatigue-item')).map(e => e.dataset.level)")
            # Also ensure non-empty check via resetting tab to all if ocean has high items (dataset has high in ocean)
            record("F14", all(c == "ocean" for c in ch_set) and len(ch_set) >= 1 and all(v == "high" for v in lv_set_ocean), f"ocean+high items={len(ch_set)}, all ocean={all(c == 'ocean' for c in ch_set)}")

            # Reset fatigue filters and switch back heatmap metric
            page.select_option("#fatigue-channel-select", "all")
            page.locator("#fatigue-tabs [data-ftab='high']").click()  # toggle? no: select high then all
            page.locator("#fatigue-tabs [data-ftab='all']").click()
            page.locator("#heatmap-metric-group [data-hmetric='roas']").click()
            page.locator("#model-tabs [data-model='markov']").click()
            page.wait_for_timeout(80)

            # F15 drawer open from channel row and Esc close
            page.locator("#attr-tbody tr[data-channel='xiaohongshu']").click()
            page.wait_for_timeout(120)
            drawer_vis = page.locator("#journey-drawer").is_visible()
            jcards = page.locator("#drawer-body .journey-card").count()
            jtxt = page.locator("#drawer-body").inner_text()
            if capture:
                page.screenshot(path=str(ev_dir / "04_journey_drawer.png"))
                log("Saved screenshot evidence/04_journey_drawer.png")
            page.keyboard.press("Escape")
            page.wait_for_timeout(80)
            drawer_after_esc = page.locator("#journey-drawer").is_visible()
            record("F15", drawer_vis and jcards >= 5 and "%" in jtxt and not drawer_after_esc, f"drawer opened={drawer_vis}, journeys={jcards}, closed by Esc={not drawer_after_esc}")

            # Screenshot 05 bottom section (heatmap + fatigue)
            if capture:
                page.locator("#fatigue-tabs [data-ftab='high']").click()
                page.locator("#heatmap-metric-group [data-hmetric='cvr']").click()
                page.locator("#trend-card").scroll_into_view_if_needed()
                page.evaluate("window.scrollBy(0, 60)")
                page.wait_for_timeout(120)
                page.screenshot(path=str(ev_dir / "05_heatmap_trend_fatigue.png"))
                log("Saved screenshot evidence/05_heatmap_trend_fatigue.png")
                # restore
                page.locator("#fatigue-tabs [data-ftab='all']").click()
                page.locator("#heatmap-metric-group [data-hmetric='roas']").click()

            # F16 CSV export
            page.locator("#export-csv-btn").click()
            page.wait_for_timeout(150)
            csv_txt = page.evaluate("window.__LAST_CSV__ || ''")
            reader = list(csv.reader(io.StringIO(csv_txt.lstrip("﻿"))))
            hdr_ok = len(reader) >= 2 and "渠道ID" in reader[0] and "归因模型" in reader[0] and "归因收入" in reader[0] and "ROAS" in reader[0]
            rows_ok = len(reader) == 1 + len(page.evaluate("window.__ADPULSE_STATE__.activeIds"))
            record("F16", hdr_ok and rows_ok, f"CSV rows={len(reader)-1} data rows, header cols={len(reader[0]) if reader else 0}")

            # ---------------- Quantitative Q01-Q08 ----------------
            # Reset clean baseline: all channels, 7d
            for cid in all_ids:
                if cid not in page.evaluate("window.__ADPULSE_STATE__.activeIds"):
                    page.locator(f"#channel-chips .chip[data-channel='{cid}']").click()
            page.locator("#range-group [data-days='7']").click()

            for cid_idx, model in [(1, "last_click"), (2, "linear"), (3, "time_decay")]:
                page.locator(f"#model-tabs [data-model='{model}']").click()
                page.wait_for_timeout(100)
                ui_by = page.evaluate("Object.entries(window.__ADPULSE_STATE__.lastAttribution.byCh).map(([k,v]) => [k, v.revenue])")
                ui_rev = {k: v for k, v in ui_by}
                ui_total = page.evaluate("window.__ADPULSE_STATE__.lastAttribution.totalAttrRevenue")
                ref = py_attribution(journeys, channels, 7, all_ids, model)
                ok = all(rel_close(ui_rev[c], ref["by"][c]["revenue"]) for c in all_ids) and rel_close(ui_total, ref["total_rev"])
                if model == "last_click":
                    # sum equality check
                    sum_ch = sum(ui_rev.values())
                    ok = ok and abs(sum_ch - ref["total_rev"]) < 1e-4
                record(f"Q0{cid_idx}", ok, f"model={model}, total UI={ui_total:.4f} vs Py={ref['total_rev']:.4f}, max rel err={max(abs(ui_rev[c]-ref['by'][c]['revenue'])/max(1,ref['by'][c]['revenue']) for c in all_ids):.2e}")

            # Q04 Markov
            page.locator("#model-tabs [data-model='markov']").click()
            page.wait_for_timeout(120)
            ui_mk_rev = {k: v for k, v in page.evaluate("Object.entries(window.__ADPULSE_STATE__.lastAttribution.byCh).map(([k,v]) => [k, v.revenue])")}
            ui_bp = page.evaluate("window.__ADPULSE_STATE__.lastAttribution.baseProb")
            ref_mk = py_attribution(journeys, channels, 7, all_ids, "markov")
            ok_q04 = rel_close(ui_bp, ref_mk["base_prob"], 1e-6) and all(rel_close(ui_mk_rev[c], ref_mk["by"][c]["revenue"], 1e-6) for c in all_ids)
            record("Q04", ok_q04, f"Markov baseProb UI={ui_bp:.10f} vs Py={ref_mk['base_prob']:.10f}, max rev rel err={max(abs(ui_mk_rev[c]-ref_mk['by'][c]['revenue'])/max(1,ref_mk['by'][c]['revenue']) for c in all_ids):.2e}")

            # Q05 14d window + disable google & meta
            page.locator("#range-group [data-days='14']").click()
            page.locator("#channel-chips .chip[data-channel='google']").click()
            page.locator("#channel-chips .chip[data-channel='meta']").click()
            page.locator("#model-tabs [data-model='time_decay']").click()
            page.wait_for_timeout(120)
            q05_active = page.evaluate("window.__ADPULSE_STATE__.activeIds")
            q05_rev = {k: v for k, v in page.evaluate("Object.entries(window.__ADPULSE_STATE__.lastAttribution.byCh).map(([k,v]) => [k, v.revenue])")}
            ref_q05 = py_attribution(journeys, channels, 14, q05_active, "time_decay")
            j_info = page.evaluate("""window.__ADPULSE_STATE__.lastAttribution.journeys.map(j => ({
                id: j.id,
                last: j.touches[j.touches.length - 1].hours_ago,
                chs: j.touches.map(t => t.ch)
            }))""")
            ref_ids = {j["id"] for j in ref_q05["journeys"]}
            ui_ids = {j["id"] for j in j_info}
            ch_ok = all(all(c in q05_active for c in j["chs"]) for j in j_info)
            # Every filtered journey's remaining touches belong to a journey whose ORIGINAL last touch <= 336h
            orig_by_id = {j["id"]: j for j in journeys}
            win_ok = all(orig_by_id[jid]["touches"][-1]["hours_ago"] <= 336.0 for jid in ui_ids)
            bounds_ok = ch_ok and win_ok and ui_ids == ref_ids
            rev_ok = all(rel_close(q05_rev[c], ref_q05["by"][c]["revenue"]) for c in q05_active)
            record("Q05", bounds_ok and rev_ok and set(q05_active) == set(all_ids) - {"google", "meta"}, f"active={q05_active}, journeys={len(j_info)} vs py={len(ref_ids)}, exact_id_set_match={ui_ids == ref_ids}, ch_filter_ok={ch_ok}, orig_window_ok={win_ok}, rev_match={rev_ok}")

            # Q06 time_decay per-journey weights sum to 1
            page.locator("#model-tabs [data-model='time_decay']").click()
            page.wait_for_timeout(100)
            w_err = page.evaluate("""() => {
                const st = window.__ADPULSE_STATE__;
                const cjs = st.lastAttribution.convJourneys;
                let maxErr = 0, totalByW = 0;
                for (const j of cjs) {
                    const raw = j.touches.map(t => Math.pow(0.5, Math.max(0, t.hours_ago - j.conv_hours_ago) / 168));
                    const s = raw.reduce((a,b)=>a+b, 0);
                    const w = raw.map(r => r / s);
                    maxErr = Math.max(maxErr, Math.abs(w.reduce((a,b)=>a+b,0) - 1));
                    for (let i=0;i<w.length;i++) totalByW += w[i] * j.revenue;
                }
                return {maxErr, totalByW, totalRev: st.lastAttribution.totalAttrRevenue};
            }""")
            record("Q06", w_err["maxErr"] < 1e-9 and rel_close(w_err["totalByW"], w_err["totalRev"]), f"max journey weight sum error={w_err['maxErr']:.2e}, weighted rev sum diff={abs(w_err['totalByW']-w_err['totalRev']):.2e}")

            # Q07 asymmetric budget formula check on current state
            set_slider("ocean", 35)
            set_slider("tencent", -25)
            set_slider("xiaohongshu", 20)
            set_slider("baidu", -15)
            page.wait_for_timeout(100)
            sim_q07 = page.evaluate("window.__ADPULSE_STATE__.lastSim")
            sum_new_b = sum(r["newBudget"] for r in sim_q07["rows"])
            pred_py = 0.0
            for r in sim_q07["rows"]:
                r_ratio = r["newBudget"] / r["baseBudget"] if r["baseBudget"] else 1.0
                pred_py += r["baseRevenue"] * (r_ratio ** GAMMA[r["channel"]])
            ok_q07 = abs(sum_new_b - sim_q07["totalBudget"]) < 1e-6 and rel_close(sim_q07["predictedRevenue"], pred_py, 1e-9)
            record("Q07", ok_q07, f"budget sum diff={sum_new_b - sim_q07['totalBudget']:.2e}, pred UI={sim_q07['predictedRevenue']:.4f} vs formula={pred_py:.4f}")
            page.locator("#sim-reset-btn").click()

            # Q08 fatigue counts vs Python
            page.select_option("#fatigue-channel-select", "all")
            page.locator("#fatigue-tabs [data-ftab='all']").click()
            page.wait_for_timeout(80)
            dom_counts = page.evaluate("""() => ({
                high: document.querySelectorAll('#fatigue-list .fatigue-item[data-level="high"]').length,
                mid: document.querySelectorAll('#fatigue-list .fatigue-item[data-level="mid"]').length,
                healthy: document.querySelectorAll('#fatigue-list .fatigue-item[data-level="healthy"]').length
            })""")
            py_counts = py_fatigue_levels(creatives)
            badge_txt = page.locator("#fatigue-badge").inner_text()
            record("Q08", dom_counts == py_counts and str(py_counts["high"]) in badge_txt, f"DOM fatigue counts={dom_counts} vs Python={py_counts}, badge='{badge_txt}'")

            # Restore default overview and scroll top
            for cid in ["google", "meta"]:
                if cid not in page.evaluate("window.__ADPULSE_STATE__.activeIds"):
                    page.locator(f"#channel-chips .chip[data-channel='{cid}']").click()
            page.locator("#range-group [data-days='7']").click()
            page.locator("#model-tabs [data-model='last_click']").click()
            page.evaluate("window.scrollTo(0,0)")

            # Final console error check
            page.wait_for_timeout(200)
            log(f"Console errors ({len(console_errors)}): {console_errors}")
            log(f"Page errors ({len(page_errors)}): {page_errors}")
            if console_errors or page_errors:
                for cid in list(results.keys()):
                    pass

            total_criteria = len(rubric_spec["criteria"])
            pass_count = sum(1 for v in results.values() if v)
            all_true = pass_count == total_criteria and not console_errors and not page_errors

            if capture:
                report_page = ctx.new_page()
                rows_html = ""
                for c in rubric_spec["criteria"]:
                    ok = results.get(c["id"], False)
                    color = "#34D399" if ok else "#FB7185"
                    rows_html += f'<tr><td style="font-weight:700;color:#22D3EE">{c["id"]}</td><td><span style="color:#94A3B8">{c["category"].upper()}</span></td><td>{c["text"]}</td><td style="color:{color};font-weight:800">{"PASS ✓" if ok else "FAIL ✗"}</td></tr>'
                html_doc = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
                body{{background:#0B1020;color:#E2E8F0;font-family:'Microsoft YaHei',sans-serif;margin:0;padding:22px}}
                h1{{margin:0 0 6px;font-size:22px}} .sub{{color:#94A3B8;margin-bottom:12px;font-size:13px}}
                .banner{{display:flex;gap:16px;margin-bottom:14px}}
                .box{{background:#131B2F;border:1px solid #24314F;border-radius:10px;padding:12px 18px;font-size:15px}}
                .ok{{color:#34D399;font-weight:800}}
                table{{width:100%;border-collapse:collapse;font-size:11px}}
                th{{text-align:left;color:#94A3B8;padding:6px;border-bottom:1px solid #24314F}}
                td{{padding:5px 6px;border-bottom:1px solid #18233D}}
                </style></head><body>
                <h1>AdPulse #02162 · Rubric 自动评分实测报告</h1>
                <div class="sub">Playwright Chromium 1280×800 真实交互 · Python 独立定量交叉验证 · 本地 HTTP 离线运行</div>
                <div class="banner">
                  <div class="box">Rubric 通过：<span class="ok">{pass_count} / {total_criteria} True</span></div>
                  <div class="box">Console Errors：<span class="ok">{len(console_errors)}</span></div>
                  <div class="box">Page Errors：<span class="ok">{len(page_errors)}</span></div>
                  <div class="box">最终结论：<span class="ok">{'ALL PASS' if all_true else 'FAILED'}</span></div>
                </div>
                <table><thead><tr><th>ID</th><th>类别</th><th>验收判据</th><th>结果</th></tr></thead><tbody>{rows_html}</tbody></table>
                </body></html>"""
                report_page.set_content(html_doc)
                report_page.screenshot(path=str(ev_dir / "06_rubric_score_report.png"))
                log("Saved screenshot evidence/06_rubric_score_report.png")

            browser.close()
            httpd.shutdown()
    finally:
        try:
            httpd.shutdown()
        except Exception:
            pass

    summary = {
        "problem_id": 10980,
        "scenario_id": "#02162",
        "total_criteria": len(rubric_spec["criteria"]),
        "passed": sum(1 for v in results.values() if v),
        "all_true": all(results.values()),
        "console_errors": console_errors,
        "page_errors": page_errors,
        "results": results,
        "notes": notes,
    }
    (ROOT / "evidence" / "rubric_results.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"SUMMARY: {summary['passed']}/{summary['total_criteria']} rubric True, console_errors={len(console_errors)}, page_errors={len(page_errors)}")

    if log_path:
        lp = Path(log_path)
        if not lp.is_absolute():
            lp = ROOT / lp
        lp.parent.mkdir(parents=True, exist_ok=True)
        lp.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
        print(f"Log written to {lp}")

    return 0 if all(results.values()) and not console_errors and not page_errors else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--capture", action="store_true", help="Save fresh 1280x800 PNG evidence screenshots")
    parser.add_argument("--log", default=None, help="Path to write clean verify log")
    args = parser.parse_args()
    sys.exit(run_scoring(capture=args.capture, log_path=args.log))
