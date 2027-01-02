# FactuVE — Respaldo Fiscal, IVA Deducible y Preparación de ISLR (Venezuela)

Aplicación web progresiva (**PWA mobile-first** para iPhone, Android y Escritorio) diseñada para fotografiar tickets térmicos o subir facturas digitales en Venezuela, oscurecer y preservar la tinta térmica con **escaneo ligero tipo CamScanner**, validar la aritmética SENIAT (`±0.05 Bs.`), verificar estrictamente la **titularidad fiscal del comprador (`Nombre + Cédula/RIF`)**, anclar la **tasa oficial del BCV** de cada fecha y preparar tanto el **Libro de Compras (IVA)** como la **Declaración Anual de Impuesto Sobre la Renta (ISLR)**.

---

## ¿Cómo ayuda FactuVE a quien declara ISLR e IVA en Venezuela?

### 1. Evita rechazos del SENIAT por errores de titularidad (`SNAT/2011/00071`)
Para deducir un costo/gasto operativo (Art. 27 Ley de ISLR) o un desgravamen personal (Art. 60), la factura **debe figurar a Nombre y Cédula/RIF del declarante**. FactuVE calcula la equivalencia entre Cédula y RIF (Módulo 11) y **rechaza en el acto** comprobantes emitidos a *"Consumidor Final"*, cajas de *"Autopago"* genéricas o terceros.

### 2. Salva tus comprobantes antes de que se borre la tinta térmica
El papel térmico de clínicas, farmacias, colegios y comercios se desvanece en pocos meses, mientras que el Código Orgánico Tributario (COT) exige conservar los respaldos durante años. FactuVE aplica un **filtro documental tipo CamScanner** que elimina sombras, oscurece las letras sobre fondo blanco limpio, purga metadatos GPS y **reduce el peso en KB** de la imagen.

### 3. Separa automáticamente lo que NO es deducible de ISLR (`IGTF 3%` y Notas No Fiscales)
Por mandato de la Ley de IGTF, el **3% de IGTF pagado en divisas no es gasto deducible de ISLR**. FactuVE desglosa en cada factura:
- **Gasto / Costo Base** (`Monto Exento + Base Imponible`),
- **IVA Soportado** (`16%` y `8%`, crédito fiscal para contribuyentes ordinarios o parte del desembolso para personas naturales no contribuyentes de IVA),
- **IGTF 3%** (aislado como informativo no deducible),
- **Notas de Crédito** (restando devoluciones automáticamente) y bloqueo de *Notas de Entrega / Documentos No Fiscales*.

### 4. Organiza múltiples declaraciones por "Cajitas" con carpetas físicas aisladas
Puedes crear una **Cajita de Proyecto** para tu declaración personal (`V-...`), otra para tu empresa o consultorio (`J-...`) y otra para un familiar:
- Cada cajita tiene su **Contribuyente**, su **Responsable**, su color y PIN opcional.
- Los comprobantes se guardan en subcarpetas físicas separadas (`backend/data/storage_privado/comprobantes/<proyecto>/`) para que **jamás se mezclen soportes entre proyectos**.

### 5. Módulo Integral de Preparación y Simulación de ISLR (Pasos Implementados)
1. **Guía Fiscal en Home y Documentación Viva** (`/docs/fiscal-ve/`): Orientación clara dentro de la aplicación sobre qué facturas pedir y cómo aprovecharlas.
2. **Rubros Oficiales de ISLR (Art. 27 y Art. 60 Ley de ISLR) + Consumo:**
   - *Desgravámenes Persona Natural (Art. 60):* **Salud, HCM y Odontología**, **Educación (Institutos Docentes)** y **Vivienda Principal (Alquiler / Intereses)**.
   - *Actividad Económica / Empresas (Art. 27):* **Costos y Gastos Operativos**.
   - *Consumo e Incentivos IVA:* **Alimentos**, **Ropa**, **Calzado**, **Mixto** y **Otros**.
3. **Semáforo Inteligente "Desgravamen Único (774 UT) vs. Desgravamen Detallado":** Compara en tiempo real tus facturas confirmadas de Salud, Educación y Vivienda frente a las **774 Unidades Tributarias** para indicarte qué opción te ahorra más impuesto.
4. **Módulo de Ingresos, Retenciones (`ARC`) y Simulador de Tarifas SENIAT:**
   - **Personas Naturales (`V` / `E`):** Cruza sueldos/honorarios, gastos de actividad independiente, mejor desgravamen (`774 UT` o Detallado), **Tarifa N° 1** (8 tramos progresivos del 6% al 34% con sustraendos oficiales en UT), rebaja personal (`10 UT` + `10 UT` por carga familiar) y retenciones `ARC`.
   - **Personas Jurídicas (`J` / `G`):** Cruza ingresos brutos anuales menos costos/gastos facturados (sin IVA crédito fiscal ni IGTF), **Tarifa N° 2** corporativa (`15%`, `22%` y `34%` en UT), anticipos pagados y retenciones de ISLR soportadas.
5. **Planilla `AR-I` para Asalariados (Decreto 1.808 — Enero y Variaciones Trimestrales):**
   - Calcula el **porcentaje (`%`) oficial de retención en nómina** tanto en la presentación inicial de **Enero** como en las variaciones de **Marzo, Junio, Septiembre y Diciembre**.
   - Incluye un **Termómetro en Vivo** que compara los desgravámenes estimados en el `AR-I` contra las facturas reales confirmadas en la cajita y exporta la **Planilla `AR-I` en Excel (`.xlsx`)** lista para entregar a Recursos Humanos.
6. **Cierre Mensual y Quincenal para Empresas (`J` / `G` — Ordinarios y Contribuyentes Especiales):**
   - Permite configurar cada cajita jurídica como **Contribuyente Ordinario (Mensual)** o **Sujeto Pasivo Especial (Quincenal: 1ra Quincena días 1–15 / 2da Quincena días 16–fin)**.
   - Incluye **Pre-liquidador de Forma 30 de IVA** (*Débito Fiscal de Ventas − Crédito Fiscal del Libro de Compras − Excedente anterior − Retenciones de IVA 75%/100%*), cálculo de **Anticipo de ISLR (1%)** con traslado automático a la declaración anual, control de retenciones Decreto 1.808 a proveedores y descarga de hoja de cierre en Excel (`.xlsx`).

---

## Arranque Rápido en Windows (1 clic)

Haz doble clic en **`iniciar_factuve.bat`** en la raíz del proyecto, o ejecuta manualmente:

### 1. Backend API (FastAPI + Pydantic v2 + Tesseract OCR Local + SQLite WAL)
```powershell
cd backend
python -m uvicorn app.main:app --reload --port 8000
```

### 2. Frontend PWA (React 18 + TypeScript + Tailwind CSS v4 + Vite)
```powershell
npm.cmd run dev
```
Abre `http://localhost:5173` en tu navegador o desde tu iPhone conectado a la misma red Wi-Fi.

---

## Despliegue Cloud y Certificación de los 4 Escudos QA

- Guía paso a paso para la nube (Vercel + Render/Docker + Turso/Supabase): ver `docs/despliegue_cloud.md`.
- Ejecución completa de los **4 Escudos de Calidad** (`audit-security` + `eslint --max-warnings 0` + `node:test & pytest` + `vite build`):
```powershell
node harness/harness.js run-qa
```
