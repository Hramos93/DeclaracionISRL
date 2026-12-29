# Ley de IVA en Venezuela: Alícuotas, Exenciones e IGTF

## 1. Alícuotas Aplicables en Tickets de Compra Minorista
En Venezuela, una misma factura de supermercado o tienda por departamentos suele contener simultáneamente múltiples tipos de gravamen:

1. **Exentos (`E` — 0%):**
   - Bienes y alimentos de consumo básico listados en el **Artículo 18 de la Ley que establece el Impuesto al Valor Agregado** (ej. arroz, harinas de cereales, pan, pastas alimenticias, huevos, carnes en estado natural, leche, queso blanco, sal, azúcar, café en grano/molido, aceite vegetal comestible, medicamentos, entre otros).
   - En los tickets fiscales aparecen marcados con `(E)` junto al precio o descripción. No generan IVA soportado, pero forman parte del `total_bs` que debe cuadrar aritméticamente.
2. **Alícuota General (`G` / `G16` — 16%):**
   - Aplicable a la generalidad de bienes muebles y servicios gravados (ropa, calzado, alimentos procesados no exentos, snacks, artículos de limpieza y cuidado personal).
   - Aparecen identificados en tickets térmicos con `(G)` o `16,00%`.
3. **Alícuota Reducida (`R` / `R8` — 8%):**
   - Aplicable a bienes y servicios específicos previstos en la Ley de IVA (ciertas carnes/animales vivos específicos, transporte aéreo nacional de pasajeros, servicios profesionales al Estado, etc.).
   - Aparecen identificados con `(R)` o `8,00%`.

## 2. Separación del IGTF (3%)
- Cuando el consumidor paga total o parcialmente en divisas en efectivo o medios distintos a cuentas nacionales en bolívares, la máquina fiscal liquida un **3% de IGTF** sobre la porción pagada en divisas.
- **Regla contable en FactuVE:** El IGTF **no es IVA deducible** ni crédito fiscal trasladable. Se extrae en campos separados (`base_igtf_bs`, `igtf_3_bs`) para que el usuario no infle por error su **IVA Deducible Acumulado**.
