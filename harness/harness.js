#!/usr/bin/env node
/* eslint-env node */

/**
 * Multi-Agent Consensus Harness (Gemini-Antigravity Starter Template)
 * Orchestrates: Cybersecurity (VETO), Software Engineering, Business Domain, UX/CX, and QA.
 */

import fs from 'node:fs';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const ROOT_DIR = path.resolve(__dirname, '..');

const CONFIG_PATH = path.join(__dirname, 'config.json');
const config = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf-8'));

function ensureDirs() {
  Object.values(config.paths).forEach((relPath) => {
    const fullPath = path.resolve(ROOT_DIR, relPath);
    if (!fs.existsSync(fullPath)) {
      fs.mkdirSync(fullPath, { recursive: true });
    }
  });
}

function getTimestamp() {
  return new Date().toISOString();
}

function generateId(prefix = 'item') {
  const dateStr = new Date().toISOString().replace(/[-:T.]/g, '').slice(0, 14);
  const rand = Math.random().toString(36).substring(2, 6);
  return `${prefix}_${dateStr}_${rand}`;
}

function collectFilesRecursively(baseDir, extensions) {
  if (!fs.existsSync(baseDir)) return [];
  const results = [];
  for (const entry of fs.readdirSync(baseDir, { withFileTypes: true })) {
    const fullPath = path.join(baseDir, entry.name);
    if (entry.isDirectory()) {
      results.push(...collectFilesRecursively(fullPath, extensions));
    } else if (extensions.includes(path.extname(entry.name).toLowerCase())) {
      results.push(fullPath);
    }
  }
  return results;
}

// ----------------------------------------------------
// 1. Create Plan
// ----------------------------------------------------
export function createPlan({ title, description, priority = 'medium', tasks = [] }) {
  if (!title || !String(title).trim()) {
    throw new Error('[Harness] El título del plan es obligatorio.');
  }
  ensureDirs();
  const planId = generateId('plan');
  const consensusId = `consensus_${planId}`;

  const plan = {
    id: planId,
    title: String(title).trim(),
    description: description || `Plan estratégico para: ${title}`,
    createdAt: getTimestamp(),
    updatedAt: getTimestamp(),
    status: 'draft',
    priority,
    consensusId,
    tasks: tasks.map((t, idx) => ({
      taskId: `task_${planId}_${idx + 1}`,
      description: typeof t === 'string' ? t : t.description,
      assignedAgent: t.assignedAgent || 'software_engineer',
      status: 'pending'
    }))
  };

  const planPath = path.join(ROOT_DIR, config.paths.plans, `${planId}.json`);
  fs.writeFileSync(planPath, JSON.stringify(plan, null, 2), 'utf-8');
  console.log(`[Harness] Plan creado exitosamente: ${planId}`);
  return plan;
}

// ----------------------------------------------------
// 2. Record Consensus (5 Agents + Cybersecurity Veto)
// ----------------------------------------------------
export function recordConsensus({ planId, topic, evaluations = {} }) {
  ensureDirs();
  const consensusId = `consensus_${planId || generateId('topic')}`;

  const missingAgents = config.consensus.requiredAgents.filter(
    (agent) => !evaluations[agent]
  );
  if (missingAgents.length > 0) {
    throw new Error(
      `[Harness] Consenso incompleto. Faltan evaluaciones de: ${missingAgents.join(', ')}`
    );
  }

  let securityStatus = 'PASSED';
  for (const vetoAgent of config.consensus.vetoEnabledAgents) {
    const ev = evaluations[vetoAgent];
    if (!ev) continue;
    if (ev.verdict === 'VETO' || ev.securityRating === 'CRITICAL') {
      securityStatus = 'BLOCKED_BY_VETO';
      break;
    }
    if (ev.verdict === 'CONDITIONAL' || ev.securityRating === 'HIGH') {
      securityStatus = 'NEEDS_MITIGATION';
    }
  }

  let finalVerdict = 'APPROVED';
  if (securityStatus === 'BLOCKED_BY_VETO') {
    finalVerdict = 'REJECTED';
  } else if (securityStatus === 'NEEDS_MITIGATION') {
    finalVerdict = 'PENDING_CHANGES';
  } else {
    const hasRejections = Object.values(evaluations).some((ev) => ev.verdict === 'REJECT');
    const hasConditionals = Object.values(evaluations).some(
      (ev) => ev.verdict === 'CONDITIONAL'
    );
    if (hasRejections) finalVerdict = 'REJECTED';
    else if (hasConditionals) finalVerdict = 'PENDING_CHANGES';
  }

  const consensus = {
    id: consensusId,
    planId: planId || null,
    createdAt: getTimestamp(),
    topic,
    securityStatus,
    finalVerdict,
    agentEvaluations: evaluations
  };

  const consensusPath = path.join(ROOT_DIR, config.paths.consensus, `${consensusId}.json`);
  fs.writeFileSync(consensusPath, JSON.stringify(consensus, null, 2), 'utf-8');

  if (planId) {
    const planPath = path.join(ROOT_DIR, config.paths.plans, `${planId}.json`);
    if (fs.existsSync(planPath)) {
      const plan = JSON.parse(fs.readFileSync(planPath, 'utf-8'));
      if (finalVerdict === 'APPROVED') plan.status = 'approved';
      else if (finalVerdict === 'REJECTED') plan.status = 'rejected';
      else plan.status = 'in_review';
      plan.updatedAt = getTimestamp();
      fs.writeFileSync(planPath, JSON.stringify(plan, null, 2), 'utf-8');
    }
  }

  console.log(
    `[Harness] Consenso registrado: ${consensusId} | Veredicto: ${finalVerdict} | Seguridad: ${securityStatus}`
  );
  return consensus;
}

// ----------------------------------------------------
// 3. Automated Recursive Security Audit
// ----------------------------------------------------
export function auditSecurity({ persist = true } = {}) {
  ensureDirs();
  const auditId = generateId('sec_audit');
  const findings = [];

  const scanDirs = config.securityScan?.scanDirs || ['src', 'api', 'public'];
  const rootFiles = config.securityScan?.rootFiles || ['index.html', 'vite.config.js', 'vercel.json'];

  const dirFiles = scanDirs.flatMap((dir) =>
    collectFilesRecursively(path.join(ROOT_DIR, dir), [
      '.js',
      '.jsx',
      '.ts',
      '.tsx',
      '.py',
      '.html',
      '.css',
      '.json'
    ])
  );
  const existingRootFiles = rootFiles
    .map((rel) => path.join(ROOT_DIR, rel))
    .filter((full) => fs.existsSync(full));

  const allScannedFiles = Array.from(new Set([...existingRootFiles, ...dirFiles]));

  // Check 1: Enlaces externos target="_blank" deben incluir rel="noopener"
  const markupFiles = allScannedFiles.filter(
    (f) => f.endsWith('.html') || f.endsWith('.jsx') || f.endsWith('.tsx')
  );
  for (const fullPath of markupFiles) {
    const relFile = path.relative(ROOT_DIR, fullPath).replace(/\\/g, '/');
    const content = fs.readFileSync(fullPath, 'utf-8');
    const blankTags = content.match(/<a\b[^>]*\btarget=["']_blank["'][^>]*>/gi) || [];
    for (const tag of blankTags) {
      if (!/\brel=["'][^"']*\bnoopener\b/i.test(tag)) {
        findings.push({
          category: 'XSS_LINK_SECURITY',
          severity: 'MEDIUM',
          file: relFile,
          description: `Enlace con target="_blank" sin rel="noopener" en ${relFile}.`,
          mitigation: 'Añadir rel="noopener noreferrer" al enlace externo.',
          status: 'OPEN'
        });
      }
    }
  }

  // Check 2: Transporte HTTPS y Canonical en archivos HTML
  const htmlFiles = allScannedFiles.filter((f) => f.endsWith('.html'));
  for (const fullPath of htmlFiles) {
    const relFile = path.relative(ROOT_DIR, fullPath).replace(/\\/g, '/');
    const content = fs.readFileSync(fullPath, 'utf-8');
    const insecureHttp =
      content.match(/http:\/\/(?!www\.w3\.org|schema\.org)[^\s"'<>]+/gi) || [];
    if (insecureHttp.length > 0) {
      findings.push({
        category: 'INSECURE_TRANSPORT',
        severity: 'HIGH',
        file: relFile,
        description: `Referencia HTTP insegura en ${relFile}: ${insecureHttp[0]}`,
        mitigation: 'Migrar todas las URLs externas a HTTPS.',
        status: 'OPEN'
      });
    }
    if (
      config.securityScan?.requireCanonicalInIndexHtml !== false &&
      relFile === 'index.html' &&
      !content.includes('rel="canonical"')
    ) {
      findings.push({
        category: 'SEO_CANONICAL_CHECK',
        severity: 'LOW',
        file: relFile,
        description: 'Falta etiqueta canonical en index.html.',
        mitigation: 'Declarar canonical HTTPS.',
        status: 'OPEN'
      });
    }
  }

  // Check 3: Ejecución dinámica peligrosa o XSS directo
  const codeFiles = allScannedFiles.filter((f) => /\.(?:js|jsx|ts|tsx|py)$/.test(f));
  const dangerousCodePatterns = [
    { regex: /\beval\s*\(/, label: 'eval()' },
    { regex: /\bnew\s+Function\s*\(/, label: 'new Function()' },
    { regex: /dangerouslySetInnerHTML/, label: 'dangerouslySetInnerHTML' },
    { regex: /href\s*=\s*["']javascript:/i, label: 'href="javascript:"' }
  ];
  for (const fullPath of codeFiles) {
    const relFile = path.relative(ROOT_DIR, fullPath).replace(/\\/g, '/');
    const code = fs.readFileSync(fullPath, 'utf-8');
    for (const { regex, label } of dangerousCodePatterns) {
      if (regex.test(code)) {
        findings.push({
          category: 'DANGEROUS_CODE_EXECUTION',
          severity: 'HIGH',
          file: relFile,
          description: `Patrón riesgoso (${label}) detectado en ${relFile}.`,
          mitigation: 'Reemplazar por manipulación segura del DOM o texto plano.',
          status: 'OPEN'
        });
      }
    }
  }

  // Check 4: Fuga de tokens y claves privadas reales
  const highConfidenceSecretPatterns = [
    { regex: /\bsb_secret_[A-Za-z0-9_-]{16,}/, label: 'Supabase Secret Key (sb_secret_)' },
    {
      regex: /\beyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}/,
      label: 'Hardcoded JWT Token'
    },
    { regex: /\b\d{8,11}:AA[A-Za-z0-9_-]{30,}\b/, label: 'Telegram Bot Token' },
    { regex: /\bEAA[A-Za-z0-9]{40,}\b/, label: 'Meta Graph Access Token (EAA...)' },
    { regex: /\bsk-[A-Za-z0-9_-]{32,}\b/, label: 'API Secret Key (sk-...)' },
    {
      regex: /-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/,
      label: 'PEM Private Key'
    }
  ];
  for (const fullPath of allScannedFiles) {
    const relFile = path.relative(ROOT_DIR, fullPath).replace(/\\/g, '/');
    const code = fs.readFileSync(fullPath, 'utf-8');
    for (const { regex, label } of highConfidenceSecretPatterns) {
      if (regex.test(code)) {
        findings.push({
          category: 'SECRET_LEAK',
          severity: 'CRITICAL',
          file: relFile,
          description: `Secreto expuesto (${label}) detectado en ${relFile}.`,
          mitigation: 'Revocar credencial inmediatamente y mover a variables de entorno.',
          status: 'OPEN'
        });
      }
    }
  }

  const hasCriticalOrHigh = findings.some(
    (f) => f.severity === 'CRITICAL' || f.severity === 'HIGH'
  );
  const overallVerdict = hasCriticalOrHigh
    ? 'FAILED'
    : findings.length > 0
      ? 'WARNING'
      : 'PASSED';

  const auditReport = {
    auditId,
    timestamp: getTimestamp(),
    target: config.projectName,
    assessor: 'cybersecurity_engineer',
    scannedFilesCount: allScannedFiles.length,
    overallVerdict,
    findings
  };

  if (persist) {
    const auditFile = path.join(ROOT_DIR, config.paths.security, `${auditId}.json`);
    fs.writeFileSync(auditFile, JSON.stringify(auditReport, null, 2), 'utf-8');
    console.log(
      `[Harness - Security] Auditoría completada (${allScannedFiles.length} archivos): ${overallVerdict} (${findings.length} hallazgos)`
    );
  }
  return auditReport;
}

// ----------------------------------------------------
// 4. Run 4-Shield QA Gate
// ----------------------------------------------------
function runShellCommand(cmdString) {
  const cmd = process.platform === 'win32' ? `cmd.exe /c "${cmdString}"` : cmdString;
  execSync(cmd, { cwd: ROOT_DIR, stdio: 'pipe' });
}

export function runQA() {
  ensureDirs();
  const reportId = generateId('qa_report');
  const details = [];
  let passedCount = 0;
  let failedCount = 0;

  // Shield 1: Security Audit
  const secReport = auditSecurity({ persist: false });
  if (secReport.overallVerdict === 'PASSED') {
    details.push({
      testName: `Recursive Security Audit (${secReport.scannedFilesCount} files)`,
      result: 'PASS'
    });
    passedCount++;
  } else {
    details.push({
      testName: `Recursive Security Audit (${secReport.scannedFilesCount} files)`,
      result: 'FAIL',
      error: JSON.stringify(secReport.findings).slice(0, 350)
    });
    failedCount++;
  }

  const commandSteps = [
    { key: 'lint', label: 'Static Code Analysis (lint)' },
    { key: 'test', label: 'Unit & Integration Tests (test)' },
    { key: 'build', label: 'Production Build Verification (build)' }
  ];

  for (const step of commandSteps) {
    const cmdStr = config.qaCommands?.[step.key];
    if (!cmdStr) continue;
    try {
      console.log(`[Harness - QA] Ejecutando ${step.label}: ${cmdStr}...`);
      runShellCommand(cmdStr);
      details.push({ testName: step.label, result: 'PASS' });
      passedCount++;
    } catch (err) {
      const out = `${err.stdout ? err.stdout.toString() : ''}\n${err.stderr ? err.stderr.toString() : ''}`.trim();
      details.push({
        testName: step.label,
        result: 'FAIL',
        error: (out || err.message).slice(-350)
      });
      failedCount++;
    }
  }

  const status = failedCount === 0 ? 'PASSED' : 'FAILED';
  const qaReport = {
    reportId,
    timestamp: getTimestamp(),
    summary: `QA Test Suite ejecutada: ${passedCount} pasaron, ${failedCount} fallaron.`,
    testsRan: passedCount + failedCount,
    passed: passedCount,
    failed: failedCount,
    status,
    details
  };

  const reportFile = path.join(ROOT_DIR, config.paths.qa, `${reportId}.json`);
  fs.writeFileSync(reportFile, JSON.stringify(qaReport, null, 2), 'utf-8');
  console.log(`[Harness - QA] Reporte generado: ${reportId} [${status}]`);
  return qaReport;
}

// ----------------------------------------------------
// 5. System Status Summary
// ----------------------------------------------------
export function getSystemStatus() {
  ensureDirs();
  const listFiles = (relDir) => {
    const full = path.join(ROOT_DIR, relDir);
    if (!fs.existsSync(full)) return [];
    return fs.readdirSync(full).filter((f) => f.endsWith('.json') && !f.endsWith('.schema.json'));
  };

  const plans = listFiles(config.paths.plans);
  const consensusList = listFiles(config.paths.consensus);
  const securityList = listFiles(config.paths.security);
  const qaList = listFiles(config.paths.qa);
  const tasksList = listFiles(config.paths.tasks);

  console.log('\n======================================================');
  console.log(`   ${config.projectName.toUpperCase()} - ESTADO DEL HARNESS`);
  console.log('======================================================');
  console.log(`- Planes Registrados:        ${plans.length}`);
  console.log(`- Actas de Consenso:         ${consensusList.length}`);
  console.log(`- Tareas Registradas:        ${tasksList.length}`);
  console.log(`- Auditorías de Seguridad:   ${securityList.length}`);
  console.log(`- Reportes de QA:            ${qaList.length}`);
  console.log(`- Agentes Requeridos:        ${config.consensus.requiredAgents.join(', ')}`);
  console.log(`- Agente con Derecho a Veto: ${config.consensus.vetoEnabledAgents.join(', ')}`);
  console.log('======================================================\n');
}

// ----------------------------------------------------
// CLI Dispatcher
// ----------------------------------------------------
const isDirectCliExecution =
  process.argv[1] && path.resolve(process.argv[1]) === __filename;

if (isDirectCliExecution) {
  const args = process.argv.slice(2);
  const command = args[0] || 'status';

  try {
    switch (command) {
      case 'status':
        getSystemStatus();
        break;
      case 'create-plan': {
        const titleIdx = args.indexOf('--title');
        const title = titleIdx !== -1 ? args[titleIdx + 1] : '';
        createPlan({ title });
        break;
      }
      case 'audit-security': {
        const audit = auditSecurity();
        if (audit.overallVerdict === 'FAILED') process.exit(1);
        break;
      }
      case 'run-qa': {
        const qa = runQA();
        if (qa.status !== 'PASSED') process.exit(1);
        break;
      }
      default:
        console.log(
          `[Harness] Comando no reconocido: ${command}. Opciones: status, create-plan, audit-security, run-qa`
        );
    }
  } catch (error) {
    console.error('[Harness Error]', error.message);
    process.exit(1);
  }
}
