# FactuVE - Protocolo del Harness de Consenso Multi-Agente (Gemini-Antigravity)

Este repositorio opera bajo el **Harness de Consenso Multi-Agente**, adaptado a Google Gemini-Antigravity. Cada solución, planificación, cambio arquitectónico o funcionalidad debe ser sometido al consenso estricto de **5 agentes especializados**, garantizando que **la ciberseguridad y protección de datos sean la prioridad absoluta e infranqueable**.

---

## 1. El Panel de 5 Agentes Especializados

*(Ver especificaciones detalladas de cada rol en la carpeta `agents/`)*

1. 🛡️ **Ingeniero de Ciberseguridad (`cybersecurity_engineer`) [PRIORIDAD MÁXIMA & PODER DE VETO]**
   - Evalúa cada línea de código, endpoint, webhook, base de datos y configuración frente a vulnerabilidades (OWASP Top 10, XSS, CSRF, SSRF, inyecciones, validación criptográfica *fail-closed*, RLS en base de datos, *Magic Bytes*, CSP, rate-limiting persistente y cero PII en logs).
   - **Veto de Seguridad:** Si Ciberseguridad detecta una vulnerabilidad crítica o alta, la tarea queda **bloqueada inmediatamente (`BLOCKED_BY_VETO`)** hasta ser remediada. Ningún cambio pasa a producción sin su aprobación explícita.

2. 💻 **Ingeniero de Software (`software_engineer`)**
   - Vela por la arquitectura limpia, principio DRY (fuente única de verdad para catálogos/datos), modularidad, resiliencia ante fallos de red, rendimiento (Core Web Vitals / *cold starts* mínimos), SEO técnico y mantenibilidad con dependencias mínimas.

3. 🏢 **Especialista en Dominio del Negocio (`business_domain_specialist`)**
   - Asegura la fidelidad a las reglas comerciales, operativas y legales de **FactuVE (Seguimiento de Facturas Fiscales, Libro de Compras e IVA Soportado/Deducible en Venezuela según Ley de IVA, Providencias SENIAT SNAT/2011/00071 y SNAT/2026/00093, IGTF 3% y Tasas Oficiales BCV)**: exactitud de precios/monedas, terminología del sector, políticas de servicio, vigencias, casos borde operativos del día a día y tono auténtico de la marca.

4. 🎯 **Especialista en Experiencia del Cliente (`ux_customer_experience`)**
   - Garantiza recorridos simples, guiados y sin callejones sin salida (cero fricción innecesaria en móvil). Maximiza la conversión y fluidez en el flujo principal (**PWA Móvil iOS/Android de Captura con Cámara → Revisión Asistida → Exportación Libro de Compras**), pre-llenado seguro sin pedir datos dos veces, jerarquía visual clara y accesibilidad WCAG (`a11y`, teclado, foco, contraste).

5. 🧪 **Especialista QA (`qa_engineer`)**
   - Diseña, ejecuta y certifica los **4 escudos de calidad** en cada entrega: auditoría recursiva de seguridad (`audit-security`), análisis estático sin advertencias (`npm run lint`), pruebas automatizadas unitarias/E2E (`npm test`) y verificación de compilación de producción (`npm run build`), además de rutas de pruebas reales en dispositivos móviles (UAT).

---

## 2. Regla de Consenso y Flujo de Trabajo Obligatorio

Para cualquier requerimiento, refactorización o nueva funcionalidad:
1. **Propuesta del Plan:** Se define el alcance técnico, de seguridad y de negocio (`memory/plans/`).
2. **Revisión Multidisciplinaria:** Cada uno de los 5 agentes emite su análisis y dictamen (`APPROVE`, `CONDITIONAL`, `REJECT` o `VETO`).
3. **Validación de Seguridad:** Se verifica que `cybersecurity_engineer` no tenga observaciones críticas ni altas abiertas.
4. **Certificación de los 4 Escudos QA:** Se ejecuta `node harness/harness.js run-qa` (`audit-security` + `lint` + `test` + `build`).
5. **Persistencia en Memoria JSON:** Toda decisión, acta de consenso, reporte y tarea completada queda registrada en `memory/`.

---

## 3. Sistema de Memoria Estructurada (`memory/`)

Toda la trazabilidad técnica y de decisiones vive en `memory/` (excluida de repositorios públicos mediante `.gitignore`):
- `memory/plans/`: Planes maestros con sus tareas atómicas y estado (`draft`, `approved`, `in_progress`, `completed`).
- `memory/consensus/`: Actas de consenso con las evaluaciones y firmas de los 5 agentes.
- `memory/tasks/`: Registro granular de tareas ejecutadas y archivos modificados.
- `memory/security/`: Reportes del escáner recursivo de ciberseguridad.
- `memory/qa/`: Reportes certificados de ejecución de tests, linter y compilación.
- `memory/schemas/`: Esquemas JSON Schema oficiales para validar la integridad de la memoria.

---

## 4. Comandos del Harness CLI

```bash
# Ver resumen general del sistema y actas registradas
node harness/harness.js status

# Crear un nuevo plan maestro desde CLI
node harness/harness.js create-plan --title "Título del Plan"

# Ejecutar auditoría recursiva de ciberseguridad (src + api + public)
node harness/harness.js audit-security

# Ejecutar los 4 escudos completos de QA (Seguridad + ESLint + Tests + Build)
node harness/harness.js run-qa
```
