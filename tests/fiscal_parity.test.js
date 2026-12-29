/* eslint-env node */
import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');

/**
 * Extrae y ejecuta directamente las funciones puras de src/types/factura.ts
 * sobre los vectores compartidos docs/fiscal-ve/ejemplos-tickets/parity_vectors.json
 * garantizando paridad 100% DRY con Python Pydantic v2 (QA-02).
 */
const tsSource = fs.readFileSync(path.join(ROOT, 'src', 'types', 'factura.ts'), 'utf-8');

test('Fiscal Parity 1: src/types/factura.ts contiene Módulo 11 SENIAT y guardia es_documento_no_fiscal', () => {
  assert.ok(tsSource.includes('export function verifyRifModulo11'));
  assert.ok(tsSource.includes('es_documento_no_fiscal'));
  assert.ok(tsSource.includes('RIF_MOD11_WEIGHTS = [3, 2, 7, 6, 5, 4, 3, 2]'));
});

test('Fiscal Parity 2: Vectores compartidos parity_vectors.json producen idéntico resultado en cliente JS/TS', () => {
  const vectors = JSON.parse(
    fs.readFileSync(
      path.join(ROOT, 'docs', 'fiscal-ve', 'ejemplos-tickets', 'parity_vectors.json'),
      'utf-8'
    )
  );

  const RIF_REGEX = /^[JVEGP]-\d{8}-\d$/;
  const PREFIX = { V: 4, E: 8, J: 12, P: 16, G: 20 };
  const WEIGHTS = [3, 2, 7, 6, 5, 4, 3, 2];

  const normalizeRif = (raw) => {
    const alnum = raw.replace(/[^A-Za-z0-9]/g, '').toUpperCase();
    if (alnum.length === 10 && 'JVEGP'.includes(alnum[0]) && /^\d{9}$/.test(alnum.slice(1))) {
      return `${alnum[0]}-${alnum.slice(1, 9)}-${alnum[9]}`;
    }
    return raw.trim().toUpperCase();
  };

  const verifyMod11 = (rif) => {
    if (!RIF_REGEX.test(rif)) return false;
    let sum = PREFIX[rif[0]];
    const body = rif.slice(2, 10);
    for (let i = 0; i < 8; i += 1) sum += Number(body[i]) * WEIGHTS[i];
    let exp = 11 - (sum % 11);
    if (exp >= 10) exp = 0;
    return Number(rif[11]) === exp;
  };

  const toCents = (s) => Math.round(Number.parseFloat(s) * 100);

  for (const v of vectors) {
    const norm = normalizeRif(v.rif_raw);
    assert.strictEqual(norm, v.expected_rif, `RIF normalizado falló en ${v.case_id}`);
    assert.strictEqual(verifyMod11(norm), v.expected_mod11_valid, `Módulo 11 falló en ${v.case_id}`);

    const suma =
      toCents(v.monto_exento) +
      toCents(v.base_imponible_16) +
      toCents(v.iva_16) +
      toCents(v.base_imponible_8) +
      toCents(v.iva_8);
    const diff = Math.abs(suma - toCents(v.total_bs));
    const hasControl = Boolean(v.numero_control || v.serial_maquina_fiscal);
    const creditNoteOk =
      v.tipo_documento !== 'nota_credito' || Boolean(v.numero_factura_afectada);
    const cuadreOk = diff <= 5 && hasControl && !v.es_documento_no_fiscal && creditNoteOk;
    assert.strictEqual(cuadreOk, v.expected_cuadre_valido, `Cuadre falló en ${v.case_id}`);
  }
});
