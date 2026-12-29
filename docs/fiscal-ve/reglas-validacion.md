# Reglas de Validación Tributaria y de Negocio — FactuVE

> **Estado:** Vigente | **Trazabilidad código:** `backend/app/schemas/factura.py` y `backend/app/models/entities.py`

## 1. Identificación Fiscal (RIF)
- **Expresión regular canónica:** `^[JVEGP]-\d{8}-\d$`
  - `J`: Persona Jurídica | `V`: Venezolano / Firma Personal | `E`: Extranjero | `G`: Ente Gubernamental | `P`: Pasaporte.
- **Normalización post-OCR:** Los tickets térmicos suelen imprimir `J123456789`, `J-123456789` o `J 12345678 9`. El validador limpia caracteres no alfanuméricos y si encuentra `[JVEGP]` + 9 dígitos lo normaliza a `X-########-#` antes de validar el patrón.

## 2. Requisitos Formales del Comprobante
Para que una factura pueda pasar a `confirmada` debe poseer:
1. `rif_emisor` válido y `razon_social_emisor`.
2. `numero_factura` no vacío.
3. `fecha_emision` válida.
4. **Al menos uno** de los siguientes identificadores de control SENIAT:
   - `serial_maquina_fiscal` (tickets térmicos con logotipo fiscal `MH`, ej. `Z1B1234567`).
   - `numero_control` (facturas digitales o formas libres, ej. `00-00145892`).

## 3. Regla Estricta de Cuadre Aritmético (`±0.05 Bs.`)
Toda precisión monetaria se procesa en `Decimal` (`NUMERIC(18, 2)`):

$$\text{diferencia} = \left| (\text{monto\_exento} + \text{base\_imponible\_16} + \text{iva\_16} + \text{base\_imponible\_8} + \text{iva\_8}) - \text{total\_bs} \right|$$

- **Condición bloqueante:** Si `diferencia > 0.05`, la factura **jamás** puede tener estado `confirmada`; el sistema fuerza `estado = "revisar"` y registra el motivo en `motivos_revision`.
- **Consistencia de alícuotas:**
  - `abs(round(base_imponible_16 * 0.16, 2) - iva_16) <= 0.05`
  - `abs(round(base_imponible_8 * 0.08, 2) - iva_8) <= 0.05`
- **Tratamiento del IGTF (3%):**
  - El Impuesto a las Grandes Transacciones Financieras (`igtf_3_bs`, causado por pagos en divisas o criptoactivos distintos al bolívar) **no forma parte del crédito fiscal de IVA** (`iva_deducible_bs = iva_16 + iva_8`).
  - Se almacena en `base_igtf_bs` e `igtf_3_bs`; `total_bs` representa el total fiscal de la factura antes de IGTF, y `total_pagado_con_igtf_bs` refleja el desembolso total cuando aplica IGTF.

## 4. Tasa Oficial BCV y Equivalente Histórico en USD
- Cada factura se vincula a la tasa oficial `usd_bs` del **Banco Central de Venezuela (BCV)** vigente en su `fecha_emision`.
- **Fines de semana y feriados bancarios:** Si no existe publicación exacta para `fecha_emision`, se toma la tasa publicada inmediata anterior (`fecha_valor <= fecha_emision ORDER BY fecha_valor DESC LIMIT 1`).
- Los equivalentes `total_usd_bcv` e `iva_deducible_usd_bcv` quedan congelados con `tasa_bcv_aplicada` para evitar distorsión histórica.

## 5. Prevención de Duplicados y Nomenclatura de Respaldos
- **Unicidad lógica:** No pueden coexistir dos facturas activas del mismo usuario con igual `(owner_id, rif_emisor, numero_factura)`.
- **Nomenclatura de archivo de respaldo:** `YYYY-MM-DD_RIF_NroFactura.ext` (sanitizando caracteres especiales del número de factura).

## 6. Clasificación de Rubros (`categorias`)
| Slug | Descripción Operativa | Uso en Dashboard |
| :--- | :--- | :--- |
| `alimentos` | Supermercados, mercados, panaderías e insumos alimenticios (suelen combinar ítems `(E)` y `(G)` 16%). | Filtro primario |
| `ropa` | Prendas de vestir y textiles (usualmente gravados al 16%). | Filtro primario |
| `calzado` | Calzado personal/familiar (usualmente gravado al 16%). | Filtro secundario / agrupable |
| `mixto` | Compras que mezclan alimentos, hogar, vestido o cuidado personal en un solo ticket. | Filtro primario |
| `otros` | Servicios, farmacia u otros gastos documentados. | Filtro complementario |
