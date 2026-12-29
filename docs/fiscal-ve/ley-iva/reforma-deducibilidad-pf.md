# Respaldo Documental ante Reformas Tributarias y Aprovechamiento de Gastos

## Contexto Operativo
FactuVE permite organizar cronológica y contablemente los comprobantes fiscales de consumo cotidiano (**alimentos, ropa, calzado y compras mixtas**), garantizando:

1. **Integridad formal del soporte:** Conservación digital legible del ticket térmico (cuya tinta termosensible se borra en pocas semanas) o PDF original, vinculado por hash `SHA-256` y nomenclatura estándar `YYYY-MM-DD_RIF_NroFactura.ext`.
2. **Separación exacta entre Gasto Exento y Base Gravada:** Permite conocer al cierre de cada mes cuánto del gasto familiar/personal estuvo gravado con IVA (16% / 8%) y cuál es el monto exacto de **IVA soportado/deducible** tanto en **Bolívares (Bs.)** como en **USD a tasa oficial BCV del día de compra**.
3. **Exportación tipo Libro de Compras:** Facilita entregar al contador una hoja limpia (CSV / Excel `.xlsx`) acompañada del archivo `.zip` con todos los comprobantes verificados (`estado = confirmada`).
