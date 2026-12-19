# Respaldo de fotos en Amazon S3

FAENA respalda en un bucket de S3 toda la evidencia fotográfica que genera:

| Tipo | Origen | Ubicación en el bucket |
|---|---|---|
| `camara` | La foto diaria de cada cámara de bodega | `obra/operacion/camara/2026-12-19/CAM-BODEGA/2026-12-19.jpg` |
| `recorrido` | Las fotos de evidencia de cada recorrido | `obra/operacion/recorrido/2026-12-19/REC-…/BODEGA_00_t0003.0s.jpg` |

- **Cuándo se sube:** el monitor revisa la cola cada minuto y sube lo pendiente.
- **Sin internet:** la foto queda pendiente y se reintenta. Después de 5 fallos queda marcada con error.
- **Copia local:** se mantiene siempre. FAENA nunca depende de S3 para funcionar.
- **Integridad:** cada objeto lleva en sus metadatos la huella SHA-256 de la foto, la fecha, la cámara o el recorrido y el entorno. Así se puede comprobar después que la evidencia no se modificó.
- **Registro:** cada subida queda en el registro de actividad (`respaldar_fotos_nube`).
- **Cifrado:** los objetos se guardan cifrados en S3 (SSE-S3, AES-256).
- **Estado:** se ve en el panel, en "El agente → Monitoreando".

## Configuración (una vez)

1. **Crear el bucket.** En la consola de AWS, entra a S3 y toca *Create bucket*.
   - Nombre: por ejemplo `faena-evidencia-<empresa>`.
   - Región: `sa-east-1` (São Paulo), la más cercana a Chile.
   - Deja activado **Block all public access**. El bucket tiene que ser privado: las fotos pueden mostrar a trabajadores.
2. **Crear un usuario solo para FAENA.** En IAM, entra a *Users → Create user* (por ejemplo `faena-subida-fotos`), sin acceso a la consola.
   - Adjúntale esta política, que solo le permite subir fotos a ese bucket:
     ```json
     {
       "Version": "2012-10-17",
       "Statement": [{
         "Effect": "Allow",
         "Action": "s3:PutObject",
         "Resource": "arn:aws:s3:::NOMBRE-DEL-BUCKET/*"
       }]
     }
     ```
3. **Crear sus claves.** En el usuario, entra a *Security credentials → Create access key → Application running outside AWS*.
4. **Escribir en `.env`.** Lo hace la persona responsable, nunca en un chat ni en el código:
   ```
   FAENA_S3_BUCKET=nombre-del-bucket
   FAENA_S3_REGION=sa-east-1
   AWS_ACCESS_KEY_ID=...
   AWS_SECRET_ACCESS_KEY=...
   ```
   `FAENA_S3_PREFIJO` es opcional. Por defecto se usa el nombre de la obra.
5. **Reiniciar FAENA.** En el primer minuto sube las fotos que ya existían.

**Qué no puede hacer el usuario de FAENA:** con ese permiso no puede leer, borrar ni sobrescribir el resto del bucket. Para que tampoco pueda sobrescribir una foto ya subida, activa **Versioning** en el bucket; si es para auditoría, también **Object Lock**.
