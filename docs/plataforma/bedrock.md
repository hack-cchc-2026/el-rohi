# Visión del recorrido con Amazon Bedrock

FAENA puede analizar las fotos del recorrido con un modelo de Amazon Bedrock en vez de la API de Anthropic. Todo lo demás queda igual: zonas por QR, cruce con lo esperado, alertas, acciones por política y gasto por recorrido.

## Activarlo

En `.env`:

```
FAENA_VISION_PROVEEDOR=bedrock
FAENA_BEDROCK_REGION=us-east-2
FAENA_BEDROCK_MODEL=amazon.nova-lite-v1:0
```

Credenciales, en este orden:
1. `AWS_ACCESS_KEY_ID` y `AWS_SECRET_ACCESS_KEY` del mismo `.env` (las del respaldo S3), si el usuario IAM tiene además el permiso de Bedrock.
2. Si están vacías, el perfil de AWS CLI: agrega `AWS_PROFILE=tu-perfil` en `.env` y deja la sesión iniciada con `aws login --profile tu-perfil`.

Política mínima para el usuario IAM de FAENA (además de `s3:PutObject` sobre el bucket):

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["bedrock:InvokeModel"],
    "Resource": "arn:aws:bedrock:us-east-2::foundation-model/amazon.nova-lite-v1:0"
  }]
}
```

Reinicia FAENA. Arriba en el panel debe decir **"Visión: Amazon Bedrock · amazon.nova-lite-v1:0"**.

## Usar el bucket del proyecto AWS

Para que las fotos queden en el mismo bucket que usa FAENA Vision:

```
FAENA_S3_BUCKET=nombre-de-tu-bucket
FAENA_S3_REGION=us-east-2
FAENA_S3_PREFIJO=raw/empresa-001/obra-001
```

Las fotos quedan en `raw/empresa-001/obra-001/<entorno>/<camara|recorrido>/<fecha>/<ref>/archivo.jpg`.

## Probar sin el panel

```
python faena/recorrido/recorrido.py --video recorrido.mp4 --esperado esperado.json --proveedor bedrock --salida salida/
```

## Costo y límites

- Nova Lite cobra del orden de US$0,06 por millón de tokens de entrada y US$0,24 por millón de salida (precio de lista referencial; confírmalo en la consola). Un recorrido de 10 zonas con 8 fotos por zona cuesta menos de $5 CLP.
- El gasto queda registrado por recorrido igual que con Claude y respeta `FAENA_IA_TOPE_MES_USD`.
- En la prueba del equipo, Nova Lite reconoció bien qué materiales hay, pero contó mal los apilados. Para contar unidades conviene Claude (`anthropic`) o el contador especializado de FAENA Vision.
