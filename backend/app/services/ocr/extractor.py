from __future__ import annotations

from abc import ABC, abstractmethod
import base64
from datetime import date
from decimal import Decimal
import json
from typing import Optional
import httpx

from app.schemas.factura import (
    DatosQrFiscalDigital,
    EstadoFactura,
    FacturaExtraida,
    FacturaItemExtraido,
    RubroGasto,
    TipoAlicuotaItem,
    TipoDocumentoFiscal,
)
from app.services.ocr.local_ocr_ve import (
    extract_text_passes_from_bytes,
    parse_venezuelan_fiscal_text,
)


def parse_qr_seniat_payload(raw_qr: Optional[str]) -> Optional[DatosQrFiscalDigital]:
    """
    Parser extensible para códigos QR de facturación digital (Providencia SNAT/2026/00093).
    """
    if not raw_qr or not raw_qr.strip():
        return None
    cleaned = raw_qr.strip()
    if cleaned.startswith("{"):
        try:
            data = json.loads(cleaned)
            return DatosQrFiscalDigital(
                raw_payload=cleaned[:1024],
                url_verificacion=data.get("url"),
                rif_imprenta_digital=data.get("rif_imprenta"),
                hash_firma=data.get("hash"),
            )
        except (ValueError, TypeError):
            pass
    if cleaned.startswith("https://"):
        return DatosQrFiscalDigital(raw_payload=cleaned[:1024], url_verificacion=cleaned[:512])
    return DatosQrFiscalDigital(raw_payload=cleaned[:1024])


class InvoiceExtractorProvider(ABC):
    """Interfaz desacoplada para proveedores multimodales de OCR / Visión."""

    provider_name: str = "unknown"

    @abstractmethod
    def extract_invoice(
        self, payload: bytes, mime_type: str, filename_hint: str = ""
    ) -> FacturaExtraida:
        """Extrae y valida una FacturaExtraida desde imagen o PDF."""


class HeuristicDemoExtractor(InvoiceExtractorProvider):
    """
    Proveedor exclusivo para los botones explícitos de simulación rápida (__demo_*) y tests unitarios aislados.
    """

    provider_name = "demo_simulado"

    def extract_invoice(
        self, payload: bytes, mime_type: str, filename_hint: str = ""
    ) -> FacturaExtraida:
        hint = filename_hint.lower()
        today = date(2026, 12, 28)

        if "ropa" in hint:
            return FacturaExtraida(
                rif_emisor="J-31245890-1",
                razon_social_emisor="TIENDAS TEXTILES CARACAS C.A.",
                numero_factura="0012940",
                numero_control="00-00891234",
                tipo_documento=TipoDocumentoFiscal.FACTURA_DIGITAL,
                fecha_emision=today,
                categoria_slug=RubroGasto.ROPA,
                items=[
                    FacturaItemExtraido(
                        descripcion="CAMISA ALGODON MASCULINA (G)",
                        cantidad=Decimal("1.000"),
                        precio_unitario_bs=Decimal("1450.00"),
                        subtotal_bs=Decimal("1450.00"),
                        tipo_alicuota=TipoAlicuotaItem.GENERAL_16,
                        rubro_sugerido=RubroGasto.ROPA,
                    ),
                    FacturaItemExtraido(
                        descripcion="PANTALON DRILL CASUAL (G)",
                        cantidad=Decimal("1.000"),
                        precio_unitario_bs=Decimal("1800.00"),
                        subtotal_bs=Decimal("1800.00"),
                        tipo_alicuota=TipoAlicuotaItem.GENERAL_16,
                        rubro_sugerido=RubroGasto.ROPA,
                    ),
                ],
                monto_exento=Decimal("0.00"),
                base_imponible_16=Decimal("3250.00"),
                iva_16=Decimal("520.00"),
                total_bs=Decimal("3770.00"),
                confianza_ocr=Decimal("0.96"),
                estado=EstadoFactura.REVISAR,
            )

        if "descuadre" in hint:
            return FacturaExtraida(
                rif_emisor="J-40112233-4",
                razon_social_emisor="PANADERIA Y ABASTO EL SOL C.A.",
                numero_factura="0099112",
                serial_maquina_fiscal="Z1B7712345",
                tipo_documento=TipoDocumentoFiscal.TICKET_MAQUINA_FISCAL,
                fecha_emision=today,
                categoria_slug=RubroGasto.ALIMENTOS,
                monto_exento=Decimal("200.00"),
                base_imponible_16=Decimal("500.00"),
                iva_16=Decimal("80.00"),
                total_bs=Decimal("795.00"),
                confianza_ocr=Decimal("0.74"),
                estado=EstadoFactura.REVISAR,
            )

        suffix = f"{len(payload) % 10000:04d}"
        return FacturaExtraida(
            rif_emisor="J-00045678-9",
            razon_social_emisor="AUTOMERCADOS PLAZA VENEZUELA C.A.",
            numero_factura=f"0084{suffix}",
            serial_maquina_fiscal="Z1B9045120",
            tipo_documento=TipoDocumentoFiscal.TICKET_MAQUINA_FISCAL,
            fecha_emision=today,
            categoria_slug=RubroGasto.ALIMENTOS,
            items=[
                FacturaItemExtraido(
                    descripcion="HARINA DE MAIZ BLANCO 1KG (E)",
                    cantidad=Decimal("2.000"),
                    precio_unitario_bs=Decimal("68.00"),
                    subtotal_bs=Decimal("136.00"),
                    tipo_alicuota=TipoAlicuotaItem.EXENTO,
                    rubro_sugerido=RubroGasto.ALIMENTOS,
                ),
                FacturaItemExtraido(
                    descripcion="QUESO GOUDA IMPORTADO 500G (G)",
                    cantidad=Decimal("1.000"),
                    precio_unitario_bs=Decimal("850.00"),
                    subtotal_bs=Decimal("850.00"),
                    tipo_alicuota=TipoAlicuotaItem.GENERAL_16,
                    rubro_sugerido=RubroGasto.ALIMENTOS,
                ),
            ],
            monto_exento=Decimal("426.00"),
            base_imponible_16=Decimal("850.00"),
            iva_16=Decimal("136.00"),
            base_imponible_8=Decimal("0.00"),
            iva_8=Decimal("0.00"),
            total_bs=Decimal("1412.00"),
            confianza_ocr=Decimal("0.94"),
            estado=EstadoFactura.REVISAR,
        )


class LocalVenezuelanOcrExtractor(InvoiceExtractorProvider):
    """
    Extractor OCR Real On-Device (Tesseract + Preprocesador de Papel Térmico + Parser Fiscal SENIAT + pypdf).
    No requiere API key externa y extrae los datos reales de fotos y PDFs venezolanos.
    """

    provider_name = "tesseract_seniat_local"

    def extract_invoice(
        self, payload: bytes, mime_type: str, filename_hint: str = ""
    ) -> FacturaExtraida:
        primary_txt, secondary_txt = extract_text_passes_from_bytes(payload, mime_type)
        return parse_venezuelan_fiscal_text(
            text_primary=primary_txt,
            text_secondary=secondary_txt,
            is_pdf=(mime_type == "application/pdf"),
        )


class GeminiMultimodalExtractor(InvoiceExtractorProvider):
    """
    Proveedor Multimodal con Google Gemini Flash usando Structured Outputs JSON
    ajustado a las particularidades reales de tickets térmicos SENIAT en Venezuela.
    """

    provider_name = "gemini_vision"

    SYSTEM_PROMPT = (
        "Eres un auditor tributario experto en facturación fiscal del SENIAT (Venezuela). "
        "Analiza la imagen o PDF del ticket térmico o factura digital y extrae sus datos exactos:\n"
        "1. rif_emisor: Toma EXCLUSIVAMENTE el RIF del comercio emisor en el encabezado junto a SENIAT "
        "(ej. 'RIF J-503952741' -> 'J-50395274-1'). IGNORA el 'Rif:' que aparece debajo de 'Cliente:'.\n"
        "2. numero_factura: El correlativo junto a 'FACTURA:' (no confundir con 'Documento:' ni 'Caja:').\n"
        "3. serial_maquina_fiscal: Código alfanumérico de 10 caracteres al pie junto al logo 'MH' (ej. 'Z7C7039191').\n"
        "4. Montos venezolanos: Interpreta puntos como separadores de miles y comas como decimales "
        "(ej. 'Bs 21.722,44' -> '21722.44').\n"
        "5. total_bs: Toma la línea 'TOTAL' de la factura (NO tomes 'TARJETA DEBITO' ni sumes 'CAMBIO').\n"
        "6. Separa monto_exento (EXENTO), base_imponible_16 (BI G16,00%), iva_16 (IVA G16,00%), "
        "base_imponible_8, iva_8, y registra cualquier IGTF 3% aparte en base_igtf_bs e igtf_3_bs.\n"
        "7. es_documento_no_fiscal: Marca true si el comprobante dice 'NO FISCAL', 'NOTA DE ENTREGA' o 'PRE-CUENTA'.\n"
        "8. cliente_nombre y cliente_documento: Extrae el Nombre/Razón Social del comprador (Cliente:) y su Cédula/RIF "
        "(Rif:/RIF/C.I.: del cliente, nunca el del comercio emisor)."
    )

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash") -> None:
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY es obligatoria para usar GeminiMultimodalExtractor.")
        self.api_key = api_key
        self.model = model

    def extract_invoice(
        self, payload: bytes, mime_type: str, filename_hint: str = ""
    ) -> FacturaExtraida:
        b64_data = base64.b64encode(payload).decode("ascii")
        endpoint = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        body = {
            "systemInstruction": {"parts": [{"text": self.SYSTEM_PROMPT}]},
            "contents": [
                {
                    "parts": [
                        {"inlineData": {"mimeType": mime_type, "data": b64_data}},
                        {
                            "text": (
                                "Devuelve exclusivamente un objeto JSON válido con los campos de "
                                "FacturaExtraida: rif_emisor, razon_social_emisor, numero_factura, "
                                "numero_control, serial_maquina_fiscal, tipo_documento, fecha_emision (YYYY-MM-DD), "
                                "cliente_nombre, cliente_documento, "
                                "categoria_slug, items (descripcion, cantidad, precio_unitario_bs, subtotal_bs, "
                                "tipo_alicuota en E|G16|R8), monto_exento, base_imponible_16, iva_16, "
                                "base_imponible_8, iva_8, total_bs, base_igtf_bs, igtf_3_bs, confianza_ocr."
                            )
                        },
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
            },
        }
        resp = httpx.post(
            endpoint,
            headers={"x-goog-api-key": self.api_key, "Content-Type": "application/json"},
            json=body,
            timeout=30.0,
        )
        resp.raise_for_status()
        candidates = resp.json().get("candidates", [])
        if not candidates:
            raise ValueError("El modelo multimodal no devolvió resultados para el comprobante.")
        raw_text = candidates[0]["content"]["parts"][0]["text"]
        parsed = json.loads(raw_text)
        if parsed.get("qr_raw"):
            parsed["qr_fiscal"] = parse_qr_seniat_payload(parsed.pop("qr_raw"))
        return FacturaExtraida.model_validate(parsed)


class SmartAutoExtractor(InvoiceExtractorProvider):
    """
    Orquestador inteligente:
    - Si el archivo proviene explícitamente de un botón de prueba (__demo_*), usa HeuristicDemoExtractor.
    - Para cualquier foto o PDF real: usa Gemini Vision si hay API key configurada; de lo contrario
      (o ante caída de red), ejecuta LocalVenezuelanOcrExtractor (OCR Real Tesseract + Parser SENIAT).
    """

    def __init__(self, gemini_api_key: Optional[str] = None, gemini_model: str = "gemini-2.5-flash") -> None:
        self._demo = HeuristicDemoExtractor()
        self._local_ocr = LocalVenezuelanOcrExtractor()
        self._gemini = (
            GeminiMultimodalExtractor(api_key=gemini_api_key, model=gemini_model)
            if gemini_api_key
            else None
        )
        self.provider_name = "gemini_vision" if self._gemini else "tesseract_seniat_local"

    def extract_invoice(
        self, payload: bytes, mime_type: str, filename_hint: str = ""
    ) -> FacturaExtraida:
        if filename_hint.lower().startswith("__demo_"):
            return self._demo.extract_invoice(payload, mime_type, filename_hint)

        if self._gemini is not None:
            try:
                return self._gemini.extract_invoice(payload, mime_type, filename_hint)
            except httpx.HTTPError:
                # Resiliencia ante caída temporal de red: degrada a OCR Real Local (nunca a datos falsos)
                return self._local_ocr.extract_invoice(payload, mime_type, filename_hint)

        return self._local_ocr.extract_invoice(payload, mime_type, filename_hint)
