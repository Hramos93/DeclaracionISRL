# Base de Conocimiento Fiscal Venezolana (`/docs/fiscal-ve/`)

Esta carpeta actúa como **Contexto Vivo** de **FactuVE**. Concentra la normativa tributaria venezolana, formatos formales del SENIAT y reglas de negocio que gobiernan tanto el esquema **Pydantic v2** (`FacturaExtraida`) como la base de datos y las pruebas de QA tributario.

---

## Estructura Modular

- `reglas-validacion.md` — Fuente canónica de reglas matemáticas, regex de RIF, tolerancia de redondeo (`±0.05 Bs.`), resolución de tasas BCV, clasificación de rubros y máquina de estados (`revisar` / `confirmada` / `descartada`).
- `ley-iva/` — Resumen operativo de alícuotas vigentes (Exento `0%`, Reducida `8%`, General `16%`), tratamiento separado del **IGTF (`3%`)** y notas sobre reformas de aprovechamiento de gastos personales (alimentos, ropa, calzado).
- `providencias-seniat/` — Requisitos formales de validez de comprobantes físicos/máquina fiscal (**Providencia SNAT/2011/00071**) y lineamientos de facturación digital / código QR (**Providencia SNAT/2026/00093**).
- `ejemplos-tickets/` — Fixtures JSON anonimizados para pruebas automatizadas de extracción y validación. *(Nota: imágenes y PDFs reales están excluidos por `.gitignore` para proteger datos personales).*

---

## Cómo Agregar Nuevas Gacetas, Reformas o Providencias sin Romper la App

Sigue este protocolo de 4 pasos cada vez que se publique una nueva Gaceta Oficial o Providencia del SENIAT:

1. **Documentar la norma en Markdown:**
   - Crea un archivo descriptivo en `ley-iva/` o `providencias-seniat/` (ej. `providencias-seniat/snat-2027-00015-nueva-alicuota.md`) indicando: *Código oficial, fecha de Gaceta, vigencia, impacto en campos fiscales y ejemplos numéricos*.
2. **Registrar la trazabilidad en `documentos_normativos`:**
   - Añade el metadato en la semilla o mediante el endpoint de normativas asociando `codigo`, `fecha_publicacion`, `vigente` y `ruta_markdown`.
3. **Versionar parámetros sin romper históricos:**
   - **Nunca recalcules facturas pasadas ya confirmadas** con nuevas alícuotas o nuevas tasas BCV. Toda regla dependiente del tiempo debe evaluarse contra `fecha_emision` de la factura.
   - Si aparece un nuevo campo opcional (como un nuevo atributo del QR fiscal), agrégalo como `Optional[...] = None` en `DatosQrFiscalDigital` (`backend/app/schemas/factura.py`) o dentro de `qr_payload_json` en la tabla `facturas` para preservar compatibilidad hacia atrás con SQLite y bases en la nube.
4. **Actualizar `reglas-validacion.md` y añadir un caso `pytest`:**
   - Documenta el nuevo caso borde en `reglas-validacion.md`, agrega un fixture anonimizado en `ejemplos-tickets/` y ejecuta `pytest` + `node harness/harness.js run-qa` antes de desplegar.
