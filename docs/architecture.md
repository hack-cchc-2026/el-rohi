# FAENA Vision · Arquitectura de Corinto, lote 2

Referencia de código [main 1313d3c](https://github.com/Joaking24/rohi-privado/tree/1313d3c). Región seleccionada para el diseño `us-east-2` (Ohio). El inventario describe el repositorio y la demo previamente comprobada. No constituye una auditoría en vivo de AWS, sus permisos, cuotas ni facturación.

**Verde** indica implementación existente. **Naranja** indica trabajo pendiente. **Azul** indica integración opcional propuesta. Las líneas discontinuas muestran dependencias aún sin conectar. La demo puede continuar con Lambda y Step Functions mientras se evalúa cada extensión.

## 1. Arquitectura AWS

```mermaid
flowchart LR
  subgraph Web["Captura y revisión"]
    UI["Dashboard Vision · cámara e historial"]
    EXT["Dashboard Plataforma · aplicación separada"]
    ST["Dataset Studio · validación humana"]
  end
  subgraph OH["AWS · Ohio"]
    API["API Gateway HTTP"]
    L["Lambda App · API y análisis"]
    SF["Step Functions · Flow"]
    DB[("DynamoDB · Quota")]
    S[("S3 privado · bucket existente")]
    BR["Bedrock Runtime · Converse"]
    CW["CloudWatch Logs"]
    BF["Bedrock Flows · contraste"]
    AG["Agentes especializados"]
    GPU["EC2 GPU · LingBot-Map"]
    AD["Adaptadores y control de trabajos"]
  end
  CSV["Cuatro CSV empaquetados"]
  REF["Referencias revisadas por material"]
  UI <-->|HTTPS| API
  API <--> L
  L <-->|partes, vistas y resultados| S
  L <-->|estado, cupo y ediciones| DB
  L -->|StartExecution con id| SF
  SF -->|misma función| L
  L <-->|imagen o video y JSON| BR
  L --> CW
  CSV --> L
  ST -.-> REF
  REF -.-> AD
  EXT -.-> API
  SF -.-> AD
  AD -.-> BF
  BF -.-> BR
  AD -.-> AG
  AD -.-> GPU
  GPU -.-> S
  classDef hecho fill:#d6f5e9,stroke:#007267,color:#102638
  classDef falta fill:#ffebd6,stroke:#b65300,color:#102638
  classDef idea fill:#deebff,stroke:#3056aa,color:#102638
  class UI,EXT,ST,API,L,SF,DB,S,BR,CW,CSV hecho
  class REF,AD falta
  class AG,BF,GPU idea
```

### Responsabilidades y contratos

| Componente y estado | Entrada y dependencia | Salida y responsabilidad |
|---|---|---|
| [Vision](../apps/vision/plataforma.html) y [transporte](../apps/vision/aws/sw.js) · existente | Enlace privado, navegador HTTPS y foto o video | Divide en partes de 4 MB, consulta estado cada 3 s y muestra historial, zonas, marcas y plan. Fotos hasta 32 MB, videos hasta 350 MB. |
| [API y Lambda](../apps/vision/aws/servicio.py) · existentes | API HTTP, credencial de sesión, rol de ejecución | Valida acceso, recibe begin/chunk/start, devuelve id, atiende status/job/frame/piezas/edit/plan. La misma función distingue eventos HTTP y tareas. |
| S3 · externo a la pila, existente | Bucket privado indicado por Bucket y permisos IAM | Bajo `demo-aws/data/<id>/` guarda part/índice, vistas JPEG y result. El paquete de código se referencia por CodeKey. Eliminar la pila no limpia el bucket. |
| DynamoDB · existente | Clave id, contador limit y ediciones manuales | Guarda upload → running → done/error y correcciones. El tope de 30 arranques por tabla incluye fallos y no garantiza un gasto en dólares. Exportar antes de sustituir la tabla. |
| [Step Functions](../apps/vision/aws/demo.yml) · existente | StartExecution con id y rol Runner | Analizar invoca App y devuelve id y número de vistas. Catch conserva el error, MarcarError actualiza DynamoDB y Fallo termina. Sin reintentos del flujo. |
| IAM y CloudWatch · existentes | Roles Role y Runner, permiso de API, eventos Lambda | Restringen ejecución y modelos. Logs durante siete días. Evitar credenciales, imágenes y tokens de tarea en trazas. |
| [Plan de obra](../apps/vision/aws/partidas.py) · existente | Fecha, modo semanal, resultado y [materiales, partidas, material_partida y gantt](../datos/README.md) | Cruza 41 materiales con partidas activas. La cantidad de OC es el agregado del lote, no una recepción ni una cuota semanal. Preserva correcciones. Cemento y mortero requieren revisar etiqueta. |
| [Plataforma](../apps/plataforma/web/index.html) y [Studio](../apps/studio/web/index.html) · código existente separado | Recorridos y etiquetas humanas | La pila de Vision no publica estas aplicaciones. Empaqueta lógica de obra compartida. Falta conectar el dashboard y referencias aprobadas. Mantener IMG-00016 excluida hasta revisión. |

El límite de Lambda es 840 s. El navegador consulta hasta 300 veces. Una carga interrumpida, un fallo entre reservar cupo e iniciar la ejecución o el cierre de pestaña requieren consultar estado antes de repetir. El acceso de demo es compartido. Faltan aislamiento por usuario y recuperación de trabajos estancados.

## 2. Flujo interno de análisis con Amazon Bedrock

El diagrama refleja llamadas observables en [analizar.py](../apps/vision/aws/analizar.py). Lambda decide el orden, recorta imágenes y comprueba las respuestas. Las cajas de Bedrock representan modelos gestionados, no recursos creados por CloudFormation.

```mermaid
flowchart TD
  I["Partes S3 → Lambda"] --> T{"¿Video?"}
  T -->|Sí| V["FFmpeg · copia sin audio a 3 fps"]
  V --> N["Nova Lite · segundos candidatos"]
  N --> F["Hasta 5 vistas originales con muestreo temporal"]
  T -->|Foto| P["JPEG normalizado"]
  P --> A["Nova Lite · clases adicionales"]
  P --> Q["Qwen3 VL · zonas y cantidad inicial"]
  F --> Q
  Q --> Z["Lambda · filtrar cajas y recortar"]
  A --> Z
  Z -->|Más de 20 zonas| E["Error · dividir recorrido"]
  Z -->|Por zona| G["Gemma 3 · clase y cantidad independiente"]
  Z --> M["Qwen3 VL · centros visibles"]
  Z -->|Bidón ancho| B["Nova Lite · dos zonas"]
  G --> C{"¿Concuerdan clase y conteo?"}
  M --> C
  B --> C
  C -->|Sí| Y["Cantidad provisional y marcas"]
  C -->|No| R["Cantidad nula · revisar"]
  Y --> O["S3 · vistas, traza y resultado"]
  R --> O
  O --> D["Dashboard · evidencia y corrección"]
  D --> H["Plan bajo demanda · consolidar por fecha"]
  X["Referencias validadas pendientes"] -.-> W["Bedrock Flow opcional · detector y verificador"]
  W -.-> Z
  H -.-> J["Agente opcional · explicar diferencias"]
  classDef hecho fill:#d6f5e9,stroke:#007267,color:#102638
  classDef falta fill:#ffebd6,stroke:#b65300,color:#102638
  classDef idea fill:#deebff,stroke:#3056aa,color:#102638
  class I,T,V,N,F,P,A,Q,Z,E,G,M,B,C,Y,R,O,D,H hecho
  class X falta
  class W,J idea
```

- **Amazon Nova Lite** `amazon.nova-lite-v1:0` recibe bytes MP4 de hasta 15 minutos de recorrido preparado o JPEG. En foto añade categorías ausentes sin imponer un conteo. En video selecciona momentos, por lo que puede omitir objetos breves.
- **Qwen3 VL** `qwen.qwen3-vl-235b-a22b` entrega cajas normalizadas y, en otra consulta, centros por recorte. **Gemma 3** `google.gemma-3-27b-it` contrasta tipo y número. Se descartan puntos fuera de imagen o demasiado cercanos.
- El acuerdo ordinario requiere clase compatible, 1–80 marcas, cantidad Gemma igual a las marcas y coincidencia con la inicial si existe. Para bidones anchos, si faltan ambas cantidades, se permite acuerdo de clase y de ambas mitades con sus marcas. Hormigón, malla, áridos y base estabilizada quedan fuera del conteo automático de piezas.
- Las marcas son centros, no máscaras. Una zona no equivale a una unidad. Fierro por paquete, sacos y tablas por unidad visible. Sin conversión automática a kg o m³. El informe evita sumar vistas repetidas, pero el identificador de zona no prueba identidad física entre tomas. Sin evidencia no se declara stock cero.
- [Agente de Plataforma](../apps/plataforma/faena/agente_recorrido.py) y [evaluaciones](../apps/vision/EVALUACION_BEDROCK.md) son rutas separadas. No hay un agente administrado ni entrenamiento automático en la pila de Vision.

## 3. Plantillas para inspección sin despliegue

| Vista | Archivo | Alcance |
|---|---|---|
| CloudFormation actual | [demo.yml](../apps/vision/aws/demo.yml) | Fuente de verdad de API, roles, Lambda, tabla, logs y máquina. S3 es parámetro externo. |
| Workflow Studio actual | [actual.asl.json](architecture/actual.asl.json) | Misma Definition de Flow. Sustituye App.Arn por un ARN ficticio. |
| CloudFormation propuesta | [propuesta.cfn.json](architecture/propuesta.cfn.json) | Pila adicional independiente. Máquina Standard, borrador de Bedrock Flow y LaunchTemplate privado sin instancia. |
| Workflow Studio propuesto | [propuesto.asl.json](architecture/propuesto.asl.json) | Flujo futuro con rama 3D opcional, espera de callback y ruta de error. Los ARN con doce ceros son marcadores. |

1. En AWS Settings → Proyectos → Información adicional confirma Ohio. En CloudFormation abre Infrastructure Composer y abre como archivo local **una plantilla a la vez**. Revisa el lienzo y el código. Los recursos externos referenciados por parámetros no se dibujan como recursos administrados. No crear pila ni sincronizar.
2. En Step Functions abre Workflow Studio en modo de diseño de una máquina Standard. Pega el JSON ASL completo en **Code** y cambia a **Design**. Compara ambas definiciones en borradores separados. Sal sin guardar, crear ni ejecutar. No pegar la plantilla CloudFormation en el editor ASL.
3. Las llamadas internas de Lambda aparecen en el segundo Mermaid. Workflow Studio muestra tareas de Step Functions. Ver [Workflow Studio](https://docs.aws.amazon.com/step-functions/latest/dg/workflow-studio.html) y [AWS::Bedrock::Flow](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-bedrock-flow.html).

### Dependencias pendientes de la propuesta

La propuesta no está lista para ejecutar. Ninguno de los siguientes adaptadores está incluido en la Lambda actual.

- **PrepararArn** valida id, fecha y permisos. Devuelve un objeto con id, video booleano, usar3D por defecto falso y claves privadas S3. Cada tarea conserva esos campos. Pasar referencias, nunca archivos en el estado.
- **AdaptadorFlowArn** requiere versión y alias publicados del flujo y permiso de invocación limitado al alias. Invoca el nodo Entrada y recoge Salida. **DetectorArn** procesa el objeto del nodo, consulta Nova/Qwen y guarda zonas. **VerificadorArn** lee recortes, obtiene marcas y contraste de Gemma y devuelve referencias de evidencia. Ambos necesitan interpretar el evento de Bedrock Flow y responder con un objeto. **RolFlujoArn** debe permitir a Bedrock invocar solo esas dos funciones. El borrador no publica alias.
- **SolicitarGPUArn** recibe trabajo y token de callback solo para video con 3D solicitado. Debe asignar un único trabajo idempotente a EC2 con LingBot-Map, proteger el token y comunicar éxito o fallo antes de 3600 s. Entrada de vistas ordenadas desde S3 y salida prevista de poses y mapa referenciado en S3 bajo `$.mapa`. Falta validar licencia, VRAM, AMI con pesos, cupo regional, subred sin IP pública, conectividad privada, perfil IAM, apagado en éxito, fallo y expiración. Un timeout por sí solo no detiene EC2. El mapa no certifica cantidades ocultas.
- **ConsolidarArn** vincula evidencia y partidas, usando poses si existen. **PublicarArn** escribe resultado compatible y estado final. **MarcarErrorArn** registra el fallo por id. **RolEstadosArn** permite a Step Functions invocar únicamente los adaptadores. Faltan permisos de callback para el emisor y permisos mínimos por prefijo, tabla y modelo para cada función.
- **Agentes especializados** quedan fuera de la plantilla hasta evaluar beneficio. Un agente de revisión puede pedir evidencia adicional por discrepancia. Otro puede explicar diferencias con OC y Gantt usando herramientas de solo lectura. Ambos devuelven justificación y referencias al revisor. Sin permisos de modificar stock, validar conteos ni crear compras.

## 4. Plan incremental

| Orden | Entrega | Criterio de avance |
|---|---|---|
| 0 · Documentación | Revisar diagramas, ASL y permisos en GitHub | Acordar alcance, presupuesto y responsables antes de crear recursos. |
| 1 · Confiabilidad | Correlacionar id de carga, ejecución y resultado. Recuperar trabajos interrumpidos y aislar sesiones. | Una foto y un video de prueba llegan a done o error trazable. Repetir la solicitud no duplica el trabajo. |
| 2 · Evidencia | Separar referencias aprobadas de un conjunto de prueba ciego por recorrido. Priorizar ladrillo, cemento, malla ACMA, perfiles, hormigón y paneles. | Medir por clase falsos positivos, error absoluto por unidad, duplicados, abstenciones, latencia y costo por recorrido. Separar presencia de conteo. |
| 3 · Dashboard | Integrar lectura de informe y correcciones por id, fecha y semana con el dashboard existente. | Cada cantidad enlaza evidencia. Los casos ambiguos mantienen cantidad nula y las OC conservan su unidad. |
| 4 · Experimento Flows | Probar adaptadores en paralelo a la referencia con los mismos casos autorizados. | Mantener el flujo actual si la alternativa no mejora precisión o trazabilidad dentro del presupuesto. |
| 5 · 3D opcional | Probar una zona repetida con y sin mapa. | Exigir menos duplicados, medición de costo y apagado verificado incluso ante error. |
| 6 · Agentes opcionales | Ensayar explicaciones con evidencia y revisión humana. | Cada conclusión cita una vista y una partida o declara evidencia insuficiente. |

Para volver atrás conservar la ruta original y sus datos, desactivar el enrutamiento experimental y comprobar trabajos pendientes antes de retirar infraestructura. Toda prueba de pago, publicación o creación requiere autorización previa.
