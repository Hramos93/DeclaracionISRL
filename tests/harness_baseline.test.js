/* eslint-env node */
import { test } from 'node:test';
import assert from 'node:assert';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  auditSecurity,
  createPlan,
  recordConsensus
} from '../harness/harness.js';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT = path.resolve(__dirname, '..');

test('Harness Baseline 1: Los 5 esquemas JSON de memory/schemas son válidos', () => {
  const schemaDir = path.join(ROOT, 'memory', 'schemas');
  const files = fs.readdirSync(schemaDir).filter((f) => f.endsWith('.schema.json'));
  assert.strictEqual(files.length, 5);

  for (const file of files) {
    const raw = fs.readFileSync(path.join(schemaDir, file), 'utf-8');
    assert.doesNotThrow(() => JSON.parse(raw), `JSON inválido en ${file}`);
  }
});

test('Harness Baseline 2: createPlan persiste planes válidos en memory/plans/', () => {
  const plan = createPlan({
    title: 'Plan Inicial de Verificación',
    description: 'Prueba de arranque de plantilla',
    priority: 'medium',
    tasks: ['Configurar entorno', 'Ejecutar auditoría']
  });

  const savedFile = path.join(ROOT, 'memory', 'plans', `${plan.id}.json`);
  assert.ok(fs.existsSync(savedFile));
  fs.unlinkSync(savedFile);
});

test('Harness Baseline 3: VETO de Ciberseguridad bloquea inmediatamente el consenso (BLOCKED_BY_VETO)', () => {
  const consensus = recordConsensus({
    topic: 'Cambio con riesgo crítico',
    evaluations: {
      cybersecurity_engineer: {
        verdict: 'VETO',
        securityRating: 'CRITICAL',
        notes: 'Falta validación HMAC en webhook.'
      },
      software_engineer: { verdict: 'APPROVE', notes: 'OK' },
      business_domain_specialist: { verdict: 'APPROVE', notes: 'OK' },
      ux_customer_experience: { verdict: 'APPROVE', notes: 'OK' },
      qa_engineer: { verdict: 'APPROVE', notes: 'OK' }
    }
  });

  assert.strictEqual(consensus.securityStatus, 'BLOCKED_BY_VETO');
  assert.strictEqual(consensus.finalVerdict, 'REJECTED');

  const savedFile = path.join(ROOT, 'memory', 'consensus', `${consensus.id}.json`);
  if (fs.existsSync(savedFile)) fs.unlinkSync(savedFile);
});

test('Harness Baseline 4: Escáner auditSecurity() funciona sin errores desde el día cero', () => {
  const report = auditSecurity({ persist: false });
  assert.strictEqual(report.overallVerdict, 'PASSED');
  assert.strictEqual(report.findings.length, 0);
});
