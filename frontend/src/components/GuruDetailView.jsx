import { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  Loader2,
  RefreshCw,
  Search,
  TrendingDown,
  TrendingUp,
  Sparkles,
  LogOut,
  Minus,
} from "lucide-react";
import apiClient from "../api/client";

function formatUsdCompact(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "-";
  const num = Number(val);
  const abs = Math.abs(num);
  const sign = num < 0 ? "-" : "";
  if (abs >= 1e9) return `${sign}US$ ${(abs / 1e9).toFixed(2)} B`;
  if (abs >= 1e6) return `${sign}US$ ${(abs / 1e6).toFixed(2)} MM`;
  if (abs >= 1e3) return `${sign}US$ ${(abs / 1e3).toFixed(1)} K`;
  return `${sign}US$ ${abs.toFixed(0)}`;
}

function formatShares(val) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return "-";
  return new Intl.NumberFormat("es-AR", {
    maximumFractionDigits: 0,
  }).format(Number(val));
}

const ACTION_BADGE = {
  new: { label: "Nueva compra", cls: "bg-emerald-100 text-emerald-800 border-emerald-200", icon: Sparkles },
  add: { label: "Aumentó", cls: "bg-green-50 text-green-700 border-green-200", icon: TrendingUp },
  trim: { label: "Redujo", cls: "bg-amber-50 text-amber-800 border-amber-200", icon: TrendingDown },
  hold: { label: "Sin cambios", cls: "bg-gray-100 text-gray-600 border-gray-200", icon: Minus },
  exit: { label: "Vendió todo", cls: "bg-red-50 text-red-700 border-red-200", icon: LogOut },
};

export default function GuruDetailView({ cik, onBack, onSelectTicker }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState(null);
  const [actionFilter, setActionFilter] = useState("all"); // all | new | add | trim | hold | exit
  const [searchTerm, setSearchTerm] = useState("");
  const [selectedQuarter, setSelectedQuarter] = useState("");

  const fetchPortfolio = async (force = false, quarter = selectedQuarter) => {
    if (!cik) return;
    if (force) setRefreshing(true);
    else setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams();
      if (force) qs.set("refresh", "true");
      if (quarter) qs.set("quarter", quarter);
      const qStr = qs.toString();
      const res = await apiClient.get(
        `/gurus/${encodeURIComponent(cik)}/portfolio${qStr ? `?${qStr}` : ""}`
      );
      setData(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || "No se pudo cargar la cartera 13F del fondo.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    if (!cik) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await apiClient.get(`/gurus/${encodeURIComponent(cik)}/portfolio`);
        if (cancelled) return;
        setActionFilter("all");
        setSearchTerm("");
        setSelectedQuarter(res.data?.latest_filing?.report_date || "");
        setError(null);
        setData(res.data);
      } catch (err) {
        if (cancelled) return;
        setError(err.response?.data?.detail || "No se pudo cargar la cartera 13F del fondo.");
      } finally {
        if (!cancelled) {
          setLoading(false);
          setRefreshing(false);
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [cik]);

  const rows = useMemo(() => {
    if (!data) return [];
    const base = actionFilter === "exit" ? data.exits || [] : data.holdings || [];
    const q = searchTerm.trim().toLowerCase();
    return base.filter((row) => {
      if (actionFilter !== "all" && actionFilter !== "exit" && row.action !== actionFilter) {
        return false;
      }
      if (!q) return true;
      return (
        String(row.ticker || "").toLowerCase().includes(q) ||
        String(row.issuer_name || "").toLowerCase().includes(q) ||
        String(row.cusip || "").toLowerCase().includes(q)
      );
    });
  }, [data, actionFilter, searchTerm]);

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm py-20 flex flex-col items-center justify-center text-orange-500">
        <Loader2 className="w-8 h-8 mb-3 animate-spin" />
        <p className="text-sm font-medium text-gray-700">
          Descargando presentación oficial SEC 13F-HR y comparativa trimestral...
        </p>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-8 text-center space-y-3">
        <p className="text-sm font-semibold text-red-600">{error || "Sin datos disponibles"}</p>
        <button
          type="button"
          onClick={onBack}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-gray-300 text-xs font-semibold text-gray-700 hover:bg-gray-50 cursor-pointer"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Volver al directorio
        </button>
      </div>
    );
  }

  const counts = data.activity_counts || {};
  const latest = data.latest_filing || {};
  const prev = data.previous_filing || {};

  return (
    <div className="space-y-5">
      {/* HEADER DEL FONDO */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1 text-xs font-semibold text-orange-600 hover:text-orange-700 mb-1 cursor-pointer"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            Volver al directorio de gurús
          </button>
          <h2 className="text-xl font-bold text-gray-900">{data.fund_name}</h2>
          <p className="text-xs text-gray-600">
            Referente / Gestor:{" "}
            <strong className="text-gray-900">{data.manager_name}</strong>
            {" · "}
            CIK SEC: <span className="font-mono text-gray-700">{data.cik}</span>
            {latest.report_date && (
              <>
                {" · "}
                Período 13F:{" "}
                <strong className="text-gray-800">{latest.report_date}</strong>
                {latest.filing_date ? ` (presentado ${latest.filing_date})` : ""}
                {prev.report_date ? ` · vs. ${prev.report_date}` : ""}
              </>
            )}
          </p>
          <p className="text-[11px] text-gray-400">
            Cobertura SEC 13F-HR: solo posiciones largas en acciones y ADRs listados en EE. UU. (rezago regulatorio de hasta 45 días).
          </p>
          {data.stale && (
            <p className="text-[11px] text-amber-700 font-medium">
              Mostrando último snapshot cacheado (SEC EDGAR no respondió en la verificación reciente).
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {Array.isArray(data.available_quarters) && data.available_quarters.length > 1 && (
            <select
              aria-label="Seleccionar trimestre 13F"
              value={selectedQuarter || latest.report_date || ""}
              onChange={(e) => {
                const q = e.target.value;
                setSelectedQuarter(q);
                fetchPortfolio(false, q);
              }}
              className="px-2.5 py-2 rounded-lg border border-gray-300 bg-white text-xs font-semibold text-gray-700 focus:outline-none focus:border-orange-500 cursor-pointer"
            >
              {data.available_quarters.map((q) => (
                <option key={q.report_date} value={q.report_date}>
                  Trimestre {q.report_date} ({q.form})
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={() => fetchPortfolio(true)}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 bg-gray-50 hover:bg-gray-100 text-xs font-semibold text-gray-700 cursor-pointer disabled:opacity-60"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin text-orange-500" : ""}`} />
            {refreshing ? "Verificando SEC..." : "Verificar última presentación SEC"}
          </button>
        </div>
      </div>

      {/* TARJETAS RESUMEN */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="bg-white rounded-xl border border-gray-200 p-4 shadow-2xs">
          <p className="text-[11px] font-bold uppercase tracking-wider text-gray-400">
            Cartera 13F Reportada
          </p>
          <p className="text-xl font-extrabold text-gray-900 mt-1 tabular-nums">
            {formatUsdCompact(data.total_value_usd)}
            {data.prev_total_value_usd > 0 && data.total_value_usd != null && (() => {
              const qoqPct = ((data.total_value_usd / data.prev_total_value_usd) - 1) * 100;
              return (
                <span
                  className={`ml-2 text-xs font-bold ${
                    qoqPct >= 0 ? "text-emerald-700" : "text-red-600"
                  }`}
                >
                  {qoqPct >= 0 ? "+" : ""}
                  {qoqPct.toFixed(1)}% QoQ
                </span>
              );
            })()}
          </p>
          <p className="text-[11px] text-gray-500 mt-0.5 tabular-nums">
            Trimestre previo: {formatUsdCompact(data.prev_total_value_usd)}
          </p>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-4 shadow-2xs">
          <p className="text-[11px] font-bold uppercase tracking-wider text-gray-400">
            Posiciones Activas
          </p>
          <p className="text-xl font-extrabold text-gray-900 mt-1 tabular-nums">
            {data.holdings_count}
          </p>
          <p className="text-[11px] text-gray-500 mt-0.5">
            Concentración Top 10: <strong className="text-gray-800">{data.top10_concentration_pct}%</strong>
          </p>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-4 shadow-2xs">
          <p className="text-[11px] font-bold uppercase tracking-wider text-gray-400">
            Compras del Trimestre
          </p>
          <p className="text-xl font-extrabold text-emerald-700 mt-1 tabular-nums">
            {(counts.new || 0) + (counts.add || 0)}
          </p>
          <p className="text-[11px] text-gray-500 mt-0.5">
            {counts.new || 0} nuevas · {counts.add || 0} aumentos
          </p>
        </div>

        <div className="bg-white rounded-xl border border-gray-200 p-4 shadow-2xs">
          <p className="text-[11px] font-bold uppercase tracking-wider text-gray-400">
            Ventas del Trimestre
          </p>
          <p className="text-xl font-extrabold text-amber-700 mt-1 tabular-nums">
            {(counts.trim || 0) + (counts.exit || 0)}
          </p>
          <p className="text-[11px] text-gray-500 mt-0.5">
            {counts.trim || 0} reducciones · {counts.exit || 0} salidas totales
          </p>
        </div>
      </div>

      {/* FILTROS Y TABLA DE TENENCIAS */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-200 bg-gray-50 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {[
              { id: "all", label: `Todas (${data.holdings_count || 0})` },
              { id: "new", label: `Nuevas (${counts.new || 0})` },
              { id: "add", label: `Aumentos (${counts.add || 0})` },
              { id: "trim", label: `Reducciones (${counts.trim || 0})` },
              { id: "hold", label: `Sin cambios (${counts.hold || 0})` },
              { id: "exit", label: `Salidas totales (${counts.exit || 0})` },
            ].map((f) => (
              <button
                key={f.id}
                type="button"
                onClick={() => setActionFilter(f.id)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-colors cursor-pointer ${
                  actionFilter === f.id
                    ? "bg-orange-500 text-white shadow-2xs"
                    : "bg-white border border-gray-200 text-gray-600 hover:text-gray-900"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          <div className="relative w-64">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Filtrar por ticker o empresa..."
              className="w-full pl-8 pr-3 py-1.5 bg-white border border-gray-300 rounded-lg text-xs text-gray-800 focus:outline-none focus:border-orange-500"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left border-collapse">
            <thead>
              <tr className="border-b border-gray-200 bg-gray-50/70 text-[11px] font-bold uppercase text-gray-500">
                <th className="py-2.5 px-3">Ticker</th>
                <th className="py-2.5 px-3">Emisor</th>
                <th className="py-2.5 px-3 text-right">Peso</th>
                <th className="py-2.5 px-3 text-right">Valor</th>
                <th className="py-2.5 px-3 text-right">Precio Impl. 13F</th>
                <th className="py-2.5 px-3 text-right">% Empresa</th>
                <th className="py-2.5 px-3 text-right">Acciones</th>
                <th className="py-2.5 px-3 text-right">Cambio QoQ</th>
                <th className="py-2.5 px-3">Movimiento</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={9} className="py-10 text-center text-gray-500">
                    No hay posiciones que coincidan con el filtro seleccionado.
                  </td>
                </tr>
              ) : (
                rows.map((r, idx) => {
                  const badge = ACTION_BADGE[r.action] || ACTION_BADGE.hold;
                  const BadgeIcon = badge.icon;
                  const canOpenTicker = Boolean(r.ticker && !r.put_call && onSelectTicker);
                  return (
                    <tr key={`${r.cusip}-${r.put_call}-${idx}`} className="hover:bg-orange-50/30">
                      <td className="py-2.5 px-3 font-bold">
                        {canOpenTicker ? (
                          <button
                            type="button"
                            onClick={() => onSelectTicker(r.ticker)}
                            className="inline-flex items-center gap-0.5 text-orange-600 hover:text-orange-700 hover:underline cursor-pointer"
                          >
                            <span>{r.ticker}</span>
                            <ArrowUpRight className="w-3 h-3" />
                          </button>
                        ) : (
                          <span className="text-gray-700 font-mono text-[11px]">
                            {r.ticker || r.cusip}
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        <div className="font-medium text-gray-900">{r.issuer_name}</div>
                        <div className="text-[11px] text-gray-400">
                          {r.title_of_class}
                          {r.put_call ? (
                            <span className="ml-1.5 px-1.5 py-0.5 rounded bg-purple-100 text-purple-700 font-semibold">
                              {r.put_call}
                            </span>
                          ) : null}
                        </div>
                      </td>
                      <td className="py-2.5 px-3 text-right tabular-nums font-semibold text-gray-900">
                        {r.action === "exit"
                          ? `0,00% (ant. ${Number(r.prev_weight_pct || 0).toFixed(2)}%)`
                          : `${Number(r.weight_pct || 0).toFixed(2)}%`}
                      </td>
                      <td className="py-2.5 px-3 text-right tabular-nums font-medium text-gray-800">
                        {r.action === "exit"
                          ? formatUsdCompact(Math.abs(r.value_delta_usd || 0))
                          : formatUsdCompact(r.value_usd)}
                      </td>
                      <td className="py-2.5 px-3 text-right tabular-nums text-gray-600">
                        {r.action !== "exit" && r.shares > 0 && r.value_usd > 0
                          ? `US$ ${(r.value_usd / r.shares).toFixed(2)}`
                          : "-"}
                      </td>
                      <td className="py-2.5 px-3 text-right tabular-nums text-gray-600">
                        {r.shares_out_pct != null ? `${Number(r.shares_out_pct).toFixed(2)}%` : "-"}
                      </td>
                      <td className="py-2.5 px-3 text-right tabular-nums text-gray-700">
                        {r.action === "exit"
                          ? `${formatShares(r.prev_shares)} → 0`
                          : formatShares(r.shares)}
                      </td>
                      <td
                        className={`py-2.5 px-3 text-right tabular-nums font-semibold ${
                          r.shares_delta > 0
                            ? "text-emerald-700"
                            : r.shares_delta < 0
                            ? "text-red-600"
                            : "text-gray-500"
                        }`}
                      >
                        {r.shares_delta > 0 ? "+" : ""}
                        {formatShares(r.shares_delta)}
                        {r.shares_delta_pct !== null && r.shares_delta_pct !== undefined
                          ? ` (${r.shares_delta_pct > 0 ? "+" : ""}${r.shares_delta_pct.toFixed(1)}%)`
                          : ""}
                      </td>
                      <td className="py-2.5 px-3">
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[11px] font-semibold ${badge.cls}`}
                        >
                          <BadgeIcon className="w-3 h-3" />
                          {badge.label}
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
