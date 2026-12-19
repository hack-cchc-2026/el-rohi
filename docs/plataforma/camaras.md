# Cámara IP de bodega

FAENA usa la cámara que la obra ya tiene en la bodega o el patio de acopio (o una que se instala una vez).

## Cómo funciona
1. Una foto al día (el monitor la toma sola; también `POST /api/camaras/CAM-BODEGA/foto`).
2. En la imagen se marcan una vez los **puntos vigilados**: el rectángulo donde está el generador, el acopio de malla, los pallets de cemento.
   Cada punto apunta a un arriendo (`ARR-xxx`) o a un material del presupuesto (`MAT-xxx`).
3. Python compara cada punto con la foto anterior. Si no cambió, no se usó. Con eso calcula los días sin movimiento.
4. `plata_parada.py` cruza esos días con tarifas de arriendo, partidas terminadas, stock y precios del presupuesto.

La detección de movimiento **no usa IA** y no inventa nada. La IA (opcional) sirve para describir qué hay en la foto.

## Conectar una cámara real
Formatos: `rtsp://usuario:clave@ip:554/...` (cámaras IP y grabadores NVR) o `http(s)://.../snapshot.jpg`.

Opción rápida (usa los puntos de la demo): en `.env`
```ini
FAENA_CAMARA_BODEGA_URL=rtsp://...
```

Opción completa: crea `datos/camaras.json` (fuera del repositorio, porque la URL suele llevar la clave de la cámara):
```json
[
  { "id": "CAM-BODEGA", "nombre": "Cámara bodega", "zona": "BODEGA", "url": "rtsp://...",
    "puntos": [
      { "id": "PT-1", "nombre": "Generador", "x": 0.03, "y": 0.47, "w": 0.21, "h": 0.36, "tipo": "arriendo", "referencia": "ARR-019" },
      { "id": "PT-2", "nombre": "Malla Acma", "x": 0.43, "y": 0.55, "w": 0.22, "h": 0.30, "tipo": "material", "referencia": "MAT-008" }
    ] }
]
```
`x, y, w, h` son fracciones de la imagen (0 a 1). Luego `python run.py --reset`.

## Límites
- Con una foto al día, un equipo que se usó y volvió exactamente al mismo lugar parece quieto. Con más fotos al día, o una foto al cierre de la jornada, se reduce.
- Una persona parada frente al punto cuenta como movimiento: se equivoca hacia el lado seguro (no acusa ociosidad).
- Privacidad: la cámara mira materiales y equipos, no personas. Hay que avisar a los trabajadores y guardar las fotos solo el tiempo necesario.
