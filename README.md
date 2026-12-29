# FactuVE — Seguimiento de Facturas e IVA Deducible (Venezuela)

PWA mobile-first orientada a iPhone/Android para fotografiar tickets térmicos o subir facturas digitales venezolanas, validar el cuadre aritmético tributario (`±0.05 Bs.`), registrar el equivalente histórico en **USD a tasa oficial BCV** y exportar mensualmente el **Libro de Compras (CSV / Excel `.xlsx`) + ZIP de comprobantes**.

---

## Arranque Rápido Local (SQLite Zero-Setup — Sin instalar PostgreSQL)

FactuVE funciona de inmediato usando **SQLite local** (`backend/data/factuve.db` en modo `WAL`), sin requerir servidores de base de datos locales.

### 1. Iniciar Backend API (FastAPI + Pydantic v2)
```powershell
cd backend
python -m uvicorn app.main:app --reload --port 8000
```
*(Opcional: configura `FACTUVE_OCR_PROVIDER=gemini` y `GEMINI_API_KEY=...` para activar visión multimodal real con Gemini Flash; sin API key opera con `heuristic_demo` para pruebas offline).*

### 2. Iniciar Frontend PWA (React + TypeScript + Tailwind)
En otra terminal en la raíz del proyecto:
```powershell
npm.cmd run dev
```
Abre `http://localhost:5173` (o desde tu iPhone en la misma red local para usar la cámara nativa con `capture="environment"`).

---

## Paso a la Nube cuando estés listo
- **Frontend:** Despliegue directo en **Vercel** (`vercel.json` ya incluye cabeceras CSP, HSTS y `X-Content-Type-Options: nosniff`).
- **Base de Datos en la Nube:**
  - **Opción A (SQLite Serverless):** Turso / LibSQL usando el mismo esquema `backend/db/001_init_sqlite.sql`.
  - **Opción B (PostgreSQL Cloud con RLS):** Supabase o Neon ejecutando `backend/db/002_cloud_supabase_postgres.sql` y definiendo `DATABASE_URL` + `SUPABASE_STORAGE_BUCKET`.

---

## Gobernanza y Certificación de los 4 Escudos QA
```powershell
node harness/harness.js run-qa
```
Ejecuta de forma integrada:
1. Auditoría recursiva de ciberseguridad (`src/`, `public/`, `backend/app/`).
2. Análisis estático estricto (`npm run lint` con `--max-warnings 0`).
3. Pruebas automatizadas del Harness (`node:test`) + QA Tributario (`pytest` en `backend/tests/`).
4. Verificación de compilación de producción (`npm run build`).
