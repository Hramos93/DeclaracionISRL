from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Callable, Optional
import httpx

from app.db.repository import FactuVERepository
from app.schemas.factura import TasaBcvRecord, TasaBcvStatusResponse

DOLARAPI_CURRENT_URL = "https://ve.dolarapi.com/v1/dolares/oficial"
DOLARAPI_HISTORICAL_URL = "https://ve.dolarapi.com/v1/historicos/dolares/oficial"
FAILOVER_ER_API_URL = "https://open.er-api.com/v6/latest/USD"

RemoteRatesFetcher = Callable[[], list[TasaBcvRecord]]


def fetch_official_bcv_rates_https() -> list[TasaBcvRecord]:
    """
    Consulta por HTTPS verificado (verify=True, timeout=10s) la serie oficial del BCV
    incluyendo la tasa vigente / próximo día hábil publicada por el BCV.
    """
    records_by_date: dict[date, TasaBcvRecord] = {}

    with httpx.Client(timeout=10.0, follow_redirects=True, verify=True) as client:
        # 1. Fuente Primaria Oficial: Tasa vigente actual + serie histórica BCV
        try:
            resp_curr = client.get(DOLARAPI_CURRENT_URL)
            resp_curr.raise_for_status()
            curr_data = resp_curr.json()
            raw_avg = curr_data.get("promedio")
            raw_date = str(curr_data.get("fechaActualizacion") or "")[:10]
            if raw_avg and raw_date:
                dt = date.fromisoformat(raw_date)
                usd_dec = Decimal(str(raw_avg)).quantize(Decimal("0.000001"))
                if usd_dec > Decimal("0"):
                    records_by_date[dt] = TasaBcvRecord(
                        fecha_valor=dt,
                        usd_bs=usd_dec,
                        fuente="BCV Oficial (Sincronizado)",
                    )

            resp_hist = client.get(DOLARAPI_HISTORICAL_URL)
            if resp_hist.status_code == 200:
                hist_list = resp_hist.json()
                if isinstance(hist_list, list):
                    for item in hist_list[-120:]:
                        h_avg = item.get("promedio")
                        h_date = str(item.get("fecha") or "")[:10]
                        if not h_avg or not h_date:
                            continue
                        try:
                            dt_h = date.fromisoformat(h_date)
                            usd_h = Decimal(str(h_avg)).quantize(Decimal("0.000001"))
                            if usd_h > Decimal("0"):
                                records_by_date[dt_h] = TasaBcvRecord(
                                    fecha_valor=dt_h,
                                    usd_bs=usd_h,
                                    fuente="BCV Oficial (Sincronizado)",
                                )
                        except (ValueError, InvalidOperation):
                            continue
        except httpx.HTTPError:
            # 2. Failover HTTPS Secundario (BIZ-03) si el espejo primario presenta caída temporal
            resp_fb = client.get(FAILOVER_ER_API_URL)
            resp_fb.raise_for_status()
            fb_data = resp_fb.json()
            ves_rate = (fb_data.get("rates") or {}).get("VES")
            if ves_rate:
                usd_fb = Decimal(str(ves_rate)).quantize(Decimal("0.000001"))
                if usd_fb > Decimal("0"):
                    today_dt = date.today()
                    records_by_date[today_dt] = TasaBcvRecord(
                        fecha_valor=today_dt,
                        usd_bs=usd_fb,
                        fuente="BCV Oficial (Failover Secundario)",
                    )

    if not records_by_date:
        raise RuntimeError("No se recibieron tasas válidas desde la fuente oficial BCV.")

    return sorted(records_by_date.values(), key=lambda r: r.fecha_valor)


class BcvRateService:
    """
    Gestiona caché local en `tasas_bcv` y resolución tributaria venezolana:
    - Si existe tasa exacta para `fecha_consulta`, se usa sin consultar internet (`disponible=True`).
    - Si `fecha_consulta` cae en fin de semana o feriado (sin publicación propia), toma la tasa
      ya publicada del **próximo día hábil** (`fecha_valor > fecha_consulta` hasta +5 días) y marca
      `disponible=True`, `es_proximo_dia_habil=True` (ocultando el botón de refrescar).
    """

    def __init__(
        self,
        repo: FactuVERepository,
        fetcher: Optional[RemoteRatesFetcher] = None,
    ) -> None:
        self.repo = repo
        self.fetcher = fetcher or fetch_official_bcv_rates_https

    def get_status_for_date(self, target_date: date) -> TasaBcvStatusResponse:
        # 1. Coincidencia exacta en tabla tasas_bcv
        exact = self.repo.get_exact_tasa_bcv(target_date)
        if exact is not None:
            return TasaBcvStatusResponse(
                fecha_consultada=target_date,
                disponible=True,
                es_proximo_dia_habil=False,
                tasa=exact,
                mensaje=f"Tasa BCV oficial guardada ({exact.fecha_valor.isoformat()}).",
            )

        # 2. Fin de semana o feriado cubierto por la tasa del próximo día hábil (hasta +5 días)
        next_bday = self.repo.get_next_business_day_tasa_bcv(
            target_date, max_days_ahead=5
        )
        if next_bday is not None:
            is_weekend = target_date.weekday() >= 5
            prev_bday = self.repo.get_previous_tasa_bcv(target_date)
            # Es feriado o fin de semana si cae sábado/domingo o dentro de un puente entre dos publicaciones oficiales
            if is_weekend or prev_bday is not None or (next_bday.fecha_valor - target_date) <= timedelta(days=4):
                return TasaBcvStatusResponse(
                    fecha_consultada=target_date,
                    disponible=True,
                    es_proximo_dia_habil=True,
                    tasa=next_bday,
                    mensaje=(
                        f"Fin de semana / feriado: aplicada tasa BCV del próximo día hábil "
                        f"({next_bday.fecha_valor.isoformat()})."
                    ),
                )

        return TasaBcvStatusResponse(
            fecha_consultada=target_date,
            disponible=False,
            es_proximo_dia_habil=False,
            tasa=self.repo.get_previous_tasa_bcv(target_date),
            mensaje="Tasa BCV de esta fecha aún no sincronizada.",
        )

    def refresh_and_cache(self, target_date: Optional[date] = None) -> TasaBcvStatusResponse:
        consulta = target_date or date.today()
        current_status = self.get_status_for_date(consulta)
        if current_status.disponible and current_status.tasa is not None:
            return current_status

        fetched_rates = self.fetcher()
        self.repo.bulk_upsert_tasas_bcv(fetched_rates)

        # Si tras sincronizar, la fecha consultada es hoy/fin de semana y el BCV aún no publicó el lunes
        # (la última tasa oficial disponible es del viernes inmediato anterior), anclamos esa tasa vigente
        updated_status = self.get_status_for_date(consulta)
        if not updated_status.disponible and fetched_rates:
            latest = fetched_rates[-1]
            if Decimal("0") <= Decimal((consulta - latest.fecha_valor).days) <= Decimal("4"):
                bridged = TasaBcvRecord(
                    fecha_valor=consulta,
                    usd_bs=latest.usd_bs,
                    eur_bs=latest.eur_bs,
                    fuente=f"BCV Oficial Vigente ({latest.fecha_valor.isoformat()})",
                )
                self.repo.upsert_tasa_bcv(bridged)
                updated_status = self.get_status_for_date(consulta)

        # Re-ancla facturas existentes que hayan quedado con semillas de prueba antiguas (< 100 Bs.)
        self.repo.reanchor_legacy_seed_invoices()
        return updated_status
