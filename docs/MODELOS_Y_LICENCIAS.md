# Modelos y licencias

Ningún peso va en git. `scripts/descargar_modelos.sh` los deja en `apps/vision/modelo/` y verifica el SHA-256
(lista completa en `scripts/modelos.json`). **Las URL de origen están por confirmar con Codex** (marcadas TODO):
no quedó registrado de qué repositorio exacto se bajó cada archivo.

| Modelo | Archivo | Tamaño | Licencia | Uso | Entrenado por FAENA |
|---|---|---|---|---|---|
| Grounding DINO (columna Swin) | `model.safetensors` | 657 MB | Apache-2.0 | `detector.py` | No |
| SAM ViT-Base | `sam/model.safetensors` | 358 MB | Apache-2.0 | `segmentos.py`, `segment_api.py` | No |
| CLIP cuantizado (texto + visión, ONNX) | `clip/*.onnx` | 147 MB | MIT (modelo de OpenAI); confirmar la conversión | `clasificador.py` | No |
| YOLO ONNX, 80 clases COCO (config: yolov10) | `yolo/model.onnx` | 9 MB | AGPL-3.0 (confirmar) | `motor.py` | No |
| YOLO11n (Ultralytics) | `yolo/yolo11n.pt` | 5 MB | AGPL-3.0 | `piloto.py` | No |
| Piloto de bodega | `datos/bodega/piloto.pt` | 10 MB | privado, **no se distribuye** | `especialista.py` (sugerencias experimentales) | Sí, experimental (1 foto) |
| Claude (Anthropic) | API | — | términos comerciales de Anthropic | agente (modo `ia`), visión opcional | No |
| Amazon Nova Lite | API Bedrock | — | términos de AWS | inventario por video, recorrido (opcional) | No |

## Ojo con AGPL-3.0 (YOLO)

Si el producto se **distribuye** o se **ofrece como servicio en red** usando código o pesos AGPL, la licencia puede obligar
a publicar el código fuente del sistema. Antes de un uso comercial hay que decidir: comprar la licencia comercial de
Ultralytics, reemplazar YOLO por un detector con licencia permisiva, o aceptar las obligaciones de AGPL.

## Datos de terceros

| Dato | Origen | Licencia | Cómo se obtiene |
|---|---|---|---|
| Bricks Detection Dataset (Štursa et al.) | https://zenodo.org/records/18952529 | CC BY 4.0 (citar) | `scripts/preparar_ladrillos.py` (~157 MB) |
| Texturas de referencia (40) | Poly Haven | CC0 | `cd apps/vision && python referencias.py` · lista en `scripts/texturas_referencia.csv` |

## Datos propios (privados, nunca en git)

Fotos y videos de obra u oficina, fotogramas extraídos, `bodega.jpg`, bases `.db` y resultados de inferencia.
`obra-01.jpeg` queda fuera mientras su licencia no esté confirmada.
