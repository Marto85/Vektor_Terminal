
/**
 * Motor Auditado de Enfoques de Análisis Técnico Automático (Etapa 14B).
 * Implementa reglas ortodoxas de Tendencia, Chartismo, Ondas de Elliott + Fibonacci
 * y Momentum/Volatilidad, con confirmación transversal obligatoria de volumen (RVOL / OBV).
 */

import {
  calculateSMA,
  calculateRSI,
  calculateMACD,
  calculateATR,
  calculateBollingerBands,
} from './technicalIndicators';

export const TECHNICAL_MODES = [
  { id: 'none', label: 'Sin lente AT' },
  { id: 'trend', label: 'Tendencia y Medias' },
  { id: 'chartism', label: 'Chartismo (S/R y Figuras)' },
  { id: 'elliott', label: 'Elliott + Fibonacci' },
  { id: 'momentum', label: 'Momentum y Volatilidad' },
];

/**
 * Detecta pivotes alternados locales (Swing Highs y Swing Lows).
 */
export function findSwingPivots(candles, lookback = 5) {
  const pivots = [];
  if (!Array.isArray(candles) || candles.length < lookback * 2 + 1) return pivots;

  // Estimar ATR(14) para filtrar micro-ruido lateral
  let atrSum = 0;
  const atrWin = Math.min(14, candles.length - 1);
  for (let k = candles.length - atrWin; k < candles.length; k++) {
    const tr = Math.max(
      candles[k].high - candles[k].low,
      Math.abs(candles[k].high - candles[k - 1].close),
      Math.abs(candles[k].low - candles[k - 1].close)
    );
    atrSum += tr;
  }
  const atrApprox = atrWin > 0 ? atrSum / atrWin : 0;

  for (let i = lookback; i < candles.length - lookback; i++) {
    const curr = candles[i];
    let isHigh = true;
    let isLow = true;
    let hasLowerNeighbor = false;
    let hasHigherNeighbor = false;

    for (let j = i - lookback; j <= i + lookback; j++) {
      if (j === i) continue;
      if (candles[j].high > curr.high) isHigh = false;
      else if (candles[j].high < curr.high) hasLowerNeighbor = true;
      if (candles[j].low < curr.low) isLow = false;
      else if (candles[j].low > curr.low) hasHigherNeighbor = true;
      if (!isHigh && !isLow) break;
    }

    if (isHigh && hasLowerNeighbor) {
      pivots.push({
        index: i,
        time: curr.time,
        price: curr.high,
        volume: curr.volume || 0,
        type: 'high',
      });
    }
    if (isLow && hasHigherNeighbor) {
      pivots.push({
        index: i,
        time: curr.time,
        price: curr.low,
        volume: curr.volume || 0,
        type: 'low',
      });
    }
  }

  // Pivote provisional en las últimas `lookback` velas para no perder giros recientes (ej. pisos/techos en V)
  const tailStart = Math.max(lookback, candles.length - lookback);
  let tailHighIdx = tailStart;
  let tailLowIdx = tailStart;
  for (let i = tailStart; i < candles.length; i++) {
    if (candles[i].high > candles[tailHighIdx].high) tailHighIdx = i;
    if (candles[i].low < candles[tailLowIdx].low) tailLowIdx = i;
  }
  const lastConfirmed = pivots[pivots.length - 1];
  const minMove = Math.max(atrApprox * 0.75, candles[candles.length - 1].close * 0.012);
  if (lastConfirmed) {
    if (
      lastConfirmed.type === 'high' &&
      candles[tailLowIdx].low <= lastConfirmed.price - minMove
    ) {
      pivots.push({
        index: tailLowIdx,
        time: candles[tailLowIdx].time,
        price: candles[tailLowIdx].low,
        volume: candles[tailLowIdx].volume || 0,
        type: 'low',
        provisional: true,
      });
    } else if (
      lastConfirmed.type === 'low' &&
      candles[tailHighIdx].high >= lastConfirmed.price + minMove
    ) {
      pivots.push({
        index: tailHighIdx,
        time: candles[tailHighIdx].time,
        price: candles[tailHighIdx].high,
        volume: candles[tailHighIdx].volume || 0,
        type: 'high',
        provisional: true,
      });
    }
  }

  const alternating = [];
  for (const p of pivots) {
    const prev = alternating[alternating.length - 1];
    if (!prev) {
      alternating.push(p);
    } else if (prev.type !== p.type) {
      // Garantizar alternancia geométrica real: un high debe superar al low previo y un low ser menor al high previo
      if (p.type === 'high' && p.price > prev.price) {
        alternating.push(p);
      } else if (p.type === 'low' && p.price < prev.price) {
        alternating.push(p);
      }
    } else if (p.type === 'high' && p.price > prev.price) {
      alternating[alternating.length - 1] = p;
    } else if (p.type === 'low' && p.price < prev.price) {
      alternating[alternating.length - 1] = p;
    }
  }

  return alternating;
}

/**
 * Calcula métricas transversales de volumen: RVOL (20), sesgo acumulación/distribución y pendiente OBV.
 */
export function analyzeVolumeBehavior(candles) {
  if (!candles || candles.length < 5) {
    return {
      rvol: 1,
      avgVol20: 0,
      lastVol: 0,
      upDayAvgVol: 0,
      downDayAvgVol: 0,
      accumulationBias: 'neutral',
      obvSlopeUp: false,
      summary: 'Historial insuficiente para evaluar comportamiento de volumen.',
    };
  }

  const prior = candles.length > 1 ? candles.slice(-21, -1) : candles;
  const recent = candles.slice(-20);
  const avgVol20 = prior.reduce((acc, c) => acc + (c.volume || 0), 0) / prior.length;
  const last = candles[candles.length - 1];
  const rawLastVol = last.volume || 0;

  // Prorrateo de vela diaria en curso si la sesión regular US (09:30–16:00 ET) está abierta
  let lastVol = rawLastVol;
  let isProratedSession = false;
  if (typeof last?.time === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(last.time)) {
    try {
      const now = new Date();
      const nyParts = new Intl.DateTimeFormat('en-CA', {
        timeZone: 'America/New_York',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      }).formatToParts(now);
      const getP = (t) => nyParts.find((p) => p.type === t)?.value || '';
      const nyDate = `${getP('year')}-${getP('month')}-${getP('day')}`;
      if (last.time === nyDate) {
        const nyMin = Number(getP('hour')) * 60 + Number(getP('minute'));
        const elapsedMin = nyMin - (9 * 60 + 30);
        if (elapsedMin > 0 && elapsedMin < 390) {
          const frac = Math.max(0.1, elapsedMin / 390);
          lastVol = rawLastVol / frac;
          isProratedSession = true;
        }
      }
    } catch {
      // Fallback sin prorrateo si Intl no soporta timeZone
    }
  }

  const rvol = avgVol20 > 0 ? lastVol / avgVol20 : 1;

  let upVolSum = 0;
  let upCount = 0;
  let downVolSum = 0;
  let downCount = 0;
  let obv = 0;
  const obvSeries = [0];

  for (let i = 1; i < recent.length; i++) {
    const c = recent[i];
    const prevClose = recent[i - 1].close;
    const vol = c.volume || 0;
    if (c.close > prevClose) {
      upVolSum += vol;
      upCount += 1;
      obv += vol;
    } else if (c.close < prevClose) {
      downVolSum += vol;
      downCount += 1;
      obv -= vol;
    }
    obvSeries.push(obv);
  }

  const obvMid = obvSeries[Math.floor(obvSeries.length / 2)] ?? 0;
  const obvSlopeUp = obv > obvMid;

  const upDayAvgVol = upCount > 0 ? upVolSum / upCount : 0;
  const downDayAvgVol = downCount > 0 ? downVolSum / downCount : 0;

  let accumulationBias = 'neutral';
  if (upDayAvgVol > downDayAvgVol * 1.15 && obvSlopeUp) accumulationBias = 'accumulation';
  else if (downDayAvgVol > upDayAvgVol * 1.15 && !obvSlopeUp) accumulationBias = 'distribution';

  const biasText =
    accumulationBias === 'accumulation'
      ? 'Predomina acumulación (OBV creciente y mayor volumen promedio en ruedas alcistas).'
      : accumulationBias === 'distribution'
      ? 'Predomina distribución (OBV decreciente y mayor volumen en ruedas bajistas).'
      : 'Flujo de volumen equilibrado (sin dominancia clara de acumulación ni distribución en 20 velas).';

  const proratedTag = isProratedSession ? ' (prorrateado por rueda en curso)' : '';
  const rvolText =
    rvol >= 1.5
      ? `Expansión fuerte de volumen en la última vela${proratedTag} (RVOL ${rvol.toFixed(2)}x).`
      : rvol <= 0.7
      ? `Volumen retraído en la última vela${proratedTag} (RVOL ${rvol.toFixed(2)}x).`
      : `Volumen normal respecto a su media de 20 ruedas${proratedTag} (RVOL ${rvol.toFixed(2)}x).`;

  return {
    rvol,
    avgVol20,
    lastVol,
    upDayAvgVol,
    downDayAvgVol,
    accumulationBias,
    obvSlopeUp,
    summary: `${rvolText} ${biasText}`,
  };
}

/**
 * 1. ENFOQUE: Tendencia y Medias Móviles (Canal envolvente de regresión + Cruces SMA 50/200)
 */
function analyzeTrendMode(candles, volInfo) {
  const windowSize = Math.min(candles.length, 90);
  const slice = candles.slice(-windowSize);
  const n = slice.length;

  let sumX = 0;
  let sumY = 0;
  let sumXY = 0;
  let sumXX = 0;

  for (let i = 0; i < n; i++) {
    sumX += i;
    sumY += slice[i].close;
    sumXY += i * slice[i].close;
    sumXX += i * i;
  }

  const denom = n * sumXX - sumX * sumX;
  const slope = denom !== 0 ? (n * sumXY - sumX * sumY) / denom : 0;
  const intercept = (sumY - slope * sumX) / n;

  // Envolvente real usando distancia máxima de High/Low respecto a la línea central
  let maxUpperDev = 0;
  let maxLowerDev = 0;
  for (let i = 0; i < n; i++) {
    const est = intercept + slope * i;
    maxUpperDev = Math.max(maxUpperDev, slice[i].high - est);
    maxLowerDev = Math.max(maxLowerDev, est - slice[i].low);
  }

  const regMid = [];
  const regUpper = [];
  const regLower = [];

  for (let i = 0; i < n; i++) {
    const mid = intercept + slope * i;
    const t = slice[i].time;
    regMid.push({ time: t, value: Number(mid.toFixed(2)) });
    regUpper.push({ time: t, value: Number((mid + maxUpperDev).toFixed(2)) });
    regLower.push({ time: t, value: Number((mid - maxLowerDev).toFixed(2)) });
  }

  const sma20 = calculateSMA(candles, 20);
  const sma50 = calculateSMA(candles, 50);
  const sma200 = calculateSMA(candles, 200);

  const lastPrice = candles[candles.length - 1].close;
  const v20 = sma20.length ? sma20[sma20.length - 1].value : null;
  const v50 = sma50.length ? sma50[sma50.length - 1].value : null;
  const v200 = sma200.length ? sma200[sma200.length - 1].value : null;

  // Detectar Golden Cross / Death Cross en las últimas 15 velas
  let crossNote = '';
  if (sma50.length >= 15 && sma200.length >= 15) {
    const s50Now = sma50[sma50.length - 1].value;
    const s200Now = sma200[sma200.length - 1].value;
    const s50Prev = sma50[sma50.length - 15].value;
    const s200Prev = sma200[sma200.length - 15].value;
    if (s50Prev <= s200Prev && s50Now > s200Now) {
      crossNote = ' Señal mayor: Golden Cross reciente (SMA 50 cruzó al alza a SMA 200).';
    } else if (s50Prev >= s200Prev && s50Now < s200Now) {
      crossNote = ' Señal mayor: Death Cross reciente (SMA 50 cruzó a la baja a SMA 200).';
    }
  }

  const pctSlope = lastPrice > 0 ? ((slope * n) / lastPrice) * 100 : 0;
  let regime = 'Lateral / Consolidación';
  if (pctSlope > 4 && (!v50 || lastPrice > v50)) regime = 'Tendencia Alcista';
  else if (pctSlope < -4 && (!v50 || lastPrice < v50)) regime = 'Tendencia Bajista';

  const alignedBull = v20 && v50 && v200 && lastPrice > v20 && v20 > v50 && v50 > v200;
  const alignedBear = v20 && v50 && v200 && lastPrice < v20 && v20 < v50 && v50 < v200;

  const lastChannelLow = regLower[regLower.length - 1]?.value;
  const lastChannelHigh = regUpper[regUpper.length - 1]?.value;

  const volumeValidated =
    (regime === 'Tendencia Alcista' && volInfo.accumulationBias === 'accumulation') ||
    (regime === 'Tendencia Bajista' && volInfo.accumulationBias === 'distribution');

  const alignmentText = alignedBull
    ? 'Alineación alcista perfecta (Precio > SMA 20 > SMA 50 > SMA 200).'
    : alignedBear
    ? 'Alineación bajista perfecta (Precio < SMA 20 < SMA 50 < SMA 200).'
    : 'Medias móviles en transición sin alineación completa.';

  const volBackText = volumeValidated
    ? ' El flujo de volumen (OBV y volumen direccional) confirma la tendencia.'
    : ' Precaución: la pendiente del precio aún no cuenta con confirmación fuerte de volumen.';

  const invalidationText =
    regime === 'Tendencia Alcista'
      ? `Pérdida del piso del canal en $${lastChannelLow?.toFixed(2) ?? '-'} con RVOL > 1.2x.`
      : `Superación del techo del canal en $${lastChannelHigh?.toFixed(2) ?? '-'} con RVOL > 1.3x.`;

  return {
    mode: 'trend',
    title: 'Tendencia y Medias Móviles',
    verdict: `${regime}${volumeValidated ? ' (Confirmada por Volumen)' : ''}${crossNote}`,
    overlays: [
      { id: 'reg-upper', data: regUpper, color: 'rgba(37, 99, 235, 0.55)', lineWidth: 1, lineStyle: 2 },
      { id: 'reg-mid', data: regMid, color: '#2563eb', lineWidth: 1.5, lineStyle: 0 },
      { id: 'reg-lower', data: regLower, color: 'rgba(37, 99, 235, 0.55)', lineWidth: 1, lineStyle: 2 },
    ],
    priceLines: [
      ...(lastChannelLow
        ? [{ price: lastChannelLow, color: '#10b981', lineStyle: 2, title: 'Piso Canal' }]
        : []),
      ...(lastChannelHigh
        ? [{ price: lastChannelHigh, color: '#ef4444', lineStyle: 2, title: 'Techo Canal' }]
        : []),
    ],
    markers: [],
    explanation: {
      methodology: `Canal envolvente de regresión lineal sobre extremos reales (High/Low) de las últimas ${windowSize} velas + auditoría de medias SMA 20/50/200 y cruces Golden/Death Cross.`,
      drawnElements: `Canal dinámico entre $${lastChannelLow?.toFixed(2) ?? '-'} (soporte) y $${lastChannelHigh?.toFixed(2) ?? '-'} (resistencia). ${alignmentText}${crossNote}`,
      volumeValidation: `${volInfo.summary}${volBackText}`,
      invalidation: invalidationText,
    },
  };
}

/**
 * 2. ENFOQUE: Chartismo Clásico (Soportes, Resistencias, Figuras y Rupturas)
 */
function analyzeChartismMode(candles, pivots, volInfo) {
  const lastPrice = candles[candles.length - 1].close;
  const tolerance = 0.025;

  const clusters = [];
  for (const p of pivots) {
    const match = clusters.find((c) => Math.abs(c.level - p.price) / c.level <= tolerance);
    if (match) {
      match.level = (match.level * match.touches + p.price) / (match.touches + 1);
      match.touches += 1;
      match.avgVol = (match.avgVol * (match.touches - 1) + p.volume) / match.touches;
    } else {
      clusters.push({
        level: p.price,
        touches: 1,
        avgVol: p.volume,
      });
    }
  }

  clusters.sort((a, b) => b.touches - a.touches);

  const resistances = clusters
    .filter((c) => c.level > lastPrice)
    .sort((a, b) => a.level - b.level)
    .slice(0, 2);

  const supports = clusters
    .filter((c) => Number(c.level.toFixed(2)) < Number(lastPrice.toFixed(2)))
    .sort((a, b) => b.level - a.level)
    .slice(0, 2);

  const nearRes = resistances[0];
  const nearSup = supports[0];
  const distResPct =
    nearRes && lastPrice > 0 ? (((nearRes.level - lastPrice) / lastPrice) * 100).toFixed(1) : null;

  // Detección de figuras chartistas sobre los últimos pivotes (HCH/HCHi, Doble Techo/Piso y Triángulos)
  const last3Highs = pivots.filter((p) => p.type === 'high').slice(-3);
  const last3Lows = pivots.filter((p) => p.type === 'low').slice(-3);
  const recentHighs = last3Highs.slice(-2);
  const recentLows = last3Lows.slice(-2);
  let patternNote = '';

  if (last3Highs.length === 3) {
    const [ls, head, rs] = last3Highs;
    const shoulderDiff = Math.abs(ls.price - rs.price) / Math.max(ls.price, 0.01);
    if (head.price > ls.price * 1.015 && head.price > rs.price * 1.015 && shoulderDiff <= 0.06) {
      const neckline = recentLows.length
        ? Math.min(...recentLows.map((p) => p.price))
        : Math.min(ls.price, rs.price) * 0.98;
      const measuredTarget = Math.max(0.01, neckline - (head.price - neckline));
      patternNote = ` Figura detectada: posible Hombro-Cabeza-Hombro (HCH) bajista con cabeza en $${head.price.toFixed(2)} (objetivo medido ~$${measuredTarget.toFixed(2)}).`;
    }
  }
  if (!patternNote && last3Lows.length === 3) {
    const [ls, head, rs] = last3Lows;
    const shoulderDiff = Math.abs(ls.price - rs.price) / Math.max(ls.price, 0.01);
    if (head.price < ls.price * 0.985 && head.price < rs.price * 0.985 && shoulderDiff <= 0.06) {
      const neckline = recentHighs.length
        ? Math.max(...recentHighs.map((p) => p.price))
        : Math.max(ls.price, rs.price) * 1.02;
      const measuredTarget = neckline + (neckline - head.price);
      patternNote = ` Figura detectada: posible Hombro-Cabeza-Hombro Invertido (HCHi) alcista con cabeza en $${head.price.toFixed(2)} (objetivo medido ~$${measuredTarget.toFixed(2)}).`;
    }
  }

  if (!patternNote && recentHighs.length === 2 && recentLows.length === 2) {
    const hDiffPct = Math.abs(recentHighs[1].price - recentHighs[0].price) / recentHighs[0].price;
    const lDiffPct = Math.abs(recentLows[1].price - recentLows[0].price) / recentLows[0].price;
    const lowerVol2ndPeak =
      recentHighs[0].volume > 0 && recentHighs[1].volume > 0 && recentHighs[1].volume < recentHighs[0].volume;

    if (hDiffPct <= 0.015 && lastPrice < recentHighs[1].price * 0.98) {
      const neckline = recentLows[recentLows.length - 1].price;
      const measuredTarget = Math.max(0.01, neckline - (recentHighs[1].price - neckline));
      patternNote = ` Figura detectada: posible Doble Techo en $${recentHighs[1].price.toFixed(2)}${lowerVol2ndPeak ? ' (segundo máximo con menor volumen)' : ''} (objetivo medido ~$${measuredTarget.toFixed(2)}).`;
    } else if (lDiffPct <= 0.015 && lastPrice > recentLows[1].price * 1.02) {
      const neckline = recentHighs[recentHighs.length - 1].price;
      const measuredTarget = neckline + (neckline - recentLows[1].price);
      patternNote = ` Figura detectada: posible Doble Piso en $${recentLows[1].price.toFixed(2)} (objetivo medido ~$${measuredTarget.toFixed(2)}).`;
    } else if (last3Highs.length === 3 && last3Lows.length === 3) {
      const triHeight = Math.max(0, last3Highs[0].price - last3Lows[0].price);
      const highsFalling = last3Highs[2].price < last3Highs[1].price && last3Highs[1].price < last3Highs[0].price;
      const lowsRising = last3Lows[2].price > last3Lows[1].price && last3Lows[1].price > last3Lows[0].price;
      const flatTop3 = Math.abs(last3Highs[2].price - last3Highs[0].price) / last3Highs[0].price <= 0.02;
      const flatBot3 = Math.abs(last3Lows[2].price - last3Lows[0].price) / last3Lows[0].price <= 0.02;
      if (highsFalling && lowsRising) {
        patternNote = ` Figura detectada: Triángulo Simétrico de compresión (3 pivotes convergentes; mov. medido ±$${triHeight.toFixed(2)}).`;
      } else if (flatTop3 && lowsRising) {
        const tgt = last3Highs[2].price + triHeight;
        patternNote = ` Figura detectada: Triángulo Ascendente con techo horizontal en $${last3Highs[2].price.toFixed(2)} (objetivo medido ~$${tgt.toFixed(2)}).`;
      } else if (flatBot3 && highsFalling) {
        const tgt = Math.max(0.01, last3Lows[2].price - triHeight);
        patternNote = ` Figura detectada: Triángulo Descendente con base horizontal en $${last3Lows[2].price.toFixed(2)} (objetivo medido ~$${tgt.toFixed(2)}).`;
      }
    }
  }

  // Evaluar ruptura de rango de 30 velas previas
  const prev30 = candles.slice(-31, -1);
  const max30 = prev30.length ? Math.max(...prev30.map((c) => c.high)) : lastPrice;
  const min30 = prev30.length ? Math.min(...prev30.map((c) => c.low)) : lastPrice;

  let breakoutStatus = 'Cotizando dentro de rango entre soporte y resistencia.';
  if (lastPrice > max30) {
    breakoutStatus =
      volInfo.rvol >= 1.3
        ? `Ruptura alcista sobre $${max30.toFixed(2)} CONFIRMADA por volumen (RVOL ${volInfo.rvol.toFixed(2)}x); resistencia previa pasa a actuar como soporte (role reversal).`
        : `Ruptura alcista sobre $${max30.toFixed(2)} CON BAJO VOLUMEN (RVOL ${volInfo.rvol.toFixed(2)}x): riesgo alto de falso quiebre (fakeout).`;
  } else if (lastPrice < min30) {
    breakoutStatus =
      volInfo.rvol >= 1.3
        ? `Quiebre bajista bajo $${min30.toFixed(2)} CONFIRMADO por volumen vendedor (RVOL ${volInfo.rvol.toFixed(2)}x).`
        : `Perforación de $${min30.toFixed(2)} con bajo volumen (RVOL ${volInfo.rvol.toFixed(2)}x): posible trampa bajista.`;
  }

  const priceLines = [
    ...resistances.map((r, i) => ({
      price: Number(r.level.toFixed(2)),
      color: i === 0 ? '#ef4444' : '#f87171',
      lineStyle: i === 0 ? 0 : 2,
      title: `R${i + 1} (${r.touches}t)`,
    })),
    ...supports.map((s, i) => ({
      price: Number(s.level.toFixed(2)),
      color: i === 0 ? '#10b981' : '#34d399',
      lineStyle: i === 0 ? 0 : 2,
      title: `S${i + 1} (${s.touches}t)`,
    })),
  ];

  const markers = pivots.slice(-8).map((p) => ({
    time: p.time,
    position: p.type === 'high' ? 'aboveBar' : 'belowBar',
    color: p.type === 'high' ? '#ef4444' : '#10b981',
    shape: p.type === 'high' ? 'arrowDown' : 'arrowUp',
    text: p.type === 'high' ? 'R' : 'S',
  }));

  const targetNote = distResPct
    ? `Próximo techo R1 a +${distResPct}% ($${nearRes.level.toFixed(2)}). `
    : '';
  const invalidationNote = nearSup
    ? `${targetNote}Invalidación si cierra debajo del soporte S1 ($${nearSup.level.toFixed(2)}) con volumen.`
    : `${targetNote}Invalidación si perfora $${min30.toFixed(2)}.`;

  const fmtTouches = (n) => `${n} ${n === 1 ? 'toque' : 'toques'}`;
  const resText = resistances.length
    ? resistances.map((r) => `$${r.level.toFixed(2)} (${fmtTouches(r.touches)})`).join(' y ')
    : 'zona libre de máximos previos';
  const supText = supports.length
    ? supports.map((s) => `$${s.level.toFixed(2)} (${fmtTouches(s.touches)})`).join(' y ')
    : 'zona sin pisos cercanos';

  return {
    mode: 'chartism',
    title: 'Chartismo Clásico (Soportes, Resistencias y Figuras)',
    verdict: `${breakoutStatus}${patternNote}`,
    overlays: [],
    priceLines,
    markers,
    explanation: {
      methodology:
        'Agrupación de pivotes históricos en clústeres de memoria (±2.5%), reconocimiento geométrico de figuras (Dobles Techos/Pisos y Triángulos) y validación de rupturas por RVOL.',
      drawnElements: `Resistencias en ${resText}; Soportes en ${supText}.${patternNote}`,
      volumeValidation: `${volInfo.summary} ${breakoutStatus}`,
      invalidation: invalidationNote,
    },
  };
}

/**
 * 3. ENFOQUE: Ondas de Elliott + Retrocesos de Fibonacci (Con validación estructural y volumen por tramo)
 */
function analyzeElliottMode(candles, pivots, volInfo) {
  const recentPivots = pivots.slice(-14);
  const lastPrice = candles[candles.length - 1].close;
  const pxDec = lastPrice < 5 ? 4 : 2;
  const fmtPx = (v) => Number(v.toFixed(pxDec));

  if (recentPivots.length < 4) {
    return {
      mode: 'elliott',
      title: 'Ondas de Elliott + Fibonacci',
      verdict: `Historial insuficiente (${candles.length} velas, ${recentPivots.length} pivotes) para conteo de ondas en esta escala.`,
      overlays: [],
      priceLines: [],
      markers: [],
      explanation: {
        methodology: 'Conteo estructural sobre pivotes mayores alternados y retrocesos de Fibonacci.',
        drawnElements: 'Se requieren al menos 4 pivotes mayores alternados; probá ampliar el rango temporal.',
        volumeValidation: volInfo.summary,
        invalidation: 'N/A (historial insuficiente)',
      },
    };
  }

  // Buscar el conteo de impulso 0-1-2-3-4-5 más reciente y válido dentro de los últimos 14 pivotes
  let wavePivots = recentPivots.length >= 6 ? recentPivots.slice(-6) : recentPivots.slice(-4);
  let structuralRuleNote = 'Estructura correctiva A-B-C en curso.';
  let volumeWaveNote = volInfo.summary;
  let foundValidImpulse = false;

  for (let start = recentPivots.length - 6; start >= 0; start -= 1) {
    const cand = recentPivots.slice(start, start + 6);
    const isBullImpulse = cand[1].price > cand[0].price;
    const w1 = Math.abs(cand[1].price - cand[0].price);
    const w3 = Math.abs(cand[3].price - cand[2].price);
    const w5 = Math.abs(cand[5].price - cand[4].price);

    const w2Valid = isBullImpulse ? cand[2].price > cand[0].price : cand[2].price < cand[0].price;
    const w3Extends = isBullImpulse ? cand[3].price > cand[1].price : cand[3].price < cand[1].price;
    const w3NotShortest = w3Extends && !(w3 < w1 && w3 < w5);
    const w4NoOverlap = isBullImpulse ? cand[4].price > cand[1].price : cand[4].price < cand[1].price;
    // Vigencia clásica de Elliott: si el precio ya superó la onda 5 sin corrección A-B-C completa, ese conteo quedó obsoleto
    const wave5Exceeded = isBullImpulse ? lastPrice > cand[5].price * 1.005 : lastPrice < cand[5].price * 0.995;

    if (w2Valid && w3NotShortest && w4NoOverlap && !wave5Exceeded) {
      wavePivots = cand;
      foundValidImpulse = true;
      const barsSinceLast = candles.length - 1 - cand[5].index;
      const staleNote =
        barsSinceLast > 40
          ? ` Conteo de referencia macro completado hace ${barsSinceLast} velas (fase de consolidación / corrección pendiente de confirmación).`
          : '';
      structuralRuleNote = `Impulso ${isBullImpulse ? 'alcista' : 'bajista'} de 5 ondas (1-2-3-4-5) VÁLIDO: cumple las 3 reglas cardinales de Elliott (Onda 2 no perfora origen, Onda 3 supera Onda 1 y no es la más corta, y Onda 4 no invade Onda 1).${staleNote}`;

      const sliceW3 = candles.slice(cand[2].index, cand[3].index + 1);
      const sliceW5 = candles.slice(cand[4].index, cand[5].index + 1);
      const avgVolW3 = sliceW3.length
        ? sliceW3.reduce((acc, c) => acc + (c.volume || 0), 0) / sliceW3.length
        : 0;
      const avgVolW5 = sliceW5.length
        ? sliceW5.reduce((acc, c) => acc + (c.volume || 0), 0) / sliceW5.length
        : 0;

      if (avgVolW3 > 0 && avgVolW5 > 0) {
        volumeWaveNote =
          avgVolW5 < avgVolW3
            ? `Firma ortodoxa de volumen en Elliott: el volumen promedio de Onda 5 (${Math.round(avgVolW5).toLocaleString('es-AR')}) es menor al de Onda 3 (${Math.round(avgVolW3).toLocaleString('es-AR')}), señalando agotamiento de impulso y alta probabilidad de corrección A-B-C. ${volInfo.summary}`
            : `Expansión sostenida de volumen en Onda 5 respecto a Onda 3: momentum extendido. ${volInfo.summary}`;
      }
      break;
    }
  }

  if (!foundValidImpulse && recentPivots.length >= 6) {
    wavePivots = recentPivots.slice(-4);
    structuralRuleNote =
      'Los pivotes recientes no cumplen las reglas de impulso de 5 ondas (hay solapamiento o fallo de extensión); se clasifica como tramo correctivo A-B-C.';
  }

  const labels = wavePivots.length === 6 ? ['0', '1', '2', '3', '4', '5'] : ['0', 'A', 'B', 'C'];

  // Anclar Fibonacci directamente sobre los extremos de la poligonal vigente (wavePivots)
  const lowPivot = wavePivots.reduce((min, p) => (p.price < min.price ? p : min), wavePivots[0]);
  const highPivot = wavePivots.reduce((max, p) => (p.price > max.price ? p : max), wavePivots[0]);
  let effectiveLow = lowPivot.price;
  let effectiveHigh = highPivot.price;
  const cycleIsUp = foundValidImpulse
    ? wavePivots[1].price > wavePivots[0].price
    : wavePivots[wavePivots.length - 1].price > wavePivots[0].price;
  const priceOutsideSwing = lastPrice > effectiveHigh || lastPrice < effectiveLow;
  if (lastPrice > effectiveHigh) effectiveHigh = lastPrice;
  if (lastPrice < effectiveLow) effectiveLow = lastPrice;
  const diff = effectiveHigh - effectiveLow;

  const lastWavePivot = wavePivots[wavePivots.length - 1];
  const lastWaveIdx = candles.findIndex((c) => c.time === lastWavePivot?.time);
  const barsSinceLastPivot = lastWaveIdx >= 0 ? candles.length - 1 - lastWaveIdx : 0;
  if (barsSinceLastPivot > 45) {
    structuralRuleNote = `${structuralRuleNote} (Conteo histórico: último pivote confirmado hace ${barsSinceLastPivot} velas; pendiente de nuevo pivote.)`;
  }
  if (priceOutsideSwing) {
    structuralRuleNote = `${structuralRuleNote} (Tramo en extensión: precio actual reancla el extremo del swing Fibonacci.)`;
  }

  const fib236 = fmtPx(cycleIsUp ? effectiveHigh - diff * 0.236 : effectiveLow + diff * 0.236);
  const fib382 = fmtPx(cycleIsUp ? effectiveHigh - diff * 0.382 : effectiveLow + diff * 0.382);
  const fib500 = fmtPx(cycleIsUp ? effectiveHigh - diff * 0.5 : effectiveLow + diff * 0.5);
  const fib618 = fmtPx(cycleIsUp ? effectiveHigh - diff * 0.618 : effectiveLow + diff * 0.618);
  const fib786 = fmtPx(cycleIsUp ? effectiveHigh - diff * 0.786 : effectiveLow + diff * 0.786);
  const ext1272Raw = cycleIsUp ? effectiveLow + diff * 1.272 : effectiveHigh - diff * 1.272;
  const ext1618Raw = cycleIsUp ? effectiveLow + diff * 1.618 : effectiveHigh - diff * 1.618;
  const ext1272Num = ext1272Raw > 0 ? ext1272Raw : Math.max(0.01, effectiveLow * 0.728);
  const ext1618Num = ext1618Raw > 0 ? ext1618Raw : Math.max(0.01, Math.min(ext1272Num * 0.75, effectiveLow * 0.382));
  const ext1272 = fmtPx(ext1272Num);
  const ext1618 = fmtPx(ext1618Num);

  const waveLine = wavePivots.map((p) => ({
    time: p.time,
    value: fmtPx(p.price),
  }));

  const markers = wavePivots.map((p, idx) => ({
    time: p.time,
    position: p.type === 'high' ? 'aboveBar' : 'belowBar',
    color: '#7c3aed',
    shape: 'circle',
    text: `(${labels[idx]})`,
  }));

  const fibDirectionText = cycleIsUp
    ? 'retrocesos bajistas desde el techo del swing'
    : 'retrocesos alcistas (rebotes) desde el piso de la caída';

  const brokenGolden =
    (cycleIsUp && lastPrice < fib618) || (!cycleIsUp && lastPrice > fib618);
  let oppTarget = cycleIsUp ? Math.max(effectiveHigh, ext1272) : Math.min(effectiveLow, ext1272);
  let oppNote = `extensión 127.2% en $${ext1272}`;
  if (cycleIsUp && lastPrice >= oppTarget) {
    if (ext1618 > lastPrice) {
      oppTarget = ext1618;
      oppNote = `extensión 161.8% en $${ext1618}`;
    } else {
      oppTarget = fmtPx(lastPrice * 1.05);
      oppNote = `proyección +5% sobre cierre actual ($${fmtPx(oppTarget)})`;
    }
  } else if (!cycleIsUp && lastPrice <= oppTarget) {
    if (ext1618 < lastPrice) {
      oppTarget = ext1618;
      oppNote = `extensión 161.8% en $${ext1618}`;
    } else {
      oppTarget = fmtPx(lastPrice * 0.95);
      oppNote = `proyección -5% bajo cierre actual ($${fmtPx(oppTarget)})`;
    }
  }
  const oppText = cycleIsUp
    ? `Confirmación / ruptura opuesta: superación de $${fmtPx(oppTarget)} (${oppNote}).`
    : `Confirmación / ruptura opuesta: perforación de $${fmtPx(oppTarget)} (${oppNote}).`;
  const originPx = fmtPx(wavePivots[0].price);
  const invTargetPx = brokenGolden ? originPx : fib618;
  const invCore = brokenGolden
    ? `Invalidación estructural: nivel áureo Fib 61.8% ya vulnerado; referencia final en origen (${labels[0]}) $${invTargetPx}.`
    : `Invalidación estructural: quiebre de Fib 61.8% ($${fib618}) o del origen (${labels[0]}) en $${originPx}.`;

  return {
    mode: 'elliott',
    title: 'Ondas de Elliott + Retrocesos Fibonacci',
    verdict: structuralRuleNote,
    overlays: [
      { id: 'elliott-wave', data: waveLine, color: '#7c3aed', lineWidth: 2, lineStyle: 0 },
    ],
    priceLines: [
      { price: fib236, color: '#94a3b8', lineStyle: 2, title: 'Fib 23.6%' },
      { price: fib382, color: '#0891b2', lineStyle: 2, title: 'Fib 38.2%' },
      { price: fib500, color: '#f59e0b', lineStyle: 2, title: 'Fib 50.0%' },
      { price: fib618, color: '#dc2626', lineStyle: 2, title: 'Fib 61.8%' },
      { price: fib786, color: '#991b1b', lineStyle: 2, title: 'Fib 78.6%' },
      { price: ext1272, color: '#059669', lineStyle: 2, title: 'Ext 127.2%' },
      { price: ext1618, color: '#047857', lineStyle: 2, title: 'Ext 161.8%' },
    ],
    markers,
    explanation: {
      methodology:
        'Validación estricta de reglas cardinales de Elliott (no-perforación de Onda 2, extensión de Onda 3 y no-solapamiento de Onda 4) + retrocesos y extensiones de Fibonacci sobre el swing vigente.',
      drawnElements: `Poligonal (${labels.join('-')}) en violeta y ${fibDirectionText}: $${fib236} (23.6%), $${fib382} (38.2%), $${fib500} (50.0%), $${fib618} (61.8%), $${fib786} (78.6%) y extensiones $${ext1272} (127.2%) / $${ext1618} (161.8%). Precio actual: $${lastPrice.toFixed(pxDec)}.`,
      volumeValidation: volumeWaveNote,
      invalidation: `${invCore} | ${oppText}`,
    },
  };
}

/**
 * 4. ENFOQUE: Momentum, Divergencias RSI/MACD/OBV y Volatilidad (ATR / Bollinger Squeeze)
 */
function analyzeMomentumMode(candles, pivots, volInfo) {
  const rsi = calculateRSI(candles, 14);
  const macd = calculateMACD(candles, 12, 26, 9);
  const atr = calculateATR(candles, 14);
  const bb = calculateBollingerBands(candles, 20, 2);

  const lastPrice = candles[candles.length - 1].close;
  const lastRsi = rsi.length ? rsi[rsi.length - 1].value : null;
  const lastMacd = macd.macdLine.length ? macd.macdLine[macd.macdLine.length - 1].value : null;
  const lastSig = macd.signalLine.length ? macd.signalLine[macd.signalLine.length - 1].value : null;
  const lastAtr = atr.length ? atr[atr.length - 1].value : null;

  const rsiMap = new Map(rsi.map((r) => [r.time, r.value]));
  const highs = pivots.filter((p) => p.type === 'high').slice(-2);
  const lows = pivots.filter((p) => p.type === 'low').slice(-2);

  const divNotes = [];
  let hasBearDiv = false;
  let hasBullDiv = false;
  if (highs.length === 2) {
    const r1 = rsiMap.get(highs[0].time);
    const r2 = rsiMap.get(highs[1].time);
    if (r1 !== undefined && r2 !== undefined && r1 >= 60 && highs[1].price > highs[0].price && r2 < r1 - 2) {
      hasBearDiv = true;
      const obvConfirms = !volInfo.obvSlopeUp;
      divNotes.push(`DIVERGENCIA BAJISTA detectada: precio marcó máximo mayor ($${highs[1].price.toFixed(2)} vs $${highs[0].price.toFixed(2)}) con RSI debilitándose (${r2.toFixed(1)} vs ${r1.toFixed(1)})${obvConfirms ? ' y OBV confirmando pérdida de flujo comprador.' : ' (aún sin confirmación plena de OBV).'}`);
    }
  }
  if (lows.length === 2) {
    const r1 = rsiMap.get(lows[0].time);
    const r2 = rsiMap.get(lows[1].time);
    if (r1 !== undefined && r2 !== undefined && r1 <= 40 && lows[1].price < lows[0].price && r2 > r1 + 2) {
      hasBullDiv = true;
      const obvConfirms = volInfo.obvSlopeUp;
      divNotes.push(`DIVERGENCIA ALCISTA detectada: precio marcó mínimo menor ($${lows[1].price.toFixed(2)} vs $${lows[0].price.toFixed(2)}) con RSI creciente (${r2.toFixed(1)} vs ${r1.toFixed(1)})${obvConfirms ? ' y OBV confirmando acumulación.' : ' (pendiente de confirmación de volumen).'}`);
    }
  }
  const divergenceText = divNotes.length
    ? divNotes.join(' ')
    : 'Sin divergencias válidas en zonas extremas de RSI.';

  // Evaluar cruce real de MACD (12/26/9) en las últimas 5 velas
  let macdCross = 'none';
  const sigMap = new Map(macd.signalLine.map((s) => [s.time, s.value]));
  const alignedMacd = macd.macdLine
    .filter((m) => sigMap.has(m.time))
    .map((m) => ({ value: m.value, signal: sigMap.get(m.time) }));
  if (alignedMacd.length >= 2) {
    const recentMacd = alignedMacd.slice(-6);
    for (let i = 1; i < recentMacd.length; i += 1) {
      const prev = recentMacd[i - 1];
      const curr = recentMacd[i];
      if (prev.value <= prev.signal && curr.value > curr.signal) macdCross = 'bullish';
      else if (prev.value >= prev.signal && curr.value < curr.signal) macdCross = 'bearish';
    }
  }
  const macdNote =
    macdCross === 'bullish'
      ? ' Cruce alcista reciente en MACD sobre su línea de señal.'
      : macdCross === 'bearish'
      ? ' Cruce bajista reciente en MACD bajo su línea de señal.'
      : lastMacd !== null && lastSig !== null
      ? lastMacd > lastSig
        ? ' MACD por encima de su señal (sin cruce reciente).'
        : ' MACD por debajo de su señal (sin cruce reciente).'
      : '';

  let squeezeNote = '';
  if (bb.upper.length >= 20) {
    const widths = bb.upper.slice(-20).map((u, idx) => {
      const l = bb.lower[bb.lower.length - 20 + idx].value;
      const m = bb.middle[bb.middle.length - 20 + idx].value;
      return m > 0 ? (u.value - l) / m : 0;
    });
    const currWidth = widths[widths.length - 1];
    const minWidth = Math.min(...widths);
    if (currWidth <= minWidth * 1.08) {
      squeezeNote = ' Compresión de volatilidad activa (Bollinger Squeeze): anticipa expansión direccional fuerte.';
    }
  }

  let momentumBias = 'neutral';
  if (hasBearDiv && !hasBullDiv) momentumBias = 'bearish';
  else if (hasBullDiv && !hasBearDiv) momentumBias = 'bullish';
  else if (divNotes.length === 0) {
    if (macdCross === 'bullish' && (lastRsi === null || lastRsi < 70)) momentumBias = 'bullish';
    else if (macdCross === 'bearish' && (lastRsi === null || lastRsi > 30)) momentumBias = 'bearish';
  }

  const isBearBias = momentumBias === 'bearish';
  let stopPrice = null;
  let targetPrice = null;
  if (lastAtr && momentumBias !== 'neutral') {
    const rawStop = isBearBias ? lastPrice + 2 * lastAtr : Math.max(0.01, lastPrice - 2 * lastAtr);
    stopPrice = Number(rawStop.toFixed(2));
    const riskDist = Math.abs(lastPrice - stopPrice);
    const rawTarget = isBearBias
      ? Math.max(0.01, lastPrice - 1.5 * riskDist)
      : lastPrice + 1.5 * riskDist;
    targetPrice = Number(rawTarget.toFixed(2));
  }

  const atrNote = stopPrice
    ? `Stop técnico ${isBearBias ? 'bajista (+2x ATR)' : 'alcista (-2x ATR)'} en $${stopPrice} y Objetivo en $${targetPrice} (${isBearBias ? '-3x' : '+3x'} ATR, ratio riesgo/beneficio 1:1.5).`
    : 'Sesgo neutral: sin divergencia válida ni cruce direccional reciente en MACD (no se traza stop/objetivo direccional).';

  return {
    mode: 'momentum',
    title: 'Momentum, Divergencias y Volatilidad (ATR)',
    verdict: `${divergenceText}${macdNote}${squeezeNote}`,
    overlays: [],
    priceLines: [
      ...(stopPrice
        ? [{ price: stopPrice, color: '#ef4444', lineStyle: 2, title: 'Stop 2x ATR' }]
        : []),
      ...(targetPrice
        ? [{ price: targetPrice, color: '#10b981', lineStyle: 2, title: 'Objetivo 3x ATR' }]
        : []),
    ],
    markers: [],
    explanation: {
      methodology:
        'Auditoría de divergencias en zonas extremas de RSI (≥60 / ≤40) cruzadas con flujo OBV, cruce MACD (12/26/9), Bollinger Squeeze y dimensionamiento por ATR (14).',
      drawnElements: `RSI en ${lastRsi !== null ? lastRsi.toFixed(1) : '-'}, MACD en ${lastMacd !== null ? lastMacd.toFixed(2) : '-'} (Señal: ${lastSig !== null ? lastSig.toFixed(2) : '-'}). ${atrNote}`,
      volumeValidation: `${volInfo.summary} ${divergenceText}`,
      invalidation: stopPrice
        ? `Ejecución del stop dinámico de volatilidad en $${stopPrice}.`
        : 'Pérdida del mínimo de pivote previo.',
    },
  };
}

/**
 * Punto de entrada principal para evaluar el enfoque técnico seleccionado.
 */
export function runTechnicalAnalysisMode(candles, mode, options = {}) {
  if (!mode || mode === 'none') {
    return null;
  }
  if (!Array.isArray(candles) || candles.length < 15) {
    return {
      mode,
      insufficientHistory: true,
      title: 'Historial insuficiente',
      verdict: `Historial insuficiente (${Array.isArray(candles) ? candles.length : 0} velas; mínimo requerido: 15) para trazar este enfoque técnico en el marco temporal seleccionado.`,
      overlays: [],
      priceLines: [],
      markers: [],
      explanation: {
        methodology: 'Se requieren al menos 15 velas cerradas para calcular pivotes, indicadores y niveles técnicos.',
        drawnElements: 'Sin trazados disponibles para este marco temporal.',
        volumeValidation: 'Historial insuficiente.',
        invalidation: 'Cambiar a un marco temporal con mayor historial (ej. 1D o 1 Sem).',
      },
    };
  }

  const parsedLive = Number(options?.livePrice);
  const rawLastClose = Number(candles[candles.length - 1]?.close);
  const usedLiveOverride =
    Number.isFinite(parsedLive) &&
    parsedLive > 0 &&
    Number.isFinite(rawLastClose) &&
    Math.abs(parsedLive - rawLastClose) >= 0.01;
  const effectiveCandles =
    Number.isFinite(parsedLive) && parsedLive > 0
      ? candles.map((c, idx) =>
          idx === candles.length - 1
            ? {
                ...c,
                close: parsedLive,
                high: Math.max(Number(c.high ?? parsedLive), parsedLive),
                low: Math.min(Number(c.low ?? parsedLive), parsedLive),
              }
            : c,
        )
      : candles;

  const lookback = effectiveCandles.length > 180 ? 7 : effectiveCandles.length > 80 ? 5 : 3;
  const pivots = findSwingPivots(effectiveCandles, lookback);
  const volInfo = analyzeVolumeBehavior(effectiveCandles);

  let out = null;
  if (mode === 'trend') out = analyzeTrendMode(effectiveCandles, volInfo);
  else if (mode === 'chartism') out = analyzeChartismMode(effectiveCandles, pivots, volInfo);
  else if (mode === 'elliott') out = analyzeElliottMode(effectiveCandles, pivots, volInfo);
  else if (mode === 'momentum') out = analyzeMomentumMode(effectiveCandles, pivots, volInfo);

  if (out && usedLiveOverride && out.explanation?.drawnElements) {
    out.explanation.drawnElements = `${out.explanation.drawnElements} (Evaluado sobre cotización viva vs. cierre diario $${rawLastClose.toFixed(2)}.)`;
  }
  return out;
}
