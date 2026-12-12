# Guía de Staging y Respaldo de Base de Datos (Q3 & Q4)

## 1. Entorno de Staging recomendado
- **Base de datos (Neon):** Crear una rama `staging` desde `main` en Neon Console para aislar pruebas destructivas o migraciones nuevas sin tocar producción.
- **Backend (Render):** Crear un Web Service `vektorterminal-api-staging` apuntando a una rama `staging` (o PR previews) con su propia `DATABASE_URL` (rama `staging` de Neon), `VEKTOR_ENV=staging` y `PYTHON_VERSION=3.12.7`.
- **Frontend (Vercel):** Los Preview Deployments de Vercel apuntan automáticamente a cada Pull Request; configurar la variable `VITE_API_BASE_URL` en el scope *Preview* apuntando al backend de staging.

## 2. Respaldo y Restauración (Neon PostgreSQL)
1. **Respaldo lógico manual (`pg_dump`):**
   ```bash
   pg_dump "$DATABASE_URL" --format=custom --no-owner --no-acl -f vektor_backup_$(date +%Y%m%d).dump
   ```
2. **Restauración en rama de prueba (`pg_restore`):**
   ```bash
   pg_restore --dbname="$STAGING_DATABASE_URL" --clean --if-exists --no-owner --no-acl vektor_backup_YYYYMMDD.dump
   ```
3. **Point-in-Time Restore (PITR) en Neon:** Usar la consola de Neon -> *Branches* -> *Restore* seleccionando fecha/hora exacta antes de cualquier incidente.
4. **Verificación post-restauración:** Ejecutar `GET /ping` (disponibilidad del proceso sin consultar la DB), `GET /health` (`{"status": "ok", "database": "ok"}`), validar conteo de `users` y `portfolios`, y (como `superadmin`) revisar `GET /api/v1/internal/cache-stats` para confirmar el estado de la caché L1 en memoria.
