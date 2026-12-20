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
