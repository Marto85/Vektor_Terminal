# Frontend — VektorTerminal

Interfaz web *responsive* e instalable como **PWA (*Progressive Web App*)** desarrollada en **React + Vite + Tailwind CSS** para análisis fundamental, análisis técnico interactivo, valoración intrínseca, seguimiento macroeconómico, gestión multi-cliente de portafolios y presentación de tesis de inversión.

## Ejecución en Desarrollo (Git Bash)

Desde la raíz del proyecto:

```bash
cd frontend && npm run dev
```

*(Requiere que el backend FastAPI esté corriendo en `http://127.0.0.1:8000`).*

## Pruebas Automatizadas y Linter

```bash
cd frontend && npm test -- --run && npm run lint
```

## Compilación para Producción

```bash
cd frontend && npm run build
```

## Despliegue en Producción (Vercel)

- **Root Directory:** `frontend`
- **Build Command:** `npm run build` · **Output Directory:** `dist`
- **Proxy y Rewrites (`vercel.json`):** redirige `/api/:path*` hacia el backend desplegado en Render (`https://vektor-terminal.onrender.com/api/:path*`) bajo el mismo dominio (evitando problemas de CORS en llamadas cotidianas) y resuelve las rutas SPA hacia `/index.html`, fijando `Cache-Control: no-cache, no-store, must-revalidate` sobre `/sw.js`.

## Arquitectura y Librerías Principales

- **React + Vite + React Router (`react-router-dom`) + Code-Splitting (`vite.config.js` + `App.jsx`):** Estructura SPA modular con rutas dedicadas por vista (`/`, `/empresa/:ticker/:tab`, `/gurus`, `/gurus/:cik`, `/screener`, `/macro-lab`, `/argentina`, `/watchlists`, `/comparador`), redirección automática a `/` para usuarios no autenticados, reseteo automático del scroll al cambiar de sección, protección por sesión en **cookie `HttpOnly`** y control de acceso por roles (`superadmin`, `advisor`, `client`, `user`). Implementa carga diferida (`React.lazy` + `Suspense`) en módulos secundarios y separación de dependencias (`vendor-react`, `vendor-charts`, `vendor-ui`) mediante `manualChunks` para optimizar el bundle inicial en producción.
- **PWA Instalable (`manifest.webmanifest` + `sw.js`):** Instalable en Android, iOS y escritorio mediante Service Worker activo en producción (`import.meta.env.PROD`) con estrategia **Network-First** y activación inmediata (`skipWaiting` + `clients.claim`) para evitar pantallas en blanco tras nuevos deploys, además de descarga directa de libros Excel multi-solapa (`.xlsx`) e informes ejecutivos en PDF (`.pdf`).
- **Autenticación, Sesión y Preferencias (`AuthContext` + `LoginScreen`):** Soporta inicio de sesión con nombre de usuario o correo electrónico mediante **cookie `HttpOnly`** (`withCredentials: true`, sin almacenar JWT en `localStorage`), registro local controlado por entorno (`closed`, `invite` con código de invitación o `open` en local), recuperación de credenciales por email/código temporal de 15 minutos, flujo OAuth 2.0 nativo con **Google** y **GitHub** (con auto-registro `client` e intercambio a cookie `HttpOnly`), cambio de email propio para `superadmin` y preferencias de notificaciones (Email / Push).
- **Módulos Unificados y Nuevas Vistas (`ValuationTab.jsx`, `GurusTab.jsx`, `MacroLabTab.jsx`):** Valoración y Modelos integrados en una sola vista (`Múltiplos`, `Modelos` y `Competidores`, con redirección desde `/modelos` y remoción de *Carteras y Clientes* y *Modelos de Valuación* duplicado de la barra lateral), seguimiento institucional de **Gurús 13F** (`GurusTab.jsx` + `GuruDetailView.jsx`), **Macro Lab** con series reales ajustadas por inflación (`CPI`) e historial `P/E` de índices (`S&P 500`, `Nasdaq 100`), y utilidades centralizadas de formato numérico (`utils/format.js`).
- **Axios & Lucide React:** Cliente HTTP centralizado (`apiClient`) con `withCredentials: true` (cookie `HttpOnly`), detector inteligente de *cold-start* (`ServerWakeupBanner` con umbral de `7000 ms` solo antes de la primera respuesta o ante errores transitorios), descarga binaria `blob` e iconografía.
- **Tailwind CSS & Diseño Mobile-First (`App.jsx` + `HomeOverview.jsx`):** Adaptación responsiva con anclaje de viewport móvil (`fixed inset-0 md:static md:h-dvh`), soporte de área segura inferior (`env(safe-area-inset-bottom)`), menú lateral fijo en escritorio (`>= 768px`), menú desplegable tipo *drawer* y barra inferior fija de acceso rápido en móvil (`< 768px`), grillas adaptativas de 2 columnas en pantalla principal, tablas contables con primera columna fija (`sticky left-0`), cursor interactivo global en controles clickeables y reglas `@media print` (`print:`) para exportación limpia a PDF en el módulo de Tesis de Inversión.
- **Lightweight Charts (`lightweight-charts`) + Motor Técnico (`technicalIndicators.js` / `technicalAnalysisModes.js`):** Gráficos históricos OHLCV multi-métrica (incluyendo *Market Cap* y *Enterprise Value* con indicador de fuente de estructura de capital histórica SEC vs. aproximación actual) con temporalidades intradiarias y de cierre (`15m`, `1h`, `1D`, `1 Sem`), indicadores técnicos configurables (`SMA 20/50/200`, `EMA 12/26`, `Bollinger`, `RSI`, `MACD`, `ATR`, `OBV`, `Media Vol`) y 4 lentes automáticas de análisis técnico validadas por volumen (`Tendencia y Medias`, `Chartismo`, `Elliott + Fibonacci`, `Momentum y Volatilidad`).
- **Recharts:** Gráficos de torta por unidad de negocio/geografía, distribución de carteras y series combinadas de trayectoria financiera.
- **Axios & Lucide React:** Cliente HTTP centralizado (`apiClient`) con inyección automática de `Authorization: Bearer` e interceptores de expiración, descarga binaria `blob` e iconografía.