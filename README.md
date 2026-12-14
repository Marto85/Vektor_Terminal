# VektorTerminal — Terminal Financiera

Plataforma web full-stack *responsive* (instalable como **PWA** en Android, iOS y escritorio) de análisis fundamental, análisis técnico interactivo, valoración intrínseca, seguimiento macroeconómico, screening cuantitativo y gestión multi-cliente de carteras de inversión, construida sobre datos oficiales de la SEC (EDGAR), FRED y Yahoo Finance con persistencia en SQLite (local) y PostgreSQL en Neon (producción).

## Arquitectura en Producción

- **Frontend:** Vercel (`Root Directory: frontend`, proxy `/api/:path*` hacia Render mediante `frontend/vercel.json`).
- **Backend:** Render (`https://vektor-terminal.onrender.com`, chequeo de salud con DB en `/health` y keep-alive sin DB en `/ping` gestionado vía `cron-job.org` en franja `07:00–22:50 ART`).
- **Base de Datos:** PostgreSQL gestionada en Neon (`DATABASE_URL` normalizada automáticamente a `postgresql+psycopg2://`).
- **Acceso Móvil (PWA):** Se accede desde la misma URL de producción en Vercel y puede instalarse localmente como aplicación independiente en Android e iOS (ver sección 3 del [Manual de Usuario](docs/MANUAL_USUARIO.md) y la [Guía Visual con Capturas e Interpretación](docs/GUIA_VISUAL.md)).

## Ejecución Local (Git Bash)

1. **Iniciar Backend (FastAPI + Uvicorn):**
```bash
cd backend && source venv/Scripts/activate && uvicorn app.main:app --reload
```
El servidor queda disponible en `http://127.0.0.1:8000` (documentación interactiva en `/docs`, `/health` y `/ping`).

2. **Iniciar Frontend (React + Vite) en una segunda terminal:**
```bash
cd frontend && npm run dev
```
La aplicación queda disponible en `http://localhost:5173`.

3. **Pruebas Automatizadas y Verificación de Calidad:**
```bash
backend/venv/Scripts/pytest -v --cov=app --cov-fail-under=75 && npm --prefix frontend test -- --run && npm --prefix frontend run lint && npm --prefix frontend run build
```
*(El pipeline CI en `.github/workflows/qa.yml` ejecuta además `bandit -r app -ll -q`, `pip-audit` y `npm audit --audit-level=high` sobre Python 3.12 y Node 20).*

---

## Arquitectura y Stack Tecnológico

- **Backend:** Python 3 + FastAPI (`backend/app`)
  - **Autenticación Unificada, RBAC y OAuth 2.0:**
    - Control de acceso basado en roles (`superadmin`, `advisor`, `client`, `user`) con tokens JWT (`HS256`) almacenados en **cookie `HttpOnly`** (`vektor_access_token`, `SameSite=Lax`, `Secure` en producción) para el navegador y soporte `Authorization: Bearer` para clientes API, revocación mediante `token_version`, rotación obligatoria de clave inicial, cambio de email propio para `superadmin` y gestión administrativa de usuarios (`/api/v1/admin/users`).
    - Identidad desacoplada con nombre de usuario único (`username` alfanumérico de 3 a 32 caracteres) y correo electrónico (`email`), permitiendo iniciar sesión indistintamente con cualquiera de los dos.
    - Registro local controlado por entorno (`POST /api/v1/auth/register`): cerrado en producción por defecto (`closed`), habilitable mediante código de invitación (`VEKTOR_INVITE_CODE`) o abierto en desarrollo local; recuperación de usuario y contraseña mediante tokens temporales de 15 minutos (`PasswordResetToken`) con envío vía **SMTP** (ej. Gmail `smtp.gmail.com:587`) / **Resend** o salida en consola local; y autenticación federada OAuth 2.0 nativa con **Google** y **GitHub** (`BACKEND_PUBLIC_URL`, con auto-registro `client` e intercambio a cookie `HttpOnly` vía `/api/v1/auth/session-cookie`). Todos los endpoints analíticos y de sincronización (`/api/v1/*`) exigen autenticación (`get_current_user`) y `/company/{ticker}/filing-qa` cuenta con rate limit por usuario.
  - **Gestión de Clientes y Portafolios (CRM + PPP + TWR):** Legajos de clientes vinculados a asesores (`ClientProfile`), carteras con moneda base configurable y conversión FX automática de cotizaciones de mercado, registro de operaciones de compra, venta, dividendos y movimientos de caja (validando coherencia de moneda) con cálculo de Precio Promedio Ponderado (`PPP`), tenencias consolidadas y rendimiento ponderado por tiempo (**TWR — *Time-Weighted Return***) encadenado por sub-períodos de flujos externos con valuación histórica diaria de mercado.
  - **Estados Contables, Ratios y Asignación de Capital:** Extracción, compactación XBRL y estandarización desde `data.sec.gov` (formularios `10-K`, `10-Q`, `20-F` y `6-K`) con filtrado estricto de períodos trimestrales aislados (evitando mezcla de acumulados YTD), detección de moneda de reporte (`X-Reporting-Currency`) y respaldo normalizado, cálculo histórico de márgenes, retornos (ROIC con NOPAT neto de impuestos), Piotroski F-Score, Altman Z-Score, **ROIC / ROIIC**, **Reinvestment Rate**, **FCF ajustado por SBC** (*Stock-Based Compensation*) y descomposición **TSR Bridge**.
  - **Datos de Mercado y Normalización FX / FCF:** Cliente `yfinance` con conversión automática de moneda contable a moneda de cotización (`{FIN}{TRADE}=X` para ADRs de LatAm/internacionales), cálculo auditado de flujo de caja libre móvil (`FCF LTM = OCF LTM - |CapEx LTM|`), series históricas OHLCV intradiarias y de cierre (`15m`, `1h`, `1d`, `1wk`, `1mo`) cacheadas en `PriceHistoryCache` con estructura de capital anual histórica (acciones ajustadas por splits y deuda neta SEC) para *Market Cap* / *Enterprise Value*, y exclusión sectorial de métricas no aplicables en entidades financieras.
  - **Motores de Valoración y Auditoría de Rubros Extraordinarios:** DCF en 2 etapas unificado en backend (`dcf_engine.py`, convención **`mid_year=True`**, expansión vs. mantenimiento, ΔNWC sectorial, fade de crecimiento y `net_claims_mm` con interés minoritario, acciones preferentes, déficit de pensiones y deducción de inversiones en asociadas), WACC con tasa UST 10Y viva (`^TNX`), prima por país editable (`CRP`) y estructura de capital (`D/(D+E)`), DCF inverso (*Expectations Investing*), DDM, modelo bancario *Excess Return*, comparables sectoriales, comparador manual, Screener Fundamental y **Detector General de Rubros Extraordinarios** (anual y trimestral: compresión de margen por reinversión vs. deterioro, saltos de SG&A/OpEx, CapEx expansivo, tasa efectiva atípica, SBC y partidas no operativas) con **doble entrega** (*Realidad Fría* vs. *Sin Circunstancia Extraordinaria*).
  - **Panorama de Mercado, Macro Lab y Módulo Argentina:** Seguimiento de índices globales, curvas de rendimientos del Tesoro y **Macro Lab** con series reales ajustadas por inflación (`CPI`), tasas reales, diferenciales de crédito e historial `P/E` de índices (`S&P 500`, `Nasdaq 100`, etc.) con promedios históricos comparativos (`MacroSeriesCache`), más una pestaña dedicada a **Argentina** con Tablero Cambiario (`Mayorista A3500`, `Oficial`, `MEP`, `CCL`, brechas y canje), `Riesgo País (EMBI+)`, Renta Variable USD (`^MERV` / `ARGT`), **Visor de Trayectoria Interactiva** (`Línea + SMA20`, `Barras` y `Velas` diarias/semanales con comparativa dual), **Calculadora de Dólar Real Histórico** (actualizado por IPC Argentina desde 2002 con **empalme IPC Congreso 2007–2015** y toggle bilateral con `CPIAUCSL` de FRED), **Macroeconomía Oficial** (`BCRA v4.0`, `datos.gob.ar` INDEC/MECON), **Termómetro Social y Político** (`INDEC EPH`, `ODSA-UCA`, `UTDT ICG` con edición Superadmin en DB), **Bonos Soberanos y Provinciales USD** (`data912.com` con flujos step-up, paridad real, TIR y duration modificada) y grilla de noticias económicas/políticas RSS.
  - **Watchlists, Alertas SEC y Tesis de Inversión:** Listas de seguimiento con objetivos de precio, alertas de métricas fundamentales con preferencias de entrega (**Email** / **Push**) y **detección automática de nuevos filings SEC (`10-K`, `10-Q`, `20-F`, `6-K`) con caché de 12h en DB**, más generación de One-Pager Ejecutivo con extracción dimensional XBRL por *streaming* (`StatementBusinessSegmentsAxis`, `ProductOrServiceAxis`, `StatementGeographicalAxis`) y edición persistente (`CompanySegmentsCache`).
  - **Propiedad Institucional, Gurús 13F e Insiders (`13F` / `Form 4`):** Extracción, normalización y caché (TTL 12h) de tenedores institucionales (`13F`), módulo dedicado de **Gurús de Inversión** (`gurus_service.py` + `gurus_catalog.py`) con fondos referentes, gestor principal y compras/ventas trimestrales, y transacciones de directivos/ejecutivos (`Form 4`).
  - **Exportación Masiva e Informes Ejecutivos:** Generación de libros Excel `.xlsx` multi-solapa (`openpyxl`) con normalización contable anual o trimestral (7 hojas: *Resumen & Múltiplos*, *Resultados*, *Balance*, *Flujo de Efectivo*, *Ratios*, *Valoración* y *Propiedad e Insiders*) e informes ejecutivos `.pdf` vectoriales (`fpdf2`).
  - **Persistencia Dual, Caché L1 Zlib y Optimización de Egress en Neon:** SQLAlchemy con actualización automática de esquema al iniciar (`run_schema_migrations`), normalización a `postgresql+psycopg2://`, caché L1 en memoria comprimida con zlib (`CompressedRowCache` en `row_cache.py` validada por `last_updated` / `COUNT`), columna pre-parseada `CompanyData.parsed_summary`, proyecciones SQL livianas (`peek_company_cik()`, `peek_company_meta()`), endpoint de diagnóstico `GET /api/v1/internal/cache-stats` (`superadmin`), `/health` y `/ping` (sin consultas a DB).
- **Frontend:** React + Vite + React Router (`react-router-dom`) + Tailwind CSS + PWA (`frontend/src` y `frontend/public`)
  - Enrutamiento completo por URL (`/`, `/empresa/:ticker/:tab`, `/gurus`, `/gurus/:cik`, `/screener`, `/macro-lab`, `/argentina`, `/watchlists`, `/comparador`, con redirección automática a `/` ante sesiones no autenticadas y reseteo de scroll al inicio de cada sección), unificación de **Valoración y Modelos** en `ValuationTab.jsx` (*Múltiplos*, *Modelos* y *Competidores*, removiendo *Carteras y Clientes* y *Modelos de Valuación* duplicado de la navegación), *code-splitting* (`React.lazy` + `Suspense`) y división de chunks (`manualChunks` en `vite.config.js`), más rewrites SPA, proxy `/api` y cabeceras `no-cache` para el Service Worker en `frontend/vercel.json`.
  - Diseño adaptativo escritorio/móvil con anclaje de viewport (`fixed inset-0 md:static md:h-dvh`), soporte `safe-area-inset-bottom`, menú *drawer* y barra inferior de acceso rápido en pantallas chicas (`< 768px`), manifiesto web (`manifest.webmanifest`) y Service Worker (`sw.js`) con estrategia *Network-First* para instalación nativa en iOS, Android y escritorio.
  - **Pantalla de Bienvenida (`LandingPage.jsx`), Tema Claro/Oscuro y Cold-Start UX:** Portal público con paleta carbón/pizarra, selector de tema Claro / Oscuro (`ThemeContext`), barra lateral colapsable, gráfico interactivo OHLCV (`TradingView Lightweight Charts`), banner global de espera (`ServerWakeupBanner.jsx` + `client.js`, activo solo cuando el servidor aún no respondió en la sesión con umbral de 7s o ante errores transitorios), exportación `.xlsx` / `.pdf` / CSV y vista optimizada para impresión (`print:`).

## Estructura Principal del Proyecto

```text
Terminal Financiera/
├── .github/workflows/qa.yml               # Pipeline CI (pytest >=75% cov, bandit, pip-audit, lint, Vitest, build)
├── render.yaml                            # Blueprint de despliegue del backend en Render
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── endpoints.py               # Rutas REST analíticas (/market-overview, /macro-lab, /watchlists, /company/*, /export/*, /peers, /compare, /screener, /search)
│   │   │   ├── auth_routes.py             # Autenticación (/login, /register, /forgot-password, /reset-password, /oauth/*, /admin/users)
│   │   │   └── portfolio_routes.py        # Gestión de clientes, carteras, operaciones, cálculo PPP y TWR
│   │   ├── core/
│   │   │   ├── config.py                  # Configuración centralizada, normalización DATABASE_URL (psycopg2), secretos JWT, OAuth y SMTP/Resend
│   │   │   ├── row_cache.py               # Caché L1 en memoria comprimida con zlib (CompressedRowCache) para reducir egress en Neon
│   │   │   ├── sec_client.py              # Cliente SEC EDGAR con rate-limiting (XBRL CompanyFacts y submissions recientes)
│   │   │   ├── security.py                # Hashing bcrypt, emisión/verificación JWT y dependencias RBAC
│   │   │   └── yf_client.py               # Caché de mercado (TTL 4h), normalización FX y cálculo FCF LTM
│   │   ├── models/database.py             # Esquema SQLAlchemy (SQLite/PostgreSQL) y migraciones idempotentes
│   │   ├── services/
│   │   │   ├── auth_service.py            # Bootstrap superadmin, alta/validación de usuarios y recuperación
│   │   │   ├── email_service.py           # Envío de correos de recuperación (Resend / SMTP / consola local)
│   │   │   ├── oauth_service.py           # Flujo OAuth 2.0 nativo para Google y GitHub
│   │   │   ├── portfolio_service.py       # Lógica de portafolios, transacciones, Precio Promedio Ponderado (PPP) y TWR
│   │   │   ├── company_service.py         # Descarga y caché de hechos XBRL SEC y respaldo normalizado
│   │   │   ├── financial_parser.py        # Estandarización de Balance, Resultados y Flujo de Efectivo
│   │   │   ├── ratios_calculator.py       # Cálculo de ratios históricos, Piotroski, Altman Z, ROIIC, FCF post-SBC y TSR Bridge
│   │   │   ├── valuation_service.py       # Auditoría contable, consenso WS, DCF 2 etapas, DCF inverso y Excess Return
│   │   │   ├── thesis_service.py          # One-Pager ejecutivo y extracción dimensional XBRL
│   │   │   ├── ownership_service.py       # Propiedad institucional (13F) y operaciones de insiders (Form 4)
│   │   │   ├── gurus_service.py           # Seguimiento de carteras 13F de gurús de inversión y movimientos trimestrales
│   │   │   ├── export_service.py          # Generación de libros Excel (.xlsx) e informes ejecutivos PDF
│   │   │   ├── peers_service.py           # Comparables sectoriales y matriz manual
│   │   │   ├── screener_service.py        # Universo curado y sincronización por lotes
│   │   │   ├── market_overview_service.py # Panorama de mercado e historial de valuación de índices
│   │   │   ├── macro_lab_service.py       # Indicadores macroeconómicos, tasas y curvas
│   │   │   ├── argentina_service.py       # FX, Riesgo País, Merval/ARGT, Bonos (TIR/Paridad), Macro BCRA/INDEC, Social y Dólar Real
│   │   │   └── watchlist_service.py       # Gestión de watchlists, motor de alertas y detección de filings SEC
│   │   └── main.py                        # Punto de entrada FastAPI, CORS, routers y endpoint /health
│   ├── tests/                             # Suite de pruebas automatizadas con pytest
│   └── requirements.txt
└── frontend/
    ├── README.md
    ├── vercel.json                        # Rewrites SPA, proxy /api y cabeceras de caché para Service Worker
    ├── vite.config.js                     # Configuración Vite, Tailwind CSS, Vitest y manualChunks
    ├── index.html                         # Metadatos viewport, theme-color y enlace a manifest.webmanifest
    ├── public/
    │   ├── manifest.webmanifest           # Manifiesto PWA instalable (standalone, íconos y colores)
    │   ├── sw.js                          # Service Worker Network-First para actualización inmediata y fallback offline
    │   └── vektor-favicon.svg
    └── src/
        ├── api/client.js                  # Cliente Axios con interceptor JWT y manejo de sesión expirada
        ├── context/
        │   ├── authStore.js               # Contexto y hook useAuth
        │   └── AuthContext.jsx            # Estado de sesión, registro público, recuperación y callback OAuth
        ├── utils/
        │   ├── technicalIndicators.js     # Cálculo matemático de SMA, EMA, Bollinger, RSI, MACD, ATR y OBV
        │   └── technicalAnalysisModes.js  # Motor de diagnóstico técnico automático (Tendencia, Chartismo, Elliott+Fib, Momentum)
        ├── components/
        │   ├── auth/
        │   │   ├── LoginScreen.jsx        # Ingreso (usuario/email), registro, recuperación y OAuth Google/GitHub
        │   │   ├── ChangePasswordModal.jsx# Cambio de contraseña obligatorio u opcional
        │   │   └── UserManagementModal.jsx# Administración de usuarios y roles (superadmin)
        │   ├── HomeOverview.jsx           # Portal inicial responsive con buscador, accesos rápidos, pulso de mercado, radar y noticias
        │   ├── PortfoliosCRMTab.jsx       # Gestión de clientes, carteras y operaciones con PPP y TWR
        │   ├── MarketOverviewTab.jsx      # Panorama de mercado e índices
        │   ├── MacroLabTab.jsx            # Laboratorio macroeconómico y tasas
        │   ├── ArgentinaTab.jsx           # Tablero Argentina: FX, Visor Trayectoria, Dólar Real, Macro, Social, Bonos y Noticias
        │   ├── ServerWakeupBanner.jsx     # Aviso global y reintento automático durante cold-start de Render
        │   ├── WatchlistTab.jsx           # Listas de seguimiento y alertas
        │   ├── StockChart.jsx             # Gráfico histórico multi-métrica con indicadores y lentes de análisis técnico
        │   ├── CapitalStructurePanel.jsx  # Panel de escala, eficiencia, caja y múltiplos
        │   ├── FinancialHealthPanel.jsx   # Piotroski F-Score, Altman Z-Score, DuPont, ROIIC, FCF Post-SBC y TSR Bridge
        │   ├── ValuationTab.jsx           # Vista unificada: Múltiplos históricos, Modelos DCF/Excess Return y Competidores
        │   ├── GurusTab.jsx               # Catálogo de Gurús 13F por estilo de inversión y búsqueda
        │   ├── GuruDetailView.jsx         # Detalle de cartera 13F, gestor referente y cambios trimestrales
        │   ├── OwnershipInsidersTab.jsx   # Tenedores institucionales (13F) y operaciones de insiders (Form 4)
        │   ├── InvestmentThesisTab.jsx    # One-Pager ejecutivo de tesis de inversión y segmentos editables
        │   ├── ComparatorTab.jsx          # Comparador manual lado a lado (hasta 5 empresas)
        │   ├── ScreenerTab.jsx            # Buscador fundamental con presets, sync continuo en 2do plano, agrupación y CSV
        │   └── MetricInfoDrawer.jsx       # Glosario lateral de definiciones y rangos
        ├── __tests__/                     # Suite de pruebas automatizadas con Vitest
        ├── data/metricsGlossary.js
        ├── main.jsx                       # Punto de entrada React, ErrorBoundary global y registro PWA en producción
        └── App.jsx                        # Layout responsive desktop/mobile con carga diferida (React.lazy)
```