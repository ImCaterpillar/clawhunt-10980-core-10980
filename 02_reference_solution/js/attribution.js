/* AdPulse attribution & simulator engine — pure functions, shared by browser UI and Node verifier. */
(function (root) {
  'use strict';

  const GAMMA = {
    ocean: 0.88,
    tencent: 0.90,
    xiaohongshu: 0.92,
    baidu: 0.80,
    google: 0.86,
    meta: 0.85,
  };

  const MODELS = ['last_click', 'linear', 'time_decay', 'markov'];
  const CONVERSION_UNIT = 60;
  const MODEL_LABELS = {
    last_click: '末次点击',
    linear: '线性分摊',
    time_decay: '时间衰减(7d)',
    markov: 'Markov 移除效应',
  };

  function filterJourneys(journeys, days, activeSet) {
    const out = [];
    const maxHours = days * 24;
    for (const j of journeys) {
      if (!j.touches.length) continue;
      const lastTouch = j.touches[j.touches.length - 1];
      if (lastTouch.hours_ago > maxHours) continue;
      const touches = j.touches.filter((t) => activeSet.has(t.ch));
      if (!touches.length) continue;
      out.push({ ...j, touches });
    }
    return out;
  }

  function markovChannelRemoval(journeys, activeIds) {
    const states = ['START', ...activeIds, 'CONVERT', 'NULL'];
    const idx = Object.fromEntries(states.map((s, i) => [s, i]));
    const n = states.length;
    const counts = Array.from({ length: n }, () => new Float64Array(n));
    for (const j of journeys) {
      const seq = ['START', ...j.touches.map((t) => t.ch), j.converted ? 'CONVERT' : 'NULL'];
      for (let i = 0; i < seq.length - 1; i++) {
        const a = idx[seq[i]], b = idx[seq[i + 1]];
        if (a !== undefined && b !== undefined) counts[a][b] += 1;
      }
    }
    // Non-renormalized node removal per brief: P_red(u,NULL) = P(u,NULL) + P(u,c), other edges unchanged.
    function buildRemovalMatrix(removeId) {
      const T = Array.from({ length: n }, () => new Float64Array(n));
      for (let u = 0; u < n - 2; u++) {
        let baseDenom = 0;
        for (let v = 0; v < n; v++) baseDenom += counts[u][v];
        if (baseDenom === 0) {
          T[u][idx['NULL']] = 1.0;
          continue;
        }
        for (let v = 0; v < n; v++) {
          if (states[v] === removeId) continue;
          T[u][v] = counts[u][v] / baseDenom;
        }
        T[u][idx['NULL']] += (counts[u][idx[removeId]] || 0) / baseDenom;
      }
      T[idx['CONVERT']][idx['CONVERT']] = 1.0;
      T[idx['NULL']][idx['NULL']] = 1.0;
      return T;
    }
    function solveProb(T) {
      const sIdx = idx['START'], cIdx = idx['CONVERT'];
      let p = new Float64Array(n);
      p[sIdx] = 1.0;
      for (let iter = 0; iter < 10000; iter++) {
        const next = new Float64Array(n);
        for (let u = 0; u < n; u++) {
          if (u === cIdx) { next[cIdx] += p[u]; continue; }
          if (u === idx['NULL']) continue;
          for (let v = 0; v < n; v++) {
            if (T[u][v] > 0) next[v] += p[u] * T[u][v];
          }
        }
        let maxDiff = 0;
        for (let i = 0; i < n; i++) maxDiff = Math.max(maxDiff, Math.abs(next[i] - p[i]));
        p = next;
        if (maxDiff < 1e-12) break;
      }
      return p[cIdx];
    }

    const baseP = solveProb(buildRemovalMatrix(null));
    const removal = {};
    for (const cid of activeIds) {
      const pRed = solveProb(buildRemovalMatrix(cid));
      removal[cid] = Math.max(0, baseP > 0 ? 1 - pRed / baseP : 0);
    }
    return { baseProb: baseP, removal };
  }

  function computeAttribution(rawJourneys, channels, days, activeIds, model) {
    const activeSet = new Set(activeIds);
    const journeys = filterJourneys(rawJourneys, days, activeSet);
    const channelMap = Object.fromEntries(channels.map((c) => [c.id, c]));
    const convJourneys = journeys.filter((j) => j.converted);
    const totalAttrRevenue = convJourneys.reduce((s, j) => s + j.revenue, 0);

    const byCh = {};
    for (const cid of activeIds) {
      byCh[cid] = { channel: cid, name: channelMap[cid] ? channelMap[cid].name : cid, color: channelMap[cid] ? channelMap[cid].color : '#fff', credit: 0, revenue: 0, conversions: 0, touchCount: 0, avgFreqAssist: 0 };
    }

    if (model === 'markov') {
      const { baseProb, removal } = markovChannelRemoval(journeys, activeIds);
      let sumRem = 0;
      for (const cid of activeIds) sumRem += removal[cid];
      for (const cid of activeIds) {
        const share = sumRem > 0 ? removal[cid] / sumRem : 1 / activeIds.length;
        byCh[cid].credit = share;
        byCh[cid].revenue = totalAttrRevenue * share;
        byCh[cid].conversions = convJourneys.length * CONVERSION_UNIT * share;
      }
      for (const j of journeys) for (const t of j.touches) if (byCh[t.ch]) byCh[t.ch].touchCount++;
      return { model, days, activeIds: [...activeIds], journeys, convJourneys, totalAttrRevenue, byCh, baseProb, removal };
    }

    for (const j of convJourneys) {
      const ts = j.touches;
      const weights = new Array(ts.length).fill(0);
      if (model === 'last_click') {
        weights[ts.length - 1] = 1;
      } else if (model === 'linear') {
        for (let i = 0; i < ts.length; i++) weights[i] = 1 / ts.length;
      } else if (model === 'time_decay') {
        const raw = ts.map((t) => Math.pow(0.5, Math.max(0, t.hours_ago - j.conv_hours_ago) / (7 * 24)));
        const s = raw.reduce((a, b) => a + b, 0);
        for (let i = 0; i < raw.length; i++) weights[i] = raw[i] / s;
      }
      for (let i = 0; i < ts.length; i++) {
        const b = byCh[ts[i].ch];
        if (b) {
          b.credit += weights[i];
          b.revenue += weights[i] * j.revenue;
          b.conversions += weights[i] * CONVERSION_UNIT;
        }
      }
    }
    for (const j of journeys) for (const t of j.touches) if (byCh[t.ch]) byCh[t.ch].touchCount++;
    let sumCredit = 0;
    for (const cid of activeIds) sumCredit += byCh[cid].credit;
    for (const cid of activeIds) {
      byCh[cid].share = sumCredit > 0 ? byCh[cid].credit / sumCredit : 0;
    }
    return { model, days, activeIds: [...activeIds], journeys, convJourneys, totalAttrRevenue, byCh, baseProb: null, removal: null };
  }

  function computeSpend(channels, daily, days, activeIds) {
    const activeSet = new Set(activeIds);
    const spendByCh = {};
    for (const c of channels) spendByCh[c.id] = 0;
    let prevTotalSpend = 0, curTotalSpend = 0;
    for (const r of daily) {
      if (!activeSet.has(r.channel)) continue;
      if (r.day_ago < days) {
        spendByCh[r.channel] += r.spend;
        curTotalSpend += r.spend;
      } else if (r.day_ago < days * 2) {
        prevTotalSpend += r.spend;
      }
    }
    let totalSpend = 0;
    for (const cid of activeIds) totalSpend += spendByCh[cid] || 0;
    return { spendByCh, totalSpend, prevTotalSpend };
  }

  function simulateBudget(channels, activeIds, spendByCh, baseRevenueByCh, deltas) {
    const rawB = {};
    let sumRaw = 0;
    for (const cid of activeIds) {
      const b = (spendByCh[cid] || 0) * (1 + (deltas[cid] || 0));
      rawB[cid] = b;
      sumRaw += b;
    }
    const totalBudget = Object.keys(spendByCh).reduce((s, k) => activeIds.includes(k) ? s + spendByCh[k] : s, 0);
    let predictedRevenue = 0, baseRevenue = 0;
    const rows = [];
    for (const cid of activeIds) {
      const B = spendByCh[cid] || 0;
      const newB = totalBudget > 0 ? totalBudget * (rawB[cid] / sumRaw) : 0;
      const r = B > 0 ? newB / B : 1;
      const g = GAMMA[cid] || 0.85;
      const baseRev = baseRevenueByCh[cid] || 0;
      const predRev = baseRev * Math.pow(r, g);
      baseRevenue += baseRev;
      predictedRevenue += predRev;
      rows.push({ channel: cid, baseBudget: B, newBudget: newB, ratio: r, gamma: g, baseRevenue: baseRev, predictedRevenue: predRev, marginalRoas: baseRev * g * Math.pow(r, g - 1) / (B || 1) });
    }
    return {
      rows,
      totalBudget,
      baseRevenue,
      predictedRevenue,
      incrementalRevenue: predictedRevenue - baseRevenue,
      predictedRoas: totalBudget > 0 ? predictedRevenue / totalBudget : 0,
      baseRoas: totalBudget > 0 ? baseRevenue / totalBudget : 0,
    };
  }

  const api = { GAMMA, MODELS, MODEL_LABELS, filterJourneys, computeAttribution, computeSpend, simulateBudget };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  root.AttributionEngine = api;
})(typeof window !== 'undefined' ? window : globalThis);
