const MONTHS = DATA.months.map((m, i) => {
  const y = DATA.startYear + (m < 10 ? 1 : 0);
  return { name: m + ' 月', y, m, days: new Date(y, m, 0).getDate(), normal: DATA.normals[i] };
});
const DAILY = DATA.daily;
const EVENTS = DATA.events.map(event => {
  const [year, month, day] = event.startDate.split('-').map(Number);
  const [endYear, endMonth, endDay] = event.endDate.split('-').map(Number);
  const start = Date.UTC(year, month - 1, day);
  return {
    ...event,
    index: (start - Date.UTC(DATA.startYear, 9, 1)) / 86400000,
    duration: (Date.UTC(endYear, endMonth - 1, endDay) - start) / 86400000 + 1,
  };
});
const LAST = DAILY.length - 1;
const HAS_WINTER = LAST >= 0;

const days = [];
let accN = 0;
MONTHS.forEach((mo, mi) => {
  for (let d = 1; d <= mo.days; d++) days.push({ mi, d, normal: accN + mo.normal * d / mo.days });
  accN += mo.normal;
});
let accW = 0;
days.forEach((p, i) => { if (i <= LAST) { accW += DAILY[i]; p.winter = accW; } });
const TOTAL = days.length, NORMAL_TOTAL = accN;
const YMAX = Math.max(500, Math.ceil(Math.max(NORMAL_TOTAL, accW) / 100) * 100);

const NS = 'http://www.w3.org/2000/svg';
const $ = id => document.getElementById(id);
const svg = $('chart'), plot = $('plot'), tip = $('tip'), slider = $('day'), eventCard = $('eventCard');
const md = p => MONTHS[p.mi].m + '/' + String(p.d).padStart(2, '0');
const ymd = p => MONTHS[p.mi].y + '/' + String(MONTHS[p.mi].m).padStart(2, '0') + '/' + String(p.d).padStart(2, '0');

if (HAS_WINTER) {
  const p = days[LAST], diff = Math.round(p.winter - p.normal);
  const versus = diff > 0 ? '平年より ' + diff + ' cm 多い' : diff < 0 ? '平年より ' + -diff + ' cm 少ない' : '平年と等しい';
  $('lead').textContent = ymd(p) + ' までの今冬の累計降雪量は ' + p.winter + ' cm で、' + versus;
  svg.setAttribute('aria-label', '札幌の累計降雪量の折れ線グラフ。今冬は ' + ymd(p) + ' までで ' + p.winter + ' cm、同じ日までの平年は約 '
    + Math.round(p.normal) + ' cm、平年のひと冬の合計は ' + NORMAL_TOTAL + ' cm');
  slider.max = LAST;
  slider.value = LAST;
} else {
  $('lead').textContent = '今冬の観測値はまだ取り込まれていない。平年はひと冬で ' + NORMAL_TOTAL + ' cm 降る。';
  svg.setAttribute('aria-label', '札幌の累計降雪量の折れ線グラフ。平年のひと冬の合計は ' + NORMAL_TOTAL + ' cm');
  $('ctl').hidden = true;
  $('figures').hidden = true;
  $('consumption').hidden = true;
}
$('consumptionNormal').textContent = NORMAL_TOTAL;

let G = null, current = LAST, announcedEvent = null;
let phase = HAS_WINTER ? 'ready' : 'idle', introStarted = false, barRatio = 0, finalConsumptionMax = 125;
function build() {
  const W = Math.max(300, plot.clientWidth), H = Math.round(Math.max(300, Math.min(460, W * 0.5)));
  const M = { l: 48, r: 20, t: 34, b: 40 };
  const x = i => M.l + (W - M.l - M.r) * i / (TOTAL - 1);
  const y = v => H - M.b - (H - M.t - M.b) * v / YMAX;
  svg.replaceChildren();
  svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
  svg.setAttribute('height', H);
  const el = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text != null) e.textContent = text;
    svg.appendChild(e);
    return e;
  };
  const path = (n, key) => { let s = ''; for (let i = 0; i <= n; i++) s += (i ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(days[i][key]).toFixed(1); return s; };
  for (let v = 0; v <= YMAX; v += 100) {
    el('line', { x1: M.l, x2: W - M.r, y1: y(v), y2: y(v), stroke: 'var(--gray-200)', 'stroke-width': 1 });
    el('text', { x: M.l - 8, y: y(v) + 5, 'text-anchor': 'end' }, v);
  }
  el('text', { x: M.l - 8, y: 14, 'text-anchor': 'end' }, 'cm');
  let start = 0;
  MONTHS.forEach(mo => {
    el('line', { x1: x(start), x2: x(start), y1: y(0), y2: y(0) + 6, stroke: 'var(--gray-600)', 'stroke-width': 1 });
    el('text', { x: x(start + (mo.days - 1) / 2), y: H - M.b + 24, 'text-anchor': 'middle' }, mo.name);
    start += mo.days;
  });
  el('line', { x1: M.l, x2: W - M.r, y1: y(0), y2: y(0), stroke: 'var(--gray-600)', 'stroke-width': 1 });
  el('path', { d: path(TOTAL - 1, 'normal'), fill: 'none', stroke: 'var(--normal)', 'stroke-width': 2, 'stroke-dasharray': '7 5', 'stroke-linejoin': 'round' });
  const labN = el('text', { class: 'lab', x: x(TOTAL - 1), y: y(NORMAL_TOTAL) - 12, 'text-anchor': 'end' }, '平年 ' + NORMAL_TOTAL + ' cm');
  G = { W, M, x, y, path };
  G.labN = labN;
  if (HAS_WINTER) {
    G.line = el('path', { fill: 'none', stroke: 'var(--winter)', 'stroke-width': 2.5, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' });
    G.dotN = el('circle', { r: 4.5, fill: 'var(--normal)', stroke: 'var(--white)', 'stroke-width': 2 });
    G.dotW = el('circle', { r: 5.5, fill: 'var(--winter)', stroke: 'var(--white)', 'stroke-width': 2 });
    G.labW = el('text', { class: 'lab' });
    G.eventConnector = el('line', { stroke: 'var(--gray-600)', 'stroke-width': 1, 'stroke-dasharray': '3 3', visibility: 'hidden' });
    G.eventMarker = el('path', { fill: 'var(--blue-900)', stroke: 'var(--white)', 'stroke-width': 2, visibility: 'hidden' });
  }
  G.cross = el('line', { y1: M.t, y2: y(0), stroke: 'var(--gray-600)', 'stroke-width': 1, visibility: 'hidden' });
  const hit = el('rect', { x: M.l, y: M.t, width: W - M.l - M.r, height: H - M.t - M.b, fill: 'transparent' });
  hit.addEventListener('pointermove', hover);
  hit.addEventListener('pointerdown', hover);
  hit.addEventListener('pointerleave', () => { tip.hidden = true; G.cross.setAttribute('visibility', 'hidden'); });
  if (HAS_WINTER) {
    if (phase === 'trend' || phase === 'gap') {
      renderTrend(current);
      renderConsumption(0, days[LAST], 0, finalConsumptionMax, false);
    } else if (phase === 'bar' || phase === 'hitstop') {
      renderTrend(LAST);
      renderConsumption(barRatio, days[LAST], days[LAST].winter, finalConsumptionMax, false);
    } else {
      show(current);
    }
  }
}

function renderTrend(n) {
  current = n;
  const p = days[n], w = p.winter, nm = p.normal, { x, y, path } = G;
  G.line.setAttribute('d', path(n, 'winter'));
  G.dotW.setAttribute('cx', x(n)); G.dotW.setAttribute('cy', y(w));
  G.dotN.setAttribute('cx', x(n)); G.dotN.setAttribute('cy', y(nm));
  const left = x(n) < G.M.l + 130;
  G.labW.setAttribute('x', x(n) + (left ? 10 : -10));
  G.labW.setAttribute('y', y(Math.max(w, nm)) - 14);
  G.labW.setAttribute('text-anchor', left ? 'start' : 'end');
  G.labW.textContent = '今冬 ' + w + ' cm';
  $('kDate').textContent = ymd(p);
  $('dayOut').textContent = md(p);
  $('vWinter').textContent = w;
  $('vNormal').textContent = Math.round(nm);
  const diff = Math.round(w - nm);
  $('vDiff').textContent = (diff > 0 ? '+' : '') + diff;
  $('vRatio').textContent = nm >= 5 ? Math.round(w / nm * 100) + '%' : '-';
  showEvent(n);
}

function renderConsumption(ratio, datePoint, winterCm, fixedMax, updateAria = true) {
  const max = fixedMax != null ? fixedMax : Math.max(125, Math.ceil(ratio / 25) * 25);
  const clamped = Math.max(0, Math.min(max, ratio));
  const rounded = Math.round(ratio);
  const label = rounded + '%' + (rounded > 100 ? ' (+' + (rounded - 100) + '%)' : '');
  const marker = 1 + 998 * 100 / max;
  $('consumptionDate').textContent = ymd(datePoint);
  $('consumptionPercent').textContent = label;
  if (updateAria) {
    $('consumptionChart').setAttribute('aria-label', ymd(datePoint) + ' までの累計降雪量は ' + winterCm
      + ' cm、平年のひと冬の合計は ' + NORMAL_TOTAL + ' cm、消化率は ' + label);
  }
  $('consumptionBase').setAttribute('width', 998 * Math.min(clamped, 100) / max);
  $('consumptionExcess').setAttribute('x', marker);
  $('consumptionExcess').setAttribute('width', 998 * Math.max(0, clamped - 100) / max);
  $('consumptionLine').setAttribute('x1', marker);
  $('consumptionLine').setAttribute('x2', marker);
  $('consumptionMarker').style.left = 'clamp(2ch, ' + (marker / 10) + '%, calc(100% - 2ch))';
  $('consumptionMax').textContent = max + '%';
}

function show(n) {
  renderTrend(n);
  const p = days[n];
  barRatio = p.winter / NORMAL_TOTAL * 100;
  renderConsumption(barRatio, p, p.winter);
}

function safeUrl(value) {
  if (typeof value !== 'string' || !value || /[\s\x00-\x1f\x7f]/.test(value)) return null;
  try {
    const parsed = new URL(value);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null;
    if (!parsed.hostname || parsed.username || parsed.password) return null;
    return parsed.href;
  } catch {
    return null;
  }
}

function externalIcon() {
  const icon = document.createElementNS(NS, 'svg');
  icon.setAttribute('viewBox', '0 0 16 16');
  icon.setAttribute('aria-hidden', 'true');
  const path = document.createElementNS(NS, 'path');
  path.setAttribute('d', 'M6 3H3v10h10v-3M9 3h4v4M13 3L7.5 8.5');
  path.setAttribute('fill', 'none');
  path.setAttribute('stroke', 'currentColor');
  path.setAttribute('stroke-width', '1.5');
  icon.appendChild(path);
  return icon;
}

function renderEventRefs(references) {
  const list = $('eventRefs');
  list.replaceChildren();
  const items = Array.isArray(references) ? references : [];
  let count = 0;
  for (const ref of items) {
    if (!ref || typeof ref !== 'object' || typeof ref.title !== 'string' || !ref.title.trim()) continue;
    const href = safeUrl(ref.url);
    if (!href) continue;
    const li = document.createElement('li');
    const a = document.createElement('a');
    a.className = 'dads-link';
    a.setAttribute('href', href);
    a.setAttribute('rel', 'noopener noreferrer');
    const label = typeof ref.publisher === 'string' && ref.publisher.trim()
      ? ref.title.trim() + '（' + ref.publisher.trim() + '）'
      : ref.title.trim();
    a.textContent = label;
    a.appendChild(externalIcon());
    li.appendChild(a);
    list.appendChild(li);
    count += 1;
  }
  list.hidden = count === 0;
}

function showEvent(n) {
  const event = EVENTS.findLast(item => item.index <= n);
  if (!event) {
    eventCard.hidden = true;
    $('eventText').textContent = '';
    renderEventRefs([]);
    G.eventConnector.setAttribute('visibility', 'hidden');
    G.eventMarker.setAttribute('visibility', 'hidden');
    if (announcedEvent !== null) $('eventLive').textContent = '';
    announcedEvent = null;
    return;
  }
  const p = days[event.index], x = G.x(event.index), y = G.y(p.winter);
  const text = event.duration === 1
    ? md(p) + ' に ' + event.totalSnowfallCm + ' cm の降雪'
    : md(p) + ' から ' + event.duration + ' 日間で ' + event.totalSnowfallCm + ' cm の降雪';
  G.eventMarker.setAttribute('d', `M ${x} ${y - 7} L ${x + 7} ${y} L ${x} ${y + 7} L ${x - 7} ${y} Z`);
  G.eventMarker.setAttribute('aria-label', text);
  G.eventMarker.setAttribute('visibility', 'visible');
  if (announcedEvent !== event.id) {
    $('eventText').textContent = text;
    renderEventRefs(event.references);
    $('eventLive').textContent = text;
    announcedEvent = event.id;
  }
  eventCard.hidden = false;
  positionEventCard(x, y);
}

function positionEventCard(x, y) {
  if (getComputedStyle(eventCard).position !== 'absolute') {
    eventCard.style.left = '';
    eventCard.style.top = '';
    G.eventConnector.setAttribute('visibility', 'hidden');
    return;
  }
  const width = eventCard.offsetWidth, height = eventCard.offsetHeight, gap = 12;
  const clamp = (v, min, max) => Math.max(min, Math.min(v, Math.max(min, max)));
  const positions = [0, 1, 2, 3].flatMap(step => [
    [x + gap, y - height - gap - step * height],
    [x - width - gap, y - height - gap - step * height],
    [x + gap, y + gap + step * height],
    [x - width - gap, y + gap + step * height],
  ]).map(([left, top]) => [
    clamp(left, G.M.l, G.W - G.M.r - width),
    clamp(top, 0, G.y(0) - height - gap),
  ]);
  const labels = [G.labN.getBBox(), G.labW.getBBox()];
  const score = ([left, top]) => {
    const overlapsLabel = labels.some(label => left < label.x + label.width && left + width > label.x
      && top < label.y + label.height && top + height > label.y);
    return (overlapsLabel ? 1000 : 0) + days.reduce((count, point, i) => {
      const px = G.x(i);
      if (px < left - 4 || px > left + width + 4) return count;
      return count + [point.normal, point.winter].filter(value => value != null
        && G.y(value) >= top - 4 && G.y(value) <= top + height + 4).length;
    }, 0);
  };
  const best = positions.map(position => ({ position, score: score(position) }))
    .reduce((a, b) => a.score <= b.score ? a : b).position;
  eventCard.style.left = best[0] + 'px';
  eventCard.style.top = best[1] + 'px';
  G.eventConnector.setAttribute('x1', x);
  G.eventConnector.setAttribute('y1', y);
  G.eventConnector.setAttribute('x2', clamp(x, best[0], best[0] + width));
  G.eventConnector.setAttribute('y2', clamp(y, best[1], best[1] + height));
  G.eventConnector.setAttribute('visibility', 'visible');
}

function hover(ev) {
  const { W, M, x } = G, r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) * W / r.width;
  const i = Math.max(0, Math.min(TOTAL - 1, Math.round((sx - M.l) / (W - M.l - M.r) * (TOTAL - 1))));
  const p = days[i];
  G.cross.setAttribute('x1', x(i)); G.cross.setAttribute('x2', x(i)); G.cross.setAttribute('visibility', 'visible');
  let html = '<b>' + ymd(p) + '</b>';
  if (p.winter != null) html += '<i class="key"></i>今冬 ' + p.winter + ' cm<br>';
  html += '<i class="key n"></i>平年 ' + Math.round(p.normal) + ' cm';
  if (p.winter != null) { const d = Math.round(p.winter - p.normal); html += '<br>差 ' + (d > 0 ? '+' : '') + d + ' cm'; }
  else html += '<br>今冬は未観測';
  tip.innerHTML = html; tip.hidden = false;
  const px = x(i) * r.width / W, flip = px > r.width * .55;
  tip.style.left = flip ? '' : (px + 12) + 'px';
  tip.style.right = flip ? (r.width - px + 12) + 'px' : '';
  tip.style.top = Math.max(0, (ev.clientY - r.top) - 24) + 'px';
}

const ANIM = { trendMs: 1650, gapMs: 160, barMs: 850, hitStopMs: 40, cleanupMs: 1200 };
const easeOutCubic = t => 1 - Math.pow(1 - t, 3);
const easeOutBackSoft = t => 1 + 2.1 * Math.pow(t - 1, 3) + 1.1 * Math.pow(t - 1, 2);
const motionDisabled = () => matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(forced-colors: active)').matches;

const fxCanvas = $('fx');
const fxCtx = fxCanvas ? fxCanvas.getContext('2d') : null;
let fxRaf = 0, fxLast = 0, fxParticles = [], fxRings = [];

function stopFx() {
  cancelAnimationFrame(fxRaf);
  fxRaf = 0;
  fxParticles = [];
  fxRings = [];
  if (fxCtx) fxCtx.clearRect(0, 0, fxCanvas.width, fxCanvas.height);
}

function drawCrystal(ctx, r) {
  ctx.lineWidth = Math.max(1, r * 0.22);
  ctx.lineCap = 'round';
  for (let i = 0; i < 6; i++) {
    ctx.rotate(Math.PI / 3);
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.lineTo(0, -r);
    ctx.stroke();
    const b = r * 0.56, l = r * 0.28;
    ctx.beginPath();
    ctx.moveTo(0, -b);
    ctx.lineTo(-l, -b - l * 0.65);
    ctx.moveTo(0, -b);
    ctx.lineTo(l, -b - l * 0.65);
    ctx.stroke();
  }
}

function launchCelebration(isExcess, targetRatio, max) {
  if (!fxCtx || motionDisabled()) return;
  const chartRect = $('consumptionChart').getBoundingClientRect();
  const originX = chartRect.left + chartRect.width * Math.min(1, Math.max(0.02, targetRatio / max));
  const originY = chartRect.top + chartRect.height / 2;
  const dpr = Math.min(devicePixelRatio || 1, 2);
  fxCanvas.width = Math.round(innerWidth * dpr);
  fxCanvas.height = Math.round(innerHeight * dpr);
  fxCtx.setTransform(dpr, 0, 0, dpr, 0, 0);

  const cs = getComputedStyle(document.documentElement);
  const v = name => cs.getPropertyValue(name).trim();
  const palette = isExcess
    ? [v('--yellow-300'), v('--blue-900'), v('--winter'), v('--blue-200'), v('--orange-800')]
    : [v('--winter'), v('--blue-900'), v('--blue-200'), v('--yellow-300')];

  const rand = (a, b) => a + Math.random() * (b - a);
  const count = isExcess ? 104 : 60;
  fxParticles = [];
  for (let i = 0; i < count; i++) {
    const angle = rand(-Math.PI, Math.PI);
    const speed = rand(isExcess ? 120 : 90, isExcess ? 460 : 340);
    const roll = Math.random();
    const kind = roll < 0.24 ? 'crystal' : roll < 0.56 ? 'spark' : roll < 0.8 ? 'diamond' : 'dot';
    fxParticles.push({
      kind,
      x: originX + rand(-6, 6),
      y: originY + rand(-8, 8),
      vx: Math.cos(angle) * speed + rand(15, 70),
      vy: Math.sin(angle) * speed - rand(40, 120),
      size: kind === 'crystal' ? rand(5, 9) : kind === 'spark' ? rand(8, 16) : rand(3, 6),
      angle: rand(0, Math.PI * 2),
      spin: rand(-6, 6),
      life: 0,
      maxLife: rand(0.65, isExcess ? 1.35 : 1.15),
      color: palette[Math.floor(Math.random() * palette.length)],
    });
  }

  fxRings = [
    { x: originX, y: originY, r: 8, maxR: isExcess ? 130 : 96, delay: 0, life: 0, maxLife: 0.56, lw: isExcess ? 5 : 4, color: isExcess ? v('--yellow-300') : v('--winter') },
    { x: originX, y: originY, r: 6, maxR: isExcess ? 185 : 138, delay: 0.08, life: 0, maxLife: 0.72, lw: 2.5, color: isExcess ? v('--blue-900') : v('--blue-200') },
  ];
  if (isExcess) {
    fxRings.push({ x: originX, y: originY, r: 10, maxR: 230, delay: 0.16, life: 0, maxLife: 0.84, lw: 2, color: v('--winter') });
  }

  fxLast = performance.now();
  const tickFx = now => {
    const dt = Math.min(0.05, Math.max(0.001, (now - fxLast) / 1000));
    fxLast = now;
    fxCtx.clearRect(0, 0, innerWidth, innerHeight);

    fxRings = fxRings.filter(ring => {
      if (ring.delay > 0) { ring.delay -= dt; return true; }
      ring.life += dt;
      if (ring.life >= ring.maxLife) return false;
      const p = ring.life / ring.maxLife;
      const e = easeOutCubic(p);
      fxCtx.save();
      fxCtx.globalAlpha = (1 - p) * 0.9;
      fxCtx.strokeStyle = ring.color;
      fxCtx.lineWidth = Math.max(0.5, ring.lw * (1 - p * 0.75));
      fxCtx.beginPath();
      fxCtx.arc(ring.x, ring.y, ring.r + (ring.maxR - ring.r) * e, 0, Math.PI * 2);
      fxCtx.stroke();
      fxCtx.restore();
      return true;
    });

    fxParticles = fxParticles.filter(pt => {
      pt.life += dt;
      if (pt.life >= pt.maxLife) return false;
      const drag = Math.pow(0.18, dt);
      pt.vx *= drag;
      pt.vy = pt.vy * drag + 210 * dt;
      pt.x += pt.vx * dt;
      pt.y += pt.vy * dt;
      pt.angle += pt.spin * dt;
      const alpha = Math.pow(1 - pt.life / pt.maxLife, 1.35);
      fxCtx.save();
      fxCtx.globalAlpha = alpha;
      fxCtx.fillStyle = pt.color;
      fxCtx.strokeStyle = pt.color;
      fxCtx.translate(pt.x, pt.y);
      if (pt.kind === 'crystal') {
        fxCtx.rotate(pt.angle);
        drawCrystal(fxCtx, pt.size);
      } else if (pt.kind === 'spark') {
        fxCtx.rotate(Math.atan2(pt.vy, pt.vx));
        fxCtx.lineWidth = isExcess ? 2.6 : 2.1;
        fxCtx.lineCap = 'round';
        fxCtx.beginPath();
        fxCtx.moveTo(-pt.size, 0);
        fxCtx.lineTo(0, 0);
        fxCtx.stroke();
      } else if (pt.kind === 'diamond') {
        fxCtx.rotate(pt.angle);
        const s = pt.size;
        fxCtx.beginPath();
        fxCtx.moveTo(0, -s);
        fxCtx.lineTo(s * 0.7, 0);
        fxCtx.lineTo(0, s);
        fxCtx.lineTo(-s * 0.7, 0);
        fxCtx.closePath();
        fxCtx.fill();
      } else {
        fxCtx.beginPath();
        fxCtx.arc(0, 0, pt.size * 0.6, 0, Math.PI * 2);
        fxCtx.fill();
      }
      fxCtx.restore();
      return true;
    });

    fxRaf = (fxParticles.length || fxRings.length) ? requestAnimationFrame(tickFx) : 0;
    if (!fxRaf) fxCtx.clearRect(0, 0, innerWidth, innerHeight);
  };
  fxRaf = requestAnimationFrame(tickFx);
}

let raf = 0, timerId = 0, cleanupTimerId = 0;
function clearCelebrateClasses() {
  const stage = $('consumptionStage'), pct = $('consumptionPercent'), line = $('consumptionLine');
  if (stage) stage.classList.remove('is-celebrate', 'is-celebrate-excess');
  if (pct) pct.classList.remove('is-pop', 'is-pop-excess');
  if (line) line.classList.remove('is-cross');
}

function stop() {
  cancelAnimationFrame(raf); raf = 0;
  clearTimeout(timerId); timerId = 0;
  clearTimeout(cleanupTimerId); cleanupTimerId = 0;
  stopFx();
  clearCelebrateClasses();
  if (phase === 'trend' || phase === 'gap' || phase === 'bar' || phase === 'hitstop' || phase === 'replay') {
    phase = 'done';
  }
}

function triggerFinale(isExcess, targetRatio, max) {
  phase = 'done';
  const stage = $('consumptionStage'), pct = $('consumptionPercent');
  if (stage) stage.classList.add(isExcess ? 'is-celebrate-excess' : 'is-celebrate');
  if (pct) pct.classList.add(isExcess ? 'is-pop-excess' : 'is-pop');
  launchCelebration(isExcess, targetRatio, max);
  window.dispatchEvent(new CustomEvent('snowtally:burst', { detail: { excess: isExcess, intensity: isExcess ? 1.8 : 1 } }));
  cleanupTimerId = setTimeout(() => { cleanupTimerId = 0; clearCelebrateClasses(); }, ANIM.cleanupMs);
}

function runTween(durationMs, onFrame, onDone) {
  let finished = false;
  const t0 = performance.now();
  const finish = () => {
    if (finished) return;
    finished = true;
    cancelAnimationFrame(raf); raf = 0;
    clearTimeout(timerId); timerId = 0;
    onDone();
  };
  const step = () => {
    if (finished) return;
    const k = Math.max(0, Math.min(1, (performance.now() - t0) / durationMs));
    onFrame(k);
    if (k < 1) {
      raf = requestAnimationFrame(step);
    } else {
      finish();
    }
  };
  timerId = setTimeout(finish, durationMs);
  raf = requestAnimationFrame(step);
}

function playIntro() {
  if (!HAS_WINTER || introStarted) return;
  introStarted = true;
  if (motionDisabled()) { phase = 'done'; slider.value = LAST; show(LAST); return; }

  const lastPoint = days[LAST];
  const targetRatio = lastPoint.winter / NORMAL_TOTAL * 100;
  finalConsumptionMax = Math.max(125, Math.ceil(targetRatio / 25) * 25);
  const isExcess = Math.round(targetRatio) > 100;

  const startBarPhase = () => {
    if (phase !== 'gap') return;
    phase = 'bar';
    let crossed100 = false;
    runTween(
      ANIM.barMs,
      k => {
        if (phase !== 'bar') return;
        const eased = targetRatio > 0 ? Math.max(0, easeOutBackSoft(k)) : 0;
        const r = targetRatio * eased;
        barRatio = r;
        if (targetRatio > 100 && !crossed100 && r >= 100) {
          crossed100 = true;
          $('consumptionLine').classList.add('is-cross');
        }
        renderConsumption(Math.min(targetRatio, r), lastPoint, lastPoint.winter, finalConsumptionMax, false);
      },
      () => {
        if (phase !== 'bar') return;
        if (targetRatio > 100 && !crossed100) {
          crossed100 = true;
          $('consumptionLine').classList.add('is-cross');
        }
        phase = 'hitstop';
        barRatio = targetRatio;
        renderConsumption(targetRatio, lastPoint, lastPoint.winter, finalConsumptionMax, false);
        timerId = setTimeout(() => {
          timerId = 0;
          if (phase !== 'hitstop') return;
          renderConsumption(targetRatio, lastPoint, lastPoint.winter, finalConsumptionMax, true);
          triggerFinale(isExcess, targetRatio, finalConsumptionMax);
        }, ANIM.hitStopMs);
      }
    );
  };

  phase = 'trend';
  slider.value = 0;
  renderTrend(0);
  renderConsumption(0, lastPoint, 0, finalConsumptionMax, false);
  if (LAST === 0) {
    phase = 'gap';
    timerId = setTimeout(startBarPhase, ANIM.gapMs);
    return;
  }
  runTween(
    ANIM.trendMs,
    k => {
      if (phase !== 'trend') return;
      const n = Math.round(LAST * easeOutCubic(k));
      if (n !== current) { slider.value = n; renderTrend(n); }
    },
    () => {
      if (phase !== 'trend') return;
      slider.value = LAST;
      if (current !== LAST) renderTrend(LAST);
      phase = 'gap';
      timerId = setTimeout(startBarPhase, ANIM.gapMs);
    }
  );
}

slider.addEventListener('input', () => { stop(); show(+slider.value); });
$('play').addEventListener('click', () => {
  stop();
  if (motionDisabled()) { slider.value = LAST; show(LAST); return; }
  phase = 'replay';
  runTween(
    6000,
    k => {
      if (phase !== 'replay') return;
      const n = Math.round(LAST * k);
      slider.value = n;
      if (n !== current) show(n);
    },
    () => {
      if (phase !== 'replay') return;
      slider.value = LAST;
      if (current !== LAST) show(LAST);
      phase = 'done';
    }
  );
});

let rows = '<thead><tr><th>月</th><th>平年の月合計</th><th>平年の累計</th><th>今冬の月合計</th><th>今冬の累計</th></tr></thead><tbody>';
let cn = 0, cw = 0, idx = 0;
MONTHS.forEach(mo => {
  cn += mo.normal;
  const seg = DAILY.slice(idx, idx + mo.days), has = idx <= LAST, part = has && idx + mo.days - 1 > LAST;
  const mw = seg.reduce((a, b) => a + b, 0);
  if (has) cw += mw;
  rows += '<tr><td>' + mo.name + '</td><td>' + mo.normal + ' cm</td><td>' + cn + ' cm</td><td>' + (has ? mw + ' cm' + (part ? ' (' + days[LAST].d + ' 日まで)' : '') : '-') + '</td><td>' + (has ? cw + ' cm' : '-') + '</td></tr>';
  idx += mo.days;
});
$('tbl').innerHTML = rows + '</tbody>';

build();
playIntro();
let lastW = plot.clientWidth;
new ResizeObserver(() => { if (plot.clientWidth !== lastW) { lastW = plot.clientWidth; build(); } }).observe(plot);
