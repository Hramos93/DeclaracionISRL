-- ============================================================================
-- FactuVE — Esquema Cloud PostgreSQL / Supabase / Neon (con RLS Forzado)
-- Ejecutar en el SQL Editor de Supabase/Neon cuando se migre DATABASE_URL a la nube.
-- ============================================================================
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS proyectos (
    id                      VARCHAR(64) PRIMARY KEY,
    nombre_proyecto         VARCHAR(120) NOT NULL,
    nombre_contribuyente    VARCHAR(160) NOT NULL,
    tipo_documento          CHAR(1) NOT NULL CHECK (tipo_documento IN ('V', 'E', 'J', 'G', 'P')),
    cedula_base             VARCHAR(12) NOT NULL,
    rif_fiscal              VARCHAR(14) NOT NULL,
    nombre_responsable      VARCHAR(160) NOT NULL,
    carpeta_comprobantes    VARCHAR(80) NOT NULL UNIQUE,
    regimen_iva             VARCHAR(24) NOT NULL DEFAULT 'ordinario_mensual'
                            CHECK (regimen_iva IN ('ordinario_mensual', 'especial_quincenal')),
    color_cajita            VARCHAR(20) NOT NULL DEFAULT 'emerald',
    pin_pbkdf2_hash         VARCHAR(255),
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS usuarios (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    nombre_completo     VARCHAR(160) NOT NULL,
    tipo_documento      CHAR(1) NOT NULL CHECK (tipo_documento IN ('V', 'E', 'J', 'G', 'P')),
    cedula_base         VARCHAR(12) NOT NULL,
    rif_fiscal          VARCHAR(14) NOT NULL,
    pin_pbkdf2_hash     VARCHAR(255),
    es_principal        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_usuario_documento UNIQUE (tipo_documento, cedula_base)
);

CREATE TABLE IF NOT EXISTS categorias (
    id              SMALLSERIAL PRIMARY KEY,
    slug            VARCHAR(32) NOT NULL UNIQUE CHECK (
                        slug IN (
                            'alimentos', 'ropa', 'calzado',
                            'salud_hcm', 'educacion', 'vivienda', 'operativo_actividad',
                            'mixto', 'otros'
                        )
                    ),
    nombre          VARCHAR(80) NOT NULL,
    es_deducible_pf BOOLEAN NOT NULL DEFAULT TRUE,
    descripcion     TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS perfiles_islr_anual (
    owner_id                    VARCHAR(64) NOT NULL,
    anio                        SMALLINT NOT NULL CHECK (anio >= 2000 AND anio <= 2100),
    ingresos_brutos_bs          NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (ingresos_brutos_bs >= 0),
    retenciones_arc_bs          NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (retenciones_arc_bs >= 0),
    cargas_familiares           SMALLINT NOT NULL DEFAULT 0 CHECK (cargas_familiares >= 0 AND cargas_familiares <= 20),
    valor_ut_bs                 NUMERIC(12, 4) NOT NULL DEFAULT 9.00 CHECK (valor_ut_bs > 0),
    incluir_iva_en_desgravamen  BOOLEAN NOT NULL DEFAULT TRUE,
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (owner_id, anio)
);

CREATE TABLE IF NOT EXISTS cierres_iva_periodo (
    owner_id                        VARCHAR(64) NOT NULL,
    anio                            SMALLINT NOT NULL CHECK (anio >= 2000 AND anio <= 2100),
    mes                             SMALLINT NOT NULL CHECK (mes >= 1 AND mes <= 12),
    quincena                        SMALLINT NOT NULL DEFAULT 0 CHECK (quincena IN (0, 1, 2)),
    debito_fiscal_ventas_bs         NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (debito_fiscal_ventas_bs >= 0),
    excedente_periodo_ant_bs        NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (excedente_periodo_ant_bs >= 0),
    retenciones_iva_recibidas_bs    NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (retenciones_iva_recibidas_bs >= 0),
    ingresos_brutos_periodo_bs      NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (ingresos_brutos_periodo_bs >= 0),
    porcentaje_anticipo_islr        NUMERIC(6, 2) NOT NULL DEFAULT 1.00 CHECK (porcentaje_anticipo_islr >= 0 AND porcentaje_anticipo_islr <= 10),
    retenciones_islr_terceros_bs    NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (retenciones_islr_terceros_bs >= 0),
    updated_at                      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (owner_id, anio, mes, quincena)
);

CREATE TABLE IF NOT EXISTS perfiles_ari_anual (
    owner_id                                VARCHAR(64) NOT NULL,
    anio                                    SMALLINT NOT NULL CHECK (anio >= 2000 AND anio <= 2100),
    mes_variacion                           SMALLINT NOT NULL DEFAULT 1 CHECK (mes_variacion IN (1, 3, 6, 9, 12)),
    empresa_agente_retencion                VARCHAR(160) NOT NULL DEFAULT '',
    rif_agente_retencion                    VARCHAR(20) NOT NULL DEFAULT '',
    remuneraciones_estimadas_bs             NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (remuneraciones_estimadas_bs >= 0),
    usar_desgravamen_detallado              BOOLEAN NOT NULL DEFAULT FALSE,
    est_educacion_bs                        NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (est_educacion_bs >= 0),
    est_hcm_seguros_bs                      NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (est_hcm_seguros_bs >= 0),
    est_servicios_medicos_bs                NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (est_servicios_medicos_bs >= 0),
    est_vivienda_bs                         NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (est_vivienda_bs >= 0),
    cargas_familiares                       SMALLINT NOT NULL DEFAULT 0 CHECK (cargas_familiares >= 0 AND cargas_familiares <= 20),
    impuestos_retenidos_exceso_ant_bs       NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (impuestos_retenidos_exceso_ant_bs >= 0),
    remuneraciones_percibidas_hasta_fecha_bs NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (remuneraciones_percibidas_hasta_fecha_bs >= 0),
    impuesto_retenido_hasta_fecha_bs        NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (impuesto_retenido_hasta_fecha_bs >= 0),
    valor_ut_bs                             NUMERIC(12, 4) NOT NULL DEFAULT 9.00 CHECK (valor_ut_bs > 0),
    updated_at                              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (owner_id, anio)
);

CREATE TABLE IF NOT EXISTS tasas_bcv (
    fecha_valor     DATE PRIMARY KEY,
    usd_bs          NUMERIC(18, 6) NOT NULL CHECK (usd_bs > 0),
    eur_bs          NUMERIC(18, 6) CHECK (eur_bs IS NULL OR eur_bs > 0),
    fuente          VARCHAR(80) NOT NULL DEFAULT 'BCV Oficial',
    fecha_captura   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS documentos_normativos (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    codigo              VARCHAR(80) NOT NULL UNIQUE,
    tipo                VARCHAR(40) NOT NULL CHECK (tipo IN ('ley', 'providencia', 'gaceta', 'reforma', 'regla_interna')),
    titulo              VARCHAR(255) NOT NULL,
    fecha_publicacion   DATE,
    vigente             BOOLEAN NOT NULL DEFAULT TRUE,
    ruta_markdown       VARCHAR(255) NOT NULL,
    resumen_reglas      JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS facturas (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id                UUID NOT NULL,
    categoria_id            SMALLINT NOT NULL REFERENCES categorias(id),
    rif_emisor              VARCHAR(12) NOT NULL CHECK (rif_emisor ~ '^[JVEGP]-[0-9]{8}-[0-9]$'),
    razon_social_emisor     VARCHAR(200) NOT NULL,
    numero_factura          VARCHAR(40) NOT NULL,
    numero_factura_afectada VARCHAR(40),
    numero_control          VARCHAR(40),
    serial_maquina_fiscal   VARCHAR(30),
    tipo_documento          VARCHAR(30) NOT NULL DEFAULT 'ticket_maquina_fiscal'
                            CHECK (tipo_documento IN ('ticket_maquina_fiscal', 'factura_digital', 'forma_libre', 'nota_credito')),
    fecha_emision           DATE NOT NULL,
    monto_exento            NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (monto_exento >= 0),
    base_imponible_16       NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (base_imponible_16 >= 0),
    iva_16                  NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (iva_16 >= 0),
    base_imponible_8        NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (base_imponible_8 >= 0),
    iva_8                   NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (iva_8 >= 0),
    iva_deducible_bs        NUMERIC(18, 2) GENERATED ALWAYS AS (iva_16 + iva_8) STORED,
    total_bs                NUMERIC(18, 2) NOT NULL CHECK (total_bs > 0),
    base_igtf_bs            NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (base_igtf_bs >= 0),
    igtf_3_bs               NUMERIC(18, 2) NOT NULL DEFAULT 0.00 CHECK (igtf_3_bs >= 0),
    fecha_tasa_bcv          DATE NOT NULL REFERENCES tasas_bcv(fecha_valor),
    tasa_bcv_aplicada       NUMERIC(18, 6) NOT NULL CHECK (tasa_bcv_aplicada > 0),
    total_usd_bcv           NUMERIC(18, 2) GENERATED ALWAYS AS (ROUND(total_bs / tasa_bcv_aplicada, 2)) STORED,
    iva_deducible_usd_bcv   NUMERIC(18, 2) GENERATED ALWAYS AS (ROUND((iva_16 + iva_8) / tasa_bcv_aplicada, 2)) STORED,
    comprobante_storage_key VARCHAR(255) NOT NULL,
    comprobante_mime_type   VARCHAR(64) NOT NULL CHECK (comprobante_mime_type IN ('image/jpeg', 'image/png', 'image/webp', 'image/heic', 'application/pdf')),
    comprobante_sha256      CHAR(64) NOT NULL,
    qr_payload_json         JSONB,
    estado                  VARCHAR(20) NOT NULL DEFAULT 'revisar'
                            CHECK (estado IN ('revisar', 'confirmada', 'descartada')),
    cliente_documento       VARCHAR(40),
    cliente_nombre          VARCHAR(160),
    estado_titularidad      VARCHAR(20) NOT NULL DEFAULT 'verificado'
                            CHECK (estado_titularidad IN ('verificado', 'pendiente', 'rechazado')),
    diferencia_cuadre_bs    NUMERIC(18, 2) GENERATED ALWAYS AS (
                                ABS((monto_exento + base_imponible_16 + iva_16 + base_imponible_8 + iva_8) - total_bs)
                            ) STORED,
    confianza_ocr           NUMERIC(4, 2) DEFAULT 1.00,
    motivos_revision        JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_cuadre_para_confirmar CHECK (
        estado <> 'confirmada'
        OR ABS((monto_exento + base_imponible_16 + iva_16 + base_imponible_8 + iva_8) - total_bs) <= 0.05
    ),
    CONSTRAINT uq_factura_emisor_numero UNIQUE (owner_id, rif_emisor, numero_factura)
);

CREATE TABLE IF NOT EXISTS factura_items (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    factura_id          UUID NOT NULL REFERENCES facturas(id) ON DELETE CASCADE,
    orden               SMALLINT NOT NULL DEFAULT 1,
    descripcion         VARCHAR(255) NOT NULL,
    cantidad            NUMERIC(12, 3) NOT NULL DEFAULT 1.000 CHECK (cantidad > 0),
    precio_unitario_bs  NUMERIC(18, 2) NOT NULL CHECK (precio_unitario_bs >= 0),
    subtotal_bs         NUMERIC(18, 2) NOT NULL CHECK (subtotal_bs >= 0),
    tipo_alicuota       VARCHAR(4) NOT NULL CHECK (tipo_alicuota IN ('E', 'G16', 'R8')),
    categoria_id        SMALLINT REFERENCES categorias(id)
);

ALTER TABLE facturas ENABLE ROW LEVEL SECURITY;
ALTER TABLE facturas FORCE ROW LEVEL SECURITY;
ALTER TABLE factura_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE factura_items FORCE ROW LEVEL SECURITY;

REVOKE ALL ON facturas, factura_items, tasas_bcv, categorias, documentos_normativos FROM PUBLIC;

CREATE POLICY facturas_isolation_policy ON facturas
    USING (owner_id = current_setting('app.current_user_id', true)::uuid)
    WITH CHECK (owner_id = current_setting('app.current_user_id', true)::uuid);

CREATE POLICY factura_items_isolation_policy ON factura_items
    USING (
        EXISTS (
            SELECT 1 FROM facturas f
            WHERE f.id = factura_items.factura_id
              AND f.owner_id = current_setting('app.current_user_id', true)::uuid
        )
    );
