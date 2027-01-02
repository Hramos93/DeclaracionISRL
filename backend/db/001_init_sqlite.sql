-- ============================================================================
-- FactuVE — Esquema Principal SQLite (Zero-Setup Local & Compatible con Turso/LibSQL Cloud)
-- ============================================================================
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- 0. PROYECTOS ("CAJITAS" Fiscales con Contribuyente, Responsable y Carpeta Exclusiva)
CREATE TABLE IF NOT EXISTS proyectos (
    id                      TEXT PRIMARY KEY,
    nombre_proyecto         TEXT NOT NULL,
    nombre_contribuyente    TEXT NOT NULL,
    tipo_documento          TEXT NOT NULL CHECK (tipo_documento IN ('V', 'E', 'J', 'G', 'P')),
    cedula_base             TEXT NOT NULL,
    rif_fiscal              TEXT NOT NULL,
    nombre_responsable      TEXT NOT NULL,
    carpeta_comprobantes    TEXT NOT NULL UNIQUE,
    regimen_iva             TEXT NOT NULL DEFAULT 'ordinario_mensual'
                            CHECK (regimen_iva IN ('ordinario_mensual', 'especial_quincenal')),
    color_cajita            TEXT NOT NULL DEFAULT 'emerald',
    pin_pbkdf2_hash         TEXT,
    created_at              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 0b. USUARIOS (Perfiles de Contribuyentes Titulares del IVA Deducible)
CREATE TABLE IF NOT EXISTS usuarios (
    id                  TEXT PRIMARY KEY,
    nombre_completo     TEXT NOT NULL,
    tipo_documento      TEXT NOT NULL CHECK (tipo_documento IN ('V', 'E', 'J', 'G', 'P')),
    cedula_base         TEXT NOT NULL,
    rif_fiscal          TEXT NOT NULL,
    pin_pbkdf2_hash     TEXT,
    es_principal        INTEGER NOT NULL DEFAULT 0 CHECK (es_principal IN (0, 1)),
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CONSTRAINT uq_usuario_documento UNIQUE (tipo_documento, cedula_base)
);

-- 1. CATEGORIAS
CREATE TABLE IF NOT EXISTS categorias (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    slug            TEXT NOT NULL UNIQUE CHECK (
                        slug IN (
                            'alimentos', 'ropa', 'calzado',
                            'salud_hcm', 'educacion', 'vivienda', 'operativo_actividad',
                            'mixto', 'otros'
                        )
                    ),
    nombre          TEXT NOT NULL,
    es_deducible_pf INTEGER NOT NULL DEFAULT 1 CHECK (es_deducible_pf IN (0, 1)),
    descripcion     TEXT,
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 2. TASAS_BCV (Histórico oficial Bs./USD por fecha valor)
CREATE TABLE IF NOT EXISTS tasas_bcv (
    fecha_valor     TEXT PRIMARY KEY, -- YYYY-MM-DD
    usd_bs          NUMERIC NOT NULL CHECK (usd_bs > 0),
    eur_bs          NUMERIC CHECK (eur_bs IS NULL OR eur_bs > 0),
    fuente          TEXT NOT NULL DEFAULT 'BCV Oficial',
    fecha_captura   TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 3. DOCUMENTOS_NORMATIVOS (Trazabilidad con /docs/fiscal-ve/)
CREATE TABLE IF NOT EXISTS documentos_normativos (
    id                  TEXT PRIMARY KEY,
    codigo              TEXT NOT NULL UNIQUE,
    tipo                TEXT NOT NULL CHECK (tipo IN ('ley', 'providencia', 'gaceta', 'reforma', 'regla_interna')),
    titulo              TEXT NOT NULL,
    fecha_publicacion   TEXT,
    vigente             INTEGER NOT NULL DEFAULT 1 CHECK (vigente IN (0, 1)),
    ruta_markdown       TEXT NOT NULL,
    resumen_reglas      TEXT NOT NULL DEFAULT '{}',
    created_at          TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 4. FACTURAS
CREATE TABLE IF NOT EXISTS facturas (
    id                      TEXT PRIMARY KEY,
    owner_id                TEXT NOT NULL DEFAULT 'local-owner',
    categoria_id            INTEGER NOT NULL REFERENCES categorias(id),

    rif_emisor              TEXT NOT NULL CHECK (
                                length(rif_emisor) = 12
                                AND substr(rif_emisor, 1, 1) IN ('J', 'V', 'E', 'G', 'P')
                                AND substr(rif_emisor, 2, 1) = '-'
                                AND substr(rif_emisor, 11, 1) = '-'
                            ),
    razon_social_emisor     TEXT NOT NULL,
    numero_factura          TEXT NOT NULL,
    numero_factura_afectada TEXT,
    numero_control          TEXT,
    serial_maquina_fiscal   TEXT,
    tipo_documento          TEXT NOT NULL DEFAULT 'ticket_maquina_fiscal'
                            CHECK (tipo_documento IN ('ticket_maquina_fiscal', 'factura_digital', 'forma_libre', 'nota_credito')),
    fecha_emision           TEXT NOT NULL, -- YYYY-MM-DD

    -- Montos almacenados en centavos/texto exacto Decimal (NUMERIC con 2 decimales)
    monto_exento            NUMERIC NOT NULL DEFAULT 0.00 CHECK (monto_exento >= 0),
    base_imponible_16       NUMERIC NOT NULL DEFAULT 0.00 CHECK (base_imponible_16 >= 0),
    iva_16                  NUMERIC NOT NULL DEFAULT 0.00 CHECK (iva_16 >= 0),
    base_imponible_8        NUMERIC NOT NULL DEFAULT 0.00 CHECK (base_imponible_8 >= 0),
    iva_8                   NUMERIC NOT NULL DEFAULT 0.00 CHECK (iva_8 >= 0),
    iva_deducible_bs        NUMERIC NOT NULL DEFAULT 0.00 CHECK (iva_deducible_bs >= 0),
    total_bs                NUMERIC NOT NULL CHECK (total_bs > 0),

    base_igtf_bs            NUMERIC NOT NULL DEFAULT 0.00 CHECK (base_igtf_bs >= 0),
    igtf_3_bs               NUMERIC NOT NULL DEFAULT 0.00 CHECK (igtf_3_bs >= 0),

    fecha_tasa_bcv          TEXT NOT NULL REFERENCES tasas_bcv(fecha_valor),
    tasa_bcv_aplicada       NUMERIC NOT NULL CHECK (tasa_bcv_aplicada > 0),
    total_usd_bcv           NUMERIC NOT NULL DEFAULT 0.00,
    iva_deducible_usd_bcv   NUMERIC NOT NULL DEFAULT 0.00,

    comprobante_storage_key TEXT NOT NULL,
    comprobante_mime_type   TEXT NOT NULL CHECK (comprobante_mime_type IN ('image/jpeg', 'image/png', 'image/webp', 'image/heic', 'application/pdf')),
    comprobante_sha256      TEXT NOT NULL,
    qr_payload_json         TEXT,

    estado                  TEXT NOT NULL DEFAULT 'revisar'
                            CHECK (estado IN ('revisar', 'confirmada', 'descartada')),
    cliente_documento       TEXT,
    cliente_nombre          TEXT,
    estado_titularidad      TEXT NOT NULL DEFAULT 'verificado'
                            CHECK (estado_titularidad IN ('verificado', 'pendiente', 'rechazado')),
    diferencia_cuadre_bs    NUMERIC NOT NULL DEFAULT 0.00,
    confianza_ocr           NUMERIC NOT NULL DEFAULT 1.00,
    motivos_revision        TEXT NOT NULL DEFAULT '[]',
    created_at              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),

    -- REGLA ESTRICTA DE NEGOCIO: Imposible confirmar si el descuadre supera 0.05 Bs.
    CONSTRAINT chk_cuadre_para_confirmar CHECK (
        estado <> 'confirmada'
        OR ABS((monto_exento + base_imponible_16 + iva_16 + base_imponible_8 + iva_8) - total_bs) <= 0.05001
    ),
    CONSTRAINT uq_factura_emisor_numero UNIQUE (owner_id, rif_emisor, numero_factura)
);

CREATE INDEX IF NOT EXISTS idx_facturas_owner_periodo ON facturas (owner_id, fecha_emision DESC);
CREATE INDEX IF NOT EXISTS idx_facturas_owner_estado  ON facturas (owner_id, estado);
CREATE INDEX IF NOT EXISTS idx_facturas_owner_cat     ON facturas (owner_id, categoria_id);

-- 5. FACTURA_ITEMS
CREATE TABLE IF NOT EXISTS factura_items (
    id                  TEXT PRIMARY KEY,
    factura_id          TEXT NOT NULL REFERENCES facturas(id) ON DELETE CASCADE,
    orden               INTEGER NOT NULL DEFAULT 1,
    descripcion         TEXT NOT NULL,
    cantidad            NUMERIC NOT NULL DEFAULT 1.000 CHECK (cantidad > 0),
    precio_unitario_bs  NUMERIC NOT NULL CHECK (precio_unitario_bs >= 0),
    subtotal_bs         NUMERIC NOT NULL CHECK (subtotal_bs >= 0),
    tipo_alicuota       TEXT NOT NULL CHECK (tipo_alicuota IN ('E', 'G16', 'R8')),
    categoria_id        INTEGER REFERENCES categorias(id)
);

CREATE INDEX IF NOT EXISTS idx_factura_items_factura ON factura_items (factura_id);

-- 6. STAGED_UPLOADS (Metadatos persistentes de archivos en revisión asistida — SWE-01)
CREATE TABLE IF NOT EXISTS staged_uploads (
    token       TEXT PRIMARY KEY,
    owner_id    TEXT NOT NULL,
    mime_type   TEXT NOT NULL,
    sha256      TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

-- 7. API_RATE_LIMITS (Rate-limiting persistente guardando solo SHA-256 de IP — SEC-02)
CREATE TABLE IF NOT EXISTS api_rate_limits (
    ip_sha256       TEXT NOT NULL,
    bucket          TEXT NOT NULL,
    window_epoch    INTEGER NOT NULL,
    hits            INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (ip_sha256, bucket, window_epoch)
);

-- 8. PERFILES_ISLR_ANUAL (Parámetros anuales de Ingresos, Retenciones ARC, UT y Cargas por Cajita)
CREATE TABLE IF NOT EXISTS perfiles_islr_anual (
    owner_id                    TEXT NOT NULL,
    anio                        INTEGER NOT NULL CHECK (anio >= 2000 AND anio <= 2100),
    ingresos_brutos_bs          NUMERIC NOT NULL DEFAULT 0.00 CHECK (ingresos_brutos_bs >= 0),
    retenciones_arc_bs          NUMERIC NOT NULL DEFAULT 0.00 CHECK (retenciones_arc_bs >= 0),
    cargas_familiares           INTEGER NOT NULL DEFAULT 0 CHECK (cargas_familiares >= 0 AND cargas_familiares <= 20),
    valor_ut_bs                 NUMERIC NOT NULL DEFAULT 9.00 CHECK (valor_ut_bs > 0),
    incluir_iva_en_desgravamen  INTEGER NOT NULL DEFAULT 1 CHECK (incluir_iva_en_desgravamen IN (0, 1)),
    updated_at                  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (owner_id, anio)
);

-- 9. CIERRES_IVA_PERIODO (Pre-liquidación Mensual/Quincenal Forma 30 + Anticipos ISLR Empresas)
CREATE TABLE IF NOT EXISTS cierres_iva_periodo (
    owner_id                        TEXT NOT NULL,
    anio                            INTEGER NOT NULL CHECK (anio >= 2000 AND anio <= 2100),
    mes                             INTEGER NOT NULL CHECK (mes >= 1 AND mes <= 12),
    quincena                        INTEGER NOT NULL DEFAULT 0 CHECK (quincena IN (0, 1, 2)),
    debito_fiscal_ventas_bs         NUMERIC NOT NULL DEFAULT 0.00 CHECK (debito_fiscal_ventas_bs >= 0),
    excedente_periodo_ant_bs        NUMERIC NOT NULL DEFAULT 0.00 CHECK (excedente_periodo_ant_bs >= 0),
    retenciones_iva_recibidas_bs    NUMERIC NOT NULL DEFAULT 0.00 CHECK (retenciones_iva_recibidas_bs >= 0),
    ingresos_brutos_periodo_bs      NUMERIC NOT NULL DEFAULT 0.00 CHECK (ingresos_brutos_periodo_bs >= 0),
    porcentaje_anticipo_islr        NUMERIC NOT NULL DEFAULT 1.00 CHECK (porcentaje_anticipo_islr >= 0 AND porcentaje_anticipo_islr <= 10),
    retenciones_islr_terceros_bs    NUMERIC NOT NULL DEFAULT 0.00 CHECK (retenciones_islr_terceros_bs >= 0),
    updated_at                      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (owner_id, anio, mes, quincena)
);

-- 10. PERFILES_ARI_ANUAL (Planilla AR-I Decreto 1.808 para Personas Naturales Asalariadas)
CREATE TABLE IF NOT EXISTS perfiles_ari_anual (
    owner_id                                TEXT NOT NULL,
    anio                                    INTEGER NOT NULL CHECK (anio >= 2000 AND anio <= 2100),
    mes_variacion                           INTEGER NOT NULL DEFAULT 1 CHECK (mes_variacion IN (1, 3, 6, 9, 12)),
    empresa_agente_retencion                TEXT NOT NULL DEFAULT '',
    rif_agente_retencion                    TEXT NOT NULL DEFAULT '',
    remuneraciones_estimadas_bs             NUMERIC NOT NULL DEFAULT 0.00 CHECK (remuneraciones_estimadas_bs >= 0),
    usar_desgravamen_detallado              INTEGER NOT NULL DEFAULT 0 CHECK (usar_desgravamen_detallado IN (0, 1)),
    est_educacion_bs                        NUMERIC NOT NULL DEFAULT 0.00 CHECK (est_educacion_bs >= 0),
    est_hcm_seguros_bs                      NUMERIC NOT NULL DEFAULT 0.00 CHECK (est_hcm_seguros_bs >= 0),
    est_servicios_medicos_bs                NUMERIC NOT NULL DEFAULT 0.00 CHECK (est_servicios_medicos_bs >= 0),
    est_vivienda_bs                         NUMERIC NOT NULL DEFAULT 0.00 CHECK (est_vivienda_bs >= 0),
    cargas_familiares                       INTEGER NOT NULL DEFAULT 0 CHECK (cargas_familiares >= 0 AND cargas_familiares <= 20),
    impuestos_retenidos_exceso_ant_bs       NUMERIC NOT NULL DEFAULT 0.00 CHECK (impuestos_retenidos_exceso_ant_bs >= 0),
    remuneraciones_percibidas_hasta_fecha_bs NUMERIC NOT NULL DEFAULT 0.00 CHECK (remuneraciones_percibidas_hasta_fecha_bs >= 0),
    impuesto_retenido_hasta_fecha_bs        NUMERIC NOT NULL DEFAULT 0.00 CHECK (impuesto_retenido_hasta_fecha_bs >= 0),
    valor_ut_bs                             NUMERIC NOT NULL DEFAULT 9.00 CHECK (valor_ut_bs > 0),
    updated_at                              TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (owner_id, anio)
);

-- Semillas iniciales idempotentes
INSERT OR IGNORE INTO categorias (slug, nombre, es_deducible_pf, descripcion) VALUES
    ('alimentos', 'Alimentos y Supermercado', 1, 'Compras de alimentos exentos y gravados'),
    ('ropa', 'Ropa y Textiles', 1, 'Prendas de vestir gravadas con IVA'),
    ('calzado', 'Calzado', 1, 'Calzado personal y familiar'),
    ('salud_hcm', 'Salud, HCM y Odontología (ISLR)', 1, 'Desgravamen Art. 60: servicios médicos, odontológicos, hospitalización y pólizas HCM'),
    ('educacion', 'Educación e Institutos (ISLR)', 1, 'Desgravamen Art. 60: colegios, universidades e institutos docentes en el país'),
    ('vivienda', 'Vivienda Principal (ISLR)', 1, 'Desgravamen Art. 60: canon de alquiler o intereses de préstamo de vivienda principal'),
    ('operativo_actividad', 'Costo / Gasto Operativo (ISLR)', 1, 'Deducción Art. 27: gastos normales y necesarios de actividad profesional o mercantil'),
    ('mixto', 'Gasto Mixto', 1, 'Tickets con múltiples rubros combinados'),
    ('otros', 'Otros Gastos Documentados', 1, 'Servicios y otros comprobantes fiscales');
