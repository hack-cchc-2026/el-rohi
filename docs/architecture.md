# ROHI, Inteligencia Operacional Constructiva · Arquitectura actual y propuesta

Revisado el 20/12/2026 contra el código de `main` (commit `501a3c5`, PR 1 a 18) y contra la cuenta AWS del proyecto
(`861477414655`, región `us-east-2`) con consultas de solo lectura. Lo que no se pudo verificar no aparece como operativo.

| Archivo | Qué muestra |
|---|---|
| [`architecture/FAENA_AI_Arquitectura_Actual.png`](architecture/FAENA_AI_Arquitectura_Actual.png) | Lo implementado hoy, en versión simple: 8 pasos (3840 × 2160). El detalle de cada decisión está en el flujo de IA |
| [`architecture/FAENA_AI_Arquitectura_Propuesta.png`](architecture/FAENA_AI_Arquitectura_Propuesta.png) | Lo implementado, los servicios AWS consultados y la evolución propuesta (4480 × 2520) |
| [`architecture/FAENA_AI_Flujo_IA.png`](architecture/FAENA_AI_Flujo_IA.png) | Cada modelo, qué recibe, qué hace, qué entrega y a quién (3840 × 2160) |
| [`architecture/FAENA_AI_Arquitectura.svg`](architecture/FAENA_AI_Arquitectura.svg) | Versión vectorial de la arquitectura completa |
| [`architecture/FAENA_AI_Arquitectura.drawio`](architecture/FAENA_AI_Arquitectura.drawio) | Las tres vistas editables en diagrams.net, con las figuras oficiales `mxgraph.aws4` |
| [`architecture/generar_diagramas.py`](architecture/generar_diagramas.py) | Genera todo lo anterior: `python docs/architecture/generar_diagramas.py --png` |

Los íconos del SVG y los PNG son dibujos propios con la paleta de AWS; el `.drawio` usa los íconos oficiales que trae
diagrams.net. Para cambiar un diagrama se edita el generador y se vuelve a correr, así las tres vistas no se contradicen.

**Leyenda.** Línea continua azul marino: implementado y verificado. Borde naranjo: implementado, pendiente de
validación. Azul discontinuo: integración futura. Fondo gris punteado: fuera de AWS.

## 1. Dónde corre cada cosa

FAENA tiene dos rutas implementadas. Ninguna es una plataforma de captura: en las dos el jefe de terreno solo graba.

1. **Agente de recorrido (ruta principal, la del demo).** Corre en el **PC de la obra**, no en AWS: Starlette + uvicorn
   (`apps/plataforma`, el motor de FastAPI), OpenCV, Python y SQLite. Desde AWS usa solo **Amazon Bedrock** (Converse API)
   con el perfil `faena`. El celular entra por la wifi o por un Cloudflare Tunnel con código de acceso.
2. **FAENA Vision serverless (ruta paralela, Joaquín, PR 12).** Pila de CloudFormation `faena-corinto` desplegada en
   `us-east-2`: API Gateway HTTP, una Lambda, Step Functions, DynamoDB, S3 y Bedrock (Nova Lite, Qwen3 VL, Gemma 3).
   Está **desplegada y con ejecuciones correctas** (19/12/2026), pero su propio README dice que no está entrenada ni
   validada con conteos independientes, por eso va con borde naranjo.

```mermaid
flowchart LR
  subgraph T["Fuera de AWS · terreno"]
    TEL["iPhone · Safari<br/>/camara o /agente"]
    CEL["Celular · Vision web"]
    JT["Jefe de terreno<br/>revisa y cuenta a mano"]
  end
  subgraph PC["PC de la obra · fuera de AWS"]
    ACC["Wifi LAN o Cloudflare Tunnel"] --> PLA["FAENA Plataforma<br/>Starlette + uvicorn"]
    PLA --> DIS[("Disco local<br/>datos/agente_recorridos")]
    DIS --> OCV["OpenCV · preparar_fotogramas"]
    CSV[("4 CSV: partidas, gantt,<br/>materiales, material_partida")] --> VP["ver_plan"]
    MED["Python · mediana"] --> CON["Python · consolidar"] --> INF["Informe por partida"] --> DASH["Dashboard /agente"]
    VP --> INF
    EV[("SQLite · eventos con hash")]
    GAS["Tope de gasto"]
  end
  subgraph AWS["AWS Cloud · us-east-2"]
    subgraph BR["Amazon Bedrock · Converse"]
      PLN["Nova Pro · planificador"]
      VIS["Nova Pro · visión"]
      QW["Qwen3 VL · segunda opinión ciega"]
      QC["Qwen3 VL · conteo razonado y cajas"]
    end
    subgraph SV["Vision serverless · faena-corinto"]
      API["API Gateway"] --> LA["Lambda"] --> SF["Step Functions"] --> LB["Lambda análisis"]
      LA --> DDB[("DynamoDB")]
      LA --> S3[("S3")]
      LB --> S3
      LB --> NL["Nova Lite"] & QV["Qwen3 VL"] & GM["Gemma 3 27B"]
    end
  end
  TEL --> ACC
  PLA --> PLN
  OCV --> VIS
  PLN --> VIS --> QW --> QC --> MED
  DASH --> JT
  CEL <--> API
  classDef pend stroke:#E8730C,stroke-width:3px
  class SV,QC,MED pend
```

## 2. Servicios AWS: qué se usa y qué no

Consultado el 20/12/2026 con `aws --profile faena --region us-east-2` (solo lectura).

| Servicio | ¿Se usa? | Evidencia |
|---|---|---|
| Amazon Bedrock (Converse) | Sí | Métricas de CloudWatch del 12 al 20/12: `us.amazon.nova-pro-v1:0` 267 llamadas, `qwen.qwen3-vl-235b-a22b` 250, `amazon.nova-lite-v1:0` 87, `google.gemma-3-27b-it` 78 |
| AWS Lambda | Sí | `faena-vision-demo`, python3.12 |
| AWS Step Functions | Sí | `faena-vision-demo`; últimas 8 ejecuciones SUCCEEDED el 19/12 |
| Amazon API Gateway | Sí | API HTTP `faena-vision-demo` |
| Amazon DynamoDB | Sí | Tabla `faena-corinto-Quota-…` |
| Amazon S3 | Sí, solo la ruta serverless | Bucket `faena-ai-dev-media-jga-2026` (prefijo `demo-aws/`). El respaldo de la plataforma (`faena/nube.py`) está programado pero apagado: no hay `FAENA_S3_BUCKET` en `.env` |
| CloudWatch Logs, CloudFormation, IAM | Sí | Pila `faena-corinto`, logs de la Lambda por 7 días |
| Bedrock Agents y Bedrock Flows | No | `list-agents` y `list-flows` vacíos. El planificador es un ciclo propio en `agente_recorrido.py` |
| Bedrock AgentCore | No | Sin runtimes |
| Amazon EC2 (GPU) | No | Sin instancias en us-east-2 (en otras regiones la política de la organización no deja consultar) |
| Amazon Rekognition | No | Sin proyectos; descartado (PR 14): pide cientos de recuadros a mano y cuesta ~US$ 4 por hora encendido |
| Amazon SageMaker | No | Sin endpoints |
| Claude en Bedrock | No | Hubo pocas llamadas de prueba y casi todas con error de cliente: falta habilitar el acceso |
| Nova 2 Lite, Mistral Large 3 | No en el flujo | Solo se usaron en la evaluación de modelos |
| SAM, Grounding DINO, YOLO, CLIP | No en el flujo | Existen en `apps/vision` para uso local sin costo; el agente no los llama |
| LingBot-Map | No | Etapa siguiente (`docs/plataforma/decisiones.md`) |

## 3. Ruta principal: el agente de recorrido

El LLM **planifica**; las herramientas hacen el trabajo y **Python calcula**. Si se quita el planificador, el modo
`secuencia` corre las mismas herramientas en orden fijo y queda rotulado.

| # | Paso | Quién | Recibe | Entrega |
|---|---|---|---|---|
| 1–2 | Subir el video | iPhone → FAENA Plataforma | video (hasta 2 GB) y fecha | `AR-xxxx` y la carpeta del recorrido |
| 7 | Planificar | **Amazon Nova Pro** `us.amazon.nova-pro-v1:0` | fecha, video y la salida de cada herramienta | qué herramienta usar y la explicación final (3 a 6 frases) |
| 5–6 | `ver_plan` | Python sobre los 4 CSV | fecha | partidas activas de la semana, materiales esperados y lo comprado por OC |
| 4 | `preparar_fotogramas` | OpenCV | video | 1 foto cada 0,5–30 s, máx. 300, lado 1280 px |
| 8 | `analizar_fotogramas` | **Amazon Nova Pro** (visión) | 1 foto + vocabulario cerrado | JSON forzado: familia, cantidad, confianza y evidencia |
| 9 | `verificar_material` | **Qwen3 VL 235B A22B** `qwen.qwen3-vl-235b-a22b` | la misma foto, sin decirle qué se busca | su propia lista; confirma si ve la familia con confianza ≥ 0,5 |
| 10–11 | Conteo | **Qwen3 VL** dos veces más | foto y familia confirmada | conteo razonado (filas × columnas × capas) y una caja por unidad |
| 12 | `conteo_consenso` | Python | hasta 4 conteos (Nova, Qwen ciega, razonado, cajas) | mediana; dudoso si hay menos de 2 o el mayor supera 1,5 veces al menor |
| 13 | `consolidar` | Python | todas las fotos analizadas | por familia, la mejor vista única: no suma tomas repetidas |
| 14 | `informe_final` | Python | plan + consolidado | Está · Revisar · No observado, y lo no planificado |
| 15–16 | Mostrar y validar | Dashboard `/agente` → jefe de terreno | resultado | revisa lo marcado «Revisar» y cuenta a mano lo aproximado |

```mermaid
flowchart LR
  PLN["Nova Pro · planificador<br/>tool use, temperatura 0, máx. 30 pasos"]
  PLN -.->|decide| F["OpenCV · fotos"]
  F --> V["Nova Pro · visión<br/>vocabulario cerrado"]
  V --> D1{"¿Dudoso?<br/>conf. < 0,7 o una sola foto"}
  D1 -->|No| C["consolidar<br/>mejor vista única"]
  D1 -->|Sí| Q["Qwen3 VL · ciega"]
  Q --> D2{"¿Lo ve sin pista?<br/>conf. ≥ 0,5"}
  D2 -->|No| X["se descarta en esa foto"]
  D2 -->|Sí| P1["conteo de Nova Pro"] & P2["conteo de Qwen ciega"] & P3["Qwen · razonado"] & P4["Qwen · cajas"]
  P1 & P2 & P3 & P4 --> M["Python · mediana"]
  M --> D3{"¿Coinciden?<br/>≥ 2 conteos y máx. ≤ 1,5 × mín."}
  D3 -->|Sí| C
  D3 -->|No| A["«aproximada, contar a mano»"] --> C
  C --> I["informe por partida<br/>cruce con Gantt y OC"]
  I -->|faltan segundas opiniones| PLN
  I --> DB["Dashboard /agente"] --> J["Jefe de terreno"]
```

Controles que ya están en el código:

- **Nunca inventa**: vocabulario cerrado, salida con esquema y `validar_observacion`; «No observado» no significa que falte.
- **Segunda opinión ciega**: preguntar «¿hay X?» hace que el modelo diga que sí, por eso Qwen no sabe qué se busca.
- **Autocorrección**: la primera vez que se pide el informe, si hay materiales esperados vistos sin verificar, la
  herramienta los devuelve y el agente tiene que verificarlos antes de cerrar.
- **Registro auditable**: cada herramienta queda en `eventos` (SQLite, solo agregar, encadenado por hash).
- **Gasto**: `Gasto.antes()` corta antes de cada llamada si se llega a US$ 3 por recorrido o al tope mensual (US$ 20).
- **Medición**: 24 fotos contadas a mano (`datos/dataset_recorrido`): sacos ±25% en 11 de 13 fotos con la mediana
  (8 de 13 con un solo conteo). La regla se ajustó con esas mismas fotos, por eso los pasos 10–12 van con borde naranjo.
- **Validación humana**: en esta ruta no hay corrección en pantalla; la persona revisa y cuenta en terreno.

## 4. Ruta paralela: FAENA Vision serverless

Código en `apps/vision/aws` (plantilla `demo.yml`, Lambda `servicio.py` y `analizar.py`).

| Letra | Componente | Responsabilidad |
|---|---|---|
| A | API Gateway HTTP | Recibe cargas en partes de 4 MB con un token de acceso compartido |
| B | Lambda `faena-vision-demo` | API: guarda partes en S3, reserva cupo en DynamoDB e inicia Step Functions |
| C | Step Functions `faena-vision-demo` | Una tarea: Analizar; si falla, MarcarError y Fallo. Sin reintentos |
| D | DynamoDB | Cupo de 30 arranques por despliegue y correcciones manuales |
| E | S3 | Partes originales, vistas, traza y resultado bajo `demo-aws/data/<id>/` |
| F | Lambda (análisis) | FFmpeg a 3 fps y 640 px, recortes, hasta 20 zonas por trabajo |
| G | **Amazon Nova Lite** `amazon.nova-lite-v1:0` | En video elige segundos candidatos (hasta 5 vistas); en foto agrega clases; contrasta mitades de bidones |
| H | **Qwen3 VL 235B** `qwen.qwen3-vl-235b-a22b` | Zonas de acopio con cajas y cantidad inicial; en cada recorte, centros de las unidades |
| I | **Gemma 3 27B** `google.gemma-3-27b-it` | Clase y cantidad independiente por recorte |

Decisión: si la clase concuerda y la cantidad de Gemma es igual a las marcas de Qwen (y a la inicial, si hay), la
cantidad queda **provisional**; si no, queda nula para **revisar**. Una persona corrige en Vision web y la corrección
se guarda en DynamoDB.

```mermaid
flowchart LR
  CEL["Celular · Vision web"] <--> API["API Gateway"] --> L["Lambda · API"] --> SF["Step Functions"] --> LA["Lambda · análisis"]
  L --> S3[("S3")] & DDB[("DynamoDB")]
  LA --> FF["FFmpeg 3 fps"] --> NL["Nova Lite · escenas"] --> QZ["Qwen3 VL · zonas"] --> R["recortes ≤ 20"]
  R --> G["Gemma 3 · clase y cantidad"] & QM["Qwen3 VL · marcas"] & NB["Nova Lite · dos mitades"]
  G & QM & NB --> D{"¿Concuerdan?"}
  D -->|Sí| OK["cantidad provisional"] --> S3
  D -->|No| NO["cantidad nula · revisar"] --> S3
```

## 5. Evolución propuesta (no operativa)

Nada de esto está desplegado. Se dibuja sin conexiones porque todavía no existen.

| Propuesta | Estado hoy | Se conectaría con |
|---|---|---|
| Amazon S3 · respaldo de evidencia con SHA-256 | Código listo (`faena/nube.py`), apagado | Disco local y monitor de la plataforma |
| Last Planner (restricciones y compromisos) | Por definir con Fernando; hoy solo el plan semanal de la Gantt | `ver_plan` |
| Claude en Amazon Bedrock | Sin habilitar en la cuenta | Planificador o segunda opinión |
| Amazon Bedrock Flows | Borrador en el PR 15 (sin desplegar) | Detector y verificador de la ruta serverless |
| Agentes especializados | Idea del PR 15 | Revisión de discrepancias con OC y Gantt, solo lectura |
| Amazon EC2 GPU · LingBot-Map | Etapa siguiente | Ubicar acopios en 3D sin QR, salida en S3 |
| Detector entrenado | Falta el set de prueba ciego | Conteos humanos de Dataset Studio |
| WhatsApp Business y nota de voz | Código con Twilio sandbox, fuera del demo | Canal de terreno (`ChannelAdapter`) |
| Unir las dos rutas | PR 15, plan incremental | Un solo dashboard con evidencia y correcciones |

## 6. Diferencias con la versión anterior del diagrama

- El flujo principal no pasa por API Gateway, Lambda ni Step Functions: corre en el PC y solo llama a Bedrock.
- **Nova Pro** (no Nova Lite) identifica y planifica; **Qwen3 VL** es la segunda opinión ciega y cuenta; Gemma 3 y
  Nova Lite quedan solo en la ruta serverless.
- El conteo es por **consenso de hasta 4 estimaciones con mediana en Python**, no un contraste en Lambda.
- Rekognition se descartó; Bedrock Flows, agentes administrados y EC2 GPU siguen siendo propuestas.
