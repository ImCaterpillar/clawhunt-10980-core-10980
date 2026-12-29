/* AdPulse dashboard UI controller — zero external dependencies. */
(function () {
  'use strict';
  const DATA = window.ADPULSE_DATA;
  const ENG = window.AttributionEngine;
  const CHANNELS = DATA.channels;
  const CH_MAP = Object.fromEntries(CHANNELS.map((c) => [c.id, c]));

  const state = {
    days: 7,
    model: 'last_click',
    activeIds: CHANNELS.map((c) => c.id),
    heatmapMetric: 'roas',
    trendMetric: 'spend',
    fatigueTab: 'all',
    fatigueChannel: 'all',
    deltas: Object.fromEntries(CHANNELS.map((c) => [c.id, 0])),
  };
  window.__ADPULSE_STATE__ = state;

  const $ = (id) => document.getElementById(id);
  function fmtMoney(v, digits) {
    const n = Number(v) || 0;
    if (Math.abs(n) >= 100000000) return '¥' + (n / 100000000).toFixed(2) + '亿';
    if (Math.abs(n) >= 10000 && digits === undefined) return '¥' + (n / 10000).toFixed(1) + '万';
    return '¥' + n.toLocaleString('en-US', { minimumFractionDigits: digits ?? 0, maximumFractionDigits: digits ?? 0 });
  }
  function fmtFullMoney(v) { return '¥' + (Number(v) || 0).toLocaleString('en-US', { maximumFractionDigits: 0 }); }
  function setDelta(id, pct, invertGood) {
    const el = $(id);
    if (!el || pct === null || !isFinite(pct)) { if (el) { el.textContent = '--'; el.className = 'delta flat'; } return; }
    const good = invertGood ? pct < -0.05 : pct > 0.05;
    const bad = invertGood ? pct > 0.05 : pct < -0.05;
    el.className = 'delta ' + (good ? 'up' : bad ? 'down' : 'flat');
    if (pct > 0.05) el.textContent = '▲ +' + pct.toFixed(1) + '%';
    else if (pct < -0.05) el.textContent = '▼ ' + pct.toFixed(1) + '%';
    else el.textContent = pct.toFixed(1) + '%';
  }

  function toast(msg) {
    const t = $('toast');
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => { t.hidden = true; }, 2400);
  }

  // Compute per-touch weights for a journey under current model (used by drawer)
  function journeyTouchWeights(j, attr, model) {
    const ts = j.touches;
    if (model === 'last_click') return ts.map((_, i) => (i === ts.length - 1 ? 1 : 0));
    if (model === 'linear') return ts.map(() => 1 / ts.length);
    if (model === 'time_decay') {
      const raw = ts.map((t) => Math.pow(0.5, Math.max(0, t.hours_ago - j.conv_hours_ago) / 168));
      const s = raw.reduce((a, b) => a + b, 0);
      return raw.map((r) => r / s);
    }
    // markov: allocate journey by channel removal shares normalized over channels present in journey
    const chSum = {};
    let tot = 0;
    for (const t of ts) {
      if (!chSum[t.ch]) { chSum[t.ch] = 0; }
      chSum[t.ch] += 1;
    }
    const denom = Object.keys(chSum).reduce((s, ch) => s + (attr.byCh[ch] ? attr.byCh[ch].credit : 0), 0);
    void tot;
    return ts.map((t) => (denom > 0 ? (attr.byCh[t.ch].credit || 0) / denom : 1 / ts.length));
  }

  function computeCreativeFatigue() {
    return DATA.creatives.map((cr) => {
      const earlySeries = cr.series.filter((s) => s.day_ago >= 8 && s.day_ago <= 14);
      const recentSeries = cr.series.filter((s) => s.day_ago >= 1 && s.day_ago <= 7);
      const earlyCtr = earlySeries.reduce((s, x) => s + x.ctr, 0) / earlySeries.length;
      const recentCtr = recentSeries.reduce((s, x) => s + x.ctr, 0) / recentSeries.length;
      const freqRecent = recentSeries.reduce((s, x) => s + x.freq, 0) / recentSeries.length;
      const decay = earlyCtr > 0 ? (earlyCtr - recentCtr) / earlyCtr : 0;
      let level = 'healthy';
      if (decay >= 0.25 && freqRecent >= 3.0) level = 'high';
      else if (decay >= 0.12) level = 'mid';
      return { ...cr, earlyCtr, recentCtr, freqRecent, decay, level, chName: CH_MAP[cr.channel].name, color: CH_MAP[cr.channel].color };
    });
  }
  const FATIGUE_ALL = computeCreativeFatigue();

  function renderChannelChips() {
    const wrap = $('channel-chips');
    wrap.innerHTML = '';
    for (const c of CHANNELS) {
      const on = state.activeIds.includes(c.id);
      const btn = document.createElement('button');
      btn.className = 'chip' + (on ? ' active' : '');
      btn.dataset.channel = c.id;
      btn.setAttribute('aria-pressed', on ? 'true' : 'false');
      btn.style.setProperty('--dot', c.color);
      btn.innerHTML = `<span class="dot"></span>${c.name}`;
      btn.addEventListener('click', () => toggleChannel(c.id));
      wrap.appendChild(btn);
    }
  }

  function toggleChannel(cid) {
    const idx = state.activeIds.indexOf(cid);
    if (idx >= 0) {
      if (state.activeIds.length <= 1) {
        toast('至少保留 1 个启用渠道，无法取消最后一个渠道');
        return false;
      }
      state.activeIds.splice(idx, 1);
      // Mark unselected channel delta = 0 to keep simulator clean
      state.deltas[cid] = 0;
    } else {
      state.activeIds.push(cid);
    }
    renderChannelChips();
    renderAll();
    return true;
  }
  window.__toggleChannel = toggleChannel;

  function renderKPIs(spendInfo, attr, prevAttr, prevSpendTotal) {
    const rev = attr.totalAttrRevenue;
    const roas = spendInfo.totalSpend > 0 ? rev / spendInfo.totalSpend : 0;
    const convCount = attr.convJourneys.length * 60;
    const cpa = convCount > 0 ? spendInfo.totalSpend / convCount : 0;

    const prevRev = prevAttr ? prevAttr.totalAttrRevenue : 0;
    const prevRoas = prevSpendTotal > 0 ? prevRev / prevSpendTotal : 0;
    const prevCpa = prevAttr && prevAttr.convJourneys.length ? prevSpendTotal / prevAttr.convJourneys.length : 0;

    $('kpi-spend').textContent = fmtMoney(spendInfo.totalSpend);
    $('kpi-revenue').textContent = fmtMoney(rev);
    $('kpi-revenue').dataset.raw = rev.toFixed(2);
    $('kpi-spend').dataset.raw = spendInfo.totalSpend.toFixed(2);
    $('kpi-roas').textContent = roas.toFixed(2) + 'x';
    $('kpi-cpa').textContent = '¥' + cpa.toFixed(1);
    $('kpi-model-label').textContent = ENG.MODEL_LABELS[state.model];
    $('kpi-conv-count').textContent = `归因转化 ${Math.round(convCount).toLocaleString()} 单（${attr.convJourneys.length} 组队列）`;

    const spDelta = prevSpendTotal > 0 ? (spendInfo.totalSpend - prevSpendTotal) / prevSpendTotal * 100 : null;
    setDelta('kpi-spend-delta', spDelta, false);
    const revDelta = prevRev > 0 ? (rev - prevRev) / prevRev * 100 : null;
    const roasDelta = prevRoas > 0 ? (roas - prevRoas) / prevRoas * 100 : null;
    setDelta('kpi-roas-delta', roasDelta, false);
    $('kpi-roas').title = `环比 ${revDelta !== null ? revDelta.toFixed(1) + '%' : '--'}；上一周期收入 ${fmtFullMoney(prevRev)}`;
    void prevCpa;

    const highCount = FATIGUE_ALL.filter((f) => f.level === 'high').length;
    $('fatigue-badge').textContent = `高疲劳素材 ${highCount} 条`;
    $('fatigue-badge').onclick = () => {
      state.fatigueTab = 'high';
      syncFatigueControls();
      renderFatigue();
      $('fatigue-section').scrollIntoView({ behavior: 'smooth', block: 'center' });
    };
  }

  function renderAttribution(attr) {
    const spInfo = ENG.computeSpend(CHANNELS, DATA.daily_metrics, state.days, state.activeIds);
    // Previous window: lastTouch.hours_ago in (days*24, 2*days*24]
    const maxH = state.days * 24;
    const prevSubset = DATA.touchpoint_journeys.filter((j) => {
      if (!j.touches.length) return false;
      const lh = j.touches[j.touches.length - 1].hours_ago;
      return lh > maxH && lh <= 2 * maxH;
    });
    const prevAttr = ENG.computeAttribution(prevSubset, CHANNELS, state.days * 2, state.activeIds, state.model);
    const prevSpInfo = ENG.computeSpend(CHANNELS, DATA.daily_metrics.filter((r) => r.day_ago >= state.days), CHANNELS.map((c) => c.id), state.activeIds);
    // compute prev spend precisely from rows with day_ago in [days, 2*days)
    let prevSpendTotal = 0;
    for (const r of DATA.daily_metrics) {
      if (state.activeIds.includes(r.channel) && r.day_ago >= state.days && r.day_ago < 2 * state.days) prevSpendTotal += r.spend;
    }
    void prevSpInfo;

    renderKPIs(spInfo, attr, prevAttr, prevSpendTotal);

    // Chart: horizontal bars of channel attributed revenue (and ROAS labels)
    const svg = $('attr-chart');
    const rows = state.activeIds.map((cid) => {
      const b = attr.byCh[cid];
      const spend = spInfo.spendByCh[cid] || 0;
      return { ...b, spend, roas: spend > 0 ? b.revenue / spend : 0 };
    });
    const maxRev = Math.max(...rows.map((r) => r.revenue), 1);
    const H = 196, rowH = 29, top = 14, labelW = 92, barMaxW = 285;
    let html = '';
    rows.forEach((r, i) => {
      const y = top + i * rowH;
      const w = Math.max(2, (r.revenue / maxRev) * barMaxW);
      html += `<text x="0" y="${y + 14}" fill="#CBD5E1" font-size="11">${r.name}</text>`;
      html += `<rect x="${labelW}" y="${y}" width="${barMaxW}" height="19" rx="4" fill="#0F172A"/>`;
      html += `<rect class="attr-bar" data-channel="${r.channel}" x="${labelW}" y="${y}" width="${w.toFixed(1)}" height="19" rx="4" fill="${r.color}" opacity="0.9"/>`;
      html += `<text x="${labelW + w + 8}" y="${y + 14}" fill="#E2E8F0" font-size="11" font-weight="600">${fmtMoney(r.revenue)} · ${r.roas.toFixed(2)}x</text>`;
    });
    html += `<text x="${labelW}" y="${H - 2}" fill="#64748B" font-size="10">条形长度 = 归因收入（标签右侧为渠道归因 ROAS）</text>`;
    svg.innerHTML = html;

    // Model drift insight vs last_click
    const lcAttr = state.model === 'last_click' ? attr : ENG.computeAttribution(DATA.touchpoint_journeys, CHANNELS, state.days, state.activeIds, 'last_click');
    let bestCh = null, bestLift = -Infinity;
    const lifts = [];
    for (const r of rows) {
      const lcSpend = spInfo.spendByCh[r.channel] || 0;
      const lcRoas = lcSpend > 0 ? lcAttr.byCh[r.channel].revenue / lcSpend : 0;
      const lift = lcRoas > 0 ? (r.roas - lcRoas) / lcRoas * 100 : 0;
      lifts.push({ ch: r, lift });
      if (lift > bestLift) { bestLift = lift; bestCh = r; }
    }
    if (state.model === 'last_click') {
      const topCh = [...rows].sort((a, b) => b.revenue - a.revenue)[0];
      $('model-insight').innerHTML = `<strong>末次点击口径基准</strong>：全部转化功劳 100% 归于最后触点渠道，最易高估收口型渠道。<strong>${topCh ? topCh.name : ''}</strong> 当前归因收入最高（${topCh ? fmtMoney(topCh.revenue) : '--'}），其最后一跳集中效应显著，建议切换「线性 / 时间衰减 / Markov」对比助攻渠道被低估程度。`;
    } else {
      const sortedLifts = [...lifts].sort((a, b) => b.lift - a.lift);
      const topLift = sortedLifts[0];
      const lcDrift = bestCh ? ((bestCh.revenue - lcAttr.byCh[bestCh.channel].revenue) / Math.max(1, lcAttr.byCh[bestCh.channel].revenue) * 100) : 0;
      $('model-insight').innerHTML = `<strong>模型口径漂移洞察（${ENG.MODEL_LABELS[state.model]} vs 末次点击）</strong>：提升最显著的是 <strong>${topLift.ch.name}</strong>，归因 ROAS 从末次点击口径提升 <strong>${topLift.lift >= 0 ? '+' : ''}${topLift.lift.toFixed(1)}%</strong>；其归因收入口径漂移 ${lcDrift >= 0 ? '+' : ''}${lcDrift.toFixed(1)}%。若当前为 Markov，渠道移除效应基于一阶马尔可夫链全网吸收概率精确求解（基准转化概率 ${(attr.baseProb * 100).toFixed(2)}%）。`;
    }

    // Table
    const tbody = $('attr-tbody');
    tbody.innerHTML = '';
    for (const r of rows) {
      const cpa = r.conversions > 0 ? r.spend / r.conversions : 0;
      const share = r.credit !== undefined && attr.byCh[r.channel].share !== undefined ? attr.byCh[r.channel].share : (attr.totalAttrRevenue > 0 ? r.revenue / attr.totalAttrRevenue : 0);
      const tr = document.createElement('tr');
      tr.dataset.channel = r.channel;
      tr.className = 'attr-row';
      tr.innerHTML = `
        <td><div class="ch-cell"><span class="slider-dot" style="background:${r.color}"></span>${r.name}</div></td>
        <td>${fmtMoney(r.spend)}</td>
        <td data-col="revenue">${fmtMoney(r.revenue)}</td>
        <td data-col="roas">${r.roas.toFixed(2)}x</td>
        <td>${r.conversions.toFixed(0)}</td>
        <td>¥${cpa.toFixed(1)}</td>
        <td><div>${(share * 100).toFixed(1)}%</div><div class="ch-bar"><i style="width:${(share * 100).toFixed(1)}%;background:${r.color}"></i></div></td>`;
      tr.addEventListener('click', () => openDrawer(r.channel));
      tbody.appendChild(tr);
    }
    $('window-hours-label').textContent = state.days * 24;
    $('journey-count-label').textContent = attr.journeys.length.toLocaleString();

    return { spInfo, attr, rows };
  }

  function renderSimulator(spInfo, attr) {
    const baseRevByCh = {};
    for (const cid of state.activeIds) baseRevByCh[cid] = attr.byCh[cid].revenue;
    const sim = ENG.simulateBudget(CHANNELS, state.activeIds, spInfo.spendByCh, baseRevByCh, state.deltas);
    state.lastSim = sim;

    $('sim-pred-revenue').textContent = fmtMoney(sim.predictedRevenue);
    const inc = sim.incrementalRevenue;
    const incEl = $('sim-inc-revenue');
    incEl.textContent = (inc >= 0 ? '+' : '') + fmtMoney(inc) + ` (${sim.baseRevenue > 0 ? (inc / sim.baseRevenue * 100 >= 0 ? '+' : '') + (inc / sim.baseRevenue * 100).toFixed(2) : '0.00'}%)`;
    incEl.className = inc > 1 ? 'pos' : inc < -1 ? 'neg' : 'neutral';
    $('sim-pred-roas').textContent = sim.predictedRoas.toFixed(2) + 'x';

    const grid = $('sliders-grid');
    // Build slider DOM once then update values, preserving drag state
    if (grid.children.length !== CHANNELS.length) {
      grid.innerHTML = '';
      for (const c of CHANNELS) {
        const div = document.createElement('div');
        div.className = 'slider-item';
        div.dataset.channel = c.id;
        div.dataset.inactive = state.activeIds.includes(c.id) ? 'false' : 'true';
        div.style.opacity = state.activeIds.includes(c.id) ? '1' : '0.4';
        div.innerHTML = `
          <div class="slider-top">
            <span class="slider-name"><span class="slider-dot" style="background:${c.color}"></span>${c.name} <span class="muted small">γ=${ENG.GAMMA[c.id]}</span></span>
            <span class="slider-val" id="slider-val-${c.id}">0%</span>
          </div>
          <input type="range" min="-50" max="50" step="5" value="0" id="slider-${c.id}" data-channel="${c.id}" aria-label="${c.name}预算调整滑块" />
          <div class="slider-budget"><span id="slider-base-${c.id}"></span><span id="slider-new-${c.id}"></span></div>`;
        const input = div.querySelector('input');
        input.addEventListener('input', () => {
          state.deltas[c.id] = Number(input.value) / 100;
          renderSimulator(currentContext.spInfo, currentContext.attr);
        });
        grid.appendChild(div);
      }
    }
    for (const row of sim.rows) {
      const cid = row.channel;
      const item = grid.querySelector(`.slider-item[data-channel="${cid}"]`);
      item.dataset.inactive = state.activeIds.includes(cid) ? 'false' : 'true';
      item.style.opacity = state.activeIds.includes(cid) ? '1' : '0.4';
      const pct = Math.round(state.deltas[cid] * 100);
      const input = item.querySelector('input');
      if (Number(input.value) !== pct) input.value = pct;
      item.querySelector(`#slider-val-${cid}`).textContent = (pct > 0 ? '+' : '') + pct + '%';
      item.querySelector(`#slider-base-${cid}`).textContent = '原 ' + fmtMoney(row.baseBudget);
      item.querySelector(`#slider-new-${cid}`).textContent = '→ ' + fmtMoney(row.newBudget);
    }

    const activeRows = sim.rows.filter((r) => state.activeIds.includes(r.channel) && r.baseBudget > 0);
    const upCandidates = activeRows.filter((r) => state.deltas[r.channel] < 0.5);
    const bestUp = [...upCandidates].sort((a, b) => b.marginalRoas - a.marginalRoas)[0];
    const downCandidates = activeRows.filter((r) => state.deltas[r.channel] > -0.5);
    const worstMarg = [...downCandidates].sort((a, b) => a.marginalRoas - b.marginalRoas)[0];
    const saturated = activeRows.some((r) => r.ratio > 1.01) ? '（含预算上调渠道，边际回报已按 r^γ 衰减）' : '（当前各渠道边际 ROAS 以 γ 弹性计算）';
    $('sim-advice').innerHTML = activeRows.length
      ? `💡 <strong>建议增投</strong>：${bestUp ? CH_MAP[bestUp.channel].name : '--'}（边际 ROAS 约 ${bestUp ? bestUp.marginalRoas.toFixed(2) : '--'}x，弹性最高） ｜ <strong>建议收缩/控量</strong>：${worstMarg ? CH_MAP[worstMarg.channel].name : '--'}（边际 ROAS 约 ${worstMarg ? worstMarg.marginalRoas.toFixed(2) : '--'}x，衰减更快） <span class="muted">${saturated}</span>`
      : '请至少启用 1 个渠道。';
  }

  function renderHeatmap() {
    const svg = $('heatmap-svg');
    const W = 440, H = 205, padL = 42, padT = 20;
    const cw = (W - padL - 8) / 24, rh = (H - padT - 18) / 7;
    const grid = [];
    let minV = Infinity, maxV = -Infinity;
    for (let day = 6; day >= 0; day--) {
      const row = [];
      for (let h = 0; h < 24; h++) {
        let spend = 0, clicks = 0, conv = 0, rev = 0;
        for (const r of DATA.hourly_metrics) {
          if (r.day_ago === day && r.hour === h && state.activeIds.includes(r.channel)) {
            spend += r.spend; clicks += r.clicks; conv += r.conv; rev += r.revenue;
          }
        }
        const val = state.heatmapMetric === 'roas' ? (spend > 0 ? rev / spend : 0) : (clicks > 0 ? conv / clicks : 0);
        row.push({ day, hour: h, spend, clicks, conv, revenue: rev, roas: spend > 0 ? rev / spend : 0, cvr: clicks > 0 ? conv / clicks : 0, val });
        minV = Math.min(minV, val); maxV = Math.max(maxV, val);
      }
      grid.push(row);
    }
    let html = '';
    for (let h = 0; h < 24; h += 3) {
      html += `<text x="${(padL + h * cw + 3).toFixed(1)}" y="13" fill="#94A3B8" font-size="9">${h}时</text>`;
    }
    grid.forEach((row, ri) => {
      const day = 6 - ri;
      html += `<text x="0" y="${(padT + ri * rh + rh * 0.65).toFixed(1)}" fill="#94A3B8" font-size="9.5">D-${day}</text>`;
      row.forEach((cell, ci) => {
        const t = maxV > minV ? (cell.val - minV) / (maxV - minV) : 0.5;
        // Color interpolation: navy -> cyan -> green (or purple)
        const rC = Math.round(15 + t * 25), gC = Math.round(32 + t * 185), bC = Math.round(62 + t * 175);
        const fill = `rgb(${rC},${gC},${Math.round(70 + t * 120)})`;
        const x = padL + ci * cw, y = padT + ri * rh;
        html += `<rect class="hm-cell" data-day="${cell.day}" data-hour="${cell.hour}" x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${(cw - 1.4).toFixed(2)}" height="${(rh - 1.8).toFixed(2)}" rx="2" fill="${fill}" opacity="${(0.45 + t * 0.55).toFixed(2)}"><title>D-${cell.day} ${cell.hour}:00</title></rect>`;
      });
    });
    svg.innerHTML = html;

    function showTip(cell) {
      const metricTxt = state.heatmapMetric === 'roas' ? `ROAS <strong>${cell.roas.toFixed(2)}x</strong>` : `转化率 CVR <strong>${(cell.cvr * 100).toFixed(2)}%</strong>`;
      $('heatmap-tip').innerHTML = `📍 <strong>近7天 D-${cell.day}</strong> · 时段 <strong>${String(cell.hour).padStart(2, '0')}:00–${String((cell.hour + 1) % 24).padStart(2, '0')}:00</strong> ｜ ${metricTxt} ｜ 消耗 ${fmtFullMoney(cell.spend)} ｜ 转化 ${cell.conv} 次 ｜ 收入 ${fmtFullMoney(cell.revenue)}`;
    }
    svg.querySelectorAll('.hm-cell').forEach((rect) => {
      const handler = () => {
        const d = Number(rect.dataset.day), h = Number(rect.dataset.hour);
        const cell = grid[6 - d][h];
        showTip(cell);
      };
      rect.addEventListener('mouseenter', handler);
      rect.addEventListener('click', handler);
    });
  }

  function renderTrend() {
    const svg = $('trend-svg');
    const W = 660, H = 220, padL = 54, padR = 16, padT = 18, padB = 28;
    const daysArr = [];
    for (let d = state.days - 1; d >= 0; d--) daysArr.push(d); // oldest -> newest
    const series = {};
    let maxV = 0;
    for (const cid of state.activeIds) {
      series[cid] = daysArr.map((d) => {
        const rec = DATA.daily_metrics.find((r) => r.channel === cid && r.day_ago === d);
        return rec ? rec[state.trendMetric] : 0;
      });
      for (const v of series[cid]) maxV = Math.max(maxV, v);
    }
    maxV = maxV > 0 ? maxV * 1.12 : 1;
    const pw = W - padL - padR, ph = H - padT - padB;
    const xAt = (i) => padL + (daysArr.length > 1 ? (i / (daysArr.length - 1)) * pw : pw / 2);
    const yAt = (v) => padT + ph - (v / maxV) * ph;

    let html = `<defs><linearGradient id="trendAreaGrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#22D3EE" stop-opacity="0.22"/><stop offset="100%" stop-color="#22D3EE" stop-opacity="0"/></linearGradient></defs>`;
    for (let g = 0; g <= 4; g++) {
      const y = padT + (g / 4) * ph;
      const val = maxV * (1 - g / 4);
      html += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#1E293B" stroke-dasharray="3,4"/>`;
      html += `<text x="${padL - 6}" y="${y + 3}" text-anchor="end" fill="#64748B" font-size="9.5">${(val / 10000).toFixed(1)}万</text>`;
    }
    const step = Math.max(1, Math.ceil(daysArr.length / 10));
    daysArr.forEach((d, i) => {
      if (i % step === 0 || i === daysArr.length - 1) {
        html += `<text x="${xAt(i).toFixed(1)}" y="${H - 8}" text-anchor="middle" fill="#94A3B8" font-size="9.5">D-${d}</text>`;
      }
    });
    for (const cid of state.activeIds) {
      const c = CH_MAP[cid];
      const pts = series[cid].map((v, i) => `${xAt(i).toFixed(1)},${yAt(v).toFixed(1)}`).join(' ');
      if (cid === state.activeIds[0]) {
        html += `<polygon class="trend-area" points="${padL},${padT + ph} ${pts} ${xAt(series[cid].length - 1).toFixed(1)},${padT + ph}" fill="url(#trendAreaGrad)"/>`;
      }
      html += `<polyline class="trend-line" data-channel="${cid}" fill="none" stroke="${c.color}" stroke-width="2.2" stroke-linejoin="round" points="${pts}"/>`;
    }
    // Hover crosshair group
    html += `<g id="trend-hover" visibility="hidden"><line id="trend-crosshair" x1="0" y1="${padT}" x2="0" y2="${padT + ph}" stroke="#E2E8F0" stroke-dasharray="3,3"/><g id="trend-dots"></g></g>`;
    html += `<rect id="trend-overlay" x="${padL}" y="${padT}" width="${pw}" height="${ph}" fill="transparent" style="cursor:crosshair"/>`;
    svg.innerHTML = html;
    $('trend-sub').textContent = `近 ${state.days} 天 · 日度${state.trendMetric === 'spend' ? '实际消耗' : '渠道自报收入'}走势（数据点 ${daysArr.length} 个）`;

    const overlay = svg.querySelector('#trend-overlay');
    overlay.addEventListener('mousemove', (ev) => {
      const rect = svg.getBoundingClientRect();
      const sx = ((ev.clientX - rect.left) / rect.width) * W;
      const rel = Math.max(0, Math.min(1, (sx - padL) / pw));
      const idx = Math.round(rel * (daysArr.length - 1));
      const d = daysArr[idx];
      const x = xAt(idx);
      const hg = svg.querySelector('#trend-hover');
      hg.setAttribute('visibility', 'visible');
      const line = svg.querySelector('#trend-crosshair');
      line.setAttribute('x1', x); line.setAttribute('x2', x);
      let dots = '', parts = [];
      for (const cid of state.activeIds) {
        const v = series[cid][idx];
        const y = yAt(v);
        dots += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.5" fill="${CH_MAP[cid].color}" stroke="#0B1020" stroke-width="1.5"/>`;
        parts.push(`${CH_MAP[cid].name.slice(0, 4)} ${fmtMoney(v)}`);
      }
      svg.querySelector('#trend-dots').innerHTML = dots;
      $('trend-sub').innerHTML = `📅 <strong>D-${d}</strong>（${state.trendMetric === 'spend' ? '消耗' : '自报收入'}）：` + parts.join(' ｜ ');
    });
    overlay.addEventListener('mouseleave', () => {
      svg.querySelector('#trend-hover').setAttribute('visibility', 'hidden');
      $('trend-sub').textContent = `近 ${state.days} 天 · 日度${state.trendMetric === 'spend' ? '实际消耗' : '渠道自报收入'}走势（数据点 ${daysArr.length} 个）`;
    });
  }

  function sparklineSvg(cr) {
    const vals = cr.series.map((s) => s.ctr);
    const min = Math.min(...vals) * 0.92, max = Math.max(...vals) * 1.05;
    const pts = vals.map((v, i) => `${(i / (vals.length - 1) * 86 + 3).toFixed(1)},${(28 - ((v - min) / Math.max(1e-6, max - min)) * 22).toFixed(1)}`).join(' ');
    return `<svg width="92" height="30" viewBox="0 0 92 30"><polyline fill="none" stroke="${cr.level === 'high' ? '#FB7185' : cr.level === 'mid' ? '#FBBF24' : '#34D399'}" stroke-width="1.8" points="${pts}"/></svg>`;
  }

  function syncFatigueControls() {
    document.querySelectorAll('#fatigue-tabs .seg-btn').forEach((b) => b.classList.toggle('active', b.dataset.ftab === state.fatigueTab));
    $('fatigue-channel-select').value = state.fatigueChannel;
  }

  function renderFatigue() {
    syncFatigueControls();
    const filtered = FATIGUE_ALL.filter((f) => (state.fatigueTab === 'all' || f.level === state.fatigueTab) && (state.fatigueChannel === 'all' || f.channel === state.fatigueChannel));
    filtered.sort((a, b) => b.decay - a.decay);
    const list = $('fatigue-list');
    list.innerHTML = '';
    if (!filtered.length) {
      list.innerHTML = `<div class="muted" style="padding:12px">当前筛选条件下无匹配素材</div>`;
      return;
    }
    for (const f of filtered.slice(0, 36)) {
      const div = document.createElement('div');
      div.className = 'fatigue-item';
      div.dataset.level = f.level;
      div.dataset.channel = f.channel;
      const lvText = f.level === 'high' ? '高疲劳' : f.level === 'mid' ? '中度疲劳' : '健康';
      div.innerHTML = `
        <div>
          <div class="fatigue-title" title="${f.title}">${f.title}<span class="lv-badge lv-${f.level}">${lvText}</span></div>
          <div class="fatigue-meta">${f.chName} · ${f.format} · 近7天均频次 ${f.freqRecent.toFixed(2)}</div>
        </div>
        <div>${sparklineSvg(f)}</div>
        <div class="fatigue-stats">
          <div class="decay" style="color:${f.level === 'high' ? '#FB7185' : f.level === 'mid' ? '#FBBF24' : '#34D399'}">CTR 衰减 ${(f.decay * 100).toFixed(1)}%</div>
          <div class="muted small">近期 CTR ${(f.recentCtr * 100).toFixed(2)}%</div>
        </div>`;
      list.appendChild(div);
    }
    list.dataset.totalCount = FATIGUE_ALL.length;
    list.dataset.filteredCount = filtered.length;
  }

  function openDrawer(channelId) {
    const attr = state.lastAttribution;
    if (!attr) return;
    const c = CH_MAP[channelId];
    const matching = attr.convJourneys
      .filter((j) => j.touches.some((t) => t.ch === channelId))
      .sort((a, b) => b.revenue - a.revenue)
      .slice(0, 6);
    $('drawer-title').textContent = `${c.name} · 典型转化多触点旅程`;
    $('drawer-sub').textContent = `当前模型：${ENG.MODEL_LABELS[state.model]} ｜ 窗口：近 ${state.days} 天 ｜ 展示 ${matching.length} 条真实来自 touchpoint_journeys.json 的样本（Markov 模型下按渠道功劳占比在路径内归一分摊）`;
    const body = $('drawer-body');
    body.innerHTML = '';
    for (const j of matching) {
      const weights = journeyTouchWeights(j, attr, state.model);
      const div = document.createElement('div');
      div.className = 'journey-card';
      div.dataset.journeyId = j.id;
      let nodes = '';
      j.touches.forEach((t, i) => {
        const cc = CH_MAP[t.ch];
        nodes += `<span class="path-node" style="border-color:${t.ch === channelId ? c.color : ''}">${cc.name}<br><span class="muted small">${t.hours_ago.toFixed(1)}h前</span></span>`;
        if (i < j.touches.length - 1) nodes += `<span class="path-arrow">→</span>`;
      });
      let credits = weights.map((w, i) => `<span>${CH_MAP[j.touches[i].ch].name.slice(0, 4)}: <strong style="color:#22D3EE">${(w * 100).toFixed(1)}%</strong> (分摊 ${fmtFullMoney(w * j.revenue)})</span>`).join('');
      div.innerHTML = `
        <div class="journey-head"><span>样本 <strong>${j.id}</strong> · 触点 ${j.touches.length} 个</span><span>总收入 <strong style="color:#34D399">${fmtFullMoney(j.revenue)}</strong></span></div>
        <div class="path-nodes">${nodes}<span class="path-arrow">→</span><span class="lv-badge lv-high" style="font-size:11px">转化 CONVERT</span></div>
        <div class="journey-credits">${credits}</div>`;
      body.appendChild(div);
    }
    $('drawer-overlay').hidden = false;
    $('journey-drawer').hidden = false;
    state.drawerChannel = channelId;
  }
  function closeDrawer() {
    $('drawer-overlay').hidden = true;
    $('journey-drawer').hidden = true;
    state.drawerChannel = null;
  }
  window.__openDrawer = openDrawer;

  function exportCsv() {
    const attr = state.lastAttribution;
    const spInfo = state.lastSpendInfo;
    const header = ['渠道ID', '渠道名称', '时间窗口_天', '归因模型', '实际消耗', '归因收入', 'ROAS', '归因转化数', 'CPA', '功劳占比'];
    const lines = [header.join(',')];
    for (const cid of state.activeIds) {
      const b = attr.byCh[cid];
      const spend = spInfo.spendByCh[cid] || 0;
      const roas = spend > 0 ? b.revenue / spend : 0;
      const cpa = b.conversions > 0 ? spend / b.conversions : 0;
      const share = b.share !== undefined ? b.share : (attr.totalAttrRevenue > 0 ? b.credit : 0);
      lines.push([cid, `"${b.name}"`, state.days, state.model, spend.toFixed(2), b.revenue.toFixed(2), roas.toFixed(4), b.conversions.toFixed(2), cpa.toFixed(2), (share * 100).toFixed(2) + '%'].join(','));
    }
    const csv = '﻿' + lines.join('\r\n');
    window.__LAST_CSV__ = csv;
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `adpulse_attribution_${state.model}_${state.days}d.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast('已导出当前归因 CSV（' + attr.activeIds.length + ' 个启用渠道）');
    return csv;
  }

  let currentContext = null;
  function renderAll() {
    const attr = ENG.computeAttribution(DATA.touchpoint_journeys, CHANNELS, state.days, state.activeIds, state.model);
    state.lastAttribution = attr;
    const { spInfo } = renderAttribution(attr);
    state.lastSpendInfo = spInfo;
    currentContext = { attr, spInfo };
    renderSimulator(spInfo, attr);
    renderHeatmap();
    renderTrend();
    renderFatigue();
    document.querySelectorAll('#range-group .seg-btn').forEach((b) => b.classList.toggle('active', Number(b.dataset.days) === state.days));
    document.querySelectorAll('#model-tabs .model-tab').forEach((b) => b.classList.toggle('active', b.dataset.model === state.model));
  }

  // Bind static controls
  document.querySelectorAll('#range-group .seg-btn').forEach((b) => {
    b.addEventListener('click', () => { state.days = Number(b.dataset.days); renderAll(); });
  });
  document.querySelectorAll('#model-tabs .model-tab').forEach((b) => {
    b.addEventListener('click', () => { state.model = b.dataset.model; renderAll(); });
  });
  document.querySelectorAll('#heatmap-metric-group .seg-btn').forEach((b) => {
    b.addEventListener('click', () => {
      state.heatmapMetric = b.dataset.hmetric;
      document.querySelectorAll('#heatmap-metric-group .seg-btn').forEach((x) => x.classList.toggle('active', x === b));
      renderHeatmap();
    });
  });
  document.querySelectorAll('#trend-metric-group .seg-btn').forEach((b) => {
    b.addEventListener('click', () => {
      state.trendMetric = b.dataset.tmetric;
      document.querySelectorAll('#trend-metric-group .seg-btn').forEach((x) => x.classList.toggle('active', x === b));
      renderTrend();
    });
  });
  document.querySelectorAll('#fatigue-tabs .seg-btn').forEach((b) => {
    b.addEventListener('click', () => { state.fatigueTab = b.dataset.ftab; renderFatigue(); });
  });
  $('fatigue-channel-select').addEventListener('change', (e) => { state.fatigueChannel = e.target.value; renderFatigue(); });
  $('sim-reset-btn').addEventListener('click', () => {
    for (const k of Object.keys(state.deltas)) state.deltas[k] = 0;
    renderSimulator(currentContext.spInfo, currentContext.attr);
    toast('预算沙盘已重置为各渠道 0% 调整');
  });
  $('export-csv-btn').addEventListener('click', exportCsv);
  $('drawer-close-btn').addEventListener('click', closeDrawer);
  $('drawer-overlay').addEventListener('click', closeDrawer);
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeDrawer(); });

  renderChannelChips();
  renderAll();
})();
