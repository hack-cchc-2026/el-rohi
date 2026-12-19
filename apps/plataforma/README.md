# FAENA AI · v0.1

**Agente de IA para la solicitud y el abastecimiento de materiales en obras de construcción.**
Hackathon CChC 2026 · Track "Agentes para La Obra".

> **La pregunta: ¿cuánta plata tenemos parada en la obra hoy, y qué hacemos con ella?**
> En una obra hay equipos arrendados que nadie usa y material que no se mueve, y nadie lo ve porque está repartido.
> FAENA mira la obra con la cámara de bodega y el recorrido diario, lo cruza con lo que se está pagando y con el
> presupuesto, **devuelve lo que la política permite** y deja el resto como una decisión de un toque.
> Antes de comprar, revisa si ya lo tienes parado.

![Panel](docs/captura_panel.png)

> ⚠️ **Todos los datos son sintéticos**: la obra "Condominio Los Robles" (Talca, Maule), los proveedores, los RUT y los precios son inventados.

---

## 1. Qué incluye la v0.1

| Componente | Estado |
|---|---|
| Agente con tool calling real (Anthropic) + **modo demo sin IA** rotulado | ✅ |
| 18 herramientas con entradas y salidas estructuradas y registro de cada ejecución | ✅ |
| Fórmulas determinísticas: disponible neto, duplicados, holgura y riesgo, costo total, IVA, días hábiles | ✅ con tests |
| Selección de proveedores por **costo total puesto en obra** con restricción de plazo | ✅ |
| Política de autorización (OC automática bajo $1.000.000) + **decisiones de un toque** | ✅ |
| Monitor proactivo con **reloj simulado** | ✅ |
| **Recorrido inteligente**: video grabado o **en vivo desde el iPhone**, zona por QR, alertas con fotos | ✅ (visión en modo demo o con IA) |
| Registro de actividad **encadenado por hash** (detecta alteraciones) | ✅ |
| Panel web mobile-first + página de captura para celular | ✅ |
| 108 materiales del presupuesto (hormigones, fierro, perfiles de acero, pernos, EPP, sanitario, techumbre…), 12 proveedores, 14 partidas, 20 solicitudes, 10 cotizaciones, 5 OC, arriendos | ✅ |
| 31 tests automatizados | ✅ |

## 2. Instalación (5 minutos)

Requisitos: **Python 3.10 o superior**. No se necesita tarjeta gráfica.

```bash
cd faena-ai
python -m venv .venv
# Mac/Linux:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

pip install -r requirements.txt
python run.py --reset
```

Abre **http://localhost:8000**. Arriba debe aparecer la etiqueta amarilla **"Modo demo – sin IA"**.

## 3. Modo con IA real

```bash
cp .env.example .env      # en Windows: copy .env.example .env
```

Edita `.env`:

```ini
FAENA_MODO=ia
ANTHROPIC_API_KEY=tu_clave
FAENA_LLM_MODEL=claude-sonnet-5-5
# Visión real en los recorridos (opcional):
FAENA_VISION_PROVEEDOR=anthropic
FAENA_VISION_MODEL=claude-haiku-5-5
```

Reinicia con `python run.py`. La etiqueta pasa a verde: **"IA activa – …"**. En este modo el modelo decide qué herramientas usar y en qué orden; los cálculos siguen siendo de Python.

> Ensayen siempre en modo demo (sin costo). Usen la IA real para la presentación y para probar recorridos con fotos reales.

## Operación y demo

FAENA tiene dos entornos con bases de datos separadas:

| | Operación (`python run.py`) | Demo del pitch (`python run.py --demo --reset`) |
|---|---|---|
| Fecha | La de hoy (America/Santiago) | Simulada: lunes 14/12/2026, con botones +1 día / +3 días |
| Datos | La obra (presupuesto, proveedores, inventario, arriendos vigentes) **sin** solicitudes, OC, alertas ni actividad | La misma obra con historial de ejemplo y el guion A–F |
| Base | `datos/faena.db` (nunca se borra al arrancar) | `datos/faena_demo.db` (se recarga con `--reset`) |
| Chat del panel | Escribe la oficina (`FAENA_USUARIO_PANEL`); terreno escribe por WhatsApp | Se elige quién escribe para simular |
| Monitor | Revisa solo cada minuto; una vez al día toma la foto de la cámara y resuelve la plata parada por política | Al avanzar el reloj |

Para empezar la operación de cero (borra todo lo registrado): `python run.py --borrar-operacion` (pide escribir BORRAR).

## 4. Guion de demostración (5 minutos)

Después de `python run.py --demo --reset`, la fecha simulada es el **lunes 14/12/2026**.

### El demo principal (3 minutos): plata parada

1. **Problema.** El bloque naranjo del panel muestra la plata parada hoy: **$1.403.200** ($952.000 en arriendos sin uso,
   que suben **$88.000 por día**, y $451.200 en material quieto). La foto de la cámara de bodega marca en rojo lo que no se mueve.
2. **FAENA mira.** La cámara saca una foto al día; Python compara cada punto vigilado con la foto anterior
   (sin IA: lo que no cambia, no se usó). El cemento y el terciado se mueven a diario; el generador lleva 10 días quieto.
3. **FAENA actúa.** Botón **"💰 ¿Cuánta plata tenemos parada?"** (María, administradora):
   - Placa compactadora: fundaciones terminó el 20/11 y la cámara lo confirma → **retiro por política**, sin preguntar.
   - Generador: quieto 10 días pero tabiquería sigue abierta → **decisión de un toque** (no lo devuelve solo).
   - Alzaprimas y betonera de la losa B: solo lo dicen los documentos → pide confirmarlo con un toque o en el recorrido.
   - Lana mineral quieta y una solicitud que pide comprar más → **"usen primero lo de bodega"**.
4. **Verificar, no creer.** Botón **"F · Recorrido de ejemplo"**: el recorrido confirma alzaprimas y betonera y el retiro
   pasa a la política solo (la decisión pendiente se cierra por evidencia).
5. **Pasa el tiempo.** **"+1 día"**: la cámara saca la foto nueva, el monto sube y el monitor actúa sin que nadie pregunte.

### Lo que FAENA también hace (para la ronda de preguntas)

| # | Qué hacer | Qué muestra |
|---|---|---|
| A | Botón **"A · Pedido con stock parcial"** (Juan Pérez) | Reserva 20 sacos libres (60 están comprometidos con otras partidas), compra solo lo que falta al proveedor de menor costo total y emite la OC por política. Explica por qué descartó la opción de menor precio unitario. |
| B | Botón **"B · Pedido duplicado"** (Luis Rojas) | Detecta que el cemento ya está pedido para la misma partida y **no compra de nuevo**. |
| C | Botón **"C · Comparar cotizaciones"** | Compara 3 cotizaciones: la más barata por unidad llega tarde y se recomienda Aceros del Centro. Supera el umbral, así que queda una **decisión de un toque**. |
| D | **"D · Proveedor posterga OC-0004"** (pestaña Actividad) y luego **"+1 día"** o **"⏱ Revisar"** | El monitor detecta solo una alerta **Crítica** y propone un proveedor alternativo que llega a tiempo. Apruébalo en "Qué necesito de ti". |
| E | Botón **"E · Retiro a otra partida"** (Pedro Soto) | Bloquea la salida de cemento a una partida no autorizada y pide autorización para tomarlo de otra reserva. |
| F | **"F · Recorrido de ejemplo"** (pestaña Actividad), o sube un video propio o usa el modo en vivo | Detecta 120 alzaprimas y una betonera arrendadas de una losa terminada (al 14/12: 9 días y **$486.000** pagados sin uso, más $216.000 de la placa compactadora si aún no se pidió su retiro), **pide el retiro por política**, detecta además la placa compactadora ociosa en bodega y programa un conteo ciego por una diferencia de cemento. |
| — | **"🔒 Verificar registro"** | Demuestra que nadie alteró el registro de lo que hizo el agente. |

Frases útiles para el pitch:
- *"El agente trabaja; las personas solo deciden excepciones."*
- *"FAENA no depende de que alguien diga la verdad: cruza las fuentes."*

## 5. Recorrido inteligente

1. **Imprime los carteles QR** de `docs/carteles_zonas_QR.pdf` (BODEGA, BLOQUE-B-LOSA, BLOQUE-A, BLOQUE-C, ACOPIO-ARIDOS) y pégalos a la altura de la vista en cada zona. Para otras zonas:
   `python faena/recorrido/generar_qr_zonas.py MI-ZONA OTRA-ZONA --salida carteles/`
2. Al entrar a cada zona, apunta **1 segundo al cartel** y luego camina lento mostrando materiales y equipos.
   **¿Sin cartel?** Elige la zona en el panel antes de analizar el video, o tócala en la pantalla de `/captura`. Las fotos sin zona no se envían a la IA.

**Cuánto cuesta.** Cada recorrido y cada pregunta muestran su costo real en IA, y arriba del panel se ve el gasto del mes. Con Haiku 5.5, un recorrido de 10 zonas (8 fotos de 768 px por zona) cuesta del orden de US$0,01. Topes en `.env`: `FAENA_VISION_FOTOS_ZONA`, `FAENA_VISION_FOTOS_RECORRIDO` y `FAENA_IA_TOPE_MES_USD`.

**Video de ejemplo (sin grabar).** El botón **"F · Recorrido de ejemplo"** genera un video sintético con los carteles QR de BODEGA y BLOQUE-B-LOSA y lo analiza. También se puede generar el archivo para subirlo a mano: `python faena/recorrido/generar_video_demo.py --salida recorrido_demo.mp4`. Sirve para el modo demo de visión; con IA real graben un recorrido de verdad.

**Opción grabada (la más segura).** Graba con el iPhone y sube el video en el panel, en "Recorrido inteligente".
- En el iPhone: **Ajustes → Cámara → Formatos → "Más compatible"**, para que grabe en H.264.
- Si ya grabaste en HEVC: `ffmpeg -i video.mov -c:v libx264 video.mp4`

**Opción en vivo desde el iPhone.** Abre `/captura` en Safari. Cada 1,2 s se envía una foto, y cada vez que cambia el QR el agente analiza la zona anterior.
- **Safari exige HTTPS para usar la cámara.** Usa un túnel gratuito desde el computador donde corre FAENA:
  - `cloudflared tunnel --url http://localhost:8000`, o
  - `ngrok http 8000`
  y abre en el iPhone la dirección `https://…/captura` que te entregue.
- Si falla el wifi del lugar, usa la opción grabada.

> **Modo demo de visión:** sin clave de API, el módulo de visión devuelve **respuestas de ejemplo** por zona (rotulado "MODO DEMO" en pantalla). Sirve para mostrar el flujo. Con `FAENA_VISION_PROVEEDOR=anthropic` analiza las fotos de verdad.

## 6. Tests

```bash
python -m pytest -q
```

Cubren las fórmulas, la cámara de bodega y la plata parada, los escenarios A–F, el ciclo de tool calling con respuestas simuladas del modelo y la detección de alteraciones del registro.

## 7. Docker (opcional)

```bash
docker compose up --build
```

> El Dockerfile y el compose están escritos pero **no se probaron en el entorno de desarrollo** (no había acceso a internet para descargar la imagen base). La forma verificada de correr la app es la de la sección 2.

## 8. Estructura

```
faena-ai/
├─ run.py                  # inicia el servidor (--reset recarga la demo)
├─ faena/
│  ├─ dominio.py           # fórmulas puras (con tests)
│  ├─ herramientas.py      # 18 herramientas del agente + ejecución de decisiones
│  ├─ agente.py            # agente con IA (tool calling) y agente demo (reglas)
│  ├─ parser_demo.py       # intérprete de español chileno para el modo demo
│  ├─ monitor.py           # monitor proactivo, reloj simulado, escenario D
│  ├─ recorrido_svc.py     # recorrido grabado y en vivo → alertas y acciones
│  ├─ recorrido/           # extracción de cuadros, QR, visión, cruce con el sistema
│  ├─ eventos.py           # registro de actividad encadenado por hash
│  ├─ semilla.py           # datos sintéticos de la obra del Maule
│  ├─ db.py · config.py · app.py
├─ web/                    # panel (index.html) y captura en vivo (captura.html)
├─ tests/
└─ docs/                   # arquitectura, decisiones, prompt por fases, carteles QR
```

API principal: `POST /api/chat` · `GET /api/estado` · `GET /api/actividad` · `GET /api/alertas` · `GET|POST /api/decisiones` · `POST /api/reloj` · `POST /api/monitor` · `POST /api/recorrido` · `POST /api/vivo/iniciar` · `POST /api/vivo/{id}/cuadro` · `POST /api/vivo/{id}/terminar` · `GET /api/tabla/{solicitudes|inventario|ordenes|cotizaciones|proveedores|arriendos}` · `GET /api/auditoria`.

## 9. Limitaciones reales de la v0.1

- **El modo IA no se probó contra la API real** en el entorno de desarrollo, por falta de internet. El ciclo de tool calling está probado con respuestas simuladas. **Primera tarea del equipo:** poner la clave y repetir los escenarios A–E en modo IA.
- **El modelo de visión real no se probó con fotos de obra.** Graben un recorrido corto y midan qué tan bien reconoce sus materiales. Las cantidades son estimaciones y se confirman con conteo ciego.
- **El intérprete del modo demo** entiende los escenarios y frases parecidas; no reemplaza al LLM.
- **Respaldo de fotos en AWS S3**: las fotos de cámara y recorridos se suben solas a un bucket privado, con huella SHA-256 (ver `docs/respaldo_s3.md`). Apagado hasta poner bucket y claves en `.env`.
- **WhatsApp real** funciona con el sandbox de Twilio (ver `docs/whatsapp_twilio.md`), solo texto. Para producción hace falta un número de WhatsApp Business aprobado por Meta.
- **Correos a proveedores simulados:** los retiros y recordatorios se registran como enviados, pero no salen correos reales.
- **No hay login:** el usuario se elige en el selector y los permisos por rol están solo en el diseño de las decisiones.
- **La lectura de cotizaciones en PDF, el ruteo TSP y el importador inteligente** quedaron fuera (ver `docs/FAENA_AI_Prompt_por_fases.md`).
- **Una obra por base de datos:** el esquema está listo para varias, pero la v0.1 carga una sola.
- **Feriados:** solo los del período de la demo.

## 10. Próximos pasos

1. Probar el modo IA y la visión real.
2. Canal WhatsApp Business real y correo de proveedores.
3. Lectura de cotizaciones PDF y facturas o guías electrónicas del SII (XML) para el triple cruce.
4. Importador inteligente de los archivos que Estudios ya tiene.
5. LingBot-Map (con GPU) para ubicar objetos en 3D sin QR, y un detector entrenado con fotos de obras chilenas.
