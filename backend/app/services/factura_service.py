from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional

from app.core.security import (
    build_safe_receipt_filename,
    inspect_magic_bytes,
    transcode_heic_to_jpeg_if_needed,
)
from app.db.repository import FactuVERepository, OwnershipMismatchError
from app.schemas.factura import (
    DashboardMensualResponse,
    EstadoFactura,
    ExtraccionPreviewResponse,
    FacturaExtraida,
    FacturaGuardada,
    MesResumenAnualItem,
    ResumenAnualResponse,
    RubroDashboardItem,
    RubroGasto,
    TasaBcvRecord,
    TipoAlicuotaItem,
    TipoDocumentoFiscal,
    quantize_money,
)
from app.services.bcv_service import BcvRateService
from app.services.identity_matcher import (
    TitularidadEvaluation,
    evaluate_buyer_ownership,
)
from app.services.image_enhancer import enhance_thermal_receipt_scan
from app.services.ocr.extractor import InvoiceExtractorProvider
from app.services.ocr.qr_seniat_service import (
    parse_seniat_qr_to_factura,
    render_qr_digital_voucher_png,
)
from app.services.storage.provider import ReceiptStorageProvider


def _doc_sign(f: FacturaGuardada) -> Decimal:
    return Decimal("-1") if f.tipo_documento == TipoDocumentoFiscal.NOTA_CREDITO else Decimal("1")


class FacturaApplicationService:
    """Caso de uso central: extracción, cuadre, tasa BCV, deduplicación, Notas de Crédito y dashboard."""

    def __init__(
        self,
        *,
        repo: FactuVERepository,
        storage: ReceiptStorageProvider,
        extractor: InvoiceExtractorProvider,
        bcv_service: Optional[BcvRateService] = None,
        max_upload_bytes: int = 10 * 1024 * 1024,
    ) -> None:
        self.repo = repo
        self.storage = storage
        self.extractor = extractor
        self.bcv_service = bcv_service or BcvRateService(repo)
        self.max_upload_bytes = max_upload_bytes

    def _evaluate_for_owner(
        self,
        *,
        owner_id: str,
        factura: FacturaExtraida,
        is_demo: bool = False,
    ) -> tuple[FacturaExtraida, TitularidadEvaluation]:
        identity = self.repo.get_owner_identity(owner_id)
        if identity is None:
            return (
                factura,
                TitularidadEvaluation(
                    es_valido=True,
                    estado="verificado",
                    motivo=None,
                    documento_normalizado=factura.cliente_documento,
                ),
            )

        target_factura = factura
        if is_demo and not factura.cliente_documento and not factura.cliente_nombre:
            target_factura = factura.model_copy(
                update={
                    "cliente_nombre": identity["nombre_completo"],
                    "cliente_documento": identity["rif_fiscal"],
                }
            )

        evaluation = evaluate_buyer_ownership(
            user_nombre_completo=identity["nombre_completo"],
            user_tipo_doc=identity["tipo_documento"],
            user_cedula_base=identity["cedula_base"],
            ticket_cliente_doc=target_factura.cliente_documento,
            ticket_cliente_nombre=target_factura.cliente_nombre,
        )
        return target_factura, evaluation

    def _resolve_project_folder(self, owner_id: str) -> Optional[str]:
        identity = self.repo.get_owner_identity(owner_id)
        if identity and identity.get("carpeta_comprobantes"):
            folder = str(identity["carpeta_comprobantes"])
            self.storage.ensure_project_folder(folder)
            return folder
        return None

    def create_project(
        self,
        *,
        nombre_proyecto: str,
        nombre_contribuyente: str,
        tipo_documento: str,
        cedula_contribuyente: str,
        nombre_responsable: str,
        regimen_iva: str = "ordinario_mensual",
        color_cajita: str = "emerald",
        pin: Optional[str] = None,
    ) -> dict[str, Any]:
        created = self.repo.create_proyecto(
            nombre_proyecto=nombre_proyecto,
            nombre_contribuyente=nombre_contribuyente,
            tipo_documento=tipo_documento,
            cedula_contribuyente=cedula_contribuyente,
            nombre_responsable=nombre_responsable,
            regimen_iva=regimen_iva,
            color_cajita=color_cajita,
            pin=pin,
        )
        folder = str(created["carpeta_comprobantes"])
        self.storage.ensure_project_folder(folder)

        # Si el primer proyecto adoptó comprobantes locales previos sin carpeta, los mueve a su carpeta exclusiva
        for f in self.repo.list_facturas(owner_id=created["id"]):
            if "/" not in f.comprobante_storage_key:
                new_key = f"{folder}/{Path(f.comprobante_storage_key).name}"
                self.storage.rename_receipt(f.comprobante_storage_key, new_key)
                self.repo.update_factura_storage_key_only(created["id"], f.id, new_key)

        refreshed = self.repo.get_proyecto(created["id"])
        return refreshed or created

    def extract_and_stage(
        self,
        *,
        owner_id: str,
        payload: bytes,
        filename_hint: str = "",
    ) -> ExtraccionPreviewResponse:
        raw_mime, _ = inspect_magic_bytes(payload, max_bytes=self.max_upload_bytes)
        normalized_bytes, norm_mime, _ = transcode_heic_to_jpeg_if_needed(
            payload, raw_mime
        )
        is_demo = filename_hint.lower().startswith("__demo_")

        # 1. Ejecutamos primero el motor OCR sobre la imagen normalizada original
        extracted = self.extractor.extract_invoice(
            payload=normalized_bytes, mime_type=norm_mime, filename_hint=filename_hint
        )
        if extracted.estado == EstadoFactura.CONFIRMADA:
            extracted = extracted.model_copy(update={"estado": EstadoFactura.REVISAR})

        # 2. Aplicamos realce tipo CamScanner (letras oscuras sobre papel limpio y peso ligero en KB)
        staged_bytes, mime_type, sha256 = enhance_thermal_receipt_scan(
            normalized_bytes, norm_mime, is_demo=is_demo
        )

        staged_token = self.storage.stage_upload(staged_bytes, mime_type)
        self.repo.save_staged_meta(
            token=staged_token,
            owner_id=owner_id,
            mime_type=mime_type,
            sha256=sha256,
        )

        extracted, eval_tit = self._evaluate_for_owner(
            owner_id=owner_id,
            factura=extracted,
            is_demo=is_demo,
        )

        tasa_status = self.bcv_service.get_status_for_date(extracted.fecha_emision)
        tasa = tasa_status.tasa or self.repo.resolve_tasa_bcv(extracted.fecha_emision)
        total_usd = quantize_money(extracted.total_bs / tasa.usd_bs)
        iva_usd = quantize_money(extracted.iva_deducible_total_bs / tasa.usd_bs)
        duplicada = self.repo.exists_duplicate(
            owner_id, extracted.rif_emisor, extracted.numero_factura
        )

        motor_usado = (
            "demo_simulado"
            if is_demo
            else getattr(self.extractor, "provider_name", "ocr_local")
        )

        return ExtraccionPreviewResponse(
            factura=extracted,
            staged_token=staged_token,
            mime_type=mime_type,
            sha256=sha256,
            tasa_bcv_sugerida=tasa.usd_bs,
            fecha_tasa_bcv=tasa.fecha_valor,
            tasa_bcv_disponible=tasa_status.disponible,
            tasa_es_proximo_dia_habil=tasa_status.es_proximo_dia_habil,
            total_usd_sugerido=total_usd,
            iva_deducible_usd_sugerido=iva_usd,
            posible_duplicada=duplicada,
            motor_ocr_usado=motor_usado,
            titularidad_valida=eval_tit.es_valido,
            estado_titularidad=eval_tit.estado,
            motivo_titularidad=eval_tit.motivo,
        )

    def extract_from_qr_payload(
        self, *, owner_id: str, qr_payload: str
    ) -> ExtraccionPreviewResponse:
        extracted = parse_seniat_qr_to_factura(qr_payload)
        voucher_png = render_qr_digital_voucher_png(extracted)
        mime_type, sha256 = inspect_magic_bytes(voucher_png, max_bytes=self.max_upload_bytes)
        staged_token = self.storage.stage_upload(voucher_png, mime_type)
        self.repo.save_staged_meta(
            token=staged_token,
            owner_id=owner_id,
            mime_type=mime_type,
            sha256=sha256,
        )

        extracted, eval_tit = self._evaluate_for_owner(
            owner_id=owner_id, factura=extracted, is_demo=False
        )

        tasa_status = self.bcv_service.get_status_for_date(extracted.fecha_emision)
        tasa = tasa_status.tasa or self.repo.resolve_tasa_bcv(extracted.fecha_emision)
        total_usd = quantize_money(extracted.total_bs / tasa.usd_bs)
        iva_usd = quantize_money(extracted.iva_deducible_total_bs / tasa.usd_bs)
        duplicada = self.repo.exists_duplicate(
            owner_id, extracted.rif_emisor, extracted.numero_factura
        )

        return ExtraccionPreviewResponse(
            factura=extracted,
            staged_token=staged_token,
            mime_type=mime_type,
            sha256=sha256,
            tasa_bcv_sugerida=tasa.usd_bs,
            fecha_tasa_bcv=tasa.fecha_valor,
            tasa_bcv_disponible=tasa_status.disponible,
            tasa_es_proximo_dia_habil=tasa_status.es_proximo_dia_habil,
            total_usd_sugerido=total_usd,
            iva_deducible_usd_sugerido=iva_usd,
            posible_duplicada=duplicada,
            motor_ocr_usado="qr_seniat_digital",
            titularidad_valida=eval_tit.es_valido,
            estado_titularidad=eval_tit.estado,
            motivo_titularidad=eval_tit.motivo,
        )

    def read_staged_preview(self, staged_token: str) -> tuple[bytes, str]:
        meta = self.repo.get_staged_meta(staged_token)
        raw = self.storage.read_staged(staged_token)
        if meta is None:
            mime_type, _ = inspect_magic_bytes(raw, max_bytes=self.max_upload_bytes)
            return raw, mime_type
        return raw, meta[0]

    def discard_staged_upload(self, *, owner_id: str, staged_token: str) -> None:
        self.storage.delete_staged(staged_token)
        self.repo.delete_staged_meta(staged_token)

    def save_from_staged_or_bytes(
        self,
        *,
        owner_id: str,
        factura: FacturaExtraida,
        staged_token: Optional[str] = None,
        raw_payload: Optional[bytes] = None,
        tasa_bcv_override: Optional[Decimal] = None,
    ) -> FacturaGuardada:
        validated = FacturaExtraida.model_validate(factura.model_dump())
        _, eval_tit = self._evaluate_for_owner(
            owner_id=owner_id, factura=validated, is_demo=False
        )
        if not eval_tit.es_valido:
            raise OwnershipMismatchError(
                eval_tit.motivo
                or "Factura rechazada: el Nombre y la Cédula/RIF del comprador no coinciden con el usuario activo."
            )

        already_promoted = False
        project_folder = self._resolve_project_folder(owner_id)
        if staged_token:
            try:
                raw_bytes = self.storage.read_staged(staged_token)
                meta = self.repo.get_staged_meta(staged_token)
                if meta:
                    mime_type, sha256 = meta
                else:
                    mime_type, sha256 = inspect_magic_bytes(
                        raw_bytes, max_bytes=self.max_upload_bytes
                    )
            except FileNotFoundError:
                # Recuperación resiliente si un intento previo ya había movido el archivo a comprobantes/
                recovered = self._try_recover_promoted_receipt(
                    validated, project_folder=project_folder
                )
                if recovered is None:
                    raise
                raw_bytes, mime_type, sha256 = recovered
                already_promoted = True
        elif raw_payload is not None:
            raw_mime, _ = inspect_magic_bytes(
                raw_payload, max_bytes=self.max_upload_bytes
            )
            norm_bytes, norm_mime, _ = transcode_heic_to_jpeg_if_needed(
                raw_payload, raw_mime
            )
            raw_bytes, mime_type, sha256 = enhance_thermal_receipt_scan(
                norm_bytes, norm_mime, is_demo=False
            )
        else:
            raise ValueError("Se requiere staged_token o archivo adjunto del comprobante.")

        tasa = self._resolve_or_override_tasa(validated.fecha_emision, tasa_bcv_override)

        final_key = build_safe_receipt_filename(
            fecha_emision=validated.fecha_emision,
            rif_emisor=validated.rif_emisor,
            numero_factura=validated.numero_factura,
            mime_type=mime_type,
            project_folder=project_folder,
        )

        # Primero persistimos en BD; solo si la transacción SQL tiene éxito movemos/borramos el staging
        saved_record = self.repo.create_factura(
            owner_id=owner_id,
            factura=validated,
            tasa_bcv=tasa,
            storage_key=final_key,
            mime_type=mime_type,
            sha256=sha256,
        )

        if staged_token and not already_promoted:
            self.storage.promote_staged(staged_token, final_key)
            self.repo.delete_staged_meta(staged_token)
        elif not staged_token:
            self.storage.save_receipt(final_key, raw_bytes, mime_type)

        return saved_record

    def _try_recover_promoted_receipt(
        self,
        factura: FacturaExtraida,
        *,
        project_folder: Optional[str] = None,
    ) -> Optional[tuple[bytes, str, str]]:
        for candidate_mime in ("image/jpeg", "image/png", "image/webp", "application/pdf"):
            candidate_key = build_safe_receipt_filename(
                fecha_emision=factura.fecha_emision,
                rif_emisor=factura.rif_emisor,
                numero_factura=factura.numero_factura,
                mime_type=candidate_mime,
                project_folder=project_folder,
            )
            try:
                raw = self.storage.read_receipt(candidate_key)
                mime_verif, sha = inspect_magic_bytes(raw, max_bytes=self.max_upload_bytes)
                return raw, mime_verif, sha
            except (FileNotFoundError, ValueError):
                continue
        return None

    def update_existing_factura(
        self,
        *,
        owner_id: str,
        factura_id: str,
        factura: FacturaExtraida,
        tasa_bcv_override: Optional[Decimal] = None,
    ) -> FacturaGuardada:
        validated = FacturaExtraida.model_validate(factura.model_dump())
        _, eval_tit = self._evaluate_for_owner(
            owner_id=owner_id, factura=validated, is_demo=False
        )
        if not eval_tit.es_valido:
            raise OwnershipMismatchError(
                eval_tit.motivo
                or "Factura rechazada: el Nombre y la Cédula/RIF del comprador no coinciden con el usuario activo."
            )
        current = self.repo.get_factura(owner_id, factura_id)
        tasa = self._resolve_or_override_tasa(validated.fecha_emision, tasa_bcv_override)
        project_folder = self._resolve_project_folder(owner_id)

        new_key = build_safe_receipt_filename(
            fecha_emision=validated.fecha_emision,
            rif_emisor=validated.rif_emisor,
            numero_factura=validated.numero_factura,
            mime_type=current.comprobante_mime_type,
            project_folder=project_folder,
        )
        if new_key != current.comprobante_storage_key:
            self.storage.rename_receipt(current.comprobante_storage_key, new_key)

        return self.repo.update_factura(
            owner_id=owner_id,
            factura_id=factura_id,
            factura=validated,
            tasa_bcv=tasa,
            new_storage_key=new_key,
        )

    def delete_existing_factura(self, *, owner_id: str, factura_id: str) -> None:
        storage_key = self.repo.delete_factura(owner_id, factura_id)
        remaining = [
            f
            for f in self.repo.list_facturas(owner_id=owner_id)
            if f.comprobante_storage_key == storage_key
        ]
        if not remaining:
            self.storage.delete_receipt(storage_key)

    def _resolve_or_override_tasa(
        self, fecha_emision: date, tasa_bcv_override: Optional[Decimal]
    ) -> TasaBcvRecord:
        status = self.bcv_service.get_status_for_date(fecha_emision)
        if status.disponible and status.tasa is not None:
            if tasa_bcv_override is None or abs(status.tasa.usd_bs - tasa_bcv_override) < Decimal(
                "0.001"
            ):
                return status.tasa

        if tasa_bcv_override is not None:
            return self.repo.upsert_tasa_bcv(
                TasaBcvRecord(
                    fecha_valor=fecha_emision,
                    usd_bs=tasa_bcv_override,
                    fuente="BCV Manual Verificado",
                )
            )
        return self.repo.resolve_tasa_bcv(fecha_emision)

    def build_monthly_dashboard(
        self,
        *,
        owner_id: str,
        anio: int,
        mes: int,
        quincena: Optional[int] = None,
        categoria_filtro: Optional[RubroGasto] = None,
    ) -> DashboardMensualResponse:
        q_norm = quincena if quincena in (1, 2) else 0
        all_month = self.repo.list_facturas(
            owner_id=owner_id,
            anio=anio,
            mes=mes,
            quincena=(q_norm if q_norm in (1, 2) else None),
        )
        filtered = (
            [f for f in all_month if f.categoria_slug == categoria_filtro]
            if categoria_filtro
            else all_month
        )

        confirmadas = [f for f in filtered if f.estado == EstadoFactura.CONFIRMADA]
        por_revisar = [f for f in filtered if f.estado == EstadoFactura.REVISAR]

        total_bs = sum((f.total_bs * _doc_sign(f) for f in confirmadas), Decimal("0.00"))
        total_usd = sum(
            (f.total_usd_bcv * _doc_sign(f) for f in confirmadas), Decimal("0.00")
        )
        exento_bs = sum((f.monto_exento * _doc_sign(f) for f in confirmadas), Decimal("0.00"))
        base_total_bs = sum(
            ((f.base_imponible_16 + f.base_imponible_8) * _doc_sign(f) for f in confirmadas),
            Decimal("0.00"),
        )
        iva_bs = sum(
            (f.iva_deducible_bs * _doc_sign(f) for f in confirmadas), Decimal("0.00")
        )
        iva_usd = sum(
            (f.iva_deducible_usd_bcv * _doc_sign(f) for f in confirmadas), Decimal("0.00")
        )
        igtf_bs = sum((f.igtf_3_bs * _doc_sign(f) for f in confirmadas), Decimal("0.00"))
        iva_prioritarios_bs = sum(
            (self._compute_prioritized_iva_bs(f) * _doc_sign(f) for f in confirmadas),
            Decimal("0.00"),
        )

        all_confirmadas = [f for f in all_month if f.estado == EstadoFactura.CONFIRMADA]
        por_cat: list[RubroDashboardItem] = []
        for rubro in RubroGasto:
            subset = [f for f in all_confirmadas if f.categoria_slug == rubro]
            if not subset:
                continue
            por_cat.append(
                RubroDashboardItem(
                    categoria_slug=rubro,
                    cantidad_facturas=len(subset),
                    total_bs=quantize_money(
                        sum((f.total_bs * _doc_sign(f) for f in subset), Decimal("0.00"))
                    ),
                    total_usd_bcv=quantize_money(
                        sum((f.total_usd_bcv * _doc_sign(f) for f in subset), Decimal("0.00"))
                    ),
                    iva_deducible_bs=quantize_money(
                        sum((f.iva_deducible_bs * _doc_sign(f) for f in subset), Decimal("0.00"))
                    ),
                    iva_deducible_usd_bcv=quantize_money(
                        sum(
                            (f.iva_deducible_usd_bcv * _doc_sign(f) for f in subset),
                            Decimal("0.00"),
                        )
                    ),
                )
            )

        return DashboardMensualResponse(
            anio=anio,
            mes=mes,
            quincena=q_norm,
            categoria_filtro=categoria_filtro,
            cantidad_confirmadas=len(confirmadas),
            cantidad_por_revisar=len(por_revisar),
            total_gastado_bs=quantize_money(total_bs),
            total_gastado_usd_bcv=quantize_money(total_usd),
            monto_exento_bs=quantize_money(exento_bs),
            base_imponible_total_bs=quantize_money(base_total_bs),
            iva_deducible_acumulado_bs=quantize_money(iva_bs),
            iva_deducible_acumulado_usd_bcv=quantize_money(iva_usd),
            iva_rubros_prioritarios_bs=quantize_money(iva_prioritarios_bs),
            igtf_informativo_bs=quantize_money(igtf_bs),
            por_categoria=por_cat,
        )

    @staticmethod
    def _compute_prioritized_iva_bs(f: FacturaGuardada) -> Decimal:
        """
        Calcula el IVA correspondiente a rubros prioritarios (alimentos, ropa, calzado).
        En facturas 'mixto' con líneas detalladas, prorratea según los ítems gravados prioritarios.
        """
        prioritarios = {RubroGasto.ALIMENTOS, RubroGasto.ROPA, RubroGasto.CALZADO}
        if f.categoria_slug in prioritarios:
            return f.iva_deducible_bs
        if f.categoria_slug == RubroGasto.OTROS:
            return Decimal("0.00")

        # Factura 'mixto': si tiene ítems clasificados, calcula IVA de ítems prioritarios
        if not f.items:
            return f.iva_deducible_bs

        iva_items = Decimal("0.00")
        for item in f.items:
            if item.rubro_sugerido not in prioritarios:
                continue
            if item.tipo_alicuota == TipoAlicuotaItem.GENERAL_16:
                iva_items += item.subtotal_bs * Decimal("0.16")
            elif item.tipo_alicuota == TipoAlicuotaItem.REDUCIDA_8:
                iva_items += item.subtotal_bs * Decimal("0.08")
        return min(quantize_money(iva_items), f.iva_deducible_bs)

    def build_annual_summary(self, *, owner_id: str, anio: int) -> ResumenAnualResponse:
        all_year = [
            f
            for f in self.repo.list_facturas(owner_id=owner_id, anio=anio)
            if f.estado == EstadoFactura.CONFIRMADA
        ]

        total_bs = sum((f.total_bs * _doc_sign(f) for f in all_year), Decimal("0.00"))
        total_usd = sum((f.total_usd_bcv * _doc_sign(f) for f in all_year), Decimal("0.00"))
        exento_bs = sum((f.monto_exento * _doc_sign(f) for f in all_year), Decimal("0.00"))
        base_bs = sum(
            ((f.base_imponible_16 + f.base_imponible_8) * _doc_sign(f) for f in all_year),
            Decimal("0.00"),
        )
        iva_bs = sum((f.iva_deducible_bs * _doc_sign(f) for f in all_year), Decimal("0.00"))
        iva_usd = sum(
            (f.iva_deducible_usd_bcv * _doc_sign(f) for f in all_year), Decimal("0.00")
        )

        por_mes: list[MesResumenAnualItem] = []
        for m in range(1, 13):
            m_docs = [f for f in all_year if f.fecha_emision.month == m]
            if not m_docs:
                continue
            por_mes.append(
                MesResumenAnualItem(
                    mes=m,
                    cantidad_confirmadas=len(m_docs),
                    total_gastado_bs=quantize_money(
                        sum((f.total_bs * _doc_sign(f) for f in m_docs), Decimal("0.00"))
                    ),
                    total_gastado_usd_bcv=quantize_money(
                        sum((f.total_usd_bcv * _doc_sign(f) for f in m_docs), Decimal("0.00"))
                    ),
                    iva_deducible_bs=quantize_money(
                        sum((f.iva_deducible_bs * _doc_sign(f) for f in m_docs), Decimal("0.00"))
                    ),
                    iva_deducible_usd_bcv=quantize_money(
                        sum(
                            (f.iva_deducible_usd_bcv * _doc_sign(f) for f in m_docs),
                            Decimal("0.00"),
                        )
                    ),
                )
            )

        por_cat: list[RubroDashboardItem] = []
        for rubro in RubroGasto:
            subset = [f for f in all_year if f.categoria_slug == rubro]
            if not subset:
                continue
            por_cat.append(
                RubroDashboardItem(
                    categoria_slug=rubro,
                    cantidad_facturas=len(subset),
                    total_bs=quantize_money(
                        sum((f.total_bs * _doc_sign(f) for f in subset), Decimal("0.00"))
                    ),
                    total_usd_bcv=quantize_money(
                        sum((f.total_usd_bcv * _doc_sign(f) for f in subset), Decimal("0.00"))
                    ),
                    iva_deducible_bs=quantize_money(
                        sum((f.iva_deducible_bs * _doc_sign(f) for f in subset), Decimal("0.00"))
                    ),
                    iva_deducible_usd_bcv=quantize_money(
                        sum(
                            (f.iva_deducible_usd_bcv * _doc_sign(f) for f in subset),
                            Decimal("0.00"),
                        )
                    ),
                )
            )

        return ResumenAnualResponse(
            anio=anio,
            cantidad_confirmadas_anual=len(all_year),
            total_anual_bs=quantize_money(total_bs),
            total_anual_usd_bcv=quantize_money(total_usd),
            monto_exento_anual_bs=quantize_money(exento_bs),
            base_imponible_anual_bs=quantize_money(base_bs),
            iva_deducible_anual_bs=quantize_money(iva_bs),
            iva_deducible_anual_usd_bcv=quantize_money(iva_usd),
            por_mes=por_mes,
            por_categoria=por_cat,
        )
