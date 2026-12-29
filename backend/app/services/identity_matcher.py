from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import os
import re
import unicodedata
from typing import Optional

from app.schemas.factura import RIF_MOD11_PREFIX, RIF_MOD11_WEIGHTS

NAME_STOPWORDS = {"DE", "DEL", "LA", "LAS", "EL", "LOS", "Y", "VDA", "MC"}

GENERIC_BUYER_PATTERNS = re.compile(
    r"\b(?:CONSUMIDOR\s+FINAL|CLIENTE\s+GENERICO|SIN\s+NOMBRE|CONTADO|NO\s+CONTRIBUYENTE|TIENDA\s+\d+\s+CAJA\s+\d+|AUTOPAGO)\b",
    re.IGNORECASE,
)


@dataclass
class TitularidadEvaluation:
    es_valido: bool
    estado: str  # 'verificado' | 'rechazado'
    motivo: Optional[str]
    documento_normalizado: Optional[str]


def compute_personal_rif(tipo_documento: str, cedula_raw: str) -> tuple[str, str]:
    """
    A partir de tipo ('V','E','J','G','P') y número de cédula o cuerpo RIF (ej. '14.580.230'),
    devuelve (cedula_raiz_sin_ceros_izq, rif_completo_modulo11 'V-14580230-X').
    """
    letra = (tipo_documento or "V").strip().upper()
    if letra not in RIF_MOD11_PREFIX:
        raise ValueError("Tipo de documento inválido. Usa V, E, J, G o P.")

    digits = re.sub(r"\D", "", cedula_raw or "")
    if not digits or len(digits) < 5 or len(digits) > 9:
        raise ValueError("La Cédula/RIF base debe contener entre 5 y 8 dígitos numéricos.")

    # Si el usuario introdujo los 9 dígitos del RIF completo, tomamos los 8 centrales
    if len(digits) == 9:
        body8 = digits[:8]
    else:
        body8 = digits.zfill(8)

    cedula_raiz = body8.lstrip("0") or "0"
    acumulado = RIF_MOD11_PREFIX[letra] + sum(
        int(d) * w for d, w in zip(body8, RIF_MOD11_WEIGHTS)
    )
    resto = acumulado % 11
    digito = 11 - resto
    if digito >= 10:
        digito = 0
    rif_fiscal = f"{letra}-{body8}-{digito}"
    return cedula_raiz, rif_fiscal


def extract_buyer_document_root(
    raw_doc: Optional[str], default_tipo: str = "V"
) -> tuple[Optional[str], Optional[str]]:
    """
    Normaliza el documento del comprador impreso en el ticket:
    - 'V14580230' | '¥14580230' | 'V-14.580.230' | '14580230' -> ('V', '14580230')
    - 'V-14580230-4' | 'V098765431' (9 dígitos con verificador) -> ('V', '14580230') / ('V', '9876543')
    - 'V202602061976' (> 9 dígitos, código interno de caja Autopago) -> ('INVALID', '202602061976')
    """
    if not raw_doc or not raw_doc.strip():
        return None, None

    cleaned = raw_doc.strip().upper()
    # Corrección de glifos OCR comunes para la letra 'V' en tickets térmicos
    if cleaned and cleaned[0] in ("¥", "U", "Y"):
        cleaned = "V" + cleaned[1:]

    m_letter = re.search(r"[VEJGP]", cleaned)
    letra = m_letter.group(0) if m_letter else default_tipo.upper()

    digits = re.sub(r"\D", "", cleaned)
    if not digits:
        return None, None
    if len(digits) < 6 or len(digits) > 9:
        return "INVALID", digits

    # Si tiene guion final explícito '-\d' o exactamente 9 dígitos tras letra -> es RIF (8 cuerpo + 1 dígito)
    has_explicit_check_hyphen = bool(re.search(r"-\s*\d$", cleaned)) and len(digits) == 9
    if len(digits) == 9 or has_explicit_check_hyphen:
        root = digits[:8].lstrip("0") or "0"
    else:
        root = digits.lstrip("0") or "0"

    return letra, root


def _normalize_name_tokens(text: Optional[str]) -> list[str]:
    if not text:
        return []
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in nfkd if not unicodedata.combining(ch)).upper()
    words = re.findall(r"[A-Z]{2,}", ascii_only)
    return [w for w in words if w not in NAME_STOPWORDS]


def _levenshtein_similarity(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    rows = len(a) + 1
    cols = len(b) + 1
    dist = list(range(cols))
    for i in range(1, rows):
        prev = dist[0]
        dist[0] = i
        for j in range(1, cols):
            temp = dist[j]
            cost = 0 if a[i - 1] == b[j - 1] else 1
            dist[j] = min(dist[j] + 1, dist[j - 1] + 1, prev + cost)
            prev = temp
    max_len = max(len(a), len(b))
    return 1.0 - (dist[-1] / max_len)


def evaluate_buyer_ownership(
    *,
    user_nombre_completo: str,
    user_tipo_doc: str,
    user_cedula_base: str,
    ticket_cliente_doc: Optional[str],
    ticket_cliente_nombre: Optional[str],
) -> TitularidadEvaluation:
    """
    Verifica estrictamente que la factura pertenezca al usuario contribuyente activo:
    1. Rechaza tickets anónimos / Consumidor Final / Autopago genérico.
    2. Exige coincidencia 100% en la raíz de Cédula / RIF del comprador.
    3. Exige que el nombre impreso comparta al menos un nombre/apellido del titular (tolerancia OCR >= 0.78).
    """
    nombre_raw = (ticket_cliente_nombre or "").strip()
    doc_raw = (ticket_cliente_doc or "").strip()

    if GENERIC_BUYER_PATTERNS.search(nombre_raw):
        return TitularidadEvaluation(
            es_valido=False,
            estado="rechazado",
            motivo=(
                f"Factura emitida a consumidor genérico ('{nombre_raw}'). "
                "Según SENIAT SNAT/2011/00071 debe figurar tu Nombre y Cédula/RIF para ser aceptada."
            ),
            documento_normalizado=None,
        )

    if not doc_raw:
        return TitularidadEvaluation(
            es_valido=False,
            estado="rechazado",
            motivo=(
                "La factura no presenta Cédula ni RIF del comprador. "
                "No se acepta para cálculo de IVA del contribuyente."
            ),
            documento_normalizado=None,
        )

    t_letra, t_root = extract_buyer_document_root(doc_raw, default_tipo=user_tipo_doc)
    u_root = re.sub(r"\D", "", user_cedula_base).lstrip("0") or "0"
    u_letra = user_tipo_doc.strip().upper()

    if t_letra == "INVALID" or t_root is None or t_letra != u_letra or t_root != u_root:
        return TitularidadEvaluation(
            es_valido=False,
            estado="rechazado",
            motivo=(
                f"La Cédula/RIF del comprador en la factura ('{doc_raw}') NO coincide con el usuario "
                f"activo ({u_letra}-{u_root}). Factura rechazada."
            ),
            documento_normalizado=f"{t_letra}-{t_root}" if t_letra and t_root else None,
        )

    if not nombre_raw:
        return TitularidadEvaluation(
            es_valido=False,
            estado="rechazado",
            motivo=(
                "La factura tiene tu Cédula pero no tiene Nombre/Razón Social del comprador impreso."
            ),
            documento_normalizado=f"{t_letra}-{t_root}",
        )

    user_tokens = _normalize_name_tokens(user_nombre_completo)
    ticket_tokens = _normalize_name_tokens(nombre_raw)
    if not ticket_tokens:
        return TitularidadEvaluation(
            es_valido=False,
            estado="rechazado",
            motivo="El nombre del comprador en la factura es ilegible o vacío.",
            documento_normalizado=f"{t_letra}-{t_root}",
        )

    matched_name = False
    for t_tok in ticket_tokens:
        for u_tok in user_tokens:
            if _levenshtein_similarity(t_tok, u_tok) >= 0.78:
                matched_name = True
                break
        if matched_name:
            break

    if not matched_name:
        return TitularidadEvaluation(
            es_valido=False,
            estado="rechazado",
            motivo=(
                f"El nombre impreso en la factura ('{nombre_raw}') NO coincide con el titular "
                f"registrado ('{user_nombre_completo}'). Factura rechazada."
            ),
            documento_normalizado=f"{t_letra}-{t_root}",
        )

    return TitularidadEvaluation(
        es_valido=True,
        estado="verificado",
        motivo=None,
        documento_normalizado=f"{u_letra}-{u_root}",
    )


def hash_user_pin(pin: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256$120000${salt.hex()}${dk.hex()}"


def verify_user_pin(candidate_pin: str, stored_hash: str) -> bool:
    try:
        algo, iters_str, salt_hex, dk_hex = stored_hash.split("$")
        if algo != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        cand = hashlib.pbkdf2_hmac(
            "sha256", candidate_pin.encode("utf-8"), salt, int(iters_str)
        )
        return hmac.compare_digest(cand, expected)
    except (ValueError, TypeError):
        return False
