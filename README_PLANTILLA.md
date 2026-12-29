# Plantilla Reutilizable: Harness de Consenso Multi-Agente (Gemini-Antigravity)

Esta carpeta (`ai-harness-template/`) contiene la **arquitectura base de IA y gobernanza de calidad/seguridad** destilada del ecosistema de producción de Energy Box, lista para copiar y pegar en la raíz de **cualquier nuevo proyecto** (SaaS, E-Commerce, Landing + Bot WhatsApp, App Web, API, etc.).

---

## Estructura de Carpetas Incluida

```text
ai-harness-template/
├── GEMINI.md                            # Regla maestra que Antigravity lee automáticamente al abrir el proyecto
├── README_PLANTILLA.md                  # Esta guía rápida de inicialización
├── .gitignore.template                  # Renombrar a .gitignore en el nuevo proyecto
├── .eslintrc.cjs.template               # Renombrar a .eslintrc.cjs en proyectos JS/React/Node
├── .github/
│   └── workflows/
│       └── ci.yml                       # Guardián CI en GitHub Actions (Lint + Sintaxis API + Escaneo Secretos + Build)
├── agents/                              # Manuales operativos individuales de cada uno de los 5 agentes
│   ├── 01_cybersecurity_engineer.md     # PODER DE VETO ABSOLUTO
│   ├── 02_software_engineer.md          # Arquitectura limpia, DRY y rendimiento
│   ├── 03_business_domain_specialist.md # Especialista del rubro (personalizable por negocio)
│   ├── 04_ux_customer_experience.md     # Conversión, simplicidad móvil y accesibilidad WCAG
│   └── 05_qa_engineer.md                # Tests automatizados, ESLint, CI y ruta UAT en teléfonos reales
├── harness/
│   ├── config.json                      # Nombre del proyecto, lista de agentes, rutas y comandos QA
│   └── harness.js                       # CLI ejecutable (status, create-plan, audit-security recursivo, run-qa)
├── memory/                              # Trazabilidad persistente en JSON estructurado
│   ├── plans/                           # Planes maestros y tareas atómicas
│   ├── consensus/                       # Actas firmadas por los 5 agentes
│   ├── tasks/                           # Bitácora de archivos modificados por tarea
│   ├── security/                        # Reportes de auditoría automatizada de seguridad
│   ├── qa/                              # Reportes de corrida de los 4 escudos QA
│   └── schemas/                         # Esquemas JSON Schema de validación
└── tests/
    └── harness_baseline.test.js         # Suite inicial que certifica el arnés y el poder de Veto
```

---

## Cómo iniciar un Proyecto Nuevo en 3 Pasos (2 minutos)

1. **Copia el contenido de esta carpeta** a la raíz de tu nuevo proyecto:
   - Renombra `.gitignore.template` → `.gitignore`
   - Renombra `.eslintrc.cjs.template` → `.eslintrc.cjs` (si tu proyecto usa JavaScript / React / Node)

2. **Personaliza 3 datos del nuevo negocio:**
   - En `harness/config.json`: cambia `"projectName"` por el nombre de tu nuevo proyecto y ajusta `"scanDirs"` si usas otras carpetas (por defecto escanea `src`, `api` y `public`).
   - En `GEMINI.md` y `agents/03_business_domain_specialist.md`: reemplaza los marcadores `[NOMBRE_PROYECTO]` y `[DESCRIPCION_DOMINIO_NEGOCIO]` por las reglas propias del nuevo negocio (ej. *Clínica Dental*, *Tienda Online*, *Logística*, *Restaurante*).

3. **Agrega los scripts en tu `package.json` y verifica el arranque:**
   ```json
   {
     "type": "module",
     "scripts": {
       "test": "node --test tests/*.test.js",
       "harness": "node harness/harness.js"
     }
   }
   ```
   Ejecuta en consola:
   ```bash
   node harness/harness.js status
   node harness/harness.js audit-security
   node --test tests/*.test.js
   ```

---

## Dinámica Recomendada para Trabajar con Antigravity en Nuevos Proyectos

1. **Diseño guiado por consenso:** Pide siempre que toda feature nueva pase por el consenso de los 5 agentes y persista su acta en `memory/`.
2. **Auditoría 360° periódica:** Al cerrar cada hito grande, pide: *"Quiero que cada uno de los 5 agentes haga una revisión crítica de todo el ecosistema, puntúe y proponga mejoras"*.
3. **Ciclo de mejora sin sorpresas:** Revisa cada bloque con la dinámica de 4 puntos (*¿Qué es? → ¿Cómo nos impacta? → Ejemplo real → ¿Cómo lo solucionamos?*) antes de aplicar cambios en código.
4. **Ruta UAT en teléfonos reales:** Antes de salir a producción, genera un checklist `.md` de pruebas físicas por rol (Dueño, Cliente Nuevo, Operador/Empleado) con su script SQL de limpieza post-pruebas.
