# Contrato de integración · FAENA Vision 1.0

El backend de Platform (8000) actúa como cliente HTTP. Dataset Studio (9100) puede importar la respuesta JSON como predicción separada de la anotación humana. No requiere internet, credenciales ni Bedrock. No cambiar automáticamente a un proveedor de pago ante errores.

En el mismo Mac usar FAENA_VISION_API_URL=http://127.0.0.1:8765 en el proceso cliente. En Mac2, con acceso SSH autorizado a Mac1 por red privada, abrir en Terminal y mantener activo:

    ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18765:127.0.0.1:8765 usuario@IP_PRIVADA_MAC1

En Mac2 usar FAENA_VISION_API_URL=http://127.0.0.1:18765. Verificar la huella del equipo. No publicar 8765. El túnel requiere Inicio de sesión remoto habilitado para ese usuario en Mac1. No se habilitó en esta entrega.

- GET /health devuelve service y version.
- POST /detect devuelve items con clase, puntaje y caja. Umbral inicial sugerido 0.30. No contabilizar recuadros como unidades.
- POST /api/v1/count analiza extremos de tablas. Sin X-Box busca una única pila de Tablas con puntaje >=0.30. Si hay varias, devuelve ELEGIR_PILA y opciones. Repetir solo con la pila elegida, añadiendo X-Box: x1,y1,x2,y2.
- POST /segment requiere X-Box y devuelve máscaras del recorte manual. Usar X-Stack: wood solo para extremos de tablas. Para otras categorías son propuestas genéricas sin validación.

Todos los POST llevan X-Vision: local y el archivo binario directo JPEG, PNG o WebP, máximo 16 MB, 24 MP. No usar multipart. Las imágenes se orientan por EXIF. Cajas en píxeles [izquierda, arriba, derecha exclusiva, abajo exclusivo]. Los puntos p de segmentos son relativos a zona, sumar zona[0] y zona[1] para dibujar sobre la imagen completa. score estima calidad de máscara, no certeza de cantidad.

Ejemplo para el backend Python usando solo biblioteca estándar:

    import os, json, urllib.request
    from pathlib import Path
    url = os.environ["FAENA_VISION_API_URL"].rstrip("/")
    req = urllib.request.Request(url + "/api/v1/count", data=Path("obra-01.jpeg").read_bytes(),
                                 headers={"X-Vision":"local","Content-Type":"image/jpeg"})
    with urllib.request.urlopen(req, timeout=600) as response:
        resultado = json.load(response)

Procesar en segundo plano, una imagen a la vez. No reintentar automáticamente. 403 indica cabecera o host incorrecto, 413 tamaño y 422 formato o caja. SIN_ZONA y SIN_EVIDENCIA significan desconocido. PENDIENTE_REVISION no autoriza actualizar stock. Guardar foto (SHA-256), versión, zona, candidatos y segmentos junto al ID propio de captura. Nunca sumar vistas sucesivas. El servidor no tiene autenticación propia y solo escucha en loopback.
