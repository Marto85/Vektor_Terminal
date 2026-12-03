#!/usr/bin/env python3
"""
Vektor Terminal - barrido de auditoria por API (44 tickers unicos / 45 evaluaciones).

Que hace:
  1. Se loguea (usuario/clave por variables de entorno o prompt; NUNCA se guardan).
  2. Por ticker llama: valuation, peers, profile, financials annual/quarterly y history
     (varios timeframes) midiendo status y tiempo de respuesta.
  3. Corre chequeos automaticos de consistencia y arma un DIGEST pequeno.
  4. Guarda todo en una carpeta y la comprime en un .zip para pasarselo a Claude.

Uso rapido (desde la raiz del repo, con el backend o la URL de produccion accesibles):
  pip install requests
  export VEKTOR_USER="tu_usuario"; export VEKTOR_PASS="tu_clave"      # Git Bash
  python sweep_api.py                                   # contra Vercel (proxy a Render)
  python sweep_api.py --base http://127.0.0.1:8000/api/v1   # contra backend local
  python sweep_api.py --tickers MELI,GGAL,UNH               # subconjunto
  python sweep_api.py --fast                                # sin 15m/1h

Re-ejecutable: lo ya descargado queda en out/raw y se reutiliza (usa --refresh para forzar).
Para pasarme: sube out/vektor_audit_<fecha>.zip (o solo out/digest.json + out/digest.csv).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import getpass
import json
import os
import re
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("Falta 'requests': pip install requests")

BLOCKS: dict[str, list[str]] = {
    "1_referencias": ["MELI", "MSFT", "META", "NU"],
    "2_adr_ar": ["GGAL", "YPF"],
    "3_adr_br": ["ITUB", "VALE"],
    "4_adr_eu": ["ASML", "NVO"],
    "5_eeuu": ["JPM", "BLK", "AAPL", "NVDA", "AMZN", "GOOGL", "LLY", "UNH", "XOM", "CAT",
               "LMT", "WMT", "KO", "MCD", "NEE", "PLD", "LIN", "HD", "V", "TSLA"],
    "6_semis": ["MU", "NBIS", "SNDK", "AVGO", "AMD", "TSM", "INTC", "QCOM", "TXN", "AMAT",
                "LRCX", "KLAC", "ARM", "MRVL"],
}
TICKER_BLOCK = {t: b for b, ts in BLOCKS.items() for t in ts}
ALL_TICKERS = list(dict.fromkeys(t for ts in BLOCKS.values() for t in ts))  # 44 unicos

EXPECTED_PROFILE = {"NU": "financial", "GGAL": "financial", "ITUB": "financial", "JPM": "financial",
                    "PLD": "reit"}  # el resto: "standard"
ADR_NATIVE_CCY = {"TSM": "TWD", "NVO": "DKK", "ASML": "EUR", "GGAL": "ARS",
                  "ITUB": "BRL"}
COUNTRY_RISK_TICKERS = {"GGAL", "YPF"}

# (nombre, range, interval)  -> /company/{t}/history
HISTORY_SETS = [("1y_1d", "1y", "1d"), ("5y_1wk", "5y", "1wk"), ("10y_1mo", "10y", "1mo"),
                ("3m_1h", "3m", "1h"), ("3m_15m", "3m", "15m")]
INTRADAY = {"3m_1h", "3m_15m"}


# ----------------------------------------------------------------------------- HTTP
class Api:
    def __init__(self, base: str, timeout: int):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.s = requests.Session()

    def login(self, ident: str, pw: str) -> None:
        last = None
        for attempt in range(1, 7):  # Render free puede tardar ~1 min en despertar
            try:
                r = self.s.post(f"{self.base}/auth/login", json={"identifier": ident, "password": pw},
                                timeout=max(self.timeout, 120))
                if r.status_code == 200:
                    self.s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
                    return
                last = f"HTTP {r.status_code}: {r.text[:200]}"
                if r.status_code in (400, 401, 403, 422):
                    break
            except requests.RequestException as e:
                last = repr(e)
            print(f"  login intento {attempt} fallo ({last}); reintento en 10s...", file=sys.stderr)
            time.sleep(10)
        sys.exit(f"No se pudo loguear: {last}")

    def get(self, path: str, params: dict | None = None, timeout: int | None = None, retries: int = 3):
        url = f"{self.base}{path}"
        t_out = timeout or self.timeout
        res: dict[str, Any] = {"status": None, "elapsed_s": None, "data": None, "error": None}
        for attempt in range(retries + 1):
            t0 = time.time()
            try:
                r = self.s.get(url, params=params, timeout=t_out)
                res["elapsed_s"] = round(time.time() - t0, 2)
                res["status"] = r.status_code
                try:
                    res["data"] = r.json()
                except ValueError:
                    res["data"] = None
                    res["error"] = f"no-json: {r.text[:200]}"
                if r.status_code >= 400:
                    detail = res["data"].get("detail") if isinstance(res["data"], dict) else r.text[:200]
                    res["error"] = f"HTTP {r.status_code}: {detail}"
                if r.status_code in (502, 503, 504) and attempt < retries:
                    time.sleep(5 * (attempt + 1))
                    continue
                return res
            except requests.Timeout:
                res["elapsed_s"] = round(time.time() - t0, 2)
                res["error"] = f"timeout>{t_out}s"
            except requests.RequestException as e:
                res["elapsed_s"] = round(time.time() - t0, 2)
                res["error"] = repr(e)
            if attempt < retries:
                time.sleep(3 * (attempt + 1))
        return res


# ----------------------------------------------------------------------------- helpers
def walk(obj: Any, path: str = ""):
    """Itera (path, key, value) sobre todo el JSON."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            yield p, str(k), v
            yield from walk(v, p)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            p = f"{path}[{i}]"
            yield from walk(v, p)


def num(x: Any) -> float | None:
    try:
        f = float(x)
        return f if f == f and abs(f) != float("inf") else None
    except (TypeError, ValueError):
        return None


def close(a: Any, b: Any, tol: float = 0.011) -> bool:
    fa, fb = num(a), num(b)
    return fa is not None and fb is not None and abs(fa - fb) <= tol


NEG_MULT_RE = re.compile(r"^-\d+(\.\d+)?x$")
# claves que representan acciones en circulacion (no recompras/emisiones, que pueden ser negativas legitimamente)
SHARES_KEY_RE = re.compile(r"(shares?_?(out|outstanding|diluted|basic|mm|count)|diluted|weighted|acciones)", re.I)
BAD_TEXT_RE = re.compile(r"\b(NaN|undefined|Infinity|null)\b|\$-?nan", re.I)


def currencies_seen(*docs: Any) -> list[str]:
    out: set[str] = set()
    for d in docs:
        for _, k, v in walk(d):
            if "currency" in k.lower() and isinstance(v, str) and 2 <= len(v) <= 4:
                out.add(v.upper())
    return sorted(out)


def generic_scan(doc: Any, label: str) -> dict[str, Any]:
    """Heuristicas genericas sobre cualquier respuesta (multiplos negativos, textos rotos, acciones<0)."""
    neg_mult, bad_text, neg_shares, nan_nums = [], [], [], []
    for p, k, v in walk(doc):
        if isinstance(v, str):
            if NEG_MULT_RE.match(v.strip()):
                neg_mult.append(f"{p}={v}")
            if BAD_TEXT_RE.search(v):
                bad_text.append(f"{p}={v[:80]}")
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            if SHARES_KEY_RE.search(k) and v < 0:
                neg_shares.append(f"{p}={v}")
            if v != v:
                nan_nums.append(p)
    return {f"{label}_neg_multiples": neg_mult[:10], f"{label}_bad_text": bad_text[:10],
            f"{label}_neg_shares": neg_shares[:10], f"{label}_nan": nan_nums[:10]}


def find_dup_periods(doc: Any) -> list[str]:
    """Busca listas de dicts con campo periodo/trimestre repetido (trimestres duplicados)."""
    dups: list[str] = []
    for p, k, v in walk(doc):
        if isinstance(v, list) and len(v) > 1 and all(isinstance(i, dict) for i in v):
            for key in ("period", "quarter", "label", "date", "fiscalPeriod", "year"):
                vals = [i.get(key) for i in v if i.get(key) is not None]
                if len(vals) > 1 and len(vals) != len(set(map(str, vals))):
                    dups.append(f"{p}.{key}")
                    break
    return dups[:10]


# ----------------------------------------------------------------------------- digest
def digest_valuation(t: str, val: dict) -> dict[str, Any]:
    d: dict[str, Any] = {}
    issues: list[dict[str, str]] = []

    def issue(sev: str, code: str, msg: str):
        issues.append({"sev": sev, "code": code, "msg": msg})

    routing = val.get("sector_routing") or {}
    prof = routing.get("profile")
    d["profile"] = prof
    d["profile_label"] = routing.get("label")
    d["primary_model"] = routing.get("primary_model")
    cls = val.get("classification") or {}
    d["sector"], d["industry"], d["sic"] = cls.get("sector"), cls.get("industry"), cls.get("sic")
    expected = EXPECTED_PROFILE.get(t, "standard")
    if prof != expected:
        issue("P1", "ROUTING", f"perfil '{prof}' pero se esperaba '{expected}' (sector={cls.get('sector')}, sic={cls.get('sic')})")

    cmp_ = val.get("valuation_comparison") or {}
    rep = (cmp_.get("as_reported") or {})
    nor = (cmp_.get("normalized") or {})
    d["cold_iv"], d["cold_upside_pct"] = rep.get("intrinsic_value_per_share"), rep.get("upside_pct")
    d["norm_iv"], d["norm_upside_pct"] = nor.get("intrinsic_value_per_share"), nor.get("upside_pct")
    d["delta_pct"] = cmp_.get("delta_pct")

    eng = val.get("dcf_engine") or {}
    er, en = eng.get("reported") or {}, eng.get("normalized") or {}
    d["engine_cold_price"], d["engine_norm_price"] = er.get("intrinsic_price"), en.get("intrinsic_price")
    d["horizon_years"] = en.get("horizon_years") or er.get("horizon_years")
    d["ebit_margin_start"], d["ebit_margin_end"] = en.get("ebit_margin_start_pct"), en.get("ebit_margin_end_pct")
    d["negative_terminal_fcf"] = en.get("negative_terminal_fcf")
    d["flags_active"] = eng.get("active_codes") or []
    audit = val.get("audit") or {}
    d["flags_detected"] = [f.get("canonical_code") or f.get("code") for f in (audit.get("flags") or [])]
    d["ttm_quality_warning"] = (val.get("ttm_meta") or {}).get("quality_warning")
    inp = val.get("dcf_inputs") or {}
    for k in ("recommended_rev_growth_pct", "suggested_wacc_pct", "ebit_margin_pct", "target_ebit_margin_pct",
              "margin_reversion_applied", "margin_reversion_note", "margin_step_pct_yr", "country_risk_premium_pct",
              "current_price", "shares_mm", "net_debt_mm", "revenue_base_mm", "fcf_adjusted_mm", "fcf_reported_mm",
              "capex_expansion_pct", "capex_maintenance_pct", "da_sales_pct", "tax_rate_pct", "exit_multiple_default",
              "target_price"):
        if k in inp:
            d[f"in_{k}"] = inp[k]
    d["dcf_inputs_keys"] = sorted(inp.keys())[:60]
    d["has_engine"] = bool(er)

    # --- chequeos de consistencia (solo donde el motor DCF corporativo aplica)
    if prof == "standard" and er.get("solvable"):
        if not close(d["cold_iv"], d["engine_cold_price"]):
            issue("P1", "COLD_MISMATCH", f"Valuacion(frio)={d['cold_iv']} vs motor={d['engine_cold_price']}")
        if not close(d["norm_iv"], d["engine_norm_price"]):
            issue("P1", "NORM_MISMATCH", f"Valuacion(norm)={d['norm_iv']} vs motor={d['engine_norm_price']}")
        m = eng.get("sensitivity_matrix") or []
        try:
            center = m[2]["cells"][2]
            d["sens_center"] = center
            if not close(center, d["engine_norm_price"]):
                issue("P1", "SENS_CENTER", f"celda central={center} vs normalizado={d['engine_norm_price']}")
        except (IndexError, KeyError, TypeError):
            issue("P2", "SENS_MISSING", "matriz de sensibilidad ausente o con forma inesperada")
        br = eng.get("bridge") or []
        s = sum(num(b.get("delta_per_share")) or 0.0 for b in br)
        total, resid = num(eng.get("total_delta_per_share")), num(eng.get("interaction_residual_per_share"))
        d["bridge_steps"], d["bridge_residual"] = len(br), resid
        if total is not None and resid is not None and abs((s + resid) - total) > 0.02:
            issue("P1", "BRIDGE_SUM", f"suma puente {s:.2f} + residuo {resid:.2f} != delta total {total:.2f}")
        if resid is not None and total not in (None, 0) and abs(resid) > max(1.0, 0.25 * abs(total)):
            issue("P2", "BRIDGE_RESIDUAL_BIG", f"residuo de interaccion grande: {resid} sobre delta {total}")
        g = num(inp.get("recommended_rev_growth_pct"))
        h = d["horizon_years"]
        if g is not None and h:
            exp_h = 10 if g >= 7.0 else 5
            if h != exp_h:
                issue("P1", "HORIZON", f"horizonte {h}A con crecimiento {g}% (esperado {exp_h}A)")
        proj = en.get("projections") or []
        if proj:
            ms = [num(p.get("ebitMarginPct")) for p in proj]
            ms = [x for x in ms if x is not None]
            if ms and any(abs(ms[i] - ms[i - 1]) > 6 for i in range(1, len(ms))):
                issue("P1", "MARGIN_JUMP", f"salto >6pp en margen EBIT proyectado: {ms}")
        for nm, v in (("cold", d["cold_iv"]), ("norm", d["norm_iv"])):
            fv = num(v)
            if fv is not None and fv < 0:
                issue("P0", "NEG_INTRINSIC", f"precio intrinseco {nm} negativo: {fv}")
            if fv == 0:
                issue("P2", "ZERO_INTRINSIC", f"precio intrinseco {nm} = 0 (clamp activo): revisar FCF terminal")
    elif prof == "standard" and not er.get("solvable"):
        issue("P1", "DCF_NOT_SOLVABLE", "motor DCF no resolvio (datos insuficientes?) en perfil standard")
    if prof == "financial" and er:
        issue("P1", "FIN_HAS_DCF_CARDS", "perfil financiero pero el payload trae dcf_engine.reported (revisar que la UI no muestre tarjetas DCF)")
    if prof == "reit" and not (val.get("financial_sector_inputs") or inp):
        issue("P2", "REIT_NO_INPUTS", "REIT sin inputs de DDM/FFO visibles")

    # WACC con prima pais
    if t in COUNTRY_RISK_TICKERS:
        crp = num(inp.get("country_risk_premium_pct"))
        d["crp"] = crp
        if not crp:
            issue("P1", "NO_CRP", "ticker argentino sin prima de riesgo pais en dcf_inputs (revisar nombre de campo si existe con otro nombre)")
    px, ivn = num(inp.get("current_price")), num(d.get("norm_iv"))
    ivc = num(d.get("cold_iv"))
    for nm, v in (("frio", ivc), ("norm", ivn)):
        if px and v is not None and px > 0:
            ratio = v / px
            if ratio > 3 or (0 < ratio < 0.2):
                issue("P2", "OUTLIER_IV_VS_PRICE", f"IV {nm}={v} vs precio {px} (x{ratio:.2f}): revisar moneda/modelo")
    if d.get("flags_active") and "PICO_CICLICO" in d["flags_active"]:
        issue("P2", "R12_ACTIVE", f"R12 pico ciclico activo: margen {d.get('ebit_margin_start')}% -> {d.get('ebit_margin_end')}% (verificar que no sea cambio estructural)")
    d.update(generic_scan(val, "val"))
    for k in ("val_neg_multiples", "val_bad_text", "val_neg_shares", "val_nan"):
        if d[k]:
            issue("P1" if k != "val_bad_text" else "P2", k.upper(), "; ".join(d[k][:3]))
    d["issues"] = issues
    return d


def process_ticker(api: Api, t: str, out: Path, args) -> dict[str, Any]:
    raw_dir = out / "raw" / t
    raw_dir.mkdir(parents=True, exist_ok=True)
    row: dict[str, Any] = {"ticker": t, "block": TICKER_BLOCK[t], "endpoints": {}, "issues": []}

    def fetch(name: str, path: str, params=None, timeout=None, slow=30.0):
        f = raw_dir / f"{name}.json"
        if f.exists() and not args.refresh:
            res = json.loads(f.read_text(encoding="utf-8"))
        else:
            res = api.get(path, params=params, timeout=timeout)
            f.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        row["endpoints"][name] = {"status": res.get("status"), "elapsed_s": res.get("elapsed_s"), "error": res.get("error")}
        if res.get("error"):
            row["issues"].append({"sev": "P0" if name in ("valuation", "profile") else "P1",
                                  "code": f"HTTP_{name.upper()}", "msg": str(res["error"])[:200]})
        elif (res.get("elapsed_s") or 0) > slow:
            row["issues"].append({"sev": "P2", "code": f"SLOW_{name.upper()}", "msg": f"{res['elapsed_s']}s"})
        return res.get("data")

    val = fetch("valuation", f"/company/{t}/valuation", slow=45)
    prof = fetch("profile", f"/company/{t}/profile")
    peers = fetch("peers", f"/company/{t}/peers", timeout=90, slow=20)
    fa = fetch("financials_annual", f"/company/{t}/financials/annual")
    fq = fetch("financials_quarterly", f"/company/{t}/financials/quarterly")

    pr = prof if isinstance(prof, dict) else {}
    if isinstance(val, dict):
        d = digest_valuation(t, val)
        row["issues"].extend(d.pop("issues"))
        row.update(d)

    row["profile_keys"] = sorted(pr.keys())[:60]
    row["currencies_seen"] = currencies_seen(prof, val, fa, fq)
    row["reporting_currency"] = pr.get("reporting_currency")
    row["profile_price"] = pr.get("price")
    expected_ccy = ADR_NATIVE_CCY.get(t, "USD")
    rc = str(pr.get("reporting_currency") or "").upper()
    if rc and rc != expected_ccy:
        row["issues"].append({"sev": "P1", "code": "REPORTING_CCY_UNEXPECTED",
                              "msg": f"moneda de reporte detectada {rc}, esperada {expected_ccy}"})
    if t in ADR_NATIVE_CCY and rc and rc != "USD":
        row["issues"].append({"sev": "P2", "code": "ADR_NEEDS_FX_CHECK",
                              "msg": f"reporta en {rc}: confirmar que revenue_base_mm/net_debt_mm/IV estan en USD (ver in_revenue_base_mm)"})
    # forma de peers y trimestral para diagnosticar listas vacias / estructura
    def shape(x):
        return {"type": type(x).__name__,
                "keys": sorted(x.keys())[:20] if isinstance(x, dict) else None,
                "len": len(x) if isinstance(x, (list, dict)) else None,
                "sample": json.dumps(x, ensure_ascii=False, default=str)[:500]}
    row["peers_shape"] = shape(peers)
    row["quarterly_shape"] = shape(fq)
    row["annual_shape"] = shape(fa)
    for nm, doc in (("fin_annual", fa), ("fin_quarterly", fq), ("profile", prof)):
        if doc is not None:
            g = generic_scan(doc, nm)
            row.update({k: v for k, v in g.items() if v})
            for k, v in g.items():
                if v:
                    row["issues"].append({"sev": "P1" if "neg_shares" in k or "neg_multiples" in k else "P2",
                                          "code": k.upper(), "msg": "; ".join(v[:3])})
    dups = find_dup_periods(fq)
    if dups:
        row["issues"].append({"sev": "P1", "code": "QUARTERS_DUP", "msg": ", ".join(dups)})

    # Regresiones Fase A-B: trimestres duplicados por valor, EPS Q4 = anual, MCap vs shares*px, P/BV > 250
    if isinstance(fq, list):
        rev_q = next((r for r in fq if isinstance(r, dict) and r.get("Métrica") == "Ingresos Totales"), None)
        if rev_q:
            q_cols = sorted(k for k in rev_q.keys() if re.match(r"^\d{4}-Q[1-4]$", k))
            for i in range(1, len(q_cols)):
                v1, v2 = num(rev_q.get(q_cols[i - 1])), num(rev_q.get(q_cols[i]))
                if v1 and v2 and abs(v1) > 1.0 and v1 == v2:
                    row["issues"].append({"sev": "P0", "code": "DUP_QUARTER_REV",
                                          "msg": f"{q_cols[i - 1]} == {q_cols[i]} ({v1})"})
        if isinstance(fa, list):
            eps_q = next((r for r in fq if isinstance(r, dict) and r.get("Métrica") == "BPA Diluido"), None)
            eps_a = next((r for r in fa if isinstance(r, dict) and r.get("Métrica") == "BPA Diluido"), None)
            if eps_q and eps_a:
                for k, q4_v in eps_q.items():
                    m_q4 = re.match(r"^(\d{4})-Q4$", k)
                    if m_q4:
                        yr = m_q4.group(1)
                        fy_v = num(eps_a.get(yr))
                        q4_n = num(q4_v)
                        q1_n = num(eps_q.get(f"{yr}-Q1"))
                        q2_n = num(eps_q.get(f"{yr}-Q2"))
                        if fy_v and q4_n and abs(fy_v) > 0.05 and abs(q4_n - fy_v) < 0.02 and (q1_n or q2_n):
                            row["issues"].append({"sev": "P0", "code": "Q4_ANNUAL_EPS_LEAK",
                                                  "msg": f"{k}={q4_n} igual al anual {yr}={fy_v}"})
    sm = pr.get("summary_metrics") if isinstance(pr, dict) else None
    if isinstance(sm, dict):
        cs = sm.get("capital_structure") or {}
        vl = sm.get("valuation") or {}
        px_p, sh_p, mc_p = num(pr.get("price")), num(cs.get("shares_out_mm")), num(cs.get("market_cap_mm"))
        if px_p and sh_p and mc_p and px_p > 0 and sh_p > 0 and mc_p > 0:
            calc_mc = px_p * sh_p
            if abs(calc_mc - mc_p) / mc_p > 0.03:
                row["issues"].append({"sev": "P1", "code": "MCAP_SHARES_MISMATCH",
                                      "msg": f"px*sh={calc_mc:.1f} vs mcap={mc_p:.1f}"})
        pb_v = num(vl.get("pb_ltm"))
        if pb_v is not None and pb_v > 250:
            row["issues"].append({"sev": "P0", "code": "PB_EXTREME", "msg": f"pb_ltm={pb_v} > 250"})
    row["quarterly_top_keys"] = sorted(fq.keys())[:30] if isinstance(fq, dict) else None
    row["peers_count"] = (len(peers.get("peers", [])) if isinstance(peers, dict) and isinstance(peers.get("peers"), list) else None)

    # history (para estadisticas y para sweep_tech.mjs)
    hist_dir = out / "history"
    hist_dir.mkdir(exist_ok=True)
    row["history"] = {}
    for name, rng, itv in HISTORY_SETS:
        if args.fast and name in INTRADAY:
            continue
        data = fetch(f"history_{name}", f"/company/{t}/history", params={"range": rng, "interval": itv}, slow=40)
        candles = ((data or {}).get("seriesByMetric") or {}).get("Price") if isinstance(data, dict) else None
        if candles:
            (hist_dir / f"{t}__{name}.json").write_text(json.dumps(
                {"ticker": t, "range": rng, "interval": itv, "isIntraday": bool(data.get("isIntraday")),
                 "candles": candles}), encoding="utf-8")
            last = candles[-1]
            row["history"][name] = {"n": len(candles), "last": last}
        else:
            row["history"][name] = {"n": 0}
            if name == "1y_1d":
                row["issues"].append({"sev": "P1", "code": "NO_CANDLES", "msg": "history 1y/1d sin velas"})
    return row


# ----------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default=os.getenv("VEKTOR_BASE", "https://vektor-terminal-theta.vercel.app/api/v1"))
    ap.add_argument("--out", default="out")
    ap.add_argument("--tickers", default="", help="lista separada por comas (default: los 44)")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--fast", action="store_true", help="omite 15m y 1h")
    ap.add_argument("--refresh", action="store_true", help="ignora cache en out/raw")
    ap.add_argument("--no-raw-in-zip", action="store_true", help="el zip solo lleva digests e history")
    args = ap.parse_args()

    tickers = [x.strip().upper() for x in args.tickers.split(",") if x.strip()] or ALL_TICKERS
    unknown = [x for x in tickers if x not in TICKER_BLOCK]
    if unknown:
        sys.exit(f"Tickers fuera del universo: {unknown}")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ident = os.getenv("VEKTOR_USER") or input("Usuario o email: ").strip()
    pw = os.getenv("VEKTOR_PASS") or getpass.getpass("Clave (no se guarda): ")
    api = Api(args.base, args.timeout)
    print(f"Login en {args.base} ...")
    api.login(ident, pw)
    del pw
    print(f"OK. Barriendo {len(tickers)} tickers con {args.workers} workers (puede tardar varios minutos)...")

    rows: list[dict] = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        futs = {ex.submit(process_ticker, api, t, out, args): t for t in tickers}
        for i, fu in enumerate(as_completed(futs), 1):
            t = futs[fu]
            try:
                r = fu.result()
            except Exception as e:  # no cortar el barrido por un ticker
                r = {"ticker": t, "block": TICKER_BLOCK[t], "issues": [{"sev": "P0", "code": "SCRIPT_EXC", "msg": repr(e)}]}
            rows.append(r)
            worst = min((x["sev"] for x in r.get("issues", [])), default="-")
            print(f"[{i:02d}/{len(tickers)}] {t:6s} issues={len(r.get('issues', []))} peor={worst} ({time.time() - t0:.0f}s)")
    rows.sort(key=lambda r: tickers.index(r["ticker"]))

    meta = {"generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(), "base": args.base, "tickers": tickers,
            "fast": args.fast, "universe_unique": len(ALL_TICKERS)}
    (out / "digest.json").write_text(json.dumps({"meta": meta, "tickers": rows}, ensure_ascii=False, indent=1,
                                                 default=str), encoding="utf-8")
    cols = ["ticker", "block", "profile", "primary_model", "cold_iv", "norm_iv", "delta_pct", "horizon_years",
            "ebit_margin_start", "ebit_margin_end", "flags_active", "currencies_seen", "issues_P0", "issues_P1", "issues_P2",
            "issue_codes"]
    with (out / "digest.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            iss = r.get("issues", [])
            w.writerow({**r, "flags_active": "|".join(map(str, r.get("flags_active") or [])),
                        "currencies_seen": "|".join(r.get("currencies_seen") or []),
                        "issues_P0": sum(i["sev"] == "P0" for i in iss), "issues_P1": sum(i["sev"] == "P1" for i in iss),
                        "issues_P2": sum(i["sev"] == "P2" for i in iss),
                        "issue_codes": "|".join(sorted({i["code"] for i in iss}))})

    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    zpath = out / f"vektor_audit_{stamp}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for fn in ("digest.json", "digest.csv"):
            z.write(out / fn, fn)
        for p in (out / "history").glob("*.json"):
            z.write(p, f"history/{p.name}")
        if not args.no_raw_in_zip:
            for p in (out / "raw").rglob("*.json"):
                z.write(p, f"raw/{p.relative_to(out / 'raw')}")
    print(f"\nListo. Digest: {out/'digest.json'} | Zip para pasar a Claude: {zpath} ({zpath.stat().st_size/1e6:.1f} MB)")
    print("Siguiente paso: node sweep_tech.mjs --in", out, "--repo <ruta al repo>  (auditoria tecnica sobre las velas guardadas)")


if __name__ == "__main__":
    main()