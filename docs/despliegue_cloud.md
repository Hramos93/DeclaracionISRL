# Guía de Despliegue en la Nube en 3 Pasos (Vercel + Turso SQLite Cloud + FastAPI)

Esta guía te permite llevar **FactuVE** a internet para usarlo desde tu **iPhone en cualquier supermercado o comercio de Venezuela**, sin administrar servidores PostgreSQL complejos.

---

## Paso 1: Crear tu Base de Datos SQLite en la Nube (Turso — Plan Gratuito)
1. Crea una cuenta en https://turso.tech e instala su CLI o usa el panel web para crear la base `factuve-prod`.
2. Obtén la URL `libsql://factuve-prod-<tu-usuario>.turso.io` y genera un `authToken`.
3. Forma tu cadena `DATABASE_URL`:
   ```text
   libsql://factuve-prod-<tu-usuario>.turso.io?authToken=<TU_TOKEN_TURSO>
   ```
   *(Al arrancar el backend por primera vez, FactuVE creará automáticamente las 7 tablas y las categorías iniciales).*

---

## Paso 2: Desplegar el Backend FastAPI (Render / Cloud Run / Fly.io)
El repositorio incluye `backend/Dockerfile` (con **Tesseract OCR en Español** preinstalado y usuario no-root) y `render.yaml`:
1. Conecta tu repositorio en Render (Blueprint) o Google Cloud Run apuntando a `backend/Dockerfile`.
2. Configura estas variables de entorno en el panel del servicio:
   - `DATABASE_URL`: Tu cadena `libsql://...?authToken=...` del Paso 1.
   - `FACTUVE_AUTH_REQUIRED`: `true` *(activa el blindaje fail-closed)*.
   - `FACTUVE_COOKIE_SECURE`: `true`
   - `FACTUVE_ACCESS_PIN`: Tu clave o PIN privado de 6+ dígitos para desbloquear la app desde tu iPhone.
   - `FACTUVE_SESSION_SECRET`: Cadena aleatoria de 32+ caracteres para firmar la cookie `HttpOnly`.
   - `FACTUVE_ALLOWED_ORIGINS`: La URL HTTPS exacta de tu proyecto en Vercel (ej. `https://factuve-mio.vercel.app`).
   - *(Opcional)* `GEMINI_API_KEY`: Si deseas usar visión multimodal con Gemini 2.5 Flash además del OCR Tesseract integrado.
   - *(Opcional para respaldos en la nube)* `FACTUVE_STORAGE_PROVIDER=supabase_s3`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` y `SUPABASE_STORAGE_BUCKET=comprobantes-privados`.

---

## Paso 3: Desplegar el Frontend PWA en Vercel e Instalar en iPhone
1. Importa el repositorio en **Vercel** (detecta Vite automáticamente y aplica las cabeceras CSP/HSTS de `vercel.json`).
2. Añade la variable de entorno en Vercel:
   - `VITE_API_BASE_URL`: `https://<tu-api-backend>/api/v1`
3. Abre `https://<tu-app>.vercel.app` desde **Safari en tu iPhone** → pulsa **Compartir → Agregar a pantalla de inicio**, ingresa tu PIN y comienza a fotografiar tus facturas.
