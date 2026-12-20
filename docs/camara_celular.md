# Cámara del celular: recorrido diario

El teléfono de la obra graba el recorrido de cada día y lo sube a la plataforma que corre en el computador. ROHI cuenta lo que
hay en cada sala y lo compara con la **base**, el primer recorrido o el que se marque como base.

## Cómo se usa

1. Inicia la plataforma con el acceso por la wifi encendido:

   En `apps/plataforma/.env` pon `ROHI_PLATAFORMA_LAN=1` y `ROHI_PORT=8874`, y luego:

   ```powershell
   cd apps\plataforma
   .venv\Scripts\python.exe run.py
   ```

   La consola muestra la dirección para el celular y el código de acceso.
2. En el computador abre `http://127.0.0.1:8874/inventario`. El recuadro **«Abrir en el celular»** muestra un código QR.
3. Con el celular en la **misma wifi**, apunta la Cámara al QR y toca el enlace. Se abre `/camara`.
   Para dejarla a mano, agrégala a la pantalla de inicio desde el menú del navegador.
4. Cada mañana toca **🎥 Grabar recorrido**. Al terminar la grabación, el video se sube solo, con una barra de
   progreso. Después aparecen el conteo por sala y los cambios respecto de la base. También se puede subir un video
   ya grabado con **🖼 Elegir video de la galería**.

El nombre se completa como `Recorrido AAAA-MM-DD HH:MM`. El primer recorrido queda como base. Cualquier otro se puede
marcar como base con la casilla antes de grabar o con el botón que aparece en el resultado.

Consejos de grabación: apunta unos segundos al cartel de cada sala al entrar, y graba en 1080p (sube más rápido).
Videos de hasta 2 GB.

## Por qué un `<input capture>` y no la cámara en vivo

Los navegadores del celular solo permiten `getUserMedia` (la cámara en vivo dentro de la página) en HTTPS. La plataforma en la wifi es HTTP, así
que `/camara` usa `<input type="file" accept="video/*" capture="environment">`. Este control abre la cámara trasera
nativa del celular y funciona sobre HTTP.

## Seguridad

- **Apagado por defecto.** Sin `ROHI_PLATAFORMA_LAN=1` la plataforma escucha solo en `127.0.0.1`, igual que antes.
- **Con LAN encendido** escucha en `0.0.0.0` y todo pedido que no venga del propio equipo necesita el código de acceso.
  Abrir la URL con `?codigo=XXXX` (el QR) lo guarda en una cookie `HttpOnly` por 30 días y lo quita de la dirección.
  Sin código: 401.
- El código se genera al azar en cada inicio (8 caracteres). Para fijarlo, define `ROHI_CODIGO_ACCESO` en `.env`.
  Al reiniciar con un código nuevo hay que volver a escanear el QR.
- `/api/acceso-movil` (el QR y el código) responde solo al computador (`127.0.0.1`).
- La conexión no va cifrada: úsala solo en una wifi de confianza.
- El firewall de Windows puede preguntar si se permiten conexiones entrantes a Python. Hay que aceptar para que el celular llegue.
- Excepción conocida: un proxy local que reenvíe tráfico externo a `127.0.0.1`, como un túnel de Cloudflare, entra como
  si fuera el computador.

## Visión: demo o real

- **Modo demo** (`ROHI_VISION_PROVEEDOR=mock`): los carteles y los conteos son **de
  ejemplo**. No se mira el video ni se gasta en IA. Cada recorrido trae pequeñas variaciones para que la comparación
  muestre cambios. El resultado se rotula «MODO DEMO – respuestas de ejemplo, sin IA» en la API y en la UI. Sirve para
  mostrar el flujo, no para inventariar.
- **Visión real** (`ROHI_VISION_PROVEEDOR=bedrock` o `anthropic` en `.env`): el mismo flujo cuenta lo que se ve en el
  video, con el tope de gasto mensual de `ROHI_IA_TOPE_MES_USD`.

## Código

- `apps/plataforma/web/camara.html`: página móvil.
- `apps/plataforma/rohi/acceso_movil.py`: IP de la wifi, QR en SVG (librería `qrcode`) y middleware del código.
- `apps/plataforma/rohi/inventario_video.py` › `MotorDemo`: respuestas de ejemplo del modo demo.
- `apps/plataforma/tests/test_camara.py`: subida, código de acceso y LAN apagado por defecto, sin IA real.
