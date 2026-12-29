from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
import io
import json
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageDraw

from app.schemas.factura import (
    DatosQrFiscalDigital,
    EstadoFactura,
    FacturaExtraida,
    RubroGasto,
    TipoDocumentoFiscal,
    quantize_money,
)


def _to_dec(val: object, default: str = "0.00") -> Decimal:
    if val is None or str(val).strip() == "":
        return Decimal(default)
    cleaned = str(val).strip().replace(",", ".")
    try:
        return quantize_money(Decimal(cleaned))
    except InvalidOperation:
        return Decimal(default)


def parse_seniat_qr_to_factura(raw_qr: str) -> FacturaExtraida:
    """
    Convierte la carga útil de un Código QR de Facturación Digital (Providencia SNAT/2026/00093)
    en un esquema validado FacturaExtraida SIN realizar llamadas HTTP salientes (anti-SSRF).

    Soporta 3 formatos estándar de imprentas digitales autorizadas:
    1. JSON estructurado: {"rif": "...", "razon_social": "...", "factura": "...", "control": "...", ...}
    2. URL HTTPS con parámetros fiscales: https://imprenta.ve/v?rif=...&fac=...&ctrl=...&fecha=...&bi16=...&iva16=...&total=...
    3. Cadena delimitada por pipes '|': RIF|RAZON_SOCIAL|NRO_FACTURA|NRO_CONTROL|YYYY-MM-DD|EXENTO|BASE16|IVA16|TOTAL
    """
    if not raw_qr or not raw_qr.strip():
        raise ValueError("El contenido del código QR está vacío.")
    cleaned = raw_qr.strip()
    if len(cleaned) > 1024:
        raise ValueError("El código QR excede la longitud máxima permitida (1024 caracteres).")

    # Formato 1: JSON estructurado
    if cleaned.startswith("{"):
        try:
            data = json.loads(cleaned)
        except ValueError as exc:
            raise ValueError("El JSON del código QR fiscal es inválido.") from exc

        url_verif = data.get("url")
        if url_verif and not str(url_verif).startswith("https://"):
            url_verif = None

        qr_meta = DatosQrFiscalDigital(
            raw_payload=cleaned,
            url_verificacion=url_verif,
            rif_imprenta_digital=data.get("rif_imprenta"),
            hash_firma=data.get("hash"),
        )
        fecha_raw = str(data.get("fecha") or date.today().isoformat())[:10]
        rubro_raw = str(data.get("categoria") or "mixto").lower()
        rubro = (
            RubroGasto(rubro_raw)
            if rubro_raw in {r.value for r in RubroGasto}
            else RubroGasto.MIXTO
        )
        return FacturaExtraida(
            rif_emisor=str(data.get("rif") or data.get("rif_emisor") or ""),
            razon_social_emisor=str(
                data.get("razon_social") or data.get("comercio") or "COMERCIO DIGITAL QR"
            ),
            numero_factura=str(data.get("factura") or data.get("numero_factura") or ""),
            numero_control=str(data.get("control") or data.get("numero_control") or "") or None,
            serial_maquina_fiscal=data.get("serial_mh"),
            tipo_documento=TipoDocumentoFiscal.FACTURA_DIGITAL,
            fecha_emision=date.fromisoformat(fecha_raw),
            cliente_nombre=data.get("cliente_nombre") or data.get("cliente"),
            cliente_documento=data.get("cliente_rif") or data.get("cliente_cedula"),
            categoria_slug=rubro,
            monto_exento=_to_dec(data.get("exento")),
            base_imponible_16=_to_dec(data.get("base16") or data.get("bi16")),
            iva_16=_to_dec(data.get("iva16")),
            base_imponible_8=_to_dec(data.get("base8") or data.get("bi8")),
            iva_8=_to_dec(data.get("iva8")),
            total_bs=_to_dec(data.get("total"), "0.01"),
            igtf_3_bs=_to_dec(data.get("igtf")),
            qr_fiscal=qr_meta,
            confianza_ocr=Decimal("1.00"),
            estado=EstadoFactura.REVISAR,
        )

    # Formato 2: URL HTTPS de verificación fiscal con query params
    if cleaned.lower().startswith(("https://", "http://")):
        parsed_url = urlparse(cleaned)
        if parsed_url.scheme.lower() != "https":
            raise ValueError(
                "Por seguridad, las URLs de verificación QR deben utilizar HTTPS."
            )
        qs = {k.lower(): v[0] for k, v in parse_qs(parsed_url.query).items() if v}
        if not qs.get("rif") or not (qs.get("fac") or qs.get("factura")):
            raise ValueError(
                "La URL del QR no contiene los parámetros fiscales mínimos (rif, fac/factura)."
            )
        fecha_str = qs.get("fecha", date.today().isoformat())[:10]
        return FacturaExtraida(
            rif_emisor=qs["rif"],
            razon_social_emisor=qs.get("nombre") or qs.get("razon_social") or "FACTURA DIGITAL SENIAT QR",
            numero_factura=qs.get("fac") or qs.get("factura") or "",
            numero_control=qs.get("ctrl") or qs.get("control"),
            serial_maquina_fiscal=qs.get("mh"),
            tipo_documento=TipoDocumentoFiscal.FACTURA_DIGITAL,
            fecha_emision=date.fromisoformat(fecha_str),
            cliente_nombre=qs.get("cliente"),
            cliente_documento=qs.get("ci") or qs.get("rif_cliente"),
            categoria_slug=RubroGasto.MIXTO,
            monto_exento=_to_dec(qs.get("exento")),
            base_imponible_16=_to_dec(qs.get("bi16") or qs.get("base16")),
            iva_16=_to_dec(qs.get("iva16")),
            base_imponible_8=_to_dec(qs.get("bi8") or qs.get("base8")),
            iva_8=_to_dec(qs.get("iva8")),
            total_bs=_to_dec(qs.get("total"), "0.01"),
            igtf_3_bs=_to_dec(qs.get("igtf")),
            qr_fiscal=DatosQrFiscalDigital(
                raw_payload=cleaned,
                url_verificacion=cleaned[:512],
                rif_imprenta_digital=qs.get("imprenta"),
                hash_firma=qs.get("hash"),
            ),
            confianza_ocr=Decimal("1.00"),
            estado=EstadoFactura.REVISAR,
        )

    # Formato 3: Cadena delimitada por '|'
    if "|" in cleaned:
        parts = [p.strip() for p in cleaned.split("|")]
        if len(parts) < 9:
            raise ValueError(
                "Formato QR delimitado incompleto. Se esperaban al menos 9 campos separados por '|'."
            )
        return FacturaExtraida(
            rif_emisor=parts[0],
            razon_social_emisor=parts[1] or "COMERCIO DIGITAL QR",
            numero_factura=parts[2],
            numero_control=parts[3] or None,
            tipo_documento=TipoDocumentoFiscal.FACTURA_DIGITAL,
            fecha_emision=date.fromisoformat(parts[4][:10]),
            categoria_slug=RubroGasto.MIXTO,
            monto_exento=_to_dec(parts[5]),
            base_imponible_16=_to_dec(parts[6]),
            iva_16=_to_dec(parts[7]),
            total_bs=_to_dec(parts[8], "0.01"),
            qr_fiscal=DatosQrFiscalDigital(raw_payload=cleaned),
            confianza_ocr=Decimal("1.00"),
            estado=EstadoFactura.REVISAR,
        )

    raise ValueError(
        "Formato de QR no reconocido como comprobante fiscal SENIAT (JSON, URL HTTPS o cadena '|')."
    )


def render_qr_digital_voucher_png(factura: FacturaExtraida) -> bytes:
    """
    Genera un comprobante visual PNG limpio cuando la factura ingresa por lectura directa de QR,
    garantizando que exista respaldo documental en el archivo ZIP mensual.
    """
    img = Image.new("RGB", (680, 440), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([(16, 16), (664, 424)], outline=(15, 23, 42), width=2)
    lines = [
        "COMPROBANTE DIGITAL VERIFICADO POR QR (SNAT/2026/00093)",
        f"RIF Emisor:   {factura.rif_emisor}",
        f"Comercio:     {factura.razon_social_emisor[:46]}",
        f"Nro Factura:  {factura.numero_factura}",
        f"Nro Control:  {factura.numero_control or factura.serial_maquina_fiscal or 'N/A'}",
        f"Fecha:        {factura.fecha_emision.isoformat()}",
        "--------------------------------------------------------",
        f"Monto Exento:      Bs. {factura.monto_exento}",
        f"Base Imponible 16%: Bs. {factura.base_imponible_16}",
        f"IVA 16% Deducible:  Bs. {factura.iva_16}",
        f"TOTAL OPERACION:   Bs. {factura.total_bs}",
    ]
    y = 38
    for ln in lines:
        draw.text((36, y), ln, fill=(15, 23, 42))
        y += 32

    out = io.BytesIO()
    img.save(out, format="PNG")
    return out.getvalue()
