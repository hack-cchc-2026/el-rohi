# Piloto de bodega y banco de ladrillos
La fotografía de bodega es privada. Las cajas de piloto.py son anotaciones visuales provisionales, sin conteo físico de referencia. En particular los sacos parcialmente tapados requieren revisión. No se deben publicar fotos, etiquetas o pesos derivados sin autorización. El modelo de prueba se muestra separado de la producción y no aporta filas al CSV.

## Reproducción local en este Mac
Desde la raíz, con el entorno de FAENA Vision instalado, usar en orden:
```
.venv/bin/python piloto.py
.venv/bin/python evaluar_piloto.py
.venv/bin/python especialista.py
.venv/bin/python ladrillos.py
```
El primer comando requiere la foto de bodega del caché local y modelo/yolo/yolo11n.pt de Ultralytics (AGPL-3.0). El tercero actualiza las propuestas de fotos procesadas. El cuarto prepara el banco independiente de ladrillos. Si falta el archivo local solicita los segmentos necesarios a Zenodo. Las entradas se comprueban con el CRC de ZIP. No se descargaron todas las variantes de segmentación.

## Procedencia
Bricks Detection Dataset, Dominik Štursa y colaboradores, https://zenodo.org/records/18952529, licencia https://creativecommons.org/licenses/by/4.0/ . Autores y metadatos completos en modelo/datos/zenodo.json. Se usó solo OBB/dataset_all, se convirtieron cuadriláteros a cajas rectangulares YOLO manteniendo los ID originales, se eliminaron duplicados exactos por SHA-256 priorizando prueba y validación. Datos preparados en modelo/datos/ladrillos/datos.yaml. Las clases originales son InvalidBrick, Pallete y Brick. No mezclar esas etiquetas con las de bodega. Es una escena de manipulación de ladrillos, no un conjunto de sacos o bidones.

## Validación pendiente
Reservar obras, días y recorridos distintos para prueba. Anotar cantidades visibles por clase y marcar zonas ambiguas. No distribuir fotogramas vecinos entre entrenamiento y evaluación. Comparar precisión, exhaustividad y error absoluto de conteo por categoría en fotos inéditas antes de cambiar el modelo principal.
