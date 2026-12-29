# Guía de Pruebas UAT en Teléfono Real (iPhone / Safari iOS) — FactuVE

Checklist de certificación física antes de cierre mensual o despliegue en nube pública (exigido por `05_qa_engineer.md`).

---

## 1. Instalación PWA y Cámara Nativa (iOS Safari)
- [ ] Abrir la URL de FactuVE en **Safari (iPhone)** → tocar **Compartir → Agregar a pantalla de inicio**.
- [ ] Abrir FactuVE desde el ícono instalado (modo `standalone` sin barra de direcciones y respetando el *notch* / barra inferior `safe-area-inset-bottom`).
- [ ] En **1. Capturar**, pulsar **📸 Tomar Foto de Factura** y confirmar que se abre directamente la **cámara trasera** (`capture="environment"`).
- [ ] Fotografiar un ticket térmico real: verificar que aparece el indicador `[optimizado XXXX KB → ~300 KB]` y en pocos segundos pasa a **2. Revisión**.

## 2. Revisión Asistida, Lupa, Rotación y Regla `±0.05 Bs.`
- [ ] Probar los botones **`↻ Rotar 90°`** y **`Ampliar lupa`** sobre la foto del ticket.
- [ ] Tocar cualquier campo numérico (`Base Imponible 16%`, `Total Factura`): confirmar que **Safari iOS NO hace auto-zoom brusco** (`font-size >= 16px`) y despliega el teclado decimal (`inputmode="decimal"`).
- [ ] Alterar `Total Factura` en `+1.00 Bs.` y verificar que el semáforo cambia a **Ámbar (`Requiere Revisión Manual`)** impidiendo confirmar como verificada.
- [ ] Desplegar **`📦 Líneas de Productos Extraídos del Ticket`** y verificar alícuotas (`Exento 0%`, `IVA 16%`) y etiquetas de rubro.
- [ ] Si aparece **`🔄 Actualizar Tasa`**, pulsarlo una vez: confirmar que trae la tasa oficial BCV (o la del próximo día hábil si es fin de semana/feriado) y que **el botón desaparece inmediatamente**.

## 3. Resiliencia Sin Señal (Cola Offline `IndexedDB`)
- [ ] Activar **Modo Avión** en el iPhone y tomar una foto de prueba en **1. Capturar**.
- [ ] Verificar el aviso **`📴 1 comprobante(s) guardados localmente en cola offline`**.
- [ ] Desactivar Modo Avión y pulsar **`☁️ Procesar comprobante pendiente`**: confirmar que pasa a **2. Revisión** sin haber perdido la imagen.

## 4. Dashboard Mensual, Exportación y Eliminación Segura
- [ ] En **3. Mes / IVA**, probar los filtros por rubro (`Alimentos`, `Ropa`, `Mixto`) y por estado (`! Por Revisar`, `✓ Confirmadas`), además del buscador por nombre o RIF.
- [ ] Descargar **`📗 Excel Libro Compras`** y **`📦 ZIP + Soportes`**, verificando que las imágenes dentro de `comprobantes/` llevan el formato `YYYY-MM-DD_RIF_NroFactura.jpg`.
- [ ] Eliminar la factura de prueba confirmando en el modal nativo `<dialog>` (y probando cancelar con `Cancelar` o gesto atrás).

---

## Script SQL de Limpieza Post-Pruebas UAT (SQLite / Cloud)
Ejecutar únicamente si quedaron comprobantes de prueba con número `UAT-*` o comercios de demostración:

```sql
DELETE FROM factura_items
WHERE factura_id IN (
    SELECT id FROM facturas
    WHERE numero_factura LIKE 'UAT-%'
       OR razon_social_emisor IN ('AUTOMERCADOS PLAZA VENEZUELA C.A.', 'TIENDAS TEXTILES CARACAS C.A.', 'PANADERIA Y ABASTO EL SOL C.A.')
);

DELETE FROM facturas
WHERE numero_factura LIKE 'UAT-%'
   OR razon_social_emisor IN ('AUTOMERCADOS PLAZA VENEZUELA C.A.', 'TIENDAS TEXTILES CARACAS C.A.', 'PANADERIA Y ABASTO EL SOL C.A.');
```
