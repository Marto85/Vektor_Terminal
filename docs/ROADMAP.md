# Roadmap de Desarrollo — VektorTerminal

Documento vivo de arquitectura y evolución funcional de **VektorTerminal**.

---

## Etapas Completadas

- [x] **Etapas 1 a 7 — Núcleo Analítico y Macro:** Portal de Mercado, Estados Financieros auditados SEC/EDGAR (10-K / 10-Q / 20-F), Comparador de empresas, Multi-Watchlist y Alertas, Ratios Avanzados (DuPont, Piotroski F-Score, Altman Z-Score), Modelos de Valuación (Auto/Manual) y Macro Lab.
- [x] **Etapa 8 — Tesis de Inversión / One-Pager Ejecutivo:** Ficha ejecutiva para clientes con resumen de negocio, extracción dimensional XBRL de segmentos operativos y geográficos, trayectoria financiera 5Y, puente de valuación intrínseca, riesgos clave y exportación a PDF/impresión.
- [x] **Etapa 9A — DCF Inverso (*Expectations Investing*) y Valuación Didáctica:** Cálculo por bisección del crecimiento implícito en precio a 5 y 10 años (corporativas y bancos), escenarios rápidos y ajuste fino de parámetros, semáforo de múltiplos LTM vs. Mediana 5Y, lectura relativa frente a competidores y guías metodológicas en los 4 modelos.
- [x] **Etapa 9B (Transversal — Arquitectura QA):** Suite de pruebas automatizadas Backend + Frontend (`backend/tests/` con `pytest` y `frontend/src/__tests__/` con `Vitest`) cubriendo parsers contables, motores de valuación y endpoints críticos, dejándola como puerta de control obligatoria antes de cada `push` futuro.
- [x] **Etapa 10 — Inteligencia Institucional y Exportación Masiva:** Propiedad Institucional (formularios SEC `13F`), Operaciones de *Insiders* (`Form 4`) y exportación masiva de reportes y estados financieros a `.xlsx` (libro multi-solapa de 7 hojas) y `.pdf` (informe ejecutivo vectorial).
- [x] **Etapa 11 — Arquitectura Multi-Usuario, Roles y Permisos:** Sistema de autenticación JWT y control de acceso basado en roles (`superadmin`, `advisor`, `client`), rotación de contraseña inicial y panel de administración de usuarios.
- [x] **Etapa 12 — Gestión de Clientes y Portafolios de Inversión:** Legajos de clientes, carteras multi-moneda, registro de operaciones con cálculo de Precio Promedio Ponderado (`PPP`), tenencias consolidadas y métricas de rendimiento.
- [x] **Etapa 13 — Autenticación Unificada, Registro Público, Recuperación y OAuth 2.0:** Separación de `username` único y `email`, registro público abierto con rol `client`, recuperación de usuario y clave con tokens temporales de 15 minutos (`PasswordResetToken`) y soporte nativo OAuth 2.0 para **Google** y **GitHub**.
- [x] **Etapa 14A — Análisis Técnico (Motor de Indicadores y Gráfico Avanzado):** Incorporación de indicadores técnicos configurables sobre `Lightweight Charts` (`SMA 20/50/200`, `EMA 12/26`, `Bollinger`, `RSI`, `MACD`, `ATR`, `OBV`, `Media Vol`), múltiples temporalidades (`15m`, `1h`, `1D`, `1 Sem`), vista en pantalla completa y limpieza rápida de indicadores.
- [x] **Etapa 14B — Análisis Técnico por Enfoque Seleccionable (Niveles Automáticos con Confirmación de Volumen):** Selector de lente metodológica (`Tendencia y Medias`, `Chartismo`, `Elliott + Fibonacci`, `Momentum y Volatilidad`) con trazado automático sobre el gráfico y validación transversal mediante `RVOL` y flujo `OBV`.
- [x] **Etapa 14C — Rigor Fundamental Avanzado, Catalizadores SEC y TWR en Carteras:**
  - **Asignación de Capital y Dilución Real:** cálculo histórico de **ROIIC** (interanual y acumulado multi-año), **Tasa de Reinversión**, crecimiento intrínseco sostenible, **FCF ajustado por SBC** (*Stock-Based Compensation*) con alerta de dilución económica, variación neta de acciones diluidas y **TSR Bridge**.
  - **Alerta Automática de Nuevos Filings SEC:** detección deduplicada de nuevos reportes `10-K`, `10-Q`, `20-F` y `6-K` en EDGAR (últimos 30 días) para los emisores en Watchlist con notificación directa en la campana de alertas.
  - **Auditoría de Portafolios con TWR y Dividendos:** incorporación de rendimiento ponderado por tiempo (**TWR — *Time-Weighted Return***) encadenado por sub-períodos de flujos externos y registro de dividendos/movimientos de caja en el módulo de Carteras & CRM.
- [x] **Etapa 15 — Adaptación Responsive y Versión Mobile (PWA):**
  - **Navegación Mobile y Anclaje de Viewport:** contenedor anclado en móvil (`fixed inset-0 md:static md:h-dvh`), soporte `safe-area-inset-bottom`, menú lateral desplegable (*drawer*) con cierre táctil, barra inferior fija de acceso rápido en pantallas chicas (`< 768px`) y grillas adaptativas de 2 columnas en `HomeOverview`.
  - **Tablas Financieras Responsivas:** scroll horizontal fluido con primera columna fija (`sticky left-0`) y ancho optimizado en dispositivos móviles.
  - **Progressive Web App (PWA):** configuración de `manifest.webmanifest`, ícono vectorial instalable y *service worker* (`sw.js`) con estrategia *Network-First* y activación inmediata (`skipWaiting`) para instalar la terminal en iOS, Android y escritorio.
- [x] **Etapa 16 — Despliegue en Producción (Neon PostgreSQL + Render + Vercel):**
  - **Persistencia en Neon y Backend en Render (`render.yaml` + `main.py`):** normalización explícita del driver a `postgresql+psycopg2://` (`psycopg2-binary`), endpoint de salud `/health` activo en `https://vektor-terminal.onrender.com/health` y migraciones automáticas idempotentes sin afectar SQLite local.
  - **Frontend en Vercel (`vite.config.js` + `App.jsx` + `vercel.json`):** carga diferida (`React.lazy` + `Suspense`), particionado de chunks (`manualChunks`), rewrites SPA/API apuntando al backend en Render y cabeceras `no-cache` para actualización automática del Service Worker.
- [x] **Etapa 17 — Módulo Argentina, Renta Fija USD y Gurús de Inversión (`13F`):**
  - **Mercado Argentino y Renta Fija (`argentina_service.py` + `ArgentinaTab.jsx`):** Tablero Cambiario (`Mayorista A3500`, `Oficial`, `MEP`, `CCL`), `Riesgo País (EMBI+)`, `^MERV` / `ARGT`, Visor de Trayectoria Interactiva, Calculadora de Dólar Real Histórico (IPC Argentina / bilateral `CPIAUCSL`), Macro BCRA/INDEC, Termómetro Social/Político editable por `superadmin`, y **Bonos Soberanos y Provinciales USD** con cupón step-up, paridad real, TIR y duration modificada.
  - **Gurús de Inversión (`gurus_service.py` + `GurusTab.jsx` + `GuruDetailView.jsx`):** seguimiento de carteras `13F` de fondos institucionales referentes agrupados por estilo (*GARP*, *Valor*, *Crecimiento agresivo*, *Otro*), identificación de gestor/CEO referente y análisis de compras, ventas e incrementos trimestrales.
- [x] **Etapa 18 — Unificación UX, Enrutamiento SPA, Macro Lab Avanzado y Hardening de Producción:**
  - **React Router DOM y Unificación de Valoración:** URLs dedicadas por vista (`/`, `/empresa/:ticker/:tab`, `/gurus`, `/gurus/:cik`, `/screener`, `/macro-lab`, `/argentina`, `/carteras`, etc.) con redirección a `/` sin sesión, y unificación de *Valoración* y *Modelos de Valuación* en `ValuationTab.jsx` (*Múltiplos*, *Modelos* y *Competidores*).
  - **Macro Lab Real y P/E Histórico:** series ajustadas por inflación (`CPI`) e historial `P/E` de índices (`S&P 500`, `Nasdaq 100`, etc.) con promedios históricos comparativos.
  - **OAuth 2.0, SMTP, Preferencias y QA Gate CI (`qa.yml`):** credenciales OAuth 2.0 activas en Google Cloud y GitHub, envío real de recuperación y alertas vía Gmail SMTP (`smtp.gmail.com:587`), cambio de email para `superadmin`, preferencias de alertas (Email / Push), umbral de cobertura backend `--cov-fail-under=75` (125 tests `pytest`, 27 tests `Vitest`), `bandit`, `pip-audit` y `npm audit`.
- [x] **Etapa 19 — Optimización de Egress en Neon y Mitigación de Cold Starts:**
  - **Caché L1 Zlib + `parsed_summary` + Proyecciones SQL:** implementación de `CompressedRowCache` (`row_cache.py`), resumen pre-parseado `CompanyData.parsed_summary`, proyecciones livianas (`peek_company_cik()`, `peek_company_meta()`, `macro_lab_v5`) y endpoint de diagnóstico `/api/v1/internal/cache-stats` (`superadmin`).
  - **Keep-Alive Sin DB (`/ping`):** endpoint `GET /ping` libre de consultas SQL conectado a `cron-job.org` en franja `07:00–22:50 ART` (y `.github/workflows/keepalive-warmup.yml` como respaldo) para evitar *cold starts* durante el horario operativo sin consumir cuota innecesaria de Neon ni de Render.
- [x] **Etapa 20 — Hardening de Sesión (`HttpOnly`), Rigor DCF, Argentina Empalme 2007–2015 y UX:**
  - **Seguridad de Sesión (`HttpOnly` Cookie) y Rate Limit:** migración de sesión del navegador desde `localStorage` a cookie `HttpOnly` (`vektor_access_token`, `SameSite=Lax`, `Secure` en producción, `POST /auth/session-cookie` y `POST /auth/logout`), auto-registro `client` en OAuth Google/GitHub, sanitizador `_clean_url()` para variables de entorno y rate limit por usuario en `/company/{ticker}/filing-qa`.
  - **Rigor en DCF (`mid_year=True` + `net_claims_mm`) y Traducción Resiliente:** activación de convención de mitad de año (`mid_year=True`) en `valuation_service.py`, extracción XBRL e incorporación de déficit de pensiones e inversiones en asociadas a `net_claims_mm`, y cadena de traducción a español `GoogleTranslator` -> `gtx` (`urllib.request`) -> `MyMemory` -> Wikipedia ES.
  - **Módulo Argentina y Limpieza de Navegación:** empalme de **IPC Congreso (2007–2015)** en la calculadora de Dólar Real Histórico con recálculo automático en pantalla, remoción de *Carteras y Clientes* y *Modelos de Valuación* duplicado de la barra lateral, reseteo de scroll al inicio de cada sección, conexión de `utils/format.js`, mejoras de accesibilidad en controles clickeables y detección inteligente de *cold-start* (`7000 ms` solo antes de la primera respuesta).

---

## Backlog Operativo Post-Despliegue (Producción)

- [x] **Poblado inicial del Screener en Neon:** universo curado sincronizado y operativo con actualización por lotes en segundo plano.
- [x] **Endurecimiento de seguridad y OAuth 2.0 en Render:** `ALLOWED_ORIGINS`, `FRONTEND_APP_URL`, `BACKEND_PUBLIC_URL`, Google/GitHub OAuth 2.0 y Gmail SMTP configurados en producción.
- [x] **Mitigación de *Cold Starts* en Render Free:** monitor externo configurado en `cron-job.org` cada 10 minutos (`07:00–22:50 ART`) apuntando a `https://vektor-terminal.onrender.com/ping`.
- [ ] **Entorno de Staging permanente (opcional):** replicar rama `staging` en Neon y servicio paralelo en Render según `docs/BACKUP_AND_STAGING.md`.

---

## Próximas Etapas Funcionales (Candidatas Etapa 20+)

- [ ] **Etapa 20A — Evaluación Automática de Alertas en Segundo Plano:** endpoint protegido por token invocable mediante cron externo para evaluar reglas de Watchlist y filings SEC periódicamente sin requerir sesión activa, enviando notificaciones por correo electrónico / push según preferencia del usuario.
- [ ] **Etapa 20B — Integración de CEDEARs y Valuación Local BYMA:** incorporación de ratios de conversión de CEDEARs y valuación simultánea en ARS y USD implícito (MEP/CCL) dentro del módulo de Carteras & CRM.

---

## Backlog de Refinamiento UX / Didáctico (Transversal)

- [x] **Módulo de Finanzas:** Incorporar tarjetas de lectura rápida arriba de cada estado contable (Resultados, Balance, Flujo de Efectivo y Ratios) para sintetizar generación de caja libre, posición de deuda/caja neta y evolución de retornos.
- [x] **Interacción Global de Interfaz:** Cursor `pointer` unificado en controles clickeables y pantallas de acceso responsivas.