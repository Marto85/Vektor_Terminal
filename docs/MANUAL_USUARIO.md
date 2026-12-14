# Manual de Usuario — VektorTerminal

## 1. Descripción General
**VektorTerminal** es una plataforma de investigación fundamental, análisis técnico interactivo, valoración de acciones globales y ADRs, y gestión de carteras de inversión. Integra estados contables oficiales de la SEC (EDGAR), series macroeconómicas, estimaciones de consenso y cotizaciones de mercado en una interfaz unificada *responsive* (instalable como aplicación PWA en Android, iOS y escritorio) con autenticación multi-usuario y persistencia en la nube.

> Para ver capturas de pantalla paso a paso y una guía práctica de cómo interpretar cada métrica y sección, consultá la [Guía Visual de Uso e Interpretación](GUIA_VISUAL.md).

---

## 2. Pantalla de Bienvenida, Acceso y Gestión de Cuenta

### Pantalla de Bienvenida
- Al ingresar por primera vez sin sesión activa, la plataforma presenta una **página de bienvenida** con el resumen de funcionalidades, recorrido visual interactivo y accesos directos a **Iniciar Sesión** y **Crear Cuenta**.

### Inicio de Sesión
- Podés ingresar escribiendo tu **nombre de usuario** o tu **correo electrónico** junto con tu contraseña (la sesión se mantiene segura mediante **cookie `HttpOnly`**).
- También podés acceder con un clic mediante tu cuenta de **Google** o **GitHub** (OAuth 2.0 activo en producción con alta automática como usuario `client` si es tu primer ingreso).
- *(Nota operativa: el servidor cuenta con monitoreo keep-alive en franja `07:00–22:50 ART`; fuera de ese horario, si estuvo inactivo más de 15 minutos, el primer inicio de sesión puede demorar unos segundos mientras despierta el backend).*

### Crear Cuenta (Registro por Invitación o Desarrollo)
- En entornos de producción privados, el auto-registro puede estar **cerrado** (solo un `superadmin` crea cuentas desde **Usuarios y Roles**) o habilitado mediante un **código de invitación** (`VEKTOR_INVITE_CODE`).
- Cuando el registro esté disponible, desde la pestaña **Crear cuenta** podés registrar un usuario nuevo completando un **nombre de usuario único** (3 a 32 caracteres en minúsculas, números, punto o guion bajo), tu **nombre completo**, un **correo electrónico**, el código de invitación (si aplica) y una **contraseña** de al menos 8 caracteres.
- Las cuentas creadas por registro ingresan automáticamente con el perfil **Cliente (`client`)**.

### Recuperar Usuario y Contraseña
1. Hacé clic en **¿Olvidaste tu usuario o clave?** en la pantalla de ingreso.
2. Ingresá el correo electrónico asociado a tu cuenta para recibir un recordatorio con tu nombre de usuario registrado y un código temporal válido por **15 minutos**.
3. Pegá el código recibido (o abrí directamente el enlace de recuperación) y definí una nueva contraseña para ingresar de inmediato.

### Roles y Administración de Usuarios
- **`client` / `user` (Cliente / Usuario):** acceso completo a investigación fundamental, watchlists, comparador, screener, gurús y consulta de su cartera asignada.
- **`advisor` (Asesor):** acceso a las herramientas de análisis más el módulo **Carteras & CRM** para gestionar legajos de clientes y registrar operaciones.
- **`superadmin` (Administrador):** acceso total al sistema y al panel **Usuarios y Roles** (en el menú lateral o en el menú de cuenta arriba a la derecha) para crear cuentas internas, asignar roles, vincular clientes con asesores y actualizar su propio correo electrónico desde la plataforma.

---

## 3. Búsqueda, Cabecera Global y Versión Mobile (PWA)
1. En la barra superior (o en el buscador central de *Inicio y Mercado*), escribí el **Ticker** o el nombre de la empresa (ej. `MSFT`, `AAPL`, `MELI`, `JPM`, `YPF`) y seleccioná una sugerencia del desplegable o presioná **Enter**.
2. La cabecera muestra la cotización actual en USD, la variación diaria y los botones de acción rápida:
   - **Agregar al tablero / En tu tablero:** guarda el emisor en una watchlist con objetivos de compra/venta y alertas.
   - **Mostrar / Ocultar gráfico:** despliega u oculta el panel superior con el gráfico interactivo y el resumen de métricas clave.
   - **Excel (.xlsx):** descarga un libro Excel multi-solapa (7 hojas: *Resumen & Múltiplos*, *Resultados*, *Balance*, *Flujo de Efectivo*, *Ratios*, *Valoración* y *Propiedad e Insiders*) respetando la periodicidad activa (*Anual* o *Trimestral*).
   - **Informe PDF:** genera y descarga un reporte ejecutivo vectorial en formato `.pdf` con tarjetas KPI, salud financiera, evolución contable anual, múltiplos históricos, expectativas implícitas y tenedores institucionales/insiders.
3. **Glosario interactivo (`i`):** en cualquier tabla o panel donde aparezca el ícono de información junto a una métrica, hacé clic para abrir el panel lateral con su definición, fórmula, criterios de interpretación y rangos de referencia.

### Navegación en Teléfonos
- **Menú y Barra Inferior Táctil:** al abrir el enlace de **VektorTerminal** desde un teléfono (`< 768px`), la barra lateral fija se reemplaza por un menú desplegable (**botón de menú** arriba a la izquierda) y una **barra inferior fija de acceso rápido** (*Inicio*, *Listas*, *Empresa activa* y *Más*). Al tocar cualquier sección de la barra lateral, la vista vuelve automáticamente al inicio superior de esa sección.
- **Tablas Adaptativas:** las tablas contables mantienen fija la columna de métricas (`sticky`) mientras deslizás horizontalmente los ejercicios anuales o trimestrales.

### Cómo Instalar VektorTerminal en el Celular (App Local / PWA)
La aplicación utiliza la misma URL web tanto en computadora como en teléfono, pero puede instalarse localmente en la pantalla de inicio para abrirse en pantalla completa sin la barra del navegador.

> **Importante:** No intentes instalarla desde el navegador interno de WhatsApp, Instagram o Telegram. Abrí primero el enlace directamente en **Google Chrome** (Android) o **Safari** (iPhone).

#### En Android (usando Google Chrome)
1. Abrí la URL de **VektorTerminal** en **Google Chrome**. *(Si la abriste desde WhatsApp, tocá los tres puntos `⋮` arriba a la derecha y elegí **Abrir en Chrome**)*.
2. Tocá el menú de tres puntos (`⋮`) en la esquina superior derecha de Chrome.
3. Seleccioná **Instalar aplicación** (o **Agregar a la pantalla principal**) y confirmá tocando **Instalar**.
4. Volvé a la pantalla principal de tu teléfono y abrí **VektorTerminal** desde su ícono: se ejecutará en modo aplicación sin barra de direcciones.

#### En iPhone (usando Safari)
1. Abrí la URL de **VektorTerminal** en **Safari**. *(En iOS es el único navegador que permite instalar aplicaciones web; si recibiste el link por WhatsApp, tocá el ícono de la brújula abajo a la derecha para abrirlo en Safari)*.
2. Tocá el botón **Compartir** (el cuadrado con la flecha hacia arriba en la barra inferior de Safari).
3. Deslizá hacia abajo en el menú de opciones y tocá **Agregar a inicio** (*Add to Home Screen*).
4. Confirmá tocando **Agregar** arriba a la derecha y abrí la app desde el ícono creado en tu pantalla de inicio.

### Gráfico Interactivo, Análisis Técnico y Panel de Estructura de Capital
- **Selector de métrica:** permite alternar entre *Price*, *% Change*, *Total Return* (con dividendos reinvertidos), *Drawdowns*, *10k Growth*, *Market Cap* y *Enterprise Value* (utilizando estructura de capital histórica anual de la SEC cuando está disponible en caché), en rangos de `3m` a `max` y temporalidades de velas `15m`, `1h`, `1D` y `1 Sem`, más vista en pantalla completa.
- **Indicadores Técnicos (`Indicadores`):** permite activar o limpiar con un clic medias móviles (`SMA 20`, `SMA 50`, `SMA 200`, `EMA 12`, `EMA 26`), `Bandas de Bollinger (20, 2)`, `Media Vol (20)` y sub-paneles inferiores de osciladores (`RSI 14`, `MACD 12/26/9`, `ATR 14`, `OBV`).
- **Enfoque AT (Diagnóstico Automático con Validación de Volumen):** selector de lente metodológica que traza niveles sobre el gráfico y despliega una ficha diagnóstica validada por volumen relativo (`RVOL`) y flujo `OBV`:
  - *Tendencia y Medias:* canal envolvente de regresión lineal y auditoría de alineación o cruces `SMA 20/50/200`.
  - *Chartismo (S/R y Figuras):* clústeres automáticos de soportes y resistencias (`S1/S2`, `R1/R2`), detección de dobles techos/pisos o triángulos y confirmación de rupturas por volumen.
  - *Elliott + Fibonacci:* validación de reglas cardinales de impulso (`1-2-3-4-5`) o reclasificación correctiva (`A-B-C` / `W-X-Y`), retrocesos direccionales (`38.2%`, `50.0%`, `61.8%`) y comparación de volumen por onda.
  - *Momentum y Volatilidad:* detección de divergencias RSI/OBV en zonas extremas, compresión de volatilidad (*Bollinger Squeeze*) y niveles dinámicos `Stop 2x ATR` y `Objetivo 3x ATR`.
- **Panel derecho:** resume *Datos de mercado*, *Estructura de capital*, *Eficiencia*, *Crecimiento y flujo* (incluyendo **FCF LTM** auditado) y *Valoración*.

---

## 4. Navegación por Módulos (Barra Lateral)

### A. Inicio, Panorama de Mercado y Macro Lab
- **Inicio y Mercado:** portal inicial con buscador rápido, accesos directos a flujos de trabajo (*Screener*, *Comparador*, *Value Contrarian*, *Quality Compounders*), pulso de mercado a 30 días (`SPY`, `QQQ`, `ARGT`, `^TNX`), **Radar Fundamental** (*Potencial WS*, *Alto FCF Yield* y *Recientes*) y titulares financieros filtrables.
- **Macro Lab:** presenta tasas de referencia del Tesoro de EE. UU., pendiente de curva, series reales ajustadas por inflación (`CPI`), diferenciales de crédito e historial `P/E` de los principales índices (`S&P 500`, `Nasdaq 100`, etc.) con promedios históricos comparativos (5, 10 y 15 años) para contextualizar el costo del capital.

### B. Watchlists y Alertas (incluyendo Filings SEC)
- Permite crear múltiples listas de seguimiento, reordenar emisores, definir **precios objetivo de compra y venta**, registrar notas de tesis y configurar alertas sobre métricas fundamentales o de mercado con selección de canal de entrega (**Email** y/o **Push**).
- **Alertas Automáticas de Filings SEC:** detecta automáticamente nuevas presentaciones oficiales (`10-K`, `10-Q`, `20-F`, `6-K`) de los últimos 30 días para las empresas en seguimiento y envía una notificación deduplicada con acceso directo al documento en SEC EDGAR.

### C. Resumen y Noticias
- Presenta la descripción del negocio traducida al español, el enlace al sitio corporativo oficial, las últimas noticias relevantes del emisor y los próximos eventos corporativos.

### D. Finanzas y Asignación de Capital
- **Panel de Salud Financiera y Asignación de Capital:** evalúa el contexto sectorial, **Piotroski F-Score** (0–9 con semáforo interactivo), **Altman Z-Score / Z''-Score**, **Descomposición DuPont** (3 y 5 factores), **ROIIC & Reinvestment Rate** (retorno sobre capital invertido incremental y crecimiento intrínseco), **Calidad de FCF Post-SBC** (detracción de compensación basada en acciones sobre el FCF reportado) y **TSR Bridge** (descomposición del retorno anualizado entre crecimiento fundamental, retorno de capital y cambio de múltiplo).
- **Estados Contables Estandarizados:** permite consultar las tablas en vista **Anual** o **Trimestral** (cifras expresadas en millones de USD, salvo métricas por acción), ampliar la tabla a pantalla completa con el botón de maximizar y exportar directamente a **Excel (.xlsx)**:
  - **Cuenta de Resultados**
  - **Balance de Situación**
  - **Estado de Flujo de Efectivo**
  - **Ratios** (rentabilidad, asignación de capital, márgenes, DuPont, ciclo de conversión de efectivo, liquidez y solvencia)

### E. Valoración (Múltiplos, Modelos y Competidores)
Unifica en una sola vista todas las herramientas de valuación en tres subpestañas (`Múltiplos`, `Modelos` y `Competidores`; los enlaces previos a *Modelos* redirigen automáticamente):
1. **Múltiplos y Auditoría:**
   - **Perfil Sectorial:** detecta automáticamente si la empresa es corporativa estándar o financiera/bancaria para aplicar el modelo adecuado.
   - **Auditoría de Calidad Contable y Rubros Extraordinarios (Anual y Trimestral):** detecta automáticamente variaciones notables respecto a años o trimestres previos (compresión de margen bruto u operativo por reinversión/expansión vs. deterioro, saltos en SG&A/OpEx, CapEx expansivo, tasa impositiva atípica, alta SBC o partidas no operativas). Muestra **ambas lecturas**: la valuación con la **Realidad Fría (números actuales)** y la valuación **Sin Circunstancia Extraordinaria (Normalizada)**, tanto en el DCF como en la columna adicional de **Múltiplos Normalizados (5Y)**.
   - **Consenso de Wall Street y Dinámica de Márgenes:** proyecta ingresos y BPA esperados (0Q, +1Q, 0Y, +1Y), muestra la evolución de márgenes a 5 años (distinguiendo compresión intencional con crecimiento de ventas de un deterioro estructural) y enlaza los últimos comunicados **SEC 8-K (Ítem 2.02)**.
   - **Tabla de Múltiplos Históricos:** compara valuación EV y Equity de los últimos ejercicios contra el **Actual (LTM)**, el **Promedio 5Y** y la **Mediana 5Y**.
2. **Modelos (DCF Inverso, DCF 2 Etapas y Excess Return):**
   - **DCF Inverso (Expectations Investing):** calcula la tasa de crecimiento implícita en la cotización actual del mercado a 5 y 10 años.
   - **Simulador de Valor Intrínseco:**
     - *Empresas Estándar:* **DCF en 2 Etapas** (motor unificado en backend con convención **`mid_year=True`**, ΔNWC sectorial, fade de crecimiento en años 4–5, prima por riesgo país editable y puente de valor con interés minoritario, acciones preferentes, déficit de pensiones e inversiones en asociadas) con triangulación simultánea por **Perpetuidad de Gordon** y **Múltiplo de Salida**.
     - *Bancos y Financieras:* **Modelo Excess Return** basado en ROE esperado, Costo de Equity (`Ke`), *Payout Ratio* y múltiplo de salida **P/TBV**.
3. **Competidores:**
   - Compara automáticamente la empresa activa contra sus pares directos del sector, mostrando **Promedio**, **Mediana** y la **Prima / (Descuento)** porcentual de la empresa analizada frente a la mediana del grupo.

### F. Propiedad e Insiders (SEC 13F y Form 4)
- **Estructura de Capital:** muestra el porcentaje accionario en manos de inversores institucionales, *insiders* (directivos, ejecutivos y accionistas >10%) y capital flotante/retail.
- **Top Inversores Institucionales (`13F`):** lista las principales gestoras reportantes con fecha de presentación `13F`, cantidad de acciones, porcentaje sobre el capital total, valuación de la posición (US$ MM) y variación trimestral.
- **Operaciones de Directivos y Ejecutivos (`Form 4`):** registra compras, ventas en mercado abierto y adjudicaciones reportadas ante la SEC, con resumen de flujo neto y filtros rápidos (*Todas*, *Compras* y *Ventas*).

### G. Tesis de Inversión (One-Pager Ejecutivo)
- Genera una ficha ejecutiva lista para presentar o exportar a PDF (**Exportar PDF / Presentar**):
  - **Cabecera y KPIs:** cotización actual, valor intrínseco estimado, potencial, pulso interanual del último trimestre (`YoY`), CAGR de ventas 5Y, márgenes, ROIC/ROE, Piotroski F-Score y capitalización bursátil.
  - **Pilares de Tesis y Riesgos:** síntesis estructurada en 3 pilares y alertas de auditoría contable.
  - **Desglose por Unidades de Negocio y Regiones:** extrae los cortes dimensionales XBRL desde SEC EDGAR y permite editarlos o cargarlos manualmente mediante **Personalizar Tesis y Segmentos** (con persistencia en la base de datos y botón **Restaurar SEC**). En emisores sin desglose XBRL, adapta la vista mostrando tabla de múltiplos LTM vs. Mediana 5Y y métricas de solidez.
  - **Trayectoria 5Y y Puente de Valuación:** gráfico combinado de ingresos, FCF y margen operativo junto con banda de valuación intrínseca vs. cotización actual y consenso Wall Street.

### H. Comparador
- Matriz manual para contrastar **hasta 5 empresas de cualquier sector** lado a lado.
- Permite agregar o quitar tickers desde su buscador independiente, calcular automáticamente **Promedio** y **Mediana** del grupo (excluyendo valores `N/M` y outliers extremos mayores a `250x`) y detectar de un vistazo el mejor múltiplo o margen de cada fila resaltado en verde.

### I. Screener
Buscador cuantitativo sobre un universo curado de emisores globales y ADRs:
1. **Actualización continua en segundo plano (1 clic):** el botón **Completar base (N)** o **Actualizar base (N)** inicia una sincronización automática en lotes de 4 emisores para cuidar la memoria del servidor. Mientras avanza, muestra el progreso en el banner y en una píldora superior (`Screener X/N`), permitiéndote navegar y usar libremente el resto de la plataforma o pausar cuando quieras con **Detener** (el avance ya guardado se conserva y se retoma desde donde quedó).
2. **Estrategias Predefinidas:** aplica con un clic filtros institucionales (*Universo Completo*, *Value Contrarian*, *Quality Compounders*, *Alto FCF Yield* y *GARP*) acompañados de una ficha explicativa sincronizada con su tesis y criterios.
3. **Refinamiento en cascada:** podés combinar cualquier estrategia con filtros adicionales por **Sector**, **Industria / Rubro**, capitalización, múltiplos máximos, rentabilidad mínima, endeudamiento o potencial de Wall Street.
4. **Agrupación y Personalización:**
   - **Agrupar por rubro:** organiza los resultados bajo encabezados por industria con contador de empresas.
   - **Columnas:** permite mostrar u ocultar columnas individuales o alternar entre vista *Compacta* y *Todas*.
   - **Exportar CSV:** descarga la tabla filtrada con las columnas visibles en formato compatible con Excel.
   - **Acceso directo:** hacer clic sobre cualquier fila abre inmediatamente el análisis completo de esa empresa en la terminal.

### J. Carteras & CRM (Asesores y Clientes)
- **Preferencias Visuales y Navegación:** podés alternar entre **Modo Claro** y **Modo Oscuro** desde el botón Sol/Luna en la barra superior, colapsar o expandir la barra lateral izquierda en escritorio para ganar ancho en tablas extensas, y si el servidor en la nube se encuentra despertando tras un período de inactividad, la plataforma muestra automáticamente un aviso de espera (*"Despertando el servidor..."*) y reintenta la carga sin dejar pantallas en blanco.
- **Gestión de Legajos y Portafolios:** permite a asesores y administradores administrar perfiles patrimoniales por cliente y moneda base (fija mientras existan operaciones registradas), registrar operaciones de compra, venta, dividendos, splits (`SPLIT`) y movimientos de caja (siempre en la moneda base de la cartera para preservar la consistencia del libro) con cálculo automático de **Precio Promedio Ponderado (`PPP`)** y **Rendimiento Ponderado por Tiempo (`TWR`)** valuado con cierres históricos diarios de mercado, controlar liquidez disponible y evaluar valuación a mercado en tiempo real con conversión FX automática para cotizaciones en otra moneda.
- **Vista Cliente:** los usuarios con rol `client` visualizan sus tenencias consolidadas, resultado latente/realizado, rendimiento `TWR` libre de distorsiones por aportes/retiros y movimientos históricos.

### K. Argentina (Mercado, Deuda, Macro y Coyuntura)
- **Tablero Cambiario, Riesgo País y Renta Variable USD:** cotizaciones en base venta homogénea (`Mayorista A3500`, `Oficial Minorista`, `MEP`, `CCL`) con brechas y canje, `Riesgo País (EMBI+)` y `S&P Merval en USD (CCL)` (con fallback automático al ETF `ARGT`).
- **Visor de Trayectoria Interactiva:** al hacer clic en cualquier tarjeta FX, Riesgo País, Merval/ARGT, indicador macro, social o bono, podés analizar su evolución histórica (`3M` a `MAX`) en **Línea de Tendencia (+ SMA 20)**, **Barras** o **Velas Japonesas** (diarias en bonos/renta variable y semanales en FX/Riesgo País), además de superponer una **segunda serie para comparativa dual**.
- **Dólar Actual vs. Dólar Histórico (a pesos de hoy):** calculadora por fecha puntual o rango promedio (`Oficial` desde 2002, `Blue` desde 2011, `CCL` desde 2013) que actualiza el dólar histórico usando el IPC acumulado de Argentina hasta el último mes publicado, con **empalme IPC Congreso (2007–2015)** activo por defecto (desactivable para comparar contra el INDEC crudo), toggle opcional para incluir inflación de EE.UU. (**Real Bilateral**), recálculo automático al cambiar modo o fecha, hitos prearmados (*Abril 2002*, *Néstor Kirchner 2003–2007*, *2018–2019*, *Diciembre 2023*) y gráfico histórico desde 2002.
- **Macroeconomía Oficial (BCRA · INDEC · MECON):** seguimiento en vivo con trayectoria de `IPC Mensual`, `IPC Interanual`, `Actividad (EMAE)`, `Reservas Internacionales`, `Base Monetaria`, `Tasa de Referencia`, `Resultado Primario SPN` y `Balanza Comercial`.
- **Termómetro Social y Político:** evolución histórica de `Pobreza (INDEC EPH)`, `Indigencia (INDEC EPH)`, `Pobreza (ODSA · UCA)` e `ICG (Universidad Torcuato Di Tella)`, con etiqueta de antigüedad y edición persistente en base de datos para usuarios `superadmin` (`Editar / Cargar dato`).
- **Bonos Soberanos y Provinciales en USD:** cotización en USD cada 100 VN para Globales (`GD29–GD46`), Bonares (`AL29–AL41`) y Provinciales (`BA37D`, `BDC28`, `CO26D`, `PMM29`, `NQN30`, `SF27D`), con cálculo contractual de **Cupón vigente** (incluyendo *step-ups*), **Paridad real (%)**, **TIR (%)** y **Duration modificada**.
- **Noticias de Economía y Política:** grilla con filtros por tema (`Economía`, `Política`) y medio (7 medios argentinos), enlace directo y botón **Copiar link**.

### L. Gurús de Inversión (SEC 13F)
- **Catálogo por Estilo (`/gurus`):** agrupa fondos institucionales referentes en cuatro columnas (*GARP*, *Valor*, *Crecimiento agresivo* y *Otro*), mostrando el nombre del fondo y su gestor/CEO referente (ej. Pershing Square / Bill Ackman).
- **Detalle de Cartera (`/gurus/:cik`):** permite inspeccionar las tenencias `13F` actualizadas del fondo, peso en cartera, valuación y movimientos trimestrales (nuevas compras, incrementos, reducciones y salidas totales), con enlace directo al análisis de cada empresa en la terminal.

---

## 5. Convenciones de Lectura
- **Cifras entre paréntesis:** indican valores negativos o caja neta positiva (deuda neta negativa), siguiendo la convención contable estándar.
- **`N/M` (No Significativo):** indica que el múltiplo no es interpretable porque el denominador (beneficio neto o flujo de caja libre LTM) es negativo o nulo; estos valores se excluyen del cálculo de promedios y medianas.
- **`-` (Guión):** dato no disponible o métrica no aplicable al sector (por ejemplo, `EV/EBITDA`, `P/FCF`, `FCF Yield`, `ROIC` o `DN/EBITDA` en bancos).

---

## 6. Inicio Rápido en Entorno Local (Git Bash)
- **Backend:** `cd backend && source venv/Scripts/activate && uvicorn app.main:app --reload`
- **Frontend:** `cd frontend && npm run dev`