import re
import pandas as pd
from datetime import datetime, timedelta

FINANCIAL_STATEMENTS = {
    "Cuenta de Resultados": {
        "Ingresos Totales": [
            "RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet", "SalesRevenueGoodsNet",
            "Revenue", "InterestRevenueExpenseNet", "InterestAndSimilarIncome"
        ],
        "Coste de los bienes vendidos": [
            "CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold", "CostOfSales"
        ],
        "Beneficio Bruto": ["GrossProfit"],
        "Gastos de Venta, Generales y Administrativos": [
            "SellingGeneralAndAdministrativeExpense", "GeneralAndAdministrativeExpense", "SellingAndMarketingExpense",
            "AdministrativeExpense", "SellingGeneralAndAdministrativeExpenses"
        ],
        "Investigación y Desarrollo": ["ResearchAndDevelopmentExpense"],
        "Depreciación y Amortización": [
            "DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "Depreciation",
            "AmortizationOfIntangibleAssets", "DepreciationAndAmortisationExpense"
        ],
        "Otros Gastos Operativos": ["OtherOperatingIncomeExpenseNet", "OperatingCostsAndExpenses"],
        "Gastos Operativos Totales": ["OperatingExpenses"],
        "Beneficio Operativo": ["OperatingIncomeLoss", "ProfitLossFromOperatingActivities"],
        "Ingresos por Intereses": ["InvestmentIncomeInterest", "InterestIncomeExpenseNet", "InterestIncomeOperating", "FinanceIncome"],
        "Gastos por Intereses": ["InterestExpense", "InterestExpenseDebt", "InterestExpenseNet", "FinanceCosts"],
        "Ganancias (Pérdidas) Cambiarias": ["ForeignCurrencyTransactionGainLossBeforeTax"],
        "Ingresos (Gastos) No Operativos": ["OtherNonoperatingIncomeExpense", "NonoperatingIncomeExpense", "GainLossOnInvestments"],
        "Beneficio antes de Impuestos": [
            "IncomeLossFromContinuingOperationsBeforeTaxesExtraordinaryItemsNoncontrollingInterest",
            "IncomeLossFromContinuingOperationsBeforeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments",
            "IncomeLossFromContinuingOperationsBeforeTaxesDomestic",
            "ProfitLossBeforeTax"
        ],
        "Gasto por Impuesto a las Ganancias": ["IncomeTaxExpenseBenefit", "CurrentIncomeTaxExpenseBenefit", "IncomeTaxExpenseContinuingOperations"],
        "Beneficio Neto": ["NetIncomeLoss", "ProfitLoss", "ProfitLossAttributableToOwnersOfParent"],
        "BPA Básico": ["EarningsPerShareBasic", "BasicEarningsLossPerShare"],
        "BPA Diluido": ["EarningsPerShareDiluted", "DilutedEarningsLossPerShare"],
        "Acciones en Circulación (Básicas)": [
            "WeightedAverageNumberOfSharesOutstandingBasic",
            "WeightedAverageShares",
            "EntityCommonStockSharesOutstanding",
            "CommonStockSharesOutstanding",
        ],
        "Acciones en Circulación (Diluidas)": [
            "WeightedAverageNumberOfDilutedSharesOutstanding",
            "AdjustedWeightedAverageShares",
            "WeightedAverageNumberOfSharesOutstandingBasic",
            "EntityCommonStockSharesOutstanding",
        ],
    },
    "Balance de Situación": {
        "Efectivo y equivalentes": [
            "CashAndCashEquivalentsAtCarryingValue", "CashAndCashEquivalentsFairValueDisclosure", "CashAndCashEquivalents"
        ],
        "Inversiones a corto plazo": ["ShortTermInvestments", "AvailableForSaleSecuritiesCurrent", "OtherCurrentFinancialAssets"],
        "Cuentas por cobrar": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent", "TradeAndOtherCurrentReceivables"],
        "Inventario": ["InventoryNet", "Inventories"],
        "Gastos Pagados por Adelantado": ["PrepaidExpenseCurrent"],
        "Otros activos corrientes": ["OtherAssetsCurrent", "OtherCurrentNonfinancialAssets"],
        "Total activo corriente": ["AssetsCurrent", "CurrentAssets"],
        "Inmovilizado material neto (PP&E)": ["PropertyPlantAndEquipmentNet", "PropertyPlantAndEquipment"],
        "Activos por derecho de uso (Arrendamientos)": ["OperatingLeaseRightOfUseAsset", "RightofuseAssets"],
        "Fondo de comercio": ["Goodwill"],
        "Activos intangibles": ["IntangibleAssetsNetExcludingGoodwill", "IntangibleAssetsNet", "IntangibleAssetsOtherThanGoodwill"],
        "Inversiones a largo plazo": ["LongTermInvestments", "AvailableForSaleSecuritiesNoncurrent", "NoncurrentFinancialAssets"],
        "Inversiones en asociadas": ["EquityMethodInvestments", "InvestmentsInAffiliatesSubsidiariesAssociatesAndJointVentures"],
        "Otros activos no corrientes": ["OtherAssetsNoncurrent"],
        "Total activo no corriente": ["AssetsNoncurrent", "NoncurrentAssets"],
        "Total activo": ["Assets"],
        "Cuentas por pagar": ["AccountsPayableCurrent", "TradeAndOtherCurrentPayables"],
        "Gastos Acumulados": ["AccruedLiabilitiesCurrent"],
        "Deuda a corto plazo": ["ShortTermBorrowings", "LongTermDebtCurrent", "DebtCurrent", "CommercialPaper", "CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings"],
        "Arrendamientos Operativos Corrientes": ["OperatingLeaseLiabilityCurrent"],
        "Ingresos diferidos corrientes": ["ContractWithCustomerLiabilityCurrent", "DeferredRevenueCurrent"],
        "Otros pasivos corrientes": ["OtherLiabilitiesCurrent"],
        "Total pasivo corriente": ["LiabilitiesCurrent", "CurrentLiabilities"],
        "Deuda a largo plazo": ["LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations", "NoncurrentBorrowings"],
        "Arrendamientos Operativos No Corrientes": ["OperatingLeaseLiabilityNoncurrent"],
        "Déficit de pensiones": ["PensionAndOtherPostretirementDefinedBenefitPlansLiabilitiesNoncurrent", "PensionAndOtherPostretirementDefinedBenefitPlansLiabilitiesCurrentAndNoncurrent", "PostemploymentBenefitsLiabilityNoncurrent"],
        "Pasivos por Impuestos Diferidos": ["DeferredIncomeTaxLiabilitiesNet", "DeferredTaxLiabilities"],
        "Otros pasivos no corrientes": ["OtherLiabilitiesNoncurrent"],
        "Total pasivo no corriente": ["LiabilitiesNoncurrent", "NoncurrentLiabilities"],
        "Total pasivo": ["Liabilities"],
        "Interés minoritario": ["MinorityInterest", "NoncontrollingInterestInVariableInterestEntity", "RedeemableNoncontrollingInterestEquityCarryingAmount"],
        "Acciones preferentes": ["PreferredStockValue", "RedeemablePreferredStockCarryingAmount"],
        "Capital social": ["CommonStockValue", "CommonStockIncludingAdditionalPaidInCapital", "AdditionalPaidInCapital", "IssuedCapital"],
        "Ganancias retenidas": ["RetainedEarningsAccumulatedDeficit", "RetainedEarnings"],
        "Otro resultado integral acumulado": ["AccumulatedOtherComprehensiveIncomeLossNetOfTax"],
        "Patrimonio neto": [
            "StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
            "Equity", "EquityAttributableToOwnersOfParent"
        ]
    },
    "Estado de Flujo de Efectivo": {
        "Beneficio Neto (Flujo)": ["NetIncomeLoss", "ProfitLoss"],
        "Depreciación y Amortización (CFO)": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "Depreciation", "AdjustmentsForDepreciationAndAmortisationExpense"],
        "Compensación basada en acciones": ["ShareBasedCompensation", "ShareBasedCompensationArrangementByShareBasedPaymentAwardOptionsGrantsInPeriodGross"],
        "Impuestos diferidos": ["DeferredIncomeTaxExpenseBenefit"],
        "Ganancia/Pérdida por venta de activos": ["GainLossOnSaleOfPropertyPlantEquipment"],
        "Cambios en cuentas por cobrar": ["IncreaseDecreaseInAccountsReceivable"],
        "Cambios en inventario": ["IncreaseDecreaseInInventories"],
        "Cambios en cuentas por pagar": ["IncreaseDecreaseInAccountsPayable"],
        "Cambios en el capital de trabajo": ["IncreaseDecreaseInOperatingCapital", "ChangeInOperatingAssetsAndLiabilities"],
        "Efectivo de Operaciones (CFO)": ["NetCashProvidedByUsedInOperatingActivities", "CashFlowsFromUsedInOperatingActivities"],
        "Gastos de capital (CapEx)": [
            "PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
            "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"
        ],
        "Adquisiciones e Inversiones": ["PaymentsToAcquireBusinessesNetOfCashAcquired", "PaymentsToAcquireInvestments", "PaymentsToAcquireAvailableForSaleSecuritiesDebt"],
        "Venta de Inversiones": ["ProceedsFromSaleOfAvailableForSaleSecuritiesDebt", "ProceedsFromMaturitiesOfInvestments"],
        "Efectivo de Inversión (CFI)": ["NetCashProvidedByUsedInInvestingActivities", "CashFlowsFromUsedInInvestingActivities"],
        "Emisión de Deuda": ["ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfDebt"],
        "Pago de Deuda": ["RepaymentsOfLongTermDebt", "RepaymentsOfDebt"],
        "Pago de dividendos": ["PaymentsOfDividends", "PaymentsOfDividendsCommonStock", "DividendsPaidClassifiedAsFinancingActivities"],
        "Recompra de acciones": ["PaymentsForRepurchaseOfCommonStock"],
        "Efectivo de Financiación (CFF)": ["NetCashProvidedByUsedInFinancingActivities", "CashFlowsFromUsedInFinancingActivities"],
        "Efecto del tipo de cambio": ["EffectOfExchangeRateOnCashAndCashEquivalents"],
        "Efectivo Neto Generado": ["CashAndCashEquivalentsPeriodIncreaseDecrease", "IncreaseDecreaseInCashAndCashEquivalents"],
        "Flujo de caja libre (FCF)": ["FreeCashFlow"]
    }
}

ANNUAL_FORMS = ["10-K", "10-K/A", "20-F", "20-F/A", "40-F"]
QUARTERLY_FORMS = ["10-Q", "10-K", "10-Q/A", "10-K/A", "20-F", "20-F/A", "6-K"]

SUPPORTED_XBRL_TAGS: set[str] = {
    tag
    for section in FINANCIAL_STATEMENTS.values()
    for tags in section.values()
    for tag in tags
}


def _get_taxonomy_data(raw_facts: dict) -> dict:
    facts = raw_facts.get("facts", {})
    us_gaap = facts.get("us-gaap") if isinstance(facts.get("us-gaap"), dict) else {}
    ifrs_full = facts.get("ifrs-full") if isinstance(facts.get("ifrs-full"), dict) else {}
    merged: dict = {}
    # Si ifrs-full tiene más conceptos que us-gaap (ej. emisores 20-F como STNE con 1 tag residual en us-gaap),
    # priorizar ifrs-full para no perder la taxonomía principal ni su moneda de reporte.
    if len(ifrs_full) > len(us_gaap):
        merged.update(us_gaap)
        merged.update(ifrs_full)
    else:
        merged.update(ifrs_full)
        merged.update(us_gaap)
    if isinstance(facts.get("dei"), dict):
        for k, v in facts["dei"].items():
            if k not in merged:
                merged[k] = v
    return merged


def is_foreign_adr_filer(raw_facts: dict) -> bool:
    """
    Detecta si el emisor reporta ante la SEC como extranjero (IFRS o formularios 20-F / 40-F),
    donde las acciones en circulación suelen expresarse en ordinarias locales y no en ADRs.
    """
    facts = raw_facts.get("facts") or {}
    if isinstance(facts.get("ifrs-full"), dict) and facts["ifrs-full"]:
        return True
    us_gaap = facts.get("us-gaap") or {}
    for tag in ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "Assets", "NetIncomeLoss"):
        tag_obj = us_gaap.get(tag)
        if not isinstance(tag_obj, dict):
            continue
        for entries in (tag_obj.get("units") or {}).values():
            for entry in entries:
                form = str(entry.get("form") or "").upper()
                if form in ("20-F", "20-F/A", "40-F"):
                    return True
                if form in ("10-K", "10-K/A"):
                    return False
    return False


def normalize_historical_shares(
    shares_raw: float,
    split_factor: float,
    current_shares_mm: float,
    is_foreign_adr: bool,
) -> float:
    """
    Ajusta acciones históricas por splits y, solo en emisores extranjeros (20-F/40-F/IFRS),
    normaliza la relación ordinaria/ADR cuando supera 2.5x respecto a las acciones ADR actuales.
    """
    if shares_raw <= 0:
        return current_shares_mm
    sf = float(split_factor or 1.0)
    raw = float(shares_raw)
    if sf > 1.0 and current_shares_mm > 0 and not is_foreign_adr:
        # Los 10-K recientes en SEC EDGAR suelen reexpresar años previos ya ajustados por split;
        # evitar multiplicar dos veces si raw ya está en la escala de current_shares_mm.
        if raw * sf > current_shares_mm * 2.2 and raw <= current_shares_mm * 2.2:
            sf = 1.0
    shares = raw * sf
    if current_shares_mm > 0:
        if is_foreign_adr and shares > (current_shares_mm * 2.5):
            adr_ratio = round(shares / current_shares_mm)
            return (shares / adr_ratio) if adr_ratio >= 2 else current_shares_mm
        if shares < (current_shares_mm * 0.15):
            return current_shares_mm
    return shares


def detect_reporting_currency(raw_facts: dict) -> str:
    """
    Detecta la moneda original en la que están expresados los estados financieros de SEC EDGAR
    (ej. 'USD' para empresas estadounidenses/MELI, 'ARS' para BMA, 'BRL' para PBR/NU, 'TWD' para TSM).
    """
    yf_curr = str((raw_facts.get("_yf_fallback") or {}).get("currency") or "").strip().upper()
    gaap_data = _get_taxonomy_data(raw_facts)
    probe_tags = (
        "Assets",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "InterestRevenueExpenseNet",
        "NetIncomeLoss",
        "ProfitLoss",
        "CashAndCashEquivalentsAtCarryingValue",
    )
    cutoff_year = datetime.now().year - 2
    cutoff_date = f"{cutoff_year}-01-01"
    recent_counts: dict[str, int] = {}
    all_counts: dict[str, int] = {}
    for tag in probe_tags:
        tag_obj = gaap_data.get(tag)
        if isinstance(tag_obj, dict):
            units = tag_obj.get("units") or {}
            for uk, entries in units.items():
                if isinstance(uk, str) and len(uk) == 3 and uk.isalpha() and isinstance(entries, list):
                    ccy = uk.upper()
                    all_counts[ccy] = all_counts.get(ccy, 0) + len(entries)
                    recent_n = sum(
                        1
                        for e in entries
                        if isinstance(e, dict)
                        and (str(e.get("end") or "") >= cutoff_date or int(e.get("fy") or 0) >= cutoff_year)
                    )
                    if recent_n > 0:
                        recent_counts[ccy] = recent_counts.get(ccy, 0) + recent_n
    counts = recent_counts if recent_counts else all_counts
    if counts:
        # Priorizar la moneda con mayor cobertura de hechos (ej. TWD en 20-F de TSM vs pocas traducciones USD)
        best_ccy = max(counts.items(), key=lambda kv: kv[1])[0]
        if best_ccy != "USD":
            return best_ccy
        if yf_curr and len(yf_curr) == 3 and yf_curr.isalpha() and yf_curr != "USD" and yf_curr in counts:
            return yf_curr
        return "USD"
    if len(yf_curr) == 3 and yf_curr.isalpha():
        return yf_curr
    return "USD"


def _split_factor_for_end_date(end_str: str, splits_map: dict[str, float], filed_str: str = "") -> float:
    """Factor acumulado de stock splits ocurridos después de la presentación (o fecha de cierre si falta filed)."""
    ref_date = filed_str or end_str
    if not splits_map or not ref_date:
        return 1.0
    mult = 1.0
    for sp_date, ratio in splits_map.items():
        if sp_date > ref_date and float(ratio) > 0:
            mult *= float(ratio)
    return mult


def _pick_unit_key(units_keys: list[str], rep_ccy: str, standard_name: str) -> str:
    """Elige una unidad consistente con la moneda de reporte (evitando mezclar USD y moneda local)."""
    if not units_keys:
        return ""
    if "Acciones" in standard_name:
        return "shares" if "shares" in units_keys else units_keys[0]
    if "BPA" in standard_name:
        pref = f"{rep_ccy}/shares"
        if pref in units_keys:
            return pref
        for uk in units_keys:
            if uk.upper().startswith(f"{rep_ccy}/"):
                return uk
        return "USD/shares" if "USD/shares" in units_keys else units_keys[0]
    if rep_ccy in units_keys:
        return rep_ccy
    for uk in units_keys:
        if uk.upper() == rep_ccy:
            return uk
    return "USD" if "USD" in units_keys else units_keys[0]


def extract_annual_metrics(raw_facts: dict) -> list:
    gaap_data = _get_taxonomy_data(raw_facts)
    yf_annual_fb: dict[str, dict[str, float]] = raw_facts.get("_yf_fallback", {}).get("annual", {})

    if not gaap_data and not yf_annual_fb:
        raise ValueError("No se encontraron datos contables en SEC ni en el respaldo de mercado.")
    
    rep_ccy = detect_reporting_currency(raw_facts)
    splits_map: dict[str, float] = raw_facts.get("_yf_fallback", {}).get("splits", {}) or {}
    extracted_data = []
    current_year = datetime.now().year
    years_range = [str(y) for y in range(current_year - 6, current_year + 1)]
    
    for statement, metrics in FINANCIAL_STATEMENTS.items():
        for standard_name, possible_tags in metrics.items():
            found_tag = False
            for tag in possible_tags:
                if tag in gaap_data:
                    units_keys = list(gaap_data[tag].get("units", {}).keys())
                    if not units_keys:
                        continue
                    
                    unit_key = _pick_unit_key(units_keys, rep_ccy, standard_name)
                    units = gaap_data[tag]["units"][unit_key]
                    added_for_tag = 0
                    
                    for entry in units:
                        if entry.get("form") in ANNUAL_FORMS and entry.get("fp") == "FY":
                            if statement != "Balance de Situación" and "Acciones" not in standard_name and entry.get("start") and entry.get("end"):
                                try:
                                    d_start = datetime.strptime(entry["start"], "%Y-%m-%d")
                                    d_end = datetime.strptime(entry["end"], "%Y-%m-%d")
                                    if (d_end - d_start).days < 300:
                                        continue
                                except ValueError:
                                    pass

                            fy = str(entry.get("fy"))
                            if entry.get("end"):
                                end_str = str(entry["end"])
                                fy_end = end_str[:4]
                                # Cierres de 52/53 semanas en los primeros días de enero corresponden al ejercicio anterior
                                if len(end_str) >= 10 and end_str[5:7] == "01" and end_str[8:10].isdigit() and int(end_str[8:10]) <= 7 and fy_end.isdigit():
                                    fy_end = str(int(fy_end) - 1)
                                if fy not in years_range or fy_end in years_range:
                                    fy = fy_end

                            if fy in years_range:
                                val = entry.get("val", 0.0)
                                if "BPA" not in standard_name:
                                    val = val / 1000000.0
                                end_s = str(entry.get("end") or "")
                                filed_s = str(entry.get("filed") or "")
                                sp_f = _split_factor_for_end_date(end_s or f"{fy}-12-31", splits_map, filed_s)
                                if sp_f != 1.0:
                                    if "Acciones" in standard_name:
                                        val = val * sp_f
                                    elif "BPA" in standard_name:
                                        val = val / sp_f
                                
                                extracted_data.append({
                                    "Categoría": statement,
                                    "Métrica": standard_name,
                                    "Año": fy,
                                    "Valor": val,
                                    "end": str(entry.get("end") or ""),
                                    "filed": str(entry.get("filed") or ""),
                                })
                                added_for_tag += 1
                    if added_for_tag == 0:
                        continue
                    found_tag = True
                    # Para Ingresos Totales, evaluar también Revenues/SalesRevenueNet por si ASC 606 excluye ingresos fintech (ej. MELI)
                    if standard_name == "Ingresos Totales" and tag == "RevenueFromContractWithCustomerExcludingAssessedTax":
                        continue
                    # Si SG&A tomó solo GeneralAndAdministrativeExpense, sumar SellingAndMarketingExpense si existe
                    if (
                        standard_name == "Gastos de Venta, Generales y Administrativos"
                        and tag == "GeneralAndAdministrativeExpense"
                        and "SellingAndMarketingExpense" in gaap_data
                    ):
                        sm_units_keys = list(gaap_data["SellingAndMarketingExpense"].get("units", {}).keys())
                        if sm_units_keys:
                            sm_uk = "USD" if "USD" in sm_units_keys else sm_units_keys[0]
                            sm_entries: dict[str, tuple[str, str, float]] = {}
                            for sm_e in gaap_data["SellingAndMarketingExpense"]["units"][sm_uk]:
                                if sm_e.get("form") in ANNUAL_FORMS and sm_e.get("fp") == "FY":
                                    sm_fy = str(sm_e.get("end") or "")[:4] or str(sm_e.get("fy"))
                                    if sm_fy in years_range:
                                        sort_k = (str(sm_e.get("end") or ""), str(sm_e.get("filed") or ""))
                                        prev_sm = sm_entries.get(sm_fy)
                                        if not prev_sm or sort_k >= (prev_sm[0], prev_sm[1]):
                                            sm_entries[sm_fy] = (sort_k[0], sort_k[1], float(sm_e.get("val", 0.0)) / 1000000.0)
                            for row_ex in extracted_data:
                                if row_ex["Métrica"] == standard_name and row_ex["Año"] in sm_entries:
                                    row_ex["Valor"] = float(row_ex["Valor"]) + sm_entries[row_ex["Año"]][2]
                    break
            
            if not found_tag:
                for y in years_range:
                    extracted_data.append({
                        "Categoría": statement,
                        "Métrica": standard_name,
                        "Año": y,
                        "Valor": 0.0,
                        "end": "",
                        "filed": "",
                    })
    
    df = pd.DataFrame(extracted_data)
    if df.empty:
        return []
    
    df = df.sort_values(by=["end", "filed", "Valor"], kind="mergesort")
    df = df.drop_duplicates(subset=["Categoría", "Métrica", "Año"], keep="last")
    df_pivot = df.pivot(index=["Categoría", "Métrica"], columns="Año", values="Valor").reset_index()
    
    for y in years_range:
        if y not in df_pivot.columns:
            df_pivot[y] = 0.0
    df_pivot = df_pivot.fillna(0.0)

    # Rellenar cualquier métrica/año que haya quedado en 0.0 desde el respaldo normalizado de yfinance
    if yf_annual_fb:
        for idx, row in df_pivot.iterrows():
            m_name = str(row["Métrica"])
            fb_years = yf_annual_fb.get(m_name, {})
            if fb_years:
                for y in years_range:
                    curr_v = float(str(df_pivot.at[idx, y] or 0.0))
                    if curr_v == 0.0 and y in fb_years and fb_years[y] != 0.0:
                        df_pivot.at[idx, y] = float(fb_years[y])

    def get_val(metric, y) -> float:
        idx = df_pivot.index[df_pivot['Métrica'] == metric].tolist()
        if idx:
            try:
                return float(str(df_pivot.at[idx[0], y]))
            except (ValueError, TypeError):
                return 0.0
        return 0.0

    def set_val(metric, y, val: float):
        idx = df_pivot.index[df_pivot['Métrica'] == metric].tolist()
        if idx:
            df_pivot.at[idx[0], y] = float(val)

    def safe_div(num, den):
        if den == 0.0 or den is None:
            return 0.0
        return num / den

    # MOTOR DE CONTINGENCIA
    for y in years_range:
        if get_val("Ingresos Totales", y) == 0.0:
            cogs_y = get_val("Coste de los bienes vendidos", y)
            gp_y = get_val("Beneficio Bruto", y)
            if cogs_y != 0.0 and gp_y != 0.0:
                set_val("Ingresos Totales", y, gp_y + cogs_y)
        if get_val("Beneficio Bruto", y) == 0.0:
            set_val("Beneficio Bruto", y, get_val("Ingresos Totales", y) - get_val("Coste de los bienes vendidos", y))
        if get_val("Gastos Operativos Totales", y) == 0.0:
            bruto_y = get_val("Beneficio Bruto", y)
            op_y = get_val("Beneficio Operativo", y)
            if bruto_y != 0.0 and op_y != 0.0:
                set_val("Gastos Operativos Totales", y, bruto_y - op_y)
            else:
                set_val(
                    "Gastos Operativos Totales",
                    y,
                    get_val("Gastos de Venta, Generales y Administrativos", y)
                    + get_val("Investigación y Desarrollo", y)
                    + get_val("Otros Gastos Operativos", y),
                )
        if get_val("Beneficio Operativo", y) == 0.0:
            set_val("Beneficio Operativo", y, get_val("Beneficio Bruto", y) - get_val("Gastos Operativos Totales", y))
        if get_val("Beneficio antes de Impuestos", y) == 0.0:
            set_val("Beneficio antes de Impuestos", y, get_val("Beneficio Operativo", y) - get_val("Gastos por Intereses", y) + get_val("Ingresos (Gastos) No Operativos", y))

        if get_val("Total pasivo corriente", y) == 0.0:
            set_val("Total pasivo corriente", y, get_val("Cuentas por pagar", y) + get_val("Deuda a corto plazo", y) + get_val("Ingresos diferidos corrientes", y) + get_val("Gastos Acumulados", y) + get_val("Otros pasivos corrientes", y))
        if get_val("Total pasivo no corriente", y) == 0.0:
            tot_pasivo = get_val("Total pasivo", y)
            pasivo_corr = get_val("Total pasivo corriente", y)
            if tot_pasivo > 0:
                set_val("Total pasivo no corriente", y, tot_pasivo - pasivo_corr)
            else:
                set_val("Total pasivo no corriente", y, get_val("Deuda a largo plazo", y) + get_val("Arrendamientos Operativos No Corrientes", y) + get_val("Pasivos por Impuestos Diferidos", y) + get_val("Otros pasivos no corrientes", y))
        if get_val("Total pasivo", y) == 0.0:
            set_val("Total pasivo", y, get_val("Total pasivo corriente", y) + get_val("Total pasivo no corriente", y))
        if get_val("Patrimonio neto", y) == 0.0:
            tot_act = get_val("Total activo", y)
            tot_pas = get_val("Total pasivo", y)
            if tot_act > 0 and tot_pas > 0:
                set_val("Patrimonio neto", y, tot_act - tot_pas)

        if get_val("Flujo de caja libre (FCF)", y) == 0.0:
            cfo = get_val("Efectivo de Operaciones (CFO)", y)
            capex = get_val("Gastos de capital (CapEx)", y)
            set_val("Flujo de caja libre (FCF)", y, cfo - capex)

    ordered_rows = []
    for cat, metrics in FINANCIAL_STATEMENTS.items():
        for metric in metrics.keys():
            row = df_pivot[(df_pivot['Categoría'] == cat) & (df_pivot['Métrica'] == metric)]
            if not row.empty:
                r_dict = row.iloc[0].to_dict()
                clean_dict = {"Categoría": r_dict["Categoría"], "Métrica": r_dict["Métrica"]}
                for y in years_range:
                    clean_dict[y] = r_dict.get(y, 0.0)
                ordered_rows.append(clean_dict)
                
                if metric == "Ingresos Totales":
                    pct_row = {"Categoría": cat, "Métrica": "% De cambio interanual", "is_pct": True, "is_sub": True}
                    for i, y in enumerate(years_range):
                        if i == 0:
                            pct_row[y] = 0.0
                        else:
                            prev = get_val(metric, years_range[i-1])
                            curr = get_val(metric, y)
                            pct_row[y] = 0.0 if curr == 0.0 else safe_div(curr - prev, prev) * 100
                    ordered_rows.append(pct_row)

                if metric == "Beneficio Bruto":
                    pct_row = {"Categoría": cat, "Métrica": "% Márgenes brutos", "is_pct": True, "is_sub": True}
                    for y in years_range:
                        pct_row[y] = safe_div(get_val(metric, y), get_val("Ingresos Totales", y)) * 100
                    ordered_rows.append(pct_row)

                if metric == "Beneficio Operativo":
                    pct_row = {"Categoría": cat, "Métrica": "% Márgenes operativos", "is_pct": True, "is_sub": True}
                    for y in years_range:
                        pct_row[y] = safe_div(get_val(metric, y), get_val("Ingresos Totales", y)) * 100
                    ordered_rows.append(pct_row)
                    
                if metric == "Flujo de caja libre (FCF)":
                    pct_row = {"Categoría": cat, "Métrica": "% Margen FCF", "is_pct": True, "is_sub": True}
                    for y in years_range:
                        pct_row[y] = safe_div(get_val(metric, y), get_val("Ingresos Totales", y)) * 100
                    ordered_rows.append(pct_row)

    for r in ordered_rows:
        for y in years_range:
            if y in r and isinstance(r[y], (int, float)):
                r[y] = round(r[y], 2)
            
    return ordered_rows


def _resolve_yf_quarter_period_key(
    date_str: str,
    period_end_dates: dict[str, datetime],
    fy_end_month: int | None,
) -> str:
    """Mapea una fecha de cierre trimestral de yfinance al period_key fiscal de SEC (evitando duplicados)."""
    dt = datetime.strptime(date_str, "%Y-%m-%d")

    best_key = None
    best_diff = 19
    for p_k, sec_dt in period_end_dates.items():
        diff = abs((dt - sec_dt).days)
        if diff < best_diff or (diff == best_diff and not p_k.endswith("-FY")):
            best_diff = diff
            best_key = p_k
    if best_key is not None:
        return best_key.replace("-FY", "-Q4") if best_key.endswith("-FY") else best_key

    adj_dt = dt - timedelta(days=7) if dt.day <= 7 else dt
    if fy_end_month and 1 <= fy_end_month <= 12 and fy_end_month != 12:
        months_into_fy = (adj_dt.month - fy_end_month - 1) % 12 + 1
        q_num = (months_into_fy - 1) // 3 + 1
        fy = adj_dt.year + 1 if adj_dt.month > fy_end_month else adj_dt.year
        return f"{fy}-Q{q_num}"

    q_num = (adj_dt.month - 1) // 3 + 1
    return f"{adj_dt.year}-Q{q_num}"


def extract_quarterly_metrics(raw_facts: dict) -> list:
    gaap_data = _get_taxonomy_data(raw_facts)
    yf_fb_root: dict = raw_facts.get("_yf_fallback", {})
    yf_q_fb: dict[str, dict[str, float]] = yf_fb_root.get("quarterly", {})
    yf_q_by_date: dict[str, dict[str, float]] = yf_fb_root.get("quarterly_by_date", {})

    if not gaap_data and not yf_q_fb and not yf_q_by_date:
        raise ValueError("No se encontraron datos trimestrales en SEC ni en el respaldo de mercado.")
    
    current_year = datetime.now().year
    target_years = [current_year + 1 - i for i in range(6)]
    
    found_periods = set()
    period_end_dates: dict[str, datetime] = {}
    fy_end_months: list[int] = []
    for tag_data in gaap_data.values():
        for units in tag_data.get("units", {}).values():
            for entry in units:
                fy = entry.get("fy", 0)
                fp = entry.get("fp", "")
                form = entry.get("form", "")
                
                if fy in target_years and form in QUARTERLY_FORMS:
                    if fp in ["Q1", "Q2", "Q3", "Q4", "FY"]:
                        p_k = f"{fy}-{fp}"
                        found_periods.add(p_k)
                        end_s = str(entry.get("end") or "")
                        if end_s:
                            try:
                                end_dt = datetime.strptime(end_s, "%Y-%m-%d")
                                prev_dt = period_end_dates.get(p_k)
                                if prev_dt is None or end_dt > prev_dt:
                                    period_end_dates[p_k] = end_dt
                                if fp in ("FY", "Q4"):
                                    adj_end = end_dt - timedelta(days=7) if end_dt.day <= 7 else end_dt
                                    fy_end_months.append(adj_end.month)
                            except ValueError:
                                pass

    fy_end_month: int | None = None
    if fy_end_months:
        fy_end_month = max(set(fy_end_months), key=fy_end_months.count)

    resolved_yf_q: dict[str, dict[str, float]] = {}
    if yf_q_by_date:
        for m_name, d_map in yf_q_by_date.items():
            resolved_yf_q[m_name] = {}
            for d_str, val in d_map.items():
                try:
                    p_k = _resolve_yf_quarter_period_key(d_str, period_end_dates, fy_end_month)
                    found_periods.add(p_k)
                    if p_k not in resolved_yf_q[m_name] or resolved_yf_q[m_name][p_k] == 0.0:
                        resolved_yf_q[m_name][p_k] = val
                except ValueError:
                    pass
    else:
        resolved_yf_q = yf_q_fb
        for p_map in yf_q_fb.values():
            for p_k in p_map.keys():
                found_periods.add(p_k)
                        
    rep_ccy = detect_reporting_currency(raw_facts)
    splits_map: dict[str, float] = raw_facts.get("_yf_fallback", {}).get("splits", {}) or {}
    extracted_data = []
    for statement, metrics in FINANCIAL_STATEMENTS.items():
        for standard_name, possible_tags in metrics.items():
            found_tag = False
            for tag in possible_tags:
                if tag in gaap_data:
                    units_keys = list(gaap_data[tag].get("units", {}).keys())
                    if not units_keys:
                        continue
                    
                    unit_key = _pick_unit_key(units_keys, rep_ccy, standard_name)
                    units = gaap_data[tag]["units"][unit_key]
                    added_for_tag = 0
                    
                    for entry in units:
                        fy = entry.get("fy", 0)
                        fp = entry.get("fp", "")
                        form = entry.get("form", "")
                        
                        if fy in target_years and form in QUARTERLY_FORMS:
                            if fp in ["Q1", "Q2", "Q3", "Q4", "FY"]:
                                if (
                                    statement != "Balance de Situación"
                                    and "Acciones" not in standard_name
                                    and entry.get("start")
                                    and entry.get("end")
                                ):
                                    try:
                                        d_start = datetime.strptime(entry["start"], "%Y-%m-%d")
                                        d_end = datetime.strptime(entry["end"], "%Y-%m-%d")
                                        days = (d_end - d_start).days
                                        if fp == "FY" and days < 300:
                                            continue
                                        if fp in ("Q1", "Q2", "Q3", "Q4") and (days < 65 or days > 120):
                                            continue
                                    except ValueError:
                                        pass
                                period_key = f"{fy}-{fp}"
                                val = entry.get("val", 0.0)
                                if "BPA" not in standard_name:
                                    val = val / 1000000.0
                                end_s = str(entry.get("end") or "")
                                filed_s = str(entry.get("filed") or "")
                                sp_f = _split_factor_for_end_date(end_s or f"{fy}-12-31", splits_map, filed_s)
                                if sp_f != 1.0:
                                    if "Acciones" in standard_name:
                                        val = val * sp_f
                                    elif "BPA" in standard_name:
                                        val = val / sp_f
                                
                                extracted_data.append({
                                    "Categoría": statement,
                                    "Métrica": standard_name,
                                    "Periodo": period_key,
                                    "Valor": val,
                                    "end": str(entry.get("end") or ""),
                                    "filed": str(entry.get("filed") or ""),
                                })
                                added_for_tag += 1
                    if added_for_tag == 0:
                        continue
                    found_tag = True
                    if standard_name == "Ingresos Totales" and tag == "RevenueFromContractWithCustomerExcludingAssessedTax":
                        continue
                    break
            
            if not found_tag:
                for fp in found_periods:
                    extracted_data.append({
                        "Categoría": statement,
                        "Métrica": standard_name,
                        "Periodo": fp,
                        "Valor": 0.0,
                        "end": "",
                        "filed": "",
                    })
                    
    df = pd.DataFrame(extracted_data)
    if df.empty:
        return []
    
    df = df.sort_values(by=["end", "filed", "Valor"], kind="mergesort")
    df = df.drop_duplicates(subset=["Categoría", "Métrica", "Periodo"], keep="last")
    present_cells: set[tuple[str, str]] = {
        (str(r["Métrica"]), str(r["Periodo"]))
        for _, r in df.iterrows()
        if str(r.get("end") or "") != "" or str(r.get("filed") or "") != ""
    }
    df_pivot = df.pivot(index=["Categoría", "Métrica"], columns="Periodo", values="Valor").reset_index()
    
    for y in target_years:
        for p in ["Q1", "Q2", "Q3", "Q4", "FY"]:
            col = f"{y}-{p}"
            if col not in df_pivot.columns:
                df_pivot[col] = 0.0
    df_pivot = df_pivot.fillna(0.0)

    if resolved_yf_q:
        for idx, row in df_pivot.iterrows():
            m_name = str(row["Métrica"])
            fb_periods = resolved_yf_q.get(m_name, {})
            for p_k, val in fb_periods.items():
                if p_k in df_pivot.columns:
                    curr_v = float(str(df_pivot.at[idx, p_k] or 0.0))
                    if curr_v == 0.0 and val != 0.0:
                        df_pivot.at[idx, p_k] = float(val)
                        present_cells.add((m_name, str(p_k)))

    for y in target_years:
        fy_col = f"{y}-FY"
        q1_col = f"{y}-Q1"
        q2_col = f"{y}-Q2"
        q3_col = f"{y}-Q3"
        q4_col = f"{y}-Q4"
        
        for idx, row in df_pivot.iterrows():
            cat = row['Categoría']
            m_lbl = str(row.get("Métrica", ""))
            fy_val = float(str(df_pivot.at[idx, fy_col]))
            q1_val = float(str(df_pivot.at[idx, q1_col]))
            q2_val = float(str(df_pivot.at[idx, q2_col]))
            q3_val = float(str(df_pivot.at[idx, q3_col]))
            q4_val = float(str(df_pivot.at[idx, q4_col]))
            
            if (m_lbl, q4_col) not in present_cells and q4_val == 0.0 and fy_val != 0.0:
                if cat == "Balance de Situación" or "Acciones" in m_lbl:
                    df_pivot.at[idx, q4_col] = fy_val
                    present_cells.add((m_lbl, q4_col))
                elif "BPA" in m_lbl:
                    continue
                elif (
                    (m_lbl, q1_col) in present_cells
                    and (m_lbl, q2_col) in present_cells
                    and (m_lbl, q3_col) in present_cells
                    and q1_val != 0.0
                    and q2_val != 0.0
                    and q3_val != 0.0
                ):
                    calc_q4 = fy_val - (q1_val + q2_val + q3_val)
                    if m_lbl == "Ingresos Totales":
                        avg_q123 = (q1_val + q2_val + q3_val) / 3.0
                        if calc_q4 <= 0.0 or avg_q123 <= 0.0 or calc_q4 < 0.30 * avg_q123 or calc_q4 > 2.50 * avg_q123:
                            continue
                    df_pivot.at[idx, q4_col] = calc_q4
                    present_cells.add((m_lbl, q4_col))

        # Cálculo seguro de BPA Q4 (nunca copiar fy_val anual a Q4)
        for bpa_lbl, sh_lbl in (("BPA Básico", "Acciones Básicas"), ("BPA Diluido", "Acciones Diluidas")):
            bpa_rows = df_pivot.index[df_pivot["Métrica"] == bpa_lbl].tolist()
            if not bpa_rows:
                continue
            bpa_idx = bpa_rows[0]
            if (bpa_lbl, q4_col) in present_cells or float(str(df_pivot.at[bpa_idx, q4_col] or 0.0)) != 0.0:
                continue
            fy_eps = float(str(df_pivot.at[bpa_idx, fy_col] or 0.0))
            q1_eps = float(str(df_pivot.at[bpa_idx, q1_col] or 0.0))
            q2_eps = float(str(df_pivot.at[bpa_idx, q2_col] or 0.0))
            q3_eps = float(str(df_pivot.at[bpa_idx, q3_col] or 0.0))

            ni_rows = df_pivot.index[df_pivot["Métrica"] == "Beneficio Neto"].tolist()
            sh_rows = df_pivot.index[df_pivot["Métrica"] == sh_lbl].tolist()
            ratio_eps: float | None = None
            if ni_rows and sh_rows and ("Beneficio Neto", q4_col) in present_cells:
                ni_q4 = float(str(df_pivot.at[ni_rows[0], q4_col] or 0.0))
                sh_q4 = float(str(df_pivot.at[sh_rows[0], q4_col] or 0.0))
                if sh_q4 > 0.0:
                    ratio_eps = ni_q4 / sh_q4

            has_q123_eps = (
                fy_eps != 0.0
                and (bpa_lbl, q1_col) in present_cells
                and (bpa_lbl, q2_col) in present_cells
                and (bpa_lbl, q3_col) in present_cells
            )
            if has_q123_eps:
                calc_eps = fy_eps - (q1_eps + q2_eps + q3_eps)
                if ratio_eps is not None and abs(calc_eps - ratio_eps) > max(0.5, abs(ratio_eps) * 0.5):
                    df_pivot.at[bpa_idx, q4_col] = ratio_eps
                else:
                    df_pivot.at[bpa_idx, q4_col] = calc_eps
                present_cells.add((bpa_lbl, q4_col))
            elif ratio_eps is not None:
                df_pivot.at[bpa_idx, q4_col] = ratio_eps
                present_cells.add((bpa_lbl, q4_col))

    active_quarters = set()
    for fp in found_periods:
        parts = fp.split('-')
        if len(parts) == 2:
            y, q = parts
            if q == 'FY':
                active_quarters.add(f"{y}-Q4")
            else:
                active_quarters.add(fp)
                
    all_quarters = []
    for y in sorted(target_years):
        for q in ["Q1", "Q2", "Q3", "Q4"]:
            all_quarters.append(f"{y}-{q}")
            
    periods_range = [q for q in all_quarters if q in active_quarters][-16:]

    def get_val(metric, p) -> float:
        idx = df_pivot.index[df_pivot['Métrica'] == metric].tolist()
        if idx:
            try:
                return float(str(df_pivot.at[idx[0], p]))
            except (ValueError, TypeError):
                return 0.0
        return 0.0

    def set_val(metric, p, val: float):
        idx = df_pivot.index[df_pivot['Métrica'] == metric].tolist()
        if idx:
            df_pivot.at[idx[0], p] = float(val)

    def safe_div(num, den):
        if den == 0.0 or den is None:
            return 0.0
        return num / den

    for p in periods_range:
        if get_val("Ingresos Totales", p) == 0.0:
            cogs_p = get_val("Coste de los bienes vendidos", p)
            gp_p = get_val("Beneficio Bruto", p)
            if cogs_p != 0.0 and gp_p != 0.0:
                set_val("Ingresos Totales", p, gp_p + cogs_p)
                if ("Coste de los bienes vendidos", p) in present_cells and ("Beneficio Bruto", p) in present_cells:
                    present_cells.add(("Ingresos Totales", p))
        if get_val("Beneficio Bruto", p) == 0.0:
            rev_p = get_val("Ingresos Totales", p)
            cogs_p = get_val("Coste de los bienes vendidos", p)
            set_val("Beneficio Bruto", p, rev_p - cogs_p)
            if ("Ingresos Totales", p) in present_cells and ("Coste de los bienes vendidos", p) in present_cells:
                present_cells.add(("Beneficio Bruto", p))
        if get_val("Gastos Operativos Totales", p) == 0.0:
            bruto_p = get_val("Beneficio Bruto", p)
            op_p = get_val("Beneficio Operativo", p)
            if bruto_p != 0.0 and op_p != 0.0:
                set_val("Gastos Operativos Totales", p, bruto_p - op_p)
            else:
                set_val(
                    "Gastos Operativos Totales",
                    p,
                    get_val("Gastos de Venta, Generales y Administrativos", p)
                    + get_val("Investigación y Desarrollo", p)
                    + get_val("Otros Gastos Operativos", p),
                )
        if get_val("Beneficio Operativo", p) == 0.0:
            set_val("Beneficio Operativo", p, get_val("Beneficio Bruto", p) - get_val("Gastos Operativos Totales", p))
        if get_val("Beneficio antes de Impuestos", p) == 0.0:
            set_val("Beneficio antes de Impuestos", p, get_val("Beneficio Operativo", p) - get_val("Gastos por Intereses", p) + get_val("Ingresos (Gastos) No Operativos", p))

        if get_val("Total pasivo corriente", p) == 0.0:
            set_val("Total pasivo corriente", p, get_val("Cuentas por pagar", p) + get_val("Deuda a corto plazo", p) + get_val("Ingresos diferidos corrientes", p) + get_val("Gastos Acumulados", p) + get_val("Otros pasivos corrientes", p))
        if get_val("Total pasivo no corriente", p) == 0.0:
            tot_pasivo = get_val("Total pasivo", p)
            pasivo_corr = get_val("Total pasivo corriente", p)
            if tot_pasivo > 0:
                set_val("Total pasivo no corriente", p, tot_pasivo - pasivo_corr)
            else:
                set_val("Total pasivo no corriente", p, get_val("Deuda a largo plazo", p) + get_val("Arrendamientos Operativos No Corrientes", p) + get_val("Pasivos por Impuestos Diferidos", p) + get_val("Otros pasivos no corrientes", p))
        if get_val("Total pasivo", p) == 0.0:
            set_val("Total pasivo", p, get_val("Total pasivo corriente", p) + get_val("Total pasivo no corriente", p))
        if get_val("Patrimonio neto", p) == 0.0:
            tot_act = get_val("Total activo", p)
            tot_pas = get_val("Total pasivo", p)
            if tot_act > 0 and tot_pas > 0:
                set_val("Patrimonio neto", p, tot_act - tot_pas)

        if get_val("Flujo de caja libre (FCF)", p) == 0.0:
            cfo = get_val("Efectivo de Operaciones (CFO)", p)
            capex = get_val("Gastos de capital (CapEx)", p)
            set_val("Flujo de caja libre (FCF)", p, cfo - capex)

    ordered_rows = []
    for cat, metrics in FINANCIAL_STATEMENTS.items():
        for metric in metrics.keys():
            row = df_pivot[(df_pivot['Categoría'] == cat) & (df_pivot['Métrica'] == metric)]
            if not row.empty:
                r_dict = row.iloc[0].to_dict()
                clean_dict = {"Categoría": r_dict["Categoría"], "Métrica": r_dict["Métrica"]}
                for p in periods_range:
                    clean_dict[p] = r_dict.get(p, 0.0) if (metric, p) in present_cells else None
                ordered_rows.append(clean_dict)
                
                if metric == "Ingresos Totales":
                    pct_row = {"Categoría": cat, "Métrica": "% De cambio intertrimestral", "is_pct": True, "is_sub": True}
                    for p in periods_range:
                        idx_all = all_quarters.index(p)
                        if idx_all > 0:
                            prev_p = all_quarters[idx_all - 1]
                            if (metric, p) not in present_cells or (metric, prev_p) not in present_cells:
                                pct_row[p] = None
                            else:
                                prev = get_val(metric, prev_p)
                                curr = get_val(metric, p)
                                pct_row[p] = None if curr == 0.0 or prev == 0.0 else safe_div(curr - prev, prev) * 100
                        else:
                            pct_row[p] = None
                    ordered_rows.append(pct_row)

                if metric == "Beneficio Bruto":
                    pct_row = {"Categoría": cat, "Métrica": "% Márgenes brutos", "is_pct": True, "is_sub": True}
                    for p in periods_range:
                        if (metric, p) not in present_cells or ("Ingresos Totales", p) not in present_cells:
                            pct_row[p] = None
                        else:
                            pct_row[p] = safe_div(get_val(metric, p), get_val("Ingresos Totales", p)) * 100
                    ordered_rows.append(pct_row)

                if metric == "Beneficio Operativo":
                    pct_row = {"Categoría": cat, "Métrica": "% Márgenes operativos", "is_pct": True, "is_sub": True}
                    for p in periods_range:
                        if (metric, p) not in present_cells or ("Ingresos Totales", p) not in present_cells:
                            pct_row[p] = None
                        else:
                            pct_row[p] = safe_div(get_val(metric, p), get_val("Ingresos Totales", p)) * 100
                    ordered_rows.append(pct_row)
                    
                if metric == "Flujo de caja libre (FCF)":
                    pct_row = {"Categoría": cat, "Métrica": "% Margen FCF", "is_pct": True, "is_sub": True}
                    for p in periods_range:
                        if (metric, p) not in present_cells or ("Ingresos Totales", p) not in present_cells:
                            pct_row[p] = None
                        else:
                            pct_row[p] = safe_div(get_val(metric, p), get_val("Ingresos Totales", p)) * 100
                    ordered_rows.append(pct_row)

    for r in ordered_rows:
        for p in periods_range:
            if p in r and isinstance(r[p], (int, float)):
                r[p] = round(r[p], 2)
            
    return ordered_rows


_QUARTER_COL_RE = re.compile(r"^(\d{4})-Q([1-4])$")


def _quarter_index(col: str) -> int | None:
    m = _QUARTER_COL_RE.match(str(col).strip())
    if not m:
        return None
    return int(m.group(1)) * 4 + int(m.group(2))


def build_ttm_series(
    raw_facts: dict,
    fx_rate: float = 1.0,
    quarterly_rows: list | None = None,
) -> dict:
    """
    Construye agregados TTM reales sumando los últimos 4 trimestres consecutivos aislados
    para rubros de flujo, más RUNRATE2 (últimos 2 trimestres × 2) y saldos de balance
    del último trimestre. Si faltan trimestres consecutivos, marca is_complete=False.
    """
    rows = quarterly_rows
    if rows is None:
        try:
            rows = extract_quarterly_metrics(raw_facts)
        except Exception:
            rows = []

    if not rows:
        return {
            "is_complete": False,
            "source": "annual_fallback",
            "cutoff_label": None,
            "quarters_used": [],
            "ttm": {},
            "runrate2": {},
            "latest_balance": {},
            "rev_yoy_2q_pct": None,
            "quality_warning": "Sin serie trimestral SEC; se utiliza ejercicio anual o respaldo Yahoo.",
        }

    rev_row = next((r for r in rows if r.get("Métrica") == "Ingresos Totales"), None)
    all_q_cols = sorted(
        {
            k
            for r in rows
            for k in r.keys()
            if _quarter_index(k) is not None
        },
        key=lambda c: _quarter_index(c) or 0,
    )
    active_q = [
        c for c in all_q_cols
        if rev_row is not None and float(rev_row.get(c) or 0.0) > 0.0
    ]

    if len(active_q) < 4:
        return {
            "is_complete": False,
            "source": "annual_fallback",
            "cutoff_label": active_q[-1] if active_q else None,
            "quarters_used": active_q,
            "ttm": {},
            "runrate2": {},
            "latest_balance": {},
            "rev_yoy_2q_pct": None,
            "quality_warning": "Menos de 4 trimestres consecutivos con ingresos; se usa ejercicio anual.",
        }

    last_4 = active_q[-4:]
    q_indices = [_quarter_index(c) for c in last_4]
    is_consecutive = all(
        q_indices[i] is not None and q_indices[i - 1] is not None and (q_indices[i] - q_indices[i - 1] == 1)
        for i in range(1, 4)
    )
    if not is_consecutive:
        return {
            "is_complete": False,
            "source": "annual_fallback",
            "cutoff_label": last_4[-1],
            "quarters_used": last_4,
            "ttm": {},
            "runrate2": {},
            "latest_balance": {},
            "rev_yoy_2q_pct": None,
            "quality_warning": f"Hueco en la secuencia trimestral ({', '.join(last_4)}); se usa anual.",
        }

    last_2 = last_4[-2:]
    last_q = last_4[-1]
    ttm_flows: dict[str, float] = {}
    runrate2: dict[str, float] = {}
    latest_balance: dict[str, float] = {}

    for r in rows:
        m_name = str(r.get("Métrica") or "")
        cat = str(r.get("Categoría") or "")
        if not m_name or r.get("is_pct"):
            continue
        is_share_metric = "Acciones" in m_name or "BPA" in m_name
        mult = 1.0 if is_share_metric else float(fx_rate or 1.0)

        if cat == "Balance de Situación":
            latest_balance[m_name] = round(float(r.get(last_q) or 0.0) * mult, 2)
        else:
            s4 = sum(float(r.get(c) or 0.0) for c in last_4) * mult
            s2 = sum(float(r.get(c) or 0.0) for c in last_2) * 2.0 * mult
            ttm_flows[m_name] = round(s4, 2)
            runrate2[m_name] = round(s2, 2)

    rev_yoy_2q_pct = None
    if rev_row is not None and len(active_q) >= 6:
        idx_map = {_quarter_index(c): c for c in active_q}
        prev_pairs = [idx_map.get((_quarter_index(c) or 0) - 4) for c in last_2]
        if all(prev_pairs):
            cur_2 = sum(float(rev_row.get(c) or 0.0) for c in last_2)
            prv_2 = sum(float(rev_row.get(c) or 0.0) for c in prev_pairs if c)
            if prv_2 > 0:
                rev_yoy_2q_pct = round(((cur_2 - prv_2) / prv_2) * 100.0, 2)

    return {
        "is_complete": True,
        "source": "sec_ttm",
        "cutoff_label": last_q,
        "quarters_used": last_4,
        "ttm": ttm_flows,
        "runrate2": runrate2,
        "latest_balance": latest_balance,
        "rev_yoy_2q_pct": rev_yoy_2q_pct,
        "quality_warning": None,
    }