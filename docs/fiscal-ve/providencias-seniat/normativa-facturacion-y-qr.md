# Providencias SENIAT: Máquina Fiscal y Facturación Digital

## 1. Providencia Administrativa SNAT/2011/00071 (Normas Generales de Emisión de Facturas)
Requisitos esenciales verificados por FactuVE en facturas físicas y tickets de máquina fiscal:
- Denominación `"FACTURA"` (y no `"NOTA DE ENTREGA"`, `"PRE-CUENTA"` ni `"PRESUPUESTO"`).
- Número de factura consecutivo y único del emisor.
- **Número de Control** preimpreso/asignado por imprenta autorizada (en formatos y formas libres) o **Serial de Registro de la Máquina Fiscal** junto al logotipo fiscal `MH` (en tickets térmicos).
- Razón social y **RIF del emisor** (`[JVEGP]-########-#`).
- Fecha de emisión.
- Especificación clara del monto exento, bases imponibles por alícuota (16%, 8%), impuesto causado por separado y monto total de la operación.

## 2. Facturación Digital y Código QR (Providencia SNAT/2026/00093 y Normativa de Imprentas Digitales)
FactuVE incorpora desde su núcleo el subesquema `DatosQrFiscalDigital` (`qr_fiscal` / `qr_payload_json`) para almacenar:
- `raw_payload`: Contenido íntegro leído del código QR fiscal.
- `url_verificacion`: URL del portal o imprenta digital autorizada por el SENIAT.
- `rif_imprenta_digital`: RIF de la imprenta digital certificada que asignó el número de control.
- `hash_firma`: Sello o identificador criptográfico del documento electrónico.

Esto permite activar validaciones telemáticas de códigos QR sin alterar las tablas SQLite/Cloud existentes.
