#!/usr/bin/env node
/**
 * Vektor Terminal - barrido de auditoria TECNICA.
 *
 * Corre el motor REAL del repo (frontend/src/utils/technicalAnalysisModes.js) sobre las velas
 * que dejo sweep_api.py en <out>/history/*.json, para los 4 modos (trend, chartism, elliott,
 * momentum) y chequea reglas automaticamente:
 *   - Chartismo: R1/R2 estrictamente > precio, S1/S2 estrictamente < precio, orden de niveles.
 *   - Elliott: 3 reglas cardinales sobre la poligonal dibujada, etiquetas 0-1-2-3-4-5 vs 0-A-B-C,
 *     antiguedad del conteo y alineacion del anclaje Fibonacci con la poligonal.
 *   - Fibonacci: orden monotono de niveles, direccion coherente, invalidacion bidireccional (heuristica).
 *   - Momentum: stop/objetivo de lados opuestos y coherentes con el sesgo declarado.
 *   - RVOL: con y sin la ultima vela en el promedio; aviso de vela diaria parcial.
 *   - Textos con NaN/undefined/null.
 *
 * Uso:
 *   node sweep_tech.mjs --in out --repo ../Vektor_Terminal
 *   node sweep_tech.mjs --in out --repo ../Vektor_Terminal --tickers MELI,NVDA
 * Salida: <out>/tech_digest.json y <out>/tech_digest.csv   (pasamelos a Claude)
 */
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { pathToFileURL } from 'node:url';

const argv = process.argv.slice(2);
const arg = (k, d) => {
  const i = argv.indexOf(`--${k}`);
  return i >= 0 ? argv[i + 1] : d;
};
const IN = arg('in', 'out');
const REPO = arg('repo', '../Vektor_Terminal');
const ONLY = (arg('tickers', '') || '').split(',').map((s) => s.trim().toUpperCase()).filter(Boolean);
const MODES = ['trend', 'chartism', 'elliott', 'momentum'];

// ---- 1) copiar los 2 modulos a un tmp con imports con extension (Node ESM los exige)
const utilsDir = path.join(REPO, 'frontend', 'src', 'utils');
for (const f of ['technicalAnalysisModes.js', 'technicalIndicators.js']) {
  if (!fs.existsSync(path.join(utilsDir, f))) {
    console.error(`No encuentro ${path.join(utilsDir, f)}. Usa --repo <ruta al repo>.`);
    process.exit(1);
  }
}
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'vektor-tech-'));
fs.writeFileSync(path.join(tmp, 'package.json'), '{"type":"module"}');
for (const f of ['technicalAnalysisModes.js', 'technicalIndicators.js']) {
  const src = fs.readFileSync(path.join(utilsDir, f), 'utf8').replace(
    /from\s+'(\.[^']+?)(?<!\.js)'/g,
    (_m, p) => `from '${p}.js'`,
  );
  fs.writeFileSync(path.join(tmp, f), src);
}
const mod = await import(pathToFileURL(path.join(tmp, 'technicalAnalysisModes.js')).href);
const { runTechnicalAnalysisMode, analyzeVolumeBehavior } = mod;

// ---- helpers
const num = (x) => (Number.isFinite(Number(x)) ? Number(x) : null);
const BAD = /\b(NaN|undefined|Infinity|null)\b|\$-?nan/i;
const lineByTitle = (lines, re) => (lines || []).filter((l) => re.test(String(l.title)));
const toMs = (t) => {
  if (typeof t === 'number') return t > 1e11 ? t : t * 1000;
  const d = Date.parse(t);
  return Number.isFinite(d) ? d : null;
};

function checkChartism(out, last) {
  const issues = [];
  const R = lineByTitle(out.priceLines, /^R\d/).map((l) => l.price);
  const S = lineByTitle(out.priceLines, /^S\d/).map((l) => l.price);
  R.forEach((p, i) => {
    if (!(p > last)) issues.push({ sev: 'P1', code: 'RES_NOT_ABOVE', msg: `R${i + 1}=${p} no esta por encima de ${last}` });
  });
  S.forEach((p, i) => {
    if (!(p < last)) issues.push({ sev: 'P1', code: 'SUP_NOT_BELOW', msg: `S${i + 1}=${p} no esta por debajo de ${last}` });
  });
  if (R.length === 2 && !(R[0] < R[1])) issues.push({ sev: 'P2', code: 'RES_ORDER', msg: `R1=${R[0]} >= R2=${R[1]}` });
  if (S.length === 2 && !(S[0] > S[1])) issues.push({ sev: 'P2', code: 'SUP_ORDER', msg: `S1=${S[0]} <= S2=${S[1]}` });
  if (!R.length) issues.push({ sev: 'P2', code: 'NO_RES', msg: 'sin resistencias por encima (maximos historicos o pocos pivotes)' });
  if (!S.length) issues.push({ sev: 'P2', code: 'NO_SUP', msg: 'sin soportes por debajo' });
  return { issues, extra: { R, S } };
}

function checkElliott(out, candles, last) {
  const issues = [];
  const wave = (out.overlays || []).find((o) => o.id === 'elliott-wave');
  const pts = (wave?.data || []).map((p) => num(p.value));
  const labels = (out.markers || []).map((m) => String(m.text).replace(/[()]/g, ''));
  const extra = { labels: labels.join('-'), n_points: pts.length };
  const verdict = String(out.verdict || '');
  const claimsValid5 = /VÁLIDO/.test(verdict);

  if (pts.length === 6) {
    const [p0, p1, p2, p3, p4, p5] = pts;
    const up = p1 > p0;
    const w1 = Math.abs(p1 - p0), w3 = Math.abs(p3 - p2), w5 = Math.abs(p5 - p4);
    const r2 = up ? p2 > p0 : p2 < p0;
    const r3a = up ? p3 > p1 : p3 < p1;
    const r3b = !(w3 < w1 && w3 < w5);
    const r4 = up ? p4 > p1 : p4 < p1;
    extra.impulse_dir = up ? 'up' : 'down';
    extra.rules = { onda2_no_perfora: r2, onda3_supera_onda1: r3a, onda3_no_mas_corta: r3b, onda4_no_solapa: r4 };
    if (!(r2 && r3a && r3b && r4)) {
      issues.push({ sev: 'P1', code: 'ELLIOTT_RULE_BROKEN', msg: `poligonal 0-5 viola reglas: ${JSON.stringify(extra.rules)}` });
    }
    // alternancia de la poligonal
    const alt = [p1 - p0, p2 - p1, p3 - p2, p4 - p3, p5 - p4].every((d, i, a) => i === 0 || Math.sign(d) !== Math.sign(a[i - 1]));
    if (!alt) issues.push({ sev: 'P1', code: 'ELLIOTT_NO_ALTERNATION', msg: 'los pivotes de la poligonal no alternan alto/bajo' });
    if (labels.join('-') !== '0-1-2-3-4-5') issues.push({ sev: 'P1', code: 'ELLIOTT_LABELS', msg: `etiquetas ${labels.join('-')}` });
  } else if (pts.length === 4) {
    if (labels.join('-') !== '0-A-B-C') issues.push({ sev: 'P1', code: 'ELLIOTT_LABELS', msg: `etiquetas ${labels.join('-')} (esperado 0-A-B-C)` });
    if (/W|X|Y/.test(String(out.explanation?.drawnElements).replace(/Precio|PIVOT|Poligonal/gi, '')) && /0-A-B-C/.test(labels.join('-'))) {
      issues.push({ sev: 'P2', code: 'ELLIOTT_WXY_TEXT', msg: 'texto menciona W/X/Y con etiquetas A-B-C' });
    }
    if (claimsValid5) issues.push({ sev: 'P1', code: 'ELLIOTT_VERDICT_VS_POLY', msg: 'veredicto dice impulso valido de 5 ondas pero hay 4 puntos' });
  } else {
    issues.push({ sev: 'P2', code: 'ELLIOTT_POINTS', msg: `${pts.length} puntos en la poligonal` });
  }

  // antiguedad del conteo
  const times = (wave?.data || []).map((p) => toMs(p.time));
  const cTimes = candles.map((c) => toMs(c.time));
  if (times.length && cTimes.length) {
    const idxLast = cTimes.findIndex((t) => t === times[times.length - 1]);
    const idxFirst = cTimes.findIndex((t) => t === times[0]);
    if (idxLast >= 0) extra.bars_since_last_wave_pivot = candles.length - 1 - idxLast;
    if (idxFirst >= 0) extra.wave_span_bars = idxLast - idxFirst;
    if (idxLast >= 0 && candles.length - 1 - idxLast > Math.max(40, candles.length * 0.25)) {
      issues.push({ sev: 'P1', code: 'ELLIOTT_STALE', msg: `ultimo pivote del conteo a ${candles.length - 1 - idxLast} velas del final (${candles.length} velas)` });
    }
  }

  // Fibonacci: reconstruir el ancla desde los niveles
  const f = (t) => num(lineByTitle(out.priceLines, new RegExp(`^${t}`))[0]?.price);
  const f236 = f('Fib 23.6'), f382 = f('Fib 38.2'), f500 = f('Fib 50'), f618 = f('Fib 61.8'), f786 = f('Fib 78.6');
  const e127 = f('Ext 127.2'), e161 = f('Ext 161.8');
  const fibs = [f236, f382, f500, f618, f786];
  if (fibs.every((x) => x !== null)) {
    const dn = fibs.every((v, i) => i === 0 || v < fibs[i - 1]);
    const upS = fibs.every((v, i) => i === 0 || v > fibs[i - 1]);
    extra.fib_dir = dn ? 'retroceso_desde_techo(ciclo_alcista)' : upS ? 'rebote_desde_piso(ciclo_bajista)' : 'NO_MONOTONO';
    if (!dn && !upS) issues.push({ sev: 'P1', code: 'FIB_NOT_MONOTONE', msg: `niveles ${fibs.join(', ')}` });
    const d = dn ? (f236 - f786) / 0.55 : (f786 - f236) / 0.55;
    // ciclo alcista: nivel = high - x*d ; ciclo bajista: nivel = low + x*d
    const high = dn ? f236 + 0.236 * d : (f236 - 0.236 * d) + d;
    const low = dn ? high - d : f236 - 0.236 * d;
    extra.fib_anchor_high = Number(high.toFixed(4));
    extra.fib_anchor_low = Number(low.toFixed(4));
    if (last > high * 1.0005 || last < low * 0.9995) issues.push({ sev: 'P1', code: 'FIB_PRICE_OUTSIDE', msg: `precio ${last} fuera del swing [${low.toFixed(2)}, ${high.toFixed(2)}]` });
    if (pts.length >= 4) {
      const wmax = Math.max(...pts.filter((x) => x !== null)), wmin = Math.min(...pts.filter((x) => x !== null));
      const tol = 0.01;
      const hi_ok = Math.abs(wmax - high) / high <= tol || high === last;
      const lo_ok = Math.abs(wmin - low) / Math.max(low, 1e-9) <= tol || low === last;
      extra.fib_vs_wave = { wave_max: wmax, wave_min: wmin, hi_matches: hi_ok, lo_matches: lo_ok };
      if (!(hi_ok && lo_ok)) issues.push({ sev: 'P1', code: 'FIB_ANCHOR_VS_WAVE', msg: `ancla Fib [${low.toFixed(2)}-${high.toFixed(2)}] no coincide con extremos de la poligonal [${wmin}-${wmax}]` });
    }
    if (e127 !== null && e161 !== null) {
      const okExt = dn ? e127 > high && e161 > e127 : e127 < low && e161 < e127;
      if (!okExt) issues.push({ sev: 'P2', code: 'FIB_EXT_DIR', msg: `extensiones 127.2=${e127}, 161.8=${e161} no proyectan mas alla del swing` });
    }
  } else {
    issues.push({ sev: 'P2', code: 'FIB_MISSING', msg: 'faltan niveles Fibonacci' });
  }
  // invalidacion bidireccional (heuristica): debe haber referencia a ambos lados
  const inv = String(out.explanation?.invalidation || '');
  const invPrices = [...inv.matchAll(/-?\d+(?:[.,]\d+)?/g)].map((m) => Number(m[0].replace(',', '.'))).filter((x) => x > 0);
  const above = invPrices.some((p) => p > last), below = invPrices.some((p) => p < last);
  extra.invalidation_sides = { above, below };
  if (!(above && below)) issues.push({ sev: 'P2', code: 'INVALIDATION_ONE_SIDED', msg: `invalidacion solo referencia un lado del precio: "${inv.slice(0, 140)}"` });
  return { issues, extra };
}

function checkMomentum(out, last) {
  const issues = [];
  const stop = num(lineByTitle(out.priceLines, /^Stop/)[0]?.price);
  const tgt = num(lineByTitle(out.priceLines, /^Objetivo/)[0]?.price);
  const extra = { stop, target: tgt };
  if (stop !== null && tgt !== null) {
    if (!((stop > last && tgt < last) || (stop < last && tgt > last))) {
      issues.push({ sev: 'P1', code: 'ATR_SIDES', msg: `stop=${stop} y objetivo=${tgt} no estan a lados opuestos del precio ${last}` });
    }
    const txt = String(out.explanation?.drawnElements || '');
    if (stop > last && !/bajista/.test(txt)) issues.push({ sev: 'P1', code: 'ATR_TEXT_BIAS', msg: 'stop por encima del precio pero el texto no dice bajista' });
    if (stop < last && /bajista \(/.test(txt)) issues.push({ sev: 'P1', code: 'ATR_TEXT_BIAS', msg: 'stop por debajo del precio pero el texto dice bajista' });
    extra.rr = Math.abs(tgt - last) / Math.abs(stop - last);
    if (Math.abs(extra.rr - 1.5) > 0.05) issues.push({ sev: 'P2', code: 'ATR_RR', msg: `ratio R/R ${extra.rr.toFixed(2)} != 1.5` });
  } else issues.push({ sev: 'P2', code: 'ATR_MISSING', msg: 'sin stop/objetivo (ATR no calculable)' });
  return { issues, extra };
}

// ---- 2) recorrer historiales
const histDir = path.join(IN, 'history');
if (!fs.existsSync(histDir)) {
  console.error(`No existe ${histDir}. Corre primero sweep_api.py.`);
  process.exit(1);
}
const files = fs.readdirSync(histDir).filter((f) => f.endsWith('.json')).sort();
const rows = [];
for (const file of files) {
  const [ticker, tf] = file.replace('.json', '').split('__');
  if (ONLY.length && !ONLY.includes(ticker)) continue;
  const doc = JSON.parse(fs.readFileSync(path.join(histDir, file), 'utf8'));
  const candles = (doc.candles || []).filter((c) => num(c.close) !== null);
  if (candles.length < 15) {
    rows.push({ ticker, tf, mode: '-', n_candles: candles.length, issues: [{ sev: 'P1', code: 'FEW_CANDLES', msg: `${candles.length} velas` }] });
    continue;
  }
  const last = num(candles[candles.length - 1].close);
  // RVOL con/sin ultima vela
  const vol = analyzeVolumeBehavior(candles);
  const rec = candles.slice(-21, -1);
  const avgExcl = rec.reduce((a, c) => a + (num(c.volume) || 0), 0) / (rec.length || 1);
  const rvolExcl = avgExcl > 0 ? (num(candles[candles.length - 1].volume) || 0) / avgExcl : null;
  const lastMs = toMs(candles[candles.length - 1].time);
  const nowU = new Date();
  const marketMaybeOpen = nowU.getUTCDay() >= 1 && nowU.getUTCDay() <= 5 && nowU.getUTCHours() >= 13 && nowU.getUTCHours() < 21;
  const partialLikely = marketMaybeOpen && tf.endsWith('1d') && lastMs !== null && new Date(lastMs).toISOString().slice(0, 10) === nowU.toISOString().slice(0, 10);
  for (const mode of MODES) {
    let out, err = null;
    try {
      out = runTechnicalAnalysisMode(candles, mode, { livePrice: last });
    } catch (e) {
      err = String(e);
    }
    const row = { ticker, tf, mode, n_candles: candles.length, last_close: last, issues: [], extra: {} };
    if (err || !out) {
      row.issues.push({ sev: 'P0', code: 'ENGINE_EXC', msg: err || 'devolvio null' });
      rows.push(row);
      continue;
    }
    row.verdict = String(out.verdict || '').slice(0, 220);
    row.drawn = String(out.explanation?.drawnElements || '').slice(0, 400);
    row.invalidation = String(out.explanation?.invalidation || '').slice(0, 220);
    row.volume_note = String(out.explanation?.volumeValidation || '').slice(0, 220);
    const all = JSON.stringify(out.explanation || {}) + row.verdict;
    if (BAD.test(all)) row.issues.push({ sev: 'P1', code: 'BAD_TEXT', msg: (all.match(BAD) || [''])[0] });
    for (const l of out.priceLines || []) if (num(l.price) === null) row.issues.push({ sev: 'P1', code: 'BAD_LINE', msg: String(l.title) });
    let r;
    if (mode === 'chartism') r = checkChartism(out, last);
    else if (mode === 'elliott') r = checkElliott(out, candles, last);
    else if (mode === 'momentum') r = checkMomentum(out, last);
    if (r) {
      row.issues.push(...r.issues);
      row.extra = r.extra;
    }
    if (mode === 'trend') row.extra = { n_overlays: (out.overlays || []).length };
    row.extra.rvol = Number(vol.rvol.toFixed(2));
    row.extra.rvol_excl_last = rvolExcl === null ? null : Number(rvolExcl.toFixed(2));
    if (rvolExcl !== null && Math.abs(vol.rvol - rvolExcl) / Math.max(rvolExcl, 0.01) > 0.15) {
      row.issues.push({ sev: 'P2', code: 'RVOL_SELF_INCLUDED', msg: `RVOL ${vol.rvol.toFixed(2)} (incluye ultima vela) vs ${rvolExcl.toFixed(2)} (excluyendo)` });
    }
    if (partialLikely) row.issues.push({ sev: 'P2', code: 'RVOL_PARTIAL_DAILY', msg: 'ultima vela diaria es de hoy: volumen parcial sin ajustar' });
    rows.push(row);
  }
}

fs.writeFileSync(path.join(IN, 'tech_digest.json'), JSON.stringify({ generated: new Date().toISOString(), rows }, null, 1));
const esc = (s) => `"${String(s ?? '').replace(/"/g, '""')}"`;
const csv = ['ticker,timeframe,mode,n_candles,last_close,P0,P1,P2,issue_codes,verdict']
  .concat(rows.map((r) => {
    const c = (s) => (r.issues || []).filter((i) => i.sev === s).length;
    const codes = [...new Set((r.issues || []).map((i) => i.code))].join('|');
    return [r.ticker, r.tf, r.mode, r.n_candles, r.last_close ?? '', c('P0'), c('P1'), c('P2'), esc(codes), esc(r.verdict)].join(',');
  }))
  .join('\n');
fs.writeFileSync(path.join(IN, 'tech_digest.csv'), csv);

const tally = {};
for (const r of rows) for (const i of r.issues || []) tally[i.code] = (tally[i.code] || 0) + 1;
console.log(`Corridas: ${rows.length} (${files.length} series). Hallazgos por codigo:`);
console.table(tally);
console.log(`Salida: ${path.join(IN, 'tech_digest.json')} y .csv`);
fs.rmSync(tmp, { recursive: true, force: true });