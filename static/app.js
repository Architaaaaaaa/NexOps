const $ = id => document.getElementById(id);
const num = v => Math.round(v).toLocaleString('en-IN');
const rs = v => '₹' + num(v);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const F = {int: num, rs, score: v => Math.round(v) + '/100', pct1: v => v.toFixed(1) + '%', pct0: v => Math.round(v) + '%',
  mwh: v => (v / 1000).toFixed(1) + ' MWh', ton: v => v.toFixed(1) + ' t', kl: v => num(v / 1000) + ' kL'};
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const dark = () => document.documentElement.dataset.theme !== 'light';
const tariff = +document.body.dataset.tariff;
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const day = l => `${l.slice(8, 10)} ${MON[+l.slice(5, 7) - 1]}`;
const stamp = l => `${day(l)}, ${l.slice(11, 16)}`;
const midnights = (labels, W) => {
  const t = labels.map((l, i) => l.slice(11, 13) === '00' ? i : -1).filter(i => i >= 0);
  const k = Math.ceil(t.length / Math.max(Math.floor(W / 80), 1));
  return t.filter((_, i) => i % k === 0);
};
const META = {overview: ['Facility operations', 'Overview'], energy: ['Energy Agent', 'Energy intelligence'],
  maintenance: ['Maintenance Agent', 'Predictive maintenance'], occupancy: ['Occupancy Agent', 'Occupancy intelligence'],
  security: ['Security Agent', 'Security monitoring']};
const PART = {HVAC: '--blue', Lighting: '--amber', Equipment: '--violet', Other: '--teal'};
const STATUS = {Excellent: '--green', Good: '--blue', Warning: '--amber', Critical: '--coral'};
let D = null, tab = 'overview', busy = false, uid = 0, rt;

const tip = document.createElement('div');
tip.id = 'tip';
document.body.appendChild(tip);
function showTip(html, e) {
  tip.innerHTML = html;
  tip.style.opacity = 1;
  const w = tip.offsetWidth, h = tip.offsetHeight;
  let x = e.clientX + 16, y = e.clientY + 16;
  if (x + w > innerWidth - 8) x = e.clientX - w - 16;
  if (y + h > innerHeight - 8) y = e.clientY - h - 16;
  tip.style.transform = `translate(${x}px, ${y}px)`;
}
const hideTip = () => tip.style.opacity = 0;

function smooth(pts) {
  const n = pts.length;
  if (n < 3) return 'M' + pts.map(p => p.join(',')).join('L');
  const dx = [], m = [], t = [];
  for (let i = 0; i < n - 1; i++) { dx[i] = pts[i + 1][0] - pts[i][0] || 1e-6; m[i] = (pts[i + 1][1] - pts[i][1]) / dx[i]; }
  t[0] = m[0]; t[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) { t[i] = 0; t[i + 1] = 0; continue; }
    const a = t[i] / m[i], b = t[i + 1] / m[i], s = a * a + b * b;
    if (s > 9) { const k = 3 / Math.sqrt(s); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i]; }
  }
  let d = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 0; i < n - 1; i++) {
    const h = dx[i] / 3;
    d += `C${pts[i][0] + h},${pts[i][1] + t[i] * h} ${pts[i + 1][0] - h},${pts[i + 1][1] - t[i + 1] * h} ${pts[i + 1][0]},${pts[i + 1][1]}`;
  }
  return d;
}

const hexRgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const ramp = stops => t => {
  t = Math.min(Math.max(t, 0), 1) * (stops.length - 1);
  const i = Math.min(Math.floor(t), stops.length - 2), f = t - i, a = hexRgb(stops[i]), b = hexRgb(stops[i + 1]);
  return `rgb(${a.map((v, k) => Math.round(v + (b[k] - v) * f)).join(',')})`;
};
const warm = () => dark() ? ['#17233e', '#4a3b93', '#d4457a', '#ffb347'] : ['#eef1fb', '#b8a9f0', '#f08aa5', '#f6a623'];
const cool = () => dark() ? ['#17233e', '#1e4d8c', '#19b3b1', '#9bf5cf'] : ['#eef3fb', '#b9d3f7', '#5fd0c8', '#14966a'];

const legend = (series, marks) => `<div class="legend">${series.map(q => `<span><i style="background:${q.color}"></i>${q.name}</span>`).join('')}${marks ? `<span><i style="background:${css('--coral')}"></i>Anomaly</span>` : ''}</div>`;

function lineChart(id, o) {
  const el = $(id);
  if (!el) return;
  const W = Math.max(el.clientWidth, 280), H = o.height || 270, L = 48, R = 14, T = 14, B = 28, n = o.labels.length;
  const vals = o.series.flatMap(q => q.data).concat(o.band ? o.band.hi : []);
  const max = Math.max(...vals, 1) * 1.1, min = 0;
  const x = i => L + i / Math.max(n - 1, 1) * (W - L - R), y = v => T + (1 - (v - min) / (max - min)) * (H - T - B);
  const g = uid++, fy = o.yFmt || num;
  let s = `<svg width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><defs>`;
  o.series.forEach((q, k) => { if (q.area) s += `<linearGradient id="a${g}${k}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${q.color}" stop-opacity=".36"/><stop offset="1" stop-color="${q.color}" stop-opacity="0"/></linearGradient>`; });
  s += '</defs>';
  for (let k = 0; k <= 4; k++) {
    const v = min + (max - min) * k / 4;
    s += `<line class="gl" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${fy(v)}</text>`;
  }
  const cnt = Math.max(Math.floor(W / 100), 2);
  const ticks = o.ticks ? o.ticks(o.labels, W) : Array.from({length: cnt}, (_, k) => Math.round(k * (n - 1) / (cnt - 1)));
  ticks.forEach(i => s += `<text class="ax" x="${x(i)}" y="${H - 7}" text-anchor="middle">${(o.xFmt || (v => v))(o.labels[i])}</text>`);
  if (o.band) {
    const up = o.band.hi.map((v, i) => `${x(i)},${y(v)}`), dn = o.band.lo.map((v, i) => `${x(i)},${y(v)}`).reverse();
    s += `<polygon class="area" points="${up.join(' ')} ${dn.join(' ')}" fill="${o.band.color}" fill-opacity=".15"/>`;
  }
  o.series.forEach((q, k) => {
    const d = smooth(q.data.map((v, i) => [x(i), y(v)]));
    if (q.area) s += `<path class="area" d="${d}L${x(n - 1)},${y(min)}L${x(0)},${y(min)}Z" fill="url(#a${g}${k})"/>`;
    s += `<path class="ln${q.dash ? ' dash' : ''}" d="${d}" ${q.dash ? '' : 'pathLength="1"'} stroke="${q.color}" style="--c:${q.color}"/>`;
  });
  (o.marks || []).forEach(i => {
    const cx = x(i), cy = y(o.series[0].data[i]);
    s += `<circle class="pulse" cx="${cx}" cy="${cy}" r="4" fill="${css('--coral')}"/><circle cx="${cx}" cy="${cy}" r="4" fill="${css('--coral')}" stroke="${css('--panel')}" stroke-width="1.5"/>`;
  });
  s += `<line class="cross" y1="${T}" y2="${H - B}"/>` + o.series.map(q => `<circle class="hd" r="4.5" fill="${q.color}" stroke="${css('--panel')}" stroke-width="2"/>`).join('') + `<rect class="hit" x="${L}" y="0" width="${W - L - R}" height="${H}"/></svg>`;
  el.innerHTML = s + legend(o.series, o.marks && o.marks.length);
  const svg = el.querySelector('svg'), cross = svg.querySelector('.cross'), dots = svg.querySelectorAll('.hd'), hit = svg.querySelector('.hit');
  hit.onmousemove = e => {
    const r = svg.getBoundingClientRect(), i = Math.min(Math.max(Math.round((e.clientX - r.left - L) / (W - L - R) * (n - 1)), 0), n - 1);
    cross.style.opacity = 1; cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i));
    dots.forEach((d, k) => { d.style.opacity = 1; d.setAttribute('cx', x(i)); d.setAttribute('cy', y(o.series[k].data[i])); });
    showTip(`<b>${(o.tipTitle || (v => v))(o.labels[i])}</b>` + o.series.map(q => `<div class="tr"><i style="background:${q.color}"></i>${q.name}<b>${(o.tipFmt || fy)(q.data[i])}</b></div>`).join('') + (o.extra ? o.extra(i) : ''), e);
  };
  hit.onmouseleave = () => { cross.style.opacity = 0; dots.forEach(d => d.style.opacity = 0); hideTip(); };
}

function barChart(id, o) {
  const el = $(id);
  if (!el) return;
  const W = Math.max(el.clientWidth, 280), H = o.height || 240, L = 48, R = 8, T = 14, B = 28, n = o.data.length;
  const max = Math.max(...o.data, 1) * 1.12, y = v => T + (1 - v / max) * (H - T - B), bw = (W - L - R) / n, w = Math.max(bw * .64, 2);
  const avg = o.data.reduce((a, b) => a + b, 0) / n, g = uid++, hi = o.data.indexOf(Math.max(...o.data));
  let s = `<svg width="${W}" height="${H}"><defs><linearGradient id="b${g}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${o.color}"/><stop offset="1" stop-color="${o.color}" stop-opacity=".3"/></linearGradient></defs>`;
  for (let k = 0; k <= 4; k++) { const v = max * k / 4; s += `<line class="gl" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text class="ax" x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${num(v)}</text>`; }
  const step = Math.ceil(n / Math.max(Math.floor(W / 70), 2));
  o.data.forEach((v, i) => {
    const bx = L + i * bw + (bw - w) / 2;
    s += `<rect class="bar" data-i="${i}" x="${bx}" y="${y(v)}" width="${w}" height="${Math.max(y(0) - y(v), 0)}" rx="${Math.min(w / 2.2, 5)}" fill="url(#b${g})" style="animation-delay:${i * 14}ms"/>`;
    if (i % step === 0) s += `<text class="ax" x="${bx + w / 2}" y="${H - 7}" text-anchor="middle">${day(o.labels[i])}</text>`;
  });
  s += `<line class="avg" x1="${L}" x2="${W - R}" y1="${y(avg)}" y2="${y(avg)}"/><text class="ax" x="${W - R}" y="${y(avg) - 5}" text-anchor="end">avg ${num(avg)}</text></svg>`;
  el.innerHTML = s;
  const svg = el.querySelector('svg');
  svg.onmousemove = e => {
    const i = e.target.dataset && e.target.dataset.i;
    if (i === undefined) return hideTip();
    showTip(`<b>${day(o.labels[i])}</b><div class="tr"><i style="background:${o.color}"></i>${o.name}<b>${num(o.data[i])}${o.unit || ''}</b></div>`, e);
  };
  svg.onmouseleave = hideTip;
}

function donut(id, items, o = {}) {
  const el = $(id);
  if (!el) return;
  const r = 58, sw = 20, c = 2 * Math.PI * r, tot = items.reduce((a, b) => a + b.value, 0) || 1, g = uid++, gap = items.length > 1 ? 3 : 0;
  let acc = 0, arcs = '';
  items.forEach((it, i) => {
    const len = Math.max(it.value / tot * c - gap, .5);
    arcs += `<circle class="seg" data-i="${i}" cx="80" cy="80" r="${r}" fill="none" stroke="${it.color}" stroke-width="${sw}" stroke-dasharray="${len} ${c - len}" stroke-dashoffset="${-acc}" transform="rotate(-90 80 80)"/>`;
    acc += it.value / tot * c;
  });
  const svg = `<svg width="160" height="160" viewBox="0 0 160 160"><defs><mask id="m${g}"><circle class="sweep" cx="80" cy="80" r="${r}" fill="none" stroke="#fff" stroke-width="${sw + 8}" transform="rotate(-90 80 80)"/></mask></defs><circle cx="80" cy="80" r="${r}" fill="none" stroke="${css('--line')}" stroke-width="${sw}" opacity=".55"/><g mask="url(#m${g})">${arcs}</g><text class="dbig" x="80" y="82" text-anchor="middle">${o.center ?? ''}</text><text class="dsmall" x="80" y="99" text-anchor="middle">${o.label ?? ''}</text></svg>`;
  const list = o.legend === false ? '' : `<ul class="dleg">${items.map(it => `<li><i style="background:${it.color}"></i><span>${it.name}</span><b>${(o.fmt || num)(it.value)}</b>${o.pct === false ? '' : `<em>${Math.round(it.value / tot * 100)}%</em>`}</li>`).join('')}</ul>`;
  el.innerHTML = `<div class="donut">${svg}${list}</div>`;
  el.querySelectorAll('.seg').forEach(sg => {
    sg.onmousemove = e => { const it = items[sg.dataset.i]; showTip(`<b>${it.name}</b><div class="tr">${(o.fmt || num)(it.value)}<b>${Math.round(it.value / tot * 100)}%</b></div>`, e); };
    sg.onmouseleave = hideTip;
  });
}

function gauge(id, value) {
  const el = $(id), r = 100, cx = 130, cy = 120, len = Math.PI * r, g = uid++;
  const state = value >= 80 ? 'Healthy' : value >= 60 ? 'Needs attention' : 'Critical';
  const arc = `M${cx - r},${cy} A${r},${r} 0 0 1 ${cx + r},${cy}`;
  el.innerHTML = `<svg width="260" height="160" viewBox="0 0 260 160"><defs><linearGradient id="gg${g}" x1="0" x2="1"><stop offset="0" stop-color="${css('--coral')}"/><stop offset=".5" stop-color="${css('--amber')}"/><stop offset="1" stop-color="${css('--teal')}"/></linearGradient></defs><path d="${arc}" fill="none" stroke="${css('--line')}" stroke-width="17" stroke-linecap="round"/><path class="gfill" d="${arc}" fill="none" stroke="url(#gg${g})" stroke-width="17" stroke-linecap="round" style="stroke-dasharray:${len * value / 100} 400"/><text class="gbig" x="${cx}" y="${cy - 8}" text-anchor="middle">${value}</text><text class="gsub" x="${cx}" y="${cy + 14}" text-anchor="middle">${state}</text><text class="ax" x="${cx - r}" y="${cy + 30}" text-anchor="middle">0</text><text class="ax" x="${cx + r}" y="${cy + 30}" text-anchor="middle">100</text></svg>`;
}

function radar(id, scores) {
  const el = $(id), names = Object.keys(scores), n = names.length, cx = 130, cy = 118, R = 78, g = uid++;
  const ang = i => -Math.PI / 2 + i * 2 * Math.PI / n;
  const pt = (i, v) => [cx + Math.cos(ang(i)) * R * v / 100, cy + Math.sin(ang(i)) * R * v / 100];
  let s = `<svg width="260" height="236" viewBox="0 0 260 236"><defs><radialGradient id="rg${g}"><stop offset="0" stop-color="${css('--teal')}" stop-opacity=".55"/><stop offset="1" stop-color="${css('--blue')}" stop-opacity=".25"/></radialGradient></defs>`;
  [25, 50, 75, 100].forEach(v => s += `<polygon points="${names.map((_, i) => pt(i, v).join(',')).join(' ')}" fill="none" stroke="${css('--grid')}" stroke-width="1"/>`);
  names.forEach((_, i) => { const p = pt(i, 100); s += `<line x1="${cx}" y1="${cy}" x2="${p[0]}" y2="${p[1]}" stroke="${css('--grid')}"/>`; });
  const poly = names.map((k, i) => pt(i, scores[k]).join(',')).join(' ');
  s += `<g class="rpoly" style="transform-origin:${cx}px ${cy}px"><polygon points="${poly}" fill="url(#rg${g})" stroke="${css('--teal')}" stroke-width="2.2" stroke-linejoin="round"/>${names.map((k, i) => { const p = pt(i, scores[k]); return `<circle cx="${p[0]}" cy="${p[1]}" r="4.5" fill="${css('--teal')}" stroke="${css('--panel')}" stroke-width="2"/>`; }).join('')}</g>`;
  names.forEach((k, i) => {
    const p = pt(i, 124), c = Math.cos(ang(i)), a = c > .3 ? 'start' : c < -.3 ? 'end' : 'middle';
    s += `<text class="rl" x="${p[0]}" y="${p[1] - 2}" text-anchor="${a}">${k}</text><text class="rv" x="${p[0]}" y="${p[1] + 12}" text-anchor="${a}">${scores[k]}</text>`;
  });
  el.innerHTML = s + '</svg>';
}

function heatmap(id, rowLabels, cols, val, stops, tipFn, o = {}) {
  const el = $(id), vals = [];
  rowLabels.forEach((_, r) => { for (let c = 0; c < cols; c++) { const v = val(r, c); if (v != null) vals.push(v); } });
  const lo = Math.min(...vals), hi = Math.max(...vals), sc = ramp(stops), lw = o.labelW || 46;
  let s = `<div class="hm" style="grid-template-columns:${lw}px repeat(${cols},minmax(0,1fr))"><span></span>${Array.from({length: cols}, (_, c) => `<span class="hh">${c % 3 === 0 ? c : ''}</span>`).join('')}`;
  rowLabels.forEach((name, r) => {
    s += `<span class="hl">${name}</span>`;
    for (let c = 0; c < cols; c++) { const v = val(r, c); s += `<div class="hc" data-r="${r}" data-c="${c}" style="background:${v == null ? 'transparent' : sc((v - lo) / (hi - lo || 1))}"></div>`; }
  });
  s += `</div><div class="scale"><span>${o.fmt ? o.fmt(lo) : num(lo)}</span><i style="background:linear-gradient(90deg,${stops.join(',')})"></i><span>${o.fmt ? o.fmt(hi) : num(hi)}</span></div>`;
  el.innerHTML = s;
  el.querySelectorAll('.hc').forEach(cell => {
    cell.onmousemove = e => { const r = +cell.dataset.r, c = +cell.dataset.c, v = val(r, c); if (v != null) showTip(tipFn(rowLabels[r], c, v), e); };
    cell.onmouseleave = hideTip;
  });
}

function spark(data, color, w = 96, h = 34) {
  const mn = Math.min(...data), mx = Math.max(...data), g = uid++;
  const pts = data.map((v, i) => [i / Math.max(data.length - 1, 1) * (w - 2) + 1, h - 4 - (v - mn) / (mx - mn || 1) * (h - 10)]);
  const d = smooth(pts);
  return `<svg class="spark" width="${w}" height="${h}"><defs><linearGradient id="s${g}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${color}" stop-opacity=".38"/><stop offset="1" stop-color="${color}" stop-opacity="0"/></linearGradient></defs><path d="${d}L${w - 1},${h}L1,${h}Z" fill="url(#s${g})"/><path d="${d}" fill="none" stroke="${color}" stroke-width="1.8" stroke-linecap="round"/></svg>`;
}

const meter = (p, c) => `<div class="meter"><i style="width:${Math.min(Math.max(p, 0), 100)}%;background:${c}"></i></div>`;
const pill = (t, k) => `<span class="pill ${k || t}">${t}</span>`;
const empty = t => `<p class="pad">${t}</p>`;
const table = (head, rows) => `<table class="t"><thead><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
const alertTable = list => list.length ? table(['Time', 'Severity', 'Alert'], list.map(a => [`<span class="mono">${a.created_at.slice(5, 16)}</span>`, pill(a.severity), esc(a.message)])) : empty('No alerts.');

function countUp(root) {
  root.querySelectorAll('[data-v]').forEach(b => {
    const to = +b.dataset.v, f = F[b.dataset.f], t0 = performance.now();
    const tick = t => { const p = Math.min((t - t0) / 900, 1); b.textContent = f(to * (1 - Math.pow(1 - p, 3))); if (p < 1) requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  });
}
function kpis(id, list) {
  $(id).innerHTML = list.map(k => `<div class="kpi"><span class="kl">${k.label}</span><b data-v="${k.value}" data-f="${k.f || 'int'}">${F[k.f || 'int'](k.value)}</b><small>${k.sub || ''}</small>${k.spark ? `<div class="ks">${spark(k.spark, k.color || css('--teal'))}</div>` : ''}</div>`).join('');
  countUp($(id));
}
function gate(id, data) {
  const s = $(id), e = s.querySelector('.empty'), b = s.querySelector('.body');
  if (e) { e.hidden = !!data; e.textContent = 'No data for this facility yet. Upload a CSV on the Energy tab or reset the demo data.'; }
  if (b) b.hidden = !data;
  return !!data;
}

function renderOverview() {
  const o = D.overview, m = D.maintenance, s = D.security;
  kpis('okpis', [
    {label: 'Priority actions', value: o.actions.length, sub: 'across all agents'},
    {label: 'High severity alerts', value: o.alert_counts.High || 0, sub: `${o.alert_counts.Medium || 0} medium, ${o.alert_counts.Low || 0} low`},
    {label: 'Assets at risk', value: m ? m.kpi.predicted_failures : 0, sub: 'failure risk above 50%'},
    {label: 'Incidents, 7 days', value: s ? s.kpi.last_week : 0, sub: s ? `${s.kpi.high} high severity in 30 days` : ''}]);
  gauge('health', o.health);
  radar('radar', o.scores);
  $('engineFull').textContent = o.engine;
  $('pipe').innerHTML = o.log.map(a => `<li><span class="ck"><svg viewBox="0 0 24 24"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg></span><div><b>${a.agent} agent</b><small>completed in ${a.seconds}s</small></div></li>`).join('');
  $('actions').innerHTML = o.actions.length ? table(['Priority', 'Agent', 'Action'], o.actions.map(a => [pill(a.priority), a.agent, esc(a.action)])) : empty('No actions.');
  $('feed').innerHTML = o.alerts.length ? table(['Severity', 'Agent', 'Alert'], o.alerts.map(a => [pill(a.severity), a.agent, `${esc(a.message)}<span class="sub mono">${a.time.slice(0, 16)}</span>`])) : empty('No alerts.');
  $('report').href = '/api/report/' + $('facility').value;
  $('engine').textContent = o.engine.startsWith('LangGraph') ? 'LangGraph' : 'Sequential';
}

function renderEnergy() {
  const e = D.energy;
  if (!gate('energy', e)) return;
  const k = e.kpi, l = e.live, t = e.trend;
  $('live').classList.toggle('bad', l.anomaly);
  $('liveState').textContent = l.anomaly ? 'Anomaly in latest reading' : 'Latest reading normal';
  $('liveTime').textContent = l.time.slice(0, 16);
  $('liveKwh').textContent = num(l.kwh) + ' kWh';
  $('liveWater').textContent = num(l.water) + ' L';
  $('liveTemp').textContent = l.temp === null ? '-' : l.temp.toFixed(1) + ' °C';
  $('liveOcc').textContent = l.occupancy === null ? '-' : num(l.occupancy);
  kpis('ekpis', [
    {label: 'Energy, 30 days', value: k.total_kwh, f: 'mwh', sub: 'electricity consumed', spark: e.daily.map(r => r[1]), color: css('--blue')},
    {label: 'Energy cost', value: k.cost, f: 'rs', sub: `at ₹${tariff} per kWh`},
    {label: 'Potential savings', value: k.savings, f: 'rs', sub: `${k.co2_cut_pct.toFixed(1)}% less carbon possible`},
    {label: 'Efficiency score', value: k.efficiency, f: 'pct1', sub: 'share of energy not avoidable'},
    {label: 'Carbon emissions', value: k.co2_t, f: 'ton', sub: 'CO₂, last 30 days'},
    {label: 'Water used', value: k.water_l, f: 'kl', sub: 'last 30 days', spark: e.daily.map(r => r[2]), color: css('--cyan')}]);
  $('trendSub').textContent = `Last 7 days, hourly. ${k.anomalies} anomalous hours in 30 days.`;
  lineChart('trend', {labels: t.map(r => r[0]), height: 290, ticks: midnights, xFmt: day, tipTitle: stamp, tipFmt: v => num(v) + ' kWh',
    series: [{name: 'Actual', color: css('--teal'), area: true, data: t.map(r => r[1])}, {name: 'Expected', color: css('--muted'), dash: true, data: t.map(r => r[2])}],
    marks: t.flatMap((r, i) => r[3] ? [i] : []), extra: i => t[i][3] ? '<div class="tr bad">Flagged as anomaly</div>' : ''});
  const parts = Object.entries(e.distribution), tot = parts.reduce((a, p) => a + p[1], 0);
  donut('dist', parts.map(([n, v]) => ({name: n, value: v, color: css(PART[n] || '--teal')})), {center: (tot / 1000).toFixed(1), label: 'MWh', fmt: v => (v / 1000).toFixed(1)});
  barChart('elec', {labels: e.daily.map(r => r[0]), data: e.daily.map(r => r[1]), color: css('--blue'), name: 'Electricity', unit: ' kWh'});
  $('waterSub').textContent = `Litres per day, ${F.kl(k.water_l)} in total`;
  barChart('water', {labels: e.daily.map(r => r[0]), data: e.daily.map(r => r[2]), color: css('--cyan'), name: 'Water', unit: ' L'});
  const cell = Object.fromEntries(e.heatmap.map(r => [r[0] + '-' + r[1], r[2]]));
  heatmap('heat', DAYS, 24, (r, c) => cell[r + '-' + c], warm(), (n, c, v) => `<b>${n}, ${String(c).padStart(2, '0')}:00</b><div class="tr">Average load<b>${num(v)} kWh</b></div>`, {fmt: v => num(v) + ' kWh'});
  const f = e.forecast, band = (f.mape ?? 8) / 100, fh = f.hourly.map(r => r[1]);
  $('fcinfo').innerHTML = `Expected ${num(f.total_kwh)} kWh (${rs(f.total_kwh * tariff)}), peak ${num(f.peak_kw)} kW on ${stamp(f.peak_at)}` + (f.mape === null ? '' : `. Backtest error ${f.mape.toFixed(1)}%`);
  lineChart('forecast', {labels: f.hourly.map(r => r[0]), height: 250, ticks: midnights, xFmt: day, tipTitle: stamp, tipFmt: v => num(v) + ' kWh',
    series: [{name: 'Forecast', color: css('--violet'), area: true, data: fh}], band: {color: css('--violet'), hi: fh.map(v => v * (1 + band)), lo: fh.map(v => v * (1 - band))}});
  const h = e.hvac;
  $('hvac').innerHTML = h ? '<div id="hvring" class="chart center"></div>' + [['Status', pill(h.status)], ['kWh per cooling unit', h.intensity.toFixed(2)], ['Change vs previous 4 weeks', (h.change_pct > 0 ? '+' : '') + h.change_pct.toFixed(1) + '%']].map(r => `<div class="stat"><span>${r[0]}</span><b>${r[1]}</b></div>`).join('') : empty('Needs HVAC and temperature data.');
  if (h) donut('hvring', [{name: 'HVAC', value: h.share_pct, color: css('--blue')}, {name: 'Other loads', value: 100 - h.share_pct, color: css('--line')}], {center: Math.round(h.share_pct) + '%', label: 'of electricity', legend: false});
  const mx = Math.max(...e.recommendations.map(r => r.saving), 1);
  $('recs').innerHTML = e.recommendations.length ? e.recommendations.map(r => `<div class="rec"><div>${pill(r.priority)}</div><div><b>${esc(r.title)}</b><p>${esc(r.action)}</p></div><div class="rv"><b>${rs(r.saving)}</b><small>${num(r.kwh)} kWh · ${num(r.co2)} kg CO₂${r.water_l ? ' · ' + num(r.water_l) + ' L' : ''}</small>${meter(r.saving / mx * 100, css('--teal'))}</div></div>`).join('') : empty('No recommendations right now.');
  $('lighting').innerHTML = e.lighting.length ? table(['Hour', 'Occupancy', 'Light level', 'kWh now → target'], e.lighting.map(r => [`<span class="mono">${String(r.hour).padStart(2, '0')}:00</span>`, r.occupancy_pct + '%', `<div class="cellm"><b>${r.level}%</b>${meter(r.level, css('--amber'))}</div>`, `${r.current_kwh} → ${r.target_kwh}`])) : empty('Needs lighting and occupancy data.');
  $('ealerts').innerHTML = alertTable(e.alerts);
  const v = e.evaluation;
  if (v) {
    donut('evalRing', [{name: 'Correct', value: v.accuracy * 100, color: css('--green')}, {name: 'Wrong', value: 100 - v.accuracy * 100, color: css('--line')}], {center: (v.accuracy * 100).toFixed(1) + '%', label: 'accuracy', legend: false});
    $('evalRest').innerHTML = `<div class="mets"><div><b>${(v.precision * 100).toFixed(1)}%</b><span>Precision</span></div><div><b>${(v.recall * 100).toFixed(1)}%</b><span>Recall</span></div><div><b>${v.f1.toFixed(2)}</b><span>F1</span></div></div><div class="cm"><span></span><span>Flagged</span><span>Not flagged</span><span>Real fault</span><b class="ok">${v.tp}</b><b class="no">${v.fn}</b><span>Normal</span><b class="no">${v.fp}</b><b class="ok">${num(v.tn)}</b></div><p class="note" style="margin-top:12px">Target 85%. Flagging nothing would score ${(v.baseline_accuracy * 100).toFixed(1)}%, so precision and recall matter.</p>`;
  } else {
    $('evalRing').innerHTML = '';
    $('evalRest').innerHTML = empty('No ground-truth labels for this data, so accuracy cannot be measured.');
  }
  $('log').innerHTML = e.log.map(x => `<li>${esc(x)}</li>`).join('');
}

function renderMaintenance() {
  const m = D.maintenance;
  if (!gate('maintenance', m)) return;
  const k = m.kpi;
  kpis('mkpis', [{label: 'Assets monitored', value: k.monitored, sub: 'with sensor data'}, {label: 'Average health', value: k.average_health, f: 'score', sub: 'across all assets'},
    {label: 'Predicted failures', value: k.predicted_failures, sub: 'risk above 50%, next 14 days'}, {label: 'Open work orders', value: k.open_orders, sub: 'scheduled for service'}]);
  $('assets').innerHTML = table(['Asset', 'Health', 'Status', '14-day trend', 'Failure risk', 'Days to failure', 'Next service', 'Vibration', 'Temp'],
    m.assets.map(a => [`<b>${esc(a.name)}</b><span class="sub">${a.age} yrs old</span>`,
      `<div class="cellm"><b>${a.health}</b>${meter(a.health, css(STATUS[a.status]))}</div>`, pill(a.status), spark(a.trend, css(STATUS[a.status]), 84, 28),
      `<div class="cellm"><b>${a.risk}%</b>${meter(a.risk, a.risk > 50 ? css('--coral') : css('--teal'))}</div>`, a.days_left ?? '-',
      `<span class="mono">${a.next_service}</span>`, a.vibration.toFixed(1) + ' mm/s', a.temperature.toFixed(0) + ' °C']));
  donut('mdist', Object.entries(m.distribution).map(([n, v]) => ({name: n, value: v, color: css(STATUS[n])})), {center: k.monitored, label: 'assets', pct: false});
  const life = [...m.assets].sort((a, b) => b.life_used - a.life_used);
  $('life').innerHTML = life.map(a => `<div class="sbar" style="grid-template-columns:170px 1fr 120px"><span>${esc(a.name)}</span>${meter(a.life_used, a.life_used >= 80 ? css('--coral') : a.life_used >= 60 ? css('--amber') : css('--teal'))}<b>${a.life_used}% · ${a.age} yrs</b></div>`).join('');
  $('orders').innerHTML = m.work_orders.length ? table(['Asset', 'Issue', 'Due', 'Priority', 'Status', ''], m.work_orders.map(w => [`<b>${esc(w.asset_name)}</b>`, w.issue_type, `<span class="mono">${w.maintenance_date}</span>`, pill(w.priority), pill(w.status),
    w.status === 'Open' ? `<button class="btn sm" onclick="closeOrder(${w.maintenance_id})">Mark done</button>` : ''])) : empty('No work orders.');
  $('malerts').innerHTML = alertTable(m.alerts);
}

function renderOccupancy() {
  const p = D.occupancy;
  if (!gate('occupancy', p)) return;
  const k = p.kpi;
  kpis('pkpis', [{label: 'People now', value: k.people_now, sub: 'across all zones'}, {label: 'Occupancy rate', value: k.occupancy_rate, f: 'pct0', sub: 'working hours, 30 days'},
    {label: 'Overcrowding hours', value: k.overcrowding, sub: 'zone-hours at 90% or more'}, {label: 'Forecast accuracy', value: k.forecast_accuracy, f: 'pct1', sub: '7-day holdout, target 80%'},
    {label: 'Forecast peak', value: k.peak_forecast, sub: 'people, next 7 days'}]);
  $('zones').innerHTML = p.zones.map(z => {
    const c = z.peak >= 85 ? '--amber' : z.average < 40 ? '--blue' : '--teal';
    return `<div class="zrow"><div class="zn"><b>${z.zone}</b><small>${z.now} of ${z.capacity} now</small></div><div class="zbar"><i style="width:${z.average}%;background:${css(c)}"></i><u style="left:${Math.min(z.peak, 100)}%"></u></div><div class="zv"><b>${z.average}%</b><small>peak ${z.peak}%</small></div></div>`;
  }).join('') + '<p class="note" style="margin-top:10px">Bar is average use. The marker is the 95th percentile.</p>';
  const names = p.zones.map(z => z.zone), cell = Object.fromEntries(p.heatmap.map(r => [r[0] + '|' + r[1], r[2]]));
  heatmap('pheat', names, 24, (r, c) => cell[names[r] + '|' + c], cool(), (n, c, v) => `<b>${n}, ${String(c).padStart(2, '0')}:00</b><div class="tr">Average use<b>${v}%</b></div>`, {labelW: 96, fmt: v => v + '%'});
  $('pfcinfo').textContent = `Peak of about ${num(k.peak_forecast)} people. Accuracy ${k.forecast_accuracy}% on the last 7 days.`;
  const pf = p.forecast.map(r => r[1]);
  lineChart('pforecast', {labels: p.forecast.map(r => r[0]), height: 250, ticks: midnights, xFmt: day, tipTitle: stamp, tipFmt: v => num(v) + ' people',
    series: [{name: 'Predicted people', color: css('--cyan'), area: true, data: pf}]});
  $('advice').innerHTML = p.advice.map(a => `<li>${esc(a)}</li>`).join('');
  $('palerts').innerHTML = alertTable(p.alerts);
}

function renderSecurity() {
  const s = D.security;
  if (!gate('security', s)) return;
  const k = s.kpi;
  kpis('skpis', [{label: 'Access events', value: k.access_events, sub: 'last 30 days'}, {label: 'Denied attempts', value: k.denied, sub: 'last 30 days'},
    {label: 'Incidents', value: k.incidents, sub: `${k.high} high severity`}, {label: 'Last 7 days', value: k.last_week, sub: 'incidents'}, {label: 'Visitors', value: k.visitors, sub: 'unique IDs'}]);
  $('events').innerHTML = table(['Time', 'Severity', 'Type', 'Zone', 'Person', 'Detail'], s.events.map(e => [`<span class="mono">${e.timestamp.slice(5, 16)}</span>`, pill(e.severity), `<b>${esc(e.event_type)}</b>`, e.zone, `<span class="mono">${esc(e.person)}</span>`, esc(e.detail)]));
  const mx = Math.max(...s.summary.map(r => r[1]), 1);
  $('summary').innerHTML = s.summary.map(r => `<div class="sbar" style="grid-template-columns:130px 1fr 28px"><span>${esc(r[0])}</span>${meter(r[1] / mx * 100, css('--violet'))}<b>${r[1]}</b></div>`).join('');
  $('visitors').innerHTML = table(['Time', 'Visitor', 'Zone', 'Result'], s.visitors.map(v => [`<span class="mono">${v.timestamp.slice(5, 16)}</span>`, `<span class="mono">${v.person}</span>`, v.zone, pill(v.result)]));
}

const RENDER = {overview: renderOverview, energy: renderEnergy, maintenance: renderMaintenance, occupancy: renderOccupancy, security: renderSecurity};
function paint() {
  if (!D) return;
  RENDER[tab]();
  $(tab).querySelectorAll('.card,.kpi').forEach((c, i) => c.style.setProperty('--i', Math.min(i, 14)));
}
function show(t) {
  tab = t;
  document.querySelectorAll('.tab').forEach(s => s.hidden = s.id !== t);
  document.querySelectorAll('#tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === t));
  $('eyebrow').textContent = META[t][0];
  $('title').textContent = META[t][1];
  hideTip();
  paint();
}

async function api(url, opts) {
  const r = await fetch(url, opts), j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
async function task(text, fn) {
  if (busy) return;
  busy = true;
  $('msg').textContent = text;
  try { $('msg').textContent = (await fn()) || ''; }
  catch (e) { $('msg').textContent = 'Error: ' + e.message; }
  busy = false;
}
async function load() { D = await api('/api/facility/' + $('facility').value); paint(); }
async function loadFacilities() {
  const keep = $('facility').value, list = await api('/api/facilities');
  $('facility').innerHTML = list.map(f => `<option value="${f.facility_id}">${esc(f.facility_name)} · ${esc(f.facility_type)}</option>`).join('');
  if (list.some(f => String(f.facility_id) === keep)) $('facility').value = keep;
}
const step = fault => task('Reading sensors...', async () => { await api(`/api/simulate/${$('facility').value}${fault ? '?fault=1' : ''}`, {method: 'POST'}); await load(); });
const closeOrder = id => task('Updating work order...', async () => { await api('/api/workorder/' + id, {method: 'POST'}); await load(); });

document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => show(b.dataset.tab));
$('facility').onchange = () => task('Running agents...', load);
$('tick').onclick = () => step(false);
$('fault').onclick = () => step(true);
setInterval(() => { if ($('auto').checked) step(Math.random() < .08); }, 6000);
$('upload').onsubmit = e => { e.preventDefault(); task('Uploading...', async () => { const r = await api('/api/upload', {method: 'POST', body: new FormData(e.target)}); await loadFacilities(); await load(); return `Added ${r.inserted} rows, rejected ${r.rejected}.`; }); };
$('reset').onclick = () => task('Resetting...', async () => { await api('/api/reset', {method: 'POST'}); await loadFacilities(); await load(); return 'Demo data restored.'; });
$('search').onsubmit = e => {
  e.preventDefault();
  task('Searching...', async () => {
    const r = await api(`/api/investigate/${$('facility').value}?person=${encodeURIComponent($('person').value)}`);
    $('history').innerHTML = r.length ? table(['Time', 'Zone', 'Result', 'Role', 'Source'], r.map(x => [`<span class="mono">${x.timestamp.slice(5, 16)}</span>`, x.zone, pill(x.result), x.role, x.source])) : empty('No records for that ID.');
  });
};
$('theme').onclick = () => {
  const t = dark() ? 'light' : 'dark';
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem('theme', t); } catch (e) {}
  paint();
};
window.addEventListener('resize', () => { clearTimeout(rt); rt = setTimeout(paint, 160); });
try { const t = localStorage.getItem('theme'); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
task('Running agents...', async () => { await loadFacilities(); await load(); });
