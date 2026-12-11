/**
 * Utilidades centralizadas de formateo numérico para Vektor Terminal (locale es-AR).
 */

export function formatNumber(val, decimals = 2, fallback = "-") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return fallback;
  return new Intl.NumberFormat("es-AR", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(Number(val));
}

export function formatUsdCompact(val, fallback = "-") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return fallback;
  const num = Number(val);
  const abs = Math.abs(num);
  const sign = num < 0 ? "-" : "";
  if (abs >= 1e9) return `${sign}US$ ${(abs / 1e9).toFixed(2)} B`;
  if (abs >= 1e6) return `${sign}US$ ${(abs / 1e6).toFixed(2)} MM`;
  if (abs >= 1e3) return `${sign}US$ ${(abs / 1e3).toFixed(1)} K`;
  return `${sign}US$ ${abs.toFixed(0)}`;
}

export function formatPercent(val, decimals = 1, showSign = false, fallback = "-") {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return fallback;
  const num = Number(val);
  const sign = showSign && num > 0 ? "+" : "";
  return `${sign}${num.toFixed(decimals)}%`;
}

export function formatMultiple(val, decimals = 1, notMeaningful = false) {
  if (notMeaningful) return "N/M";
  if (val === null || val === undefined || Number.isNaN(Number(val)) || Number(val) <= 0) {
    return "-";
  }
  return `${Number(val).toFixed(decimals)}x`;
}
