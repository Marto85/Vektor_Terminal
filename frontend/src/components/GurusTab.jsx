import { useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, Globe, Loader2, Search, Users } from "lucide-react";
import apiClient from "../api/client";
import GuruDetailView from "./GuruDetailView";

export default function GurusTab({ selectedCik = "", onSelectGuru, onSelectTicker }) {
  const [directory, setDirectory] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [secResults, setSecResults] = useState([]);
  const [searchingSec, setSearchingSec] = useState(false);

  // Paginación independiente por categoría (como en la vista de 4 columnas)
  const [pageSizeByCat, setPageSizeByCat] = useState({});
  const [pageByCat, setPageByCat] = useState({});

  useEffect(() => {
    let cancelled = false;
    const loadDirectory = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await apiClient.get("/gurus");
        if (!cancelled) {
          setDirectory(res.data);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err.response?.data?.detail || "No se pudo cargar el directorio de gurús.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    loadDirectory();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleSecSearch = async () => {
    const q = searchQuery.trim();
    if (q.length < 3) return;
    setSearchingSec(true);
    try {
      const res = await apiClient.get(
        `/gurus?q=${encodeURIComponent(q)}&include_sec=true`
      );
      setSecResults(res.data?.sec_matches || []);
    } catch {
      setSecResults([]);
    } finally {
      setSearchingSec(false);
    }
  };

  if (selectedCik) {
    return (
      <GuruDetailView
        cik={selectedCik}
        onBack={() => onSelectGuru?.("")}
        onSelectTicker={onSelectTicker}
      />
    );
  }

  if (loading) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm py-20 flex flex-col items-center justify-center text-orange-500">
        <Loader2 className="w-8 h-8 mb-3 animate-spin" />
        <p className="text-sm font-medium text-gray-700">
          Cargando directorio de gurús de inversión...
        </p>
      </div>
    );
  }

  if (error || !directory) {
    return (
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-10 text-center text-sm font-semibold text-red-600">
        {error || "Error al cargar gurús"}
      </div>
    );
  }

  const qLow = searchQuery.trim().toLowerCase();
  const categories = (directory.categories || []).map((cat) => {
    const filteredItems = (cat.items || []).filter((item) => {
      if (!qLow) return true;
      return (
        item.fund_name.toLowerCase().includes(qLow) ||
        item.manager_name.toLowerCase().includes(qLow) ||
        item.cik.includes(qLow)
      );
    });
    const pageSize = pageSizeByCat[cat.id] || 10;
    const totalPages = Math.max(1, Math.ceil(filteredItems.length / pageSize));
    const currentPage = Math.min(pageByCat[cat.id] || 1, totalPages);
    const startIdx = (currentPage - 1) * pageSize;
    const pageItems = filteredItems.slice(startIdx, startIdx + pageSize);
    return {
      ...cat,
      filteredTotal: filteredItems.length,
      pageSize,
      currentPage,
      totalPages,
      startIdx,
      pageItems,
    };
  });

  return (
    <div className="space-y-5">
      {/* HEADER + BUSCADOR */}
      <div className="bg-white rounded-xl border border-gray-200 shadow-sm p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="w-10 h-10 rounded-lg bg-orange-50 border border-orange-200 text-orange-600 flex items-center justify-center shrink-0">
            <Users className="w-5 h-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-gray-900">
              Seguimiento de gurús de la inversión
            </h1>
            <p className="text-xs text-gray-500 mt-0.5">
              Posiciones trimestrales oficiales SEC 13F-HR (acciones y ADRs listados en EE. UU.), con compras, aumentos, reducciones y salidas.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 w-full md:w-auto">
          <div className="relative flex-1 md:w-80">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setPageByCat({});
                if (e.target.value.trim().length < 3) setSecResults([]);
              }}
              onKeyDown={(e) => {
                if (e.key === "Enter") handleSecSearch();
              }}
              placeholder="Buscar por fondo o referente (ej: Ackman, Buffett, Burry)..."
              className="w-full pl-9 pr-3 py-2 bg-gray-50 border border-gray-300 rounded-lg text-xs text-gray-900 focus:outline-none focus:bg-white focus:border-orange-500"
            />
          </div>
          {searchQuery.trim().length >= 3 && (
            <button
              type="button"
              onClick={handleSecSearch}
              disabled={searchingSec}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-gray-300 bg-white hover:bg-gray-50 text-xs font-semibold text-gray-700 cursor-pointer disabled:opacity-60"
            >
              <Globe className="w-3.5 h-3.5 text-orange-500" />
              {searchingSec ? "Buscando..." : "Buscar en SEC"}
            </button>
          )}
        </div>
      </div>

      {/* RESULTADOS EXTRA DESDE SEC EDGAR */}
      {secResults.length > 0 && (
        <div className="bg-orange-50/60 rounded-xl border border-orange-200 p-4 space-y-2">
          <p className="text-xs font-bold text-gray-800">
            Otros fondos institucionales en SEC EDGAR (13F-HR) para &ldquo;{searchQuery.trim()}&rdquo;
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
            {secResults.map((s) => (
              <button
                key={s.cik}
                type="button"
                onClick={() => onSelectGuru?.(s.cik)}
                className="text-left bg-white border border-orange-200 rounded-lg px-3 py-2 hover:border-orange-400 transition-colors cursor-pointer"
              >
                <div className="text-xs font-semibold text-gray-900 truncate">{s.fund_name}</div>
                <div className="text-[11px] text-gray-500 font-mono">CIK {s.cik}</div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* GRILLA DE 4 COLUMNAS POR ESTILO DE INVERSIÓN */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4 items-start">
        {categories.map((cat) => (
          <div
            key={cat.id}
            className="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden flex flex-col"
          >
            <div className="px-4 py-3 bg-orange-50/70 border-b border-orange-100">
              <h2 className="text-sm font-bold text-gray-900">{cat.title}</h2>
              <p className="text-[11px] text-gray-600 mt-0.5 leading-snug">
                {cat.subtitle}
              </p>
            </div>

            <div className="px-4 py-2 border-b border-gray-100 text-[11px] font-semibold text-gray-400 uppercase tracking-wider">
              Nombre del inversor / fondo
            </div>

            <div className="divide-y divide-gray-100 flex-1">
              {cat.pageItems.length === 0 ? (
                <div className="px-4 py-8 text-center text-xs text-gray-400">
                  Sin coincidencias en {cat.title}.
                </div>
              ) : (
                cat.pageItems.map((guru) => (
                  <button
                    key={guru.cik}
                    type="button"
                    onClick={() => onSelectGuru?.(guru.cik)}
                    className="w-full text-left px-4 py-3 hover:bg-orange-50/50 transition-colors cursor-pointer group"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-gray-900 group-hover:text-orange-600 transition-colors">
                        {guru.fund_name}
                      </span>
                      {guru.historical_only && (
                        <span className="px-1.5 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-700 text-[10px] font-semibold shrink-0">
                          13F hist.
                        </span>
                      )}
                    </div>
                    <div className="text-[11px] text-gray-500 mt-0.5">
                      {guru.manager_name}
                    </div>
                  </button>
                ))
              )}
            </div>

            {/* PAGINACIÓN POR COLUMNA */}
            <div className="px-4 py-2.5 border-t border-gray-100 bg-gray-50/60 flex items-center justify-between text-[11px] text-gray-600">
              <div className="flex items-center gap-1.5">
                <span>Filas:</span>
                <select
                  value={cat.pageSize}
                  onChange={(e) => {
                    const sz = Number(e.target.value);
                    setPageSizeByCat((prev) => ({ ...prev, [cat.id]: sz }));
                    setPageByCat((prev) => ({ ...prev, [cat.id]: 1 }));
                  }}
                  aria-label={`Filas por página ${cat.title}`}
                  className="bg-white border border-gray-300 rounded px-1.5 py-0.5 text-[11px] font-medium"
                >
                  <option value={10}>10</option>
                  <option value={25}>25</option>
                </select>
              </div>

              <div className="flex items-center gap-1.5 tabular-nums">
                <button
                  type="button"
                  disabled={cat.currentPage <= 1}
                  onClick={() =>
                    setPageByCat((prev) => ({ ...prev, [cat.id]: Math.max(1, cat.currentPage - 1) }))
                  }
                  aria-label={`Página anterior ${cat.title}`}
                  className="p-1 rounded hover:bg-gray-200 disabled:opacity-40 cursor-pointer disabled:cursor-default"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
                <span>
                  {cat.filteredTotal === 0
                    ? "0 de 0"
                    : `${cat.startIdx + 1}-${Math.min(cat.startIdx + cat.pageSize, cat.filteredTotal)} de ${cat.filteredTotal}`}
                </span>
                <button
                  type="button"
                  disabled={cat.currentPage >= cat.totalPages}
                  onClick={() =>
                    setPageByCat((prev) => ({ ...prev, [cat.id]: Math.min(cat.totalPages, cat.currentPage + 1) }))
                  }
                  aria-label={`Página siguiente ${cat.title}`}
                  className="p-1 rounded hover:bg-gray-200 disabled:opacity-40 cursor-pointer disabled:cursor-default"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
