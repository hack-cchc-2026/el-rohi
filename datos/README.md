# Maestro de materiales de la obra (galpón de albañilería y cubiertas)

`materiales.csv` es el listado de materiales que el agente debe identificar en el demo. Sale **solo** del listado de órdenes de compra que entregó Fernando (Lote 2). No se agregó ningún material, nombre ni cantidad que no esté en ese listado.

## Columnas

| Columna | Qué es |
|---|---|
| `codigo` | Código correlativo de este maestro (`M-001`…). |
| `producto` | Columna PRODUCTO del listado, tal cual. |
| `comentario` | Columna COMENTARIO del listado, tal cual (en la mayoría es la especificación). |
| `unidad` | Unidad tal como viene en el listado (no se normalizó). |
| `cantidad` | Suma de las cantidades de todas las OC del listado para ese material. |
| `oc` | Números de OC de donde sale el material, separados por `|`. |

Los nombres conservan los errores de tipeo del original (por ejemplo `GOLILA`) para no cambiar nada sin confirmar. No se incluyen precios ni proveedores.

## Cómo se armó

- Una fila por material. Se juntaron los duplicados claros: GN05.0(10)40/06 (4 OC), anticorrosivo gris y rojo óxido (varias OC, mismo producto con nombre escrito distinto), golilla F-436 3/4" (2 OC) y base estabilizada (3 OC).
- Las dos filas de PINO BRUTO sin número de OC son copia exacta de la OC 2152 y no se sumaron.
- Cuando el material aparece en varias OC con nombre algo distinto, se dejó el nombre de la primera aparición.

## Lo que quedó fuera (por decisión de Fernando: lo dudoso no entra)

**No son material:** carga incompleta, muestra de hormigón, sobre estadías, servicio devolución producto, subcontrato movimiento de tierra, fletes Santiago-Talca y bencina.

**EPP y consumibles:** botines, guantes, cascos y lentes; discos de corte y desbaste, brocas, electrodos, granalla, diluyentes (xilol y sintético) y pintura spray.

**Posibles duplicados sin confirmar:**
- Tubo cuadrado negro 150 x 3,0 mm (Acenor) y perfil cuadrado 150x150x3 (Prodalam).
- Hilo A193 B7 1" por metro y barra roscada A193 B7 1" x 1000.
- Perno y tuerca hexagonal ZN 3/8" y perno y tuerca UNC G2 3/8".
- Panel Frigoprof gris pizarra/blanco (ML) y panel Frigoprof blanco 9003 (M2).
- Plancha lisa color 0,5 mm y plancha lisa gris pizarra 0,5 mm, con y sin anticondensante.

**Variantes sin decidir:** cubierta F40 de 10,320 m y de 9,830 m.

**Datos contradictorios o con categoría dudosa:** tubo PVC (dice hidráulico y sanitario a la vez) y cinta de butilo (categorizada como aislante térmico).

Si alguno de estos se aclara, se agrega como fila nueva.
