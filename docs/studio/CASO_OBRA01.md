# Caso de prueba obligatorio · obra-01.jpeg

| Dato | Valor |
|---|---|
| Imagen | `IMG-00001`, copia de `FAENA.AI/obra-01.jpeg` (leído en modo solo lectura), 740×416 px, SHA-256 `6e7035ff538a5384892b…` |
| Licencia | por confirmar: uso interno, no publicar |
| Grupo de escena | `codex:obra-01` (no se reparte entre entrenamiento y prueba) |
| Clase evaluada | MAD-TAB · Tabla de madera aserrada |
| Región del conteo humano | x1=180, y1=224, x2=317, y2=352 (píxeles de la foto completa) |

## Predicciones importadas (sin ejecutar ningún modelo)

| Lote | Origen | Alcance espacial | Qué se puede evaluar |
|---|---|---|---|
| Nova Lite `respuesta-01` | `nova-prueba-01.json` (respuesta cruda de Bedrock) | **foto completa**, solo cantidades por material, sin coordenadas | Solo error de conteo, y solo contra un conteo humano de la **foto completa**. Con el conteo del recorte queda **no comparable** |
| (mismo lote) | `observaciones-01.json` | — | Es la versión parseada de la misma respuesta: el importador la detecta como repetida y no la cuenta dos veces |
| Grounding DINO `obra-01 umbral 0.30` | `detecciones-obra-01.json` | foto completa 740×416 (verificado) | Cajas de **zona/pila**, no unidades: solo se mide si cubren los objetos contados. No se convierten en conteo |
| SAM `segmentos-01` | `segmentos-01.json` | **relativo al recorte**: se sumó (+180, +224) al importar | Emparejamiento uno a uno con las tablas marcadas, falsos positivos, omitidas, máscaras fusionadas o fragmentadas, error de conteo |

La alineación de las máscaras de SAM se comprobó dibujándolas sobre la foto completa: caen sobre los cantos de las tablas dentro de la región.

## Pendiente: referencia humana

Falta el **conteo manual ciego** de una persona. Mientras no exista, la comparación responde `sin_referencia` y no se calcula ninguna métrica.
Enlace preparado: `http://127.0.0.1:9100/anotar?id=IMG-00001&clase=MAD-TAB&region=180,224,317,352`.

Una sola foto no constituye una evaluación representativa: los resultados de este caso describen solo este caso.
