# Conectar WhatsApp real (sandbox de Twilio)

Con esto, las personas de la obra le escriben a FAENA desde su propio WhatsApp y el agente les responde ahí mismo.
Los mensajes aparecen además en vivo en el chat del panel, marcados con 📱.

## 1. Cuenta y sandbox de Twilio (una vez, ~10 min)
1. Crea una cuenta gratuita en twilio.com.
2. En la consola: **Messaging → Try it out → Send a WhatsApp message**.
3. Anota el **número del sandbox** (normalmente `+1 415 523 8886`) y la **palabra clave** (`join algo-algo`).
4. Cada persona que va a escribir manda por WhatsApp `join algo-algo` a ese número. El sandbox solo acepta números que se unieron así (y la unión vence a las 72 h: si deja de responder, se vuelve a mandar el `join`).

## 2. Claves en `.env` (escríbelas tú; no las pegues en ningún chat)
Copia `.env.example` como `.env` y completa:

```ini
TWILIO_ACCOUNT_SID=AC...                    # Consola de Twilio → Account Info
TWILIO_AUTH_TOKEN=...                       # Consola de Twilio → Account Info (botón "show")
TWILIO_WHATSAPP_FROM=whatsapp:+14155238886  # el número del sandbox
FAENA_URL_PUBLICA=https://xxxx.trycloudflare.com   # la dirección del túnel, sin barra final
```

## 3. Los contactos de la obra
Crea `datos/contactos_whatsapp.json` (la carpeta `datos/` no se sube al repositorio). Formato en
`docs/contactos_whatsapp.ejemplo.json`:

```json
[
  { "telefono": "+56 9 1234 5678", "nombre": "Fernando", "rol": "jefe_terreno", "partida_habitual": "P-11" }
]
```

Roles válidos: `jefe_terreno`, `bodeguero`, `administradora_obra`, `profesional_terreno`, `adquisiciones`.
`partida_habitual` es opcional: si la persona no dice la partida, FAENA usa esa.
Un número que no está en el archivo recibe un aviso y **no puede hacer pedidos**.

## 4. Levantar y conectar
1. `python run.py` (o `python run.py --reset` para partir con la demo limpia; los contactos se vuelven a cargar solos).
2. Túnel: `& "C:\Program Files (x86)\cloudflared\cloudflared.exe" tunnel --url http://localhost:8000`
3. En Twilio, en la página del sandbox → **Sandbox settings** → **When a message comes in**:
   `https://xxxx.trycloudflare.com/api/whatsapp/twilio` · método **POST** · Guardar.
4. Si la dirección del túnel cambia, actualiza ese campo en Twilio **y** `FAENA_URL_PUBLICA` en `.env`, y reinicia FAENA.

## 5. Probar
Escribe al número del sandbox, por ejemplo:
*"necesito 10 perfiles cuadrados de 100x100x3 pal viernes pa la estructura del bloque C"*.

Comprobación rápida: `http://localhost:8000/api/canal/estado` debe mostrar `whatsapp_configurado: true` y tus contactos.

## Seguridad y límites
- Cada mensaje entrante se valida con la **firma de Twilio** (`X-Twilio-Signature`); sin firma válida, FAENA lo rechaza.
- Por ahora FAENA lee solo **texto** por WhatsApp (no notas de voz ni fotos).
- Las aprobaciones de un toque siguen en el panel.
- El sandbox es para pruebas; para producción se usa un número de WhatsApp Business aprobado por Meta (mismo código, otro número).
