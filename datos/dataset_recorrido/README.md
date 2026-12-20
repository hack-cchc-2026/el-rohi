# Dataset del recorrido

25 fotos de acopios de obra (`fotos/`), con conteo a mano de Fernando del 19/12/2026 (`conteo.xlsx`, una fila por
material y foto; una foto sin materiales va con el material vacío). Sirve para medir el agente y, más adelante, para entrenar.

- `etiquetas.json`: lo mismo que `conteo.xlsx`, en el formato que lee el script.
- `resultado_medicion.json`: lo que vio el agente en cada foto.
- Medir de nuevo: `cd apps/plataforma` y `python scripts/medir_dataset.py`. Cuesta unos US$ 0,11.

Para agregar fotos: copiarlas a `fotos/`, agregar las filas en `conteo.xlsx` y regenerar `etiquetas.json`.
Las cantidades con nota "Total hipotético" incluyen lo que no se ve; no se usan para medir el conteo.

## Resultado del 20/12/2026 (24 fotos; 1 falló en Bedrock)

| Material | Fotos donde está | Las encontró | No las vio | Inventadas |
|---|---:|---:|---:|---:|
| Sacos (cemento) | 14 | 13 | 1 | 0 |
| Ladrillo | 13 | 13 | 0 | 0 |
| Bloques de hormigón | 1 | 0 | 1 | 0 |
| Bidón plástico | 0 | 0 | 0 | 1 |

En las 3 fotos sin materiales que se pudieron analizar no inventó nada. Los pallets (madera_elaborada) no se miden:
el agente los trata como soporte, no como material.

**Conteo** (Qwen, solo cantidades visibles): sacos dentro de ±25% en 8 de 13 fotos; ladrillos en 2 de 6.
El error típico es contar de más en pallets envueltos en film (dio 30, 48 y 48 donde había 8, 16 y 16),
porque cuenta también las capas que no se ven.

## Conteo por consenso (20/12/2026)

Desde el PR siguiente, cuando la segunda opinión confirma un material, el agente lo cuenta tres veces por separado:
lo que dijo Nova Pro al mirar la foto, un conteo razonado de Qwen (filas × capas) y una detección de Qwen con una caja
por unidad. Python toma la mediana (`conteo_consenso`, función pura con tests). Si hay un solo conteo, o si el mayor supera
en más de 1,5 veces al menor, la cantidad queda marcada como aproximada y el informe pide contar a mano.

| | Sacos ±25% | Ladrillos ±25% |
|---|---:|---:|
| Un solo conteo (Qwen razonado) | 8 de 13 | 2 de 6 |
| Consenso de tres | **11 de 13** | 2 de 8 |

Cuando el agente no marca la cantidad como aproximada, acertó en 7 de 8 casos. Las pilas grandes de ladrillo siguen
débiles y casi siempre quedan marcadas para contar a mano. Ojo: la regla se ajustó con estas mismas fotos, así que hay
que confirmarla con fotos nuevas. Costo extra: unos US$ 0,001 por material contado.

Se descartó Rekognition Custom Labels: hay que dibujar a mano cientos de recuadros para entrenarlo y tenerlo encendido
cuesta unos US$ 4 por hora.
