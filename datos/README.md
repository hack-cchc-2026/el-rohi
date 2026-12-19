# Maestro de materiales de la Obra Corinto (galpón de albañilería y cubiertas)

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

---

# Partidas del presupuesto (`partidas.csv`)

`partidas.csv` sale **solo** del presupuesto LOTE 2 que entregó Fernando (promesa $288.933.514, plazo 6 meses). Una fila por línea del presupuesto, en el mismo orden. No se agregó ni corrigió nada.

| Columna | Qué es |
|---|---|
| `item` | Columna ITEM tal cual (las partidas vienen con comas, por ejemplo `2,2,1`, que es el mismo código que la columna VG de las OC). |
| `tipo` | `capitulo` (1, 2, 3…), `subcapitulo` (2.1, 2.2…) o `partida` (la línea con unidad y cantidad). |
| `partida` | Nombre tal cual, con sus errores de tipeo. |
| `unidad`, `cantidad`, `valor_unitario`, `subtotal` | Tal cual; vacío donde el presupuesto viene vacío. Montos en CLP sin formato. |

Se dejaron fuera las columnas de avance, costo real, SPI/CPI y pérdidas: son control presupuestario, que está fuera del alcance del demo.

Comprobación: la suma de los capítulos da $288.933.514, igual a la promesa. Dentro de los capítulos 2 y 7 la suma de partidas difiere en $1 y $2 por redondeo del Excel.

## Rarezas del original, sin corregir
- `2,8,2` dice `#¡REF!` (error de fórmula en el Excel) con cantidad 0.
- `2,3,1 CONFECCION` viene sin unidad, cantidad ni valor.
- `3,1,2` y todo el capítulo 4 vienen sin cantidad (subtotal 0).
- La línea de ASEO Y ENTREGA del capítulo 6 no tiene ítem.
- El subcapítulo HERRRAMIENTAS dice `7.1` (igual que GASTOS FINANCIEROS); sus partidas son `7,10,1`, así que probablemente es 7.10.
- No existe `7,3,1` ni `7.4`.

## Vínculo material ↔ partida (`material_partida.csv`)

Sale de la columna VG del listado de OC de Fernando: el VG de cada OC es el ítem de la partida. Una fila por material y OC, porque un material puede venir de varias OC.

| Columna | Qué es |
|---|---|
| `codigo` | Material de `materiales.csv`. |
| `oc` | Número de OC. |
| `vg` | Columna VG tal cual. |
| `item_partida` | Ítem de `partidas.csv`. Solo se llena si el VG es exactamente un ítem del presupuesto; si no, queda vacío. |
| `cantidad` | Cantidad de esa OC. Las cantidades por material suman lo mismo que `materiales.csv`. |
| `nota` | Por qué quedó sin vincular. |

Los 41 materiales de `materiales.csv` quedan vinculados a una partida. 38 salen del VG de su OC. Las OC de otros 3 no traen VG, así que Fernando les asignó la partida el 19/12/2026: el cemento (M-045) y el ladrillo (M-047) van a la 2,7,1 ALBAÑILERIA, y la malla ACMA (M-043) va a la 2,4,3 MALLA ACMA C-188 (ENFIERRADURA). Esos 3 tienen `vg` vacío y lo dicen en `nota`.

**Sacados por decisión de Fernando (19/12/2026: "si no los trae los sacas").** Se eliminaron de `materiales.csv` y del vínculo los materiales cuya OC no trae VG o trae un VG que no existe en el presupuesto:
- OC sin VG: plancha L/frío 1.2 y tubulares rectangulares 150/100/3, 80/40/2 y 60/40/2 (OC 3033), escalerilla ACMA (3022) y Firetex FX 5062 (3178).
- VG `2.61`: perfil ángulo 30/30/3 y pletina A270ES 32*3 (OC 2906).
- Base estabilizada (M-014): se sacó la OC 3056 (292 m3, sin VG). Quedan 265 m3 de las OC 2533 y 2878 (partida 2,1,3).

Los códigos `M-` no se renumeraron, así que hay saltos.

---

# Carta Gantt PROPUESTA (`gantt.csv`, `gantt.xlsx`, `gantt_project.xml`)

**No es la Gantt real de la obra.** Fernando pidió que Claude la armara porque no había una. La secuencia y las duraciones son una propuesta para que él las revise; ningún documento de la obra las respalda. Todas las filas dicen `estado = propuesta`.

- Sale de `partidas.csv`: una tarea por cada partida con cantidad mayor que 0. Quedan fuera los gastos generales (capítulo 7) y las partidas sin cantidad (2,3,1, 2,4,4, 2,8,2, 3,1,2, todo el capítulo 4 y 5.6).
- Plazo del presupuesto: 6 meses. Con el inicio provisional del **lunes 04/01/2027** (Fernando aún no da la fecha real), termina el 01/07/2027.
- Fechas en días hábiles de Chile: lunes a viernes, sin los feriados de enero a julio de 2027.
- Todas las dependencias son fin a inicio. La secuencia es la de un galpón: preliminares, excavación y fundaciones, vigas de fundación, instalaciones bajo radier, rellenos, radier, estructura metálica, cubierta y hojalatería, revestimiento, terminaciones, instalaciones y entrega. La albañilería parte en paralelo con la estructura.
- 1.3 ASEO Y ORDEN dura 85 días hábiles (4 meses, como dice el presupuesto) desde el inicio.

Para cambiar la fecha o las duraciones, edita `SECUENCIA` o pasa la fecha en `scripts/generar_gantt.py` y vuelve a generar los archivos:

```
python scripts/generar_gantt.py --inicio 2027-03-01
```

`gantt_project.xml` se abre en MS Project con Archivo > Abrir, eligiendo el tipo XML. Trae el calendario Chile con los feriados, los capítulos como tareas resumen y las predecesoras, así que Project recalcula si se mueve una duración. No se ha probado en Project.
