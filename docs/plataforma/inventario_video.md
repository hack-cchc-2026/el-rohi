# Inventario por video

Página: **http://localhost:8000** (o `/inventario`). El panel de abastecimiento quedó en `/panel`.

1. Graba un video del recorrido (**sin límite de duración**; en videos largos FAENA reparte como máximo 120 fotos a lo largo del video). Al entrar a cada sala, muestra su cartel unos segundos ("Baño", "Sala de descanso", "Sala de trabajo").
2. Súbelo en la página y toca **Analizar con IA**. El primer video queda como **base**.
3. Cambia cosas de lugar, saca o agrega objetos, y sube un segundo video. FAENA muestra qué **se movió**, qué **disminuyó**, qué **ya no está**, qué **aumentó** y qué es **nuevo**.

Cómo funciona: 1 foto por segundo → la IA lee los carteles (Python asigna cada foto a la sala del último cartel) → la IA cuenta los objetos de cada sala (máx. 8 fotos por sala) → Python compara contra la base.

Requiere visión real (`FAENA_VISION_PROVEEDOR=bedrock` o `anthropic`). Cada video hace 2 llamadas para leer carteles + 1 por sala; con Nova Lite cuesta del orden de $1 a $3 CLP.

Límites: las cantidades son lo que la IA ve; objetos tapados o fuera de cuadro no se cuentan. Para "no se está usando" hace falta comparar varios días (lo hace la cámara de bodega en obra).

## Gestionar los videos

En la lista "Videos analizados" (y en la vista de cada video) están **Ver**, **Usar como base**, **Renombrar**, **Reanalizar** (vuelve a usar IA con el mismo video, ~$1–3 CLP), **CSV** (descarga el conteo para Excel) y **Eliminar**; arriba está **🗑 Borrar todos**. Lo eliminado no se pierde: se mueve a `datos/inventarios_papelera/` y aparece en la sección **Papelera** de la página, con **Restaurar**. Para borrarlo de verdad, elimina esa carpeta. Si eliminas la base, el próximo video que subas pasa a ser la base.
