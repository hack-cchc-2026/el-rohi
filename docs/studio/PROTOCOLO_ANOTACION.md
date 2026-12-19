# Protocolo de anotación · FAENA Dataset Studio

Cómo se etiquetan y cuentan las fotos para que el dataset sea **confiable y trazable**. Aplica a toda persona que
anote o revise. Herramienta: `http://127.0.0.1:9100/anotar?id=IMG-xxxxx`.

## 1. Reglas de oro

1. **Lo que se ve, no lo que se supone.** Se marca solo lo visible en la foto. Lo que se intuye detrás de una pila va como "objetos ocultos" en el conteo, no como anotación.
2. **Coordenadas siempre en píxeles de la foto original completa**, aunque se trabaje dentro de una región. La herramienta lo hace sola.
3. **Una anotación = un objeto**, salvo los tipos de grupo (grupo, paquete, pallet, pila), que llevan su cantidad si se conoce.
4. **Nunca se copia el resultado de un modelo como respuesta humana.** El conteo ciego es el predeterminado.
5. **Siempre con responsable.** Cada cambio queda con nombre, fecha y hora en el historial. Nada se borra físicamente: lo eliminado se puede restaurar.

## 2. Geometrías

| Herramienta | Tecla | Cuándo usarla |
|---|---|---|
| Caja (bounding box) | B | Objetos sueltos o la cara visible de un objeto en una pila. Ajustar al borde visible, sin margen |
| Polígono | P | Cuando la caja incluiría mucho de otros objetos (pilas en diagonal, formas irregulares) o para segmentación. Clic por vértice, Enter o doble clic para cerrar |
| Centro | C | Conteo rápido de muchos objetos iguales (cantos de tablas, extremos de barras o tubos). Un punto en el centro de cada cara |
| Región | R | Delimita la zona que se cuenta (p. ej. la cara frontal de una pila). El conteo de la sesión considera solo lo que cae dentro |

## 3. Tipos de objeto

| Tipo | Tecla | Significado | Cuenta como |
|---|---|---|---|
| individual | 1 | Un objeto completo y visible | 1 |
| grupo | 2 | Varios objetos marcados juntos | su cantidad, o "desconocida" |
| paquete | 3 | Paquete de fábrica (atado, zunchado) | cantidad de la etiqueta si se lee; si no, desconocida |
| pallet | 4 | Pallet con unidades | ídem |
| pila | 5 | Pila completa como un todo | ídem |
| cara_visible | 6 | La cara de un objeto dentro de una pila (canto de tabla, extremo de barra) | 1 |
| parcial | 7 | Objeto que se ve solo en parte | 1 |
| desconocido | 8 | Hay objetos pero no se puede saber cuántos | no suma al conteo exacto |

Banderas: **Oculto** (O), tapado por otro objeto. **Truncado** (T), cortado por el borde de la foto. **Oclusión %**, si se puede estimar. **ID instancia**, para seguir el mismo objeto entre fotos de una secuencia.

## 4. Conteo en una sesión

1. Elegir la clase (las ⭐ son prioritarias).
2. Si se cuenta solo una parte de la foto, dibujar la **región** (R).
3. Dejar marcado **conteo ciego** y presionar **Iniciar conteo**. Desde ese momento las predicciones de los modelos no se muestran para esa foto.
4. Marcar cada objeto (centro o caja). El contador muestra las unidades marcadas dentro de la región.
5. **Registrar el conteo** con la cantidad visible confirmada, los objetos ocultos estimados, la calidad de imagen, el ángulo y la iluminación. Si se contó físicamente en terreno, se anota también la cantidad física confirmada.
6. Si se pide ver las predicciones antes de registrar, queda registrado y el conteo deja de ser ciego.

## 5. Estados de una imagen

`SIN_ETIQUETAR` → `EN_REVISION` (alguien empezó a anotar) → `ETIQUETADO` (hay un conteo registrado) →
`VALIDADO` / `RECHAZADO` / `REQUIERE_SEGUNDA_REVISION` (decide un revisor **distinto** del anotador).
Una imagen no puede quedar VALIDADA solo con predicciones de modelos: se exige un conteo humano y un revisor humano.

## 6. Doble conteo

Para medir la confiabilidad del ground truth, dos personas cuentan la misma foto **por separado** (cada una en su propia sesión ciega). El sistema registra la discrepancia. Si difieren, la imagen pasa a `REQUIERE_SEGUNDA_REVISION`.

## 7. Atajos

V seleccionar · B caja · P polígono · C centro · R región · H o Espacio mover · rueda zoom · 0 ajustar · O oculto · T truncado ·
1–8 tipo de objeto · Supr eliminar · Esc cancelar · ⌘Z deshacer · ⇧⌘Z rehacer · ] siguiente imagen · [ anterior.
Con la herramienta Seleccionar (V) se puede arrastrar una caja o un punto para corregir su posición.
Cada cambio se guarda solo en el momento ("Guardado ✓" arriba). Las operaciones se ejecutan en orden, así que deshacer nunca se adelanta a un guardado pendiente.
