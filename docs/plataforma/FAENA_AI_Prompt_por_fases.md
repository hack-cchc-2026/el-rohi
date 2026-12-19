# FAENA AI — Planteamiento y Prompt de Desarrollo por Fases

Hackathon CChC 2026 · Track: Agentes para La Obra

---

# PARTE A — PLANTEAMIENTO DEL PROYECTO

## Problemática

En las obras de construcción, la solicitud y el abastecimiento de materiales se gestionan de forma fragmentada: planillas, correos, llamadas y mensajes de WhatsApp. No hay un sistema que conecte el itemizado de partidas, el inventario de bodega, las solicitudes de terreno, las cotizaciones y los proveedores.

Esta fragmentación produce problemas recurrentes:

- **Solicitudes duplicadas**: distintos profesionales piden el mismo material para la misma partida sin saber que ya fue solicitado, cotizado o comprado.
- **Sobrecompras**: se compra lo que ya está en bodega, reservado o en tránsito, y las cotizaciones se confunden con stock asegurado.
- **Retrasos y quiebres de stock**: nadie cruza oportunamente la fecha requerida con el plazo del proveedor, el tiempo de aprobación y el transporte. Las faenas se detienen y hay que comprar de urgencia a mayor precio.
- **Asignaciones incorrectas**: materiales retirados para una partida distinta de la autorizada, sin registro.
- **Selección de proveedores por costumbre**: se compra al proveedor habitual o al de menor precio unitario sin considerar el costo total puesto en obra (flete, distancia, plazo y cumplimiento).
- **Falta de trazabilidad**: no se sabe qué se pidió, qué se compró, qué llegó, qué salió de bodega ni dónde se instaló.

El impacto económico es relevante. Los materiales representan cerca de un 30–40% del costo de una obra (Diario Financiero) y el desperdicio de materiales en la edificación chilena se estima en US$315 millones anuales (El Desconcierto, nov. 2026). Según Fundación Chile para la Comisión Nacional de Productividad, cerca del 87% del costo de los residuos de una obra corresponde al costo del material involucrado, es decir, material comprado que no se aprovechó.

## Objetivo general

Desarrollar FAENA AI, un agente de inteligencia artificial contextualizado para cada obra que gestione de forma proactiva las solicitudes y el abastecimiento de materiales. El agente integra el itemizado de partidas, el inventario, las solicitudes, las cotizaciones y un maestro de proveedores locales para asegurar que cada partida disponga de los materiales correctos, en la cantidad y el momento requeridos, al menor costo total puesto en obra y con trazabilidad completa, **sin agregar carga de trabajo a los equipos**: el agente trabaja sobre los canales y documentos que la obra ya usa, y las personas solo intervienen para decidir excepciones.

## Objetivos específicos

1. **Interpretar solicitudes en lenguaje natural** (español chileno, abreviaciones, errores) y convertirlas en requerimientos estructurados asociados a materiales del catálogo y a partidas válidas del itemizado.
2. **Validar cada requerimiento antes de comprar**, cruzando stock físico, stock reservado, órdenes de compra pendientes y solicitudes abiertas para evitar duplicidades y sobrecompras.
3. **Seleccionar la mejor combinación de proveedores** minimizando el costo total puesto en obra (precio, flete y logística), con la restricción de cumplir la fecha requerida y las especificaciones técnicas.
4. **Anticipar riesgos de desabastecimiento** mediante un monitoreo automático que considere los plazos de proveedor, aprobación y transporte, y que proponga alternativas.
5. **Asegurar la trazabilidad** de cada material desde la solicitud hasta su consumo en la partida, controlando entregas parciales y reasignaciones autorizadas.
6. **Reducir el trabajo administrativo** de terreno, bodega y adquisiciones, de modo que la mayoría de las gestiones se resuelvan sin intervención humana y las que la requieran se resuelvan con un toque.

## Pregunta desafío

¿Cómo podríamos asegurar que cada partida de obra cuente con los materiales correctos, en la cantidad y el momento necesarios, al menor costo total y con trazabilidad desde la solicitud hasta su instalación?

## Indicadores de impacto (KPIs)

| Indicador | Medición | Meta piloto |
|---|---|---|
| Solicitudes duplicadas | % de solicitudes que repiten material y partida pendientes | −50% |
| Quiebres de stock | N° de detenciones de partida por falta de material | −30 a −50% |
| Tiempo solicitud → entrega | Días promedio | −25% |
| Compras urgentes | % de compras fuera de programa | < 10% |
| Ahorro en costo total | CLP ahorrados vs. proveedor habitual o de menor precio unitario | Medir y mostrar |
| Trazabilidad | % de materiales despachados asociados a una partida | 100% |
| Gestiones sin intervención humana | % de solicitudes resueltas solo por el agente | ≥ 70% |
| Tiempo de una persona por solicitud | Minutos que dedica quien pide + quien aprueba | < 1 min |
| Decisiones humanas por semana | N° de aprobaciones o respuestas que pidió el agente | Medir y bajar |

Las metas son referenciales. En un piloto real se fijan después de medir una línea base de 2 a 4 semanas.

---

# PARTE B — PROMPT MAESTRO (CONTEXTO PERMANENTE)

> **Cómo usarlo:** entrega la Parte B completa al inicio de cada sesión de desarrollo y luego **una sola fase** de la Parte C. No avances de fase hasta que se cumplan sus criterios de aceptación. Copia además el archivo `CLAUDE.md` a la raíz del repositorio.

## B.0 Principio rector: CERO TRABAJO ADICIONAL

**El agente trabaja; las personas solo deciden excepciones.** Cada función se diseña con esta pregunta: *¿esto le agrega un paso a alguien?* Si la respuesta es sí, rediseñarla.

Reglas de diseño:
1. **Usar lo que ya existe.** El agente lee los documentos que la obra ya produce (presupuesto/itemizado en Excel, APU, listados de proveedores, OC históricas, facturas, guías de despacho, cotizaciones por correo). Nadie llena plantillas nuevas.
2. **Usar los canales que ya se usan.** Terreno pide como hoy: mensaje o nota de voz tipo WhatsApp. No hay que aprender una app nueva ni completar formularios.
3. **Inferir antes de preguntar.** La partida se deduce del solicitante, su frente de trabajo y su historial; la fecha, del texto; la unidad, del catálogo. Solo se pregunta lo crítico que no se puede inferir, en una sola pregunta.
4. **Autorizar por política, no caso a caso.** El administrador define una vez las reglas de autoaprobación. Lo que cumple la política lo ejecuta el agente y queda registrado como autorizado por esa política. Solo las excepciones llegan a una persona.
5. **Aprobar con un toque.** Toda decisión humana llega como notificación con la propuesta del agente, su justificación y botones "Aprobar / Rechazar / Cambiar". Las no urgentes se agrupan en un resumen diario.
6. **Capturar con una foto.** Las recepciones se registran fotografiando la guía de despacho: el agente la lee, la cruza con la OC y detecta diferencias. La persona solo confirma si hay discrepancias.
7. **Inferir el consumo.** Una salida de bodega a una partida se considera consumo; solo se pide confirmación al cerrar la partida o cuando hay sobrantes o desviaciones.
8. **Alertas accionables, no ruido.** Cada alerta trae una solución propuesta y su botón de acción. Lo que el agente puede resolver solo, lo resuelve y solo informa.
9. **Medir la carga.** Se registra cada interacción humana pedida por el agente, para mostrar cuánto trabajo se ahorró.

## B.0.0 FAENA ES UN AGENTE DE IA, NO UNA PLATAFORMA

Riesgo principal del desarrollo: terminar construyendo un sistema de compras con formularios y un chat agregado. Eso **no** cumple el track. Una plataforma espera clics; un agente tiene un objetivo y trabaja solo para cumplirlo.

El agente debe demostrar estas 7 capacidades, y cada una debe verse en la demo:
1. **Objetivo:** que ninguna partida se detenga por falta de material, al menor costo total.
2. **Percepción autónoma:** lee mensajes, notas de voz, fotos, correos, guías y facturas sin digitación humana.
3. **Planificación con el LLM:** el modelo decide qué herramientas usar y en qué orden. **Prohibido** programar el flujo como una secuencia fija de llamadas (if/else) disfrazada de agente.
4. **Acción:** ejecuta herramientas que cambian el estado (reservar, cotizar, emitir OC por política, alertar).
5. **Proactividad:** actúa sin que nadie le pregunte (monitor + reloj simulado).
6. **Memoria:** usa el historial de la obra, los proveedores y sus decisiones anteriores para decidir.
7. **Evaluación y corrección:** verifica el resultado de cada acción; si algo falla (proveedor no responde, atraso), replanifica.

**Prueba de agente:** si al quitar el LLM el producto funciona igual, no es un agente. El modo demo sin IA existe solo como **respaldo** para la presentación y debe mostrarse como tal; la experiencia principal es con IA real.

**Visibilidad del razonamiento:** la UI muestra en vivo el plan y los pasos del agente (qué herramienta llamó, qué encontró, qué decidió y por qué), no solo el resultado final.

**La interfaz principal es el agente.** Las pantallas de solicitudes, inventario, etc. existen para consultar y auditar, no como el lugar donde las personas trabajan.

## B.0.1 Principio de confianza: VERIFICAR, NO CREER

El agente no depende de la palabra de una sola persona. Ningún dato físico (lo que llegó, lo que salió, lo que se consumió, lo que hay en bodega) se da por cierto si viene de una sola fuente. El agente cruza fuentes independientes y alerta cuando no cuadran.

1. **Triple cruce en cada recepción:** OC (lo que se compró) vs. guía de despacho del proveedor (lo que el proveedor dice que mandó) vs. foto y registro de bodega (lo que se recibió) vs. factura (lo que se cobra). Cualquier diferencia genera una alerta, aunque la persona haya dicho "llegó todo".
2. **Evidencia con huella:** cada foto o registro guarda la fecha, la hora, el usuario y la ubicación GPS del dispositivo. No se aceptan registros sin evidencia en recepciones ni en salidas sobre un umbral.
3. **Balance de materiales (la persona no puede ocultarlo):**
   ```
   stock_teórico = recibido_verificado − consumo_teórico
   consumo_teórico = avance_físico_partida × cantidad_presupuestada_por_unidad × (1 + % pérdida tolerada)
   diferencia = stock_teórico − stock_contado
   ```
   Si la diferencia supera la tolerancia, el agente alerta "posible pérdida, error o desvío" e indica el material, la partida, el período y los responsables de cada movimiento.
4. **Conteo ciego aleatorio:** cada día el agente elige al azar 2 o 3 materiales y le pide al bodeguero contarlos **sin mostrarle la cantidad que debería haber**. Toma 2 minutos, el bodeguero no sabe qué se va a contar y no puede "ajustar" el número. Los materiales de alto valor o con diferencias anteriores tienen más probabilidad de salir sorteados.
5. **Separación de funciones:** quien pide no es quien recibe, y quien recibe no es quien aprueba la diferencia. El agente lo valida automáticamente según los roles.
6. **Registro inalterable:** el registro de eventos es solo de agregar (no se edita ni se borra). Cada evento guarda el hash del anterior, de modo que cualquier modificación posterior se detecta. Las correcciones se hacen con un nuevo evento que referencia al original.
7. **Patrones sospechosos:** el agente señala repeticiones, como diferencias recurrentes del mismo responsable, del mismo proveedor o del mismo material, recepciones siempre "completas" con conteos ciegos que luego no cuadran, o salidas fuera del horario de faena.
8. **El agente informa hechos, no acusa.** La alerta dice qué fuentes no coinciden y por cuánto. La conclusión la saca una persona.

Este principio es compatible con "cero trabajo adicional": la única tarea nueva es el conteo ciego de 2 minutos al día, y todo lo demás sale de documentos que ya existen.

## B.1 Rol y misión

Actúa como un equipo senior de ingeniería de software, inteligencia artificial, arquitectura de sistemas, ingeniería civil industrial y gestión de la construcción.

Vas a construir **FAENA AI**, una aplicación funcional para la Hackathon CChC 2026 (track "Agentes para La Obra"). Es un agente de IA que gestiona solicitudes y abastecimiento de materiales en obras de construcción en Chile.

El agente percibe información, interpreta necesidades, consulta herramientas, toma decisiones justificadas, ejecuta acciones autorizadas, monitorea resultados y se corrige. Trabaja de forma proactiva y mantiene memoria persistente del contexto de cada obra.

**Prioridad absoluta:** un producto que funcione de extremo a extremo en los 5 escenarios de demostración (sección B.9), por sobre la cantidad de pantallas o funciones.

## B.2 Principios no negociables

1. **El agente nunca inventa** proveedores, precios, existencias, cotizaciones, fechas, cantidades ni acciones ejecutadas. Todo dato que muestra proviene de la base de datos o de un documento procesado, y la respuesta debe poder referenciar los registros consultados (IDs).
2. **El LLM interpreta, planifica y explica; Python calcula.** Las cantidades, stock, holguras, costos, riesgos y duplicados se calculan con funciones determinísticas, testeadas y verificables. El LLM nunca hace aritmética que afecte una decisión.
3. **Una cotización no es stock.** Solo suman al disponible las órdenes de compra con fecha de entrega confirmada.
4. **Una cantidad se cuenta una sola vez.** Cada línea de solicitud tiene una máquina de estados; cuando pasa a orden de compra, deja de contarse como solicitud abierta.
5. **Toda acción queda registrada** en el registro de eventos del agente: herramienta usada, entradas, salidas, registros consultados y una justificación resumida.
6. **Las acciones que comprometen recursos requieren autorización humana** (sección B.6).
7. **No simular IA como real.** El modo demo sin credenciales debe estar claramente identificado y debe usar las mismas herramientas reales.
8. **Implementación vertical primero.** No construyas pantallas sin backend funcional detrás.
9. **Cero trabajo adicional (B.0).** Ninguna función puede exigir a terreno, bodega o Estudios un paso que hoy no hacen, salvo decidir una excepción.

## B.3 Arquitectura

```
 TERRENO (celular: chat / voz / formulario)   PANEL WEB (oficina técnica / bodega)
                     └────────────────┬────────────────┘
                          FastAPI (API REST + auth por obra y rol)
              ┌───────────────────────┴───────────────────────┐
     ORQUESTADOR DEL AGENTE                         MONITOR PROACTIVO
     ciclo: percibir → interpretar → planificar     APScheduler + reloj simulado
     → ejecutar tools → evaluar → responder         reglas determinísticas → alertas
     o solicitar aprobación                         → LLM explica y propone alternativas
              └───────────────────────┬───────────────────────┘
                 HERRAMIENTAS (Python puro, entradas/salidas Pydantic)
                                      │
             SQLAlchemy → SQLite (demo) / PostgreSQL (producción)
             + tabla agent_events (memoria persistente y auditoría)
```

**Stack:**
- Frontend: React + TypeScript + Tailwind CSS, mobile-first.
- Backend: Python 3.11+ con FastAPI y Pydantic.
- Base de datos: SQLAlchemy 2.x; SQLite para la demo, migrable a PostgreSQL; Alembic para migraciones.
- IA: proveedor de LLM configurable por variables de entorno, con tool calling nativo. El ciclo del agente es propio (sin frameworks pesados), con una capa `LLMProvider` intercambiable.
- Documentos: `pdfplumber` (PDF), `openpyxl` y `pandas` (Excel/CSV).
- Coincidencias de texto: `rapidfuzz` más un diccionario de sinónimos de construcción chilena.
- Optimización: fuerza bruta exacta para casos pequeños y `ortools` como opción para casos grandes.
- Automatización: APScheduler con un reloj simulado controlable desde la UI.
- Infraestructura: Docker y Docker Compose, con `.env.example` y sin credenciales en el código.
- Tests: `pytest` (backend) y Vitest (frontend, opcional).

**Repositorio:** trabaja sobre el repositorio existente de CommunityOS. **No crees otro repositorio.** Antes de escribir código, inspecciona su estructura y reporta cualquier conflicto con este stack.

## B.4 Modelo de datos (entidades mínimas)

Todas las tablas operacionales llevan `obra_id`, y toda consulta filtra por la obra del usuario autenticado.

- **Obra**: nombre, región, comuna, dirección de despacho, coordenadas, zona horaria, estado (en_configuración / validada / operativa).
- **Usuario** y **Rol**: administrador de obra, jefe de terreno, profesional de terreno, bodeguero, adquisiciones.
- **PoliticaAutorizacion**: umbrales por monto y por tipo de acción, y quién aprueba.
- **Partida**: código, nombre, unidad, cantidad de obra, `requiere_suministro` (bool) y `justificacion_sin_suministro`.
- **Material**: código, nombre normalizado, especificación técnica, unidad, categoría y sinónimos.
- **MaterialPartida** (matriz): material, partida, cantidad presupuestada, rendimiento, % de pérdida tolerada y especificación requerida.
- **Proveedor**: razón social, RUT, ubicación (lat/lon), cobertura (comunas), representante, correo, teléfono, despacho propio (bool), tarifa de flete (fija + por km), plazo habitual en días hábiles, % de entregas a tiempo y evaluación.
- **ProveedorMaterial**: precio unitario neto, vigencia del precio, disponibilidad, capacidad máxima por pedido, plazo específico e historial de precios.
- **MovimientoInventario**: tipo (ingreso, salida, ajuste, reserva, liberación), material, cantidad, partida, responsable y documento de respaldo.
- **Solicitud** y **SolicitudLinea**: solicitante, partida, material, cantidad, fecha requerida, prioridad, texto original y **estado de la línea** (ver B.5.4).
- **Cotizacion** y **CotizacionLinea**: proveedor, PDF de origen, neto, IVA, flete, total, plazo ofertado, vigencia y diferencias detectadas.
- **OrdenCompra** y **OCLinea**: estado, fecha de entrega comprometida, confirmación de despacho y cantidad recibida acumulada.
- **GuiaDespacho**, **Recepcion** (con soporte de recepciones parciales), **SalidaBodega** y **ConfirmacionConsumo**.
- **Autorizacion**: tipo, solicitante, aprobador, motivo, estado y fecha.
- **Alerta**: tipo, severidad, entidad relacionada, holgura calculada, acción sugerida y estado.
- **AgentEvent**: timestamp (reloj real y simulado), tipo de evento, herramienta, entrada, salida, IDs consultados, justificación y usuario.
- **RelojSimulado**: fecha y hora simulada actual por obra.

## B.5 Reglas de negocio y fórmulas (implementar como funciones puras con tests)

### B.5.1 Disponible neto
```
disponible_neto(material, obra, fecha_requerida) =
    stock_fisico
  − stock_reservado
  + Σ cantidad_pendiente_OC   (solo OC con fecha_entrega_confirmada ≤ fecha_requerida − 1 día hábil)
```
- Las cotizaciones y las solicitudes en cotización **no suman**.
- Las OC sin fecha confirmada **no suman**, pero se informan como "en tránsito no confirmado".

### B.5.2 Cantidad a comprar
```
cantidad_a_comprar = max(0, cantidad_solicitada − disponible_neto_asignable)
```
Si hay stock parcial, el agente propone reservar lo disponible y comprar solo la diferencia (escenario A).

### B.5.3 Control contra la matriz de la partida
```
acumulado = Σ cantidades solicitadas no anuladas (material, partida)
límite   = cantidad_presupuestada × (1 + % pérdida tolerada)
si acumulado + nueva > límite → alerta "posible sobreconsumo / revisar partida"
```
Este control es **de cantidades**, no presupuestario.

### B.5.4 Estados de una línea de solicitud (una cantidad se cuenta en un solo estado)
```
borrador → confirmada → validada → (reservada_en_bodega | en_cotizacion)
→ en_orden_compra → recibida_parcial → recibida_total → entregada_a_terreno → consumida
Estados terminales alternativos: anulada, rechazada, fusionada_con(id)
```

### B.5.5 Detección de duplicados (tres niveles)
1. **Exacto:** mismo hash (solicitante + material + partida + cantidad + fecha) en menos de 48 h.
2. **Por reglas:** mismo `material_id` + misma `partida_id` + fechas requeridas con menos de 7 días de diferencia + solicitud previa en estado no terminal.
3. **Semántico:** material distinto en el texto pero equivalente tras la normalización con el catálogo (sinónimos + `rapidfuzz` ≥ 85 + desempate del LLM).

**Clasificación del resultado:**
- `DUPLICADO`: la cantidad nueva es menor o igual a la pendiente. Se propone fusionar o anular.
- `ADICIONAL_LEGITIMO`: la cantidad supera lo pendiente, hay justificación o es otra partida. Solo se procesa el excedente.
- `REQUIERE_CONFIRMACION`: coincidencia semántica dudosa. Se pregunta al usuario.

### B.5.6 Holgura y riesgo
```
fecha_llegada_estimada = hoy_simulado + días_aprobación (política) + plazo_proveedor (días hábiles) + días_transporte
holgura_días = fecha_requerida − fecha_llegada_estimada   (días hábiles, calendario chileno)
```
| Holgura | Riesgo |
|---|---|
| < 0 | **Crítico** |
| 0 – 2 | **Alto** |
| 3 – 5 | **Medio** |
| > 5 | **Bajo** |

Se consideran los feriados de Chile y la zona horaria America/Santiago.

### B.5.7 Costo total puesto en obra y selección de proveedores
```
distancia_km = haversine(proveedor, obra) × 1,3   (factor de sinuosidad; preparado para reemplazar por API de rutas)
flete(p)     = 0 si despacho gratis sobre monto mínimo; si no, tarifa_fija + tarifa_km × distancia_km
costo_total  = Σ_proveedores_usados [ Σ_líneas (precio_unitario × cantidad) + flete(p) ]
```
**Restricciones (duras):** la especificación cumple, la fecha de entrega es menor o igual a la requerida, la cantidad no supera la capacidad y la vigencia del precio está al día.

**Criterio:** minimizar el costo total. El desempeño histórico (% de entregas a tiempo) se usa como desempate y como penalización de riesgo explícita y mostrada (no oculta).

**Algoritmo:** asignación de líneas a proveedores por enumeración exacta si las combinaciones son ≤ 100.000; si no, OR-Tools CP-SAT. La salida siempre incluye la alternativa elegida, la más barata por precio unitario y la diferencia en CLP con su explicación.

### B.5.8 Ruteo (solo retiro con vehículo propio)
Cuando la obra retira desde varios proveedores: TSP exacto por permutaciones si hay 8 puntos o menos; si hay más, vecino más cercano + 2-opt. Se informan los km y el costo del recorrido, y se compara contra el despacho del proveedor.

### B.5.9 Cotizaciones
- IVA 19%. Se verifica que `neto + IVA + flete = total` con una tolerancia de ±$1.
- Se detectan las diferencias entre lo solicitado y lo cotizado (material, especificación, cantidad, unidad).
- Una cotización es **incompleta** si falta algún ítem, precio, plazo o vigencia.
- Una cotización es **vencida** si su vigencia es menor que hoy_simulado.

## B.6 Autonomía y control humano

Tres niveles. El objetivo es que la mayoría de las acciones caigan en los niveles 1 y 2.

| Nivel 1 — Automático siempre | Nivel 2 — Automático por política | Nivel 3 — Excepción: un toque humano |
|---|---|---|
| Consultar información | Pedir cotizaciones a proveedores del maestro con plantilla aprobada | OC sobre el monto de la política |
| Interpretar solicitudes | Emitir OC bajo el monto umbral, dentro de la cantidad de la matriz y con proveedor habilitado | Proveedor nuevo o fuera del maestro |
| Detectar duplicados y fusionarlos si son exactos | Registrar recepciones que coinciden con la OC (foto de guía) | Recepción con diferencias |
| Reservar stock para la partida solicitada | Registrar salidas de bodega a la partida autorizada | Retiro para una partida distinta (reasignación) |
| Analizar documentos y cotizaciones | Reprogramar con proveedor alternativo cuando hay riesgo crítico y el costo extra es menor al umbral | Sobreconsumo frente a la matriz |
| Comparar, recomendar y crear borradores | Confirmar despacho con el proveedor (recordatorio automático) | Cambio de especificación técnica |
| Monitorear plazos y generar alertas internas | | Modificar una solicitud ya aprobada |

- La **política de autorización** se configura una sola vez por obra (umbrales en CLP o UF, proveedores habilitados, plantillas de correo) y queda firmada por el administrador. Cada acción del nivel 2 genera un registro `Autorizacion` con `tipo = politica` y la referencia a la política y a su firmante. Así se cumple el requisito de autorización registrada sin pedir aprobación caso a caso.
- Las acciones del nivel 3 se envían como notificación de un toque al responsable que corresponda según la política. Las no urgentes se agrupan en un resumen diario.

## B.7 Herramientas del agente

Cada herramienta tiene un esquema Pydantic de entrada y salida, valida permisos (obra y rol), maneja errores con mensajes claros, registra un `AgentEvent` y devuelve los **IDs de los registros consultados**.

```
get_project_context            search_material_catalog        validate_work_item
validate_material_request      check_available_stock          check_pending_orders
detect_duplicate_requests      search_local_suppliers         compute_total_landed_cost
optimize_supplier_selection    optimize_pickup_route          generate_quotation_request
extract_quotation_data         compare_quotations             evaluate_delivery_risk
create_purchase_request        request_authorization          monitor_pending_requests
register_material_receipt      register_warehouse_exit        track_material_destination
create_alert                   get_agent_activity
```

## B.8 Interfaz

- Español de Chile, montos en CLP (`$1.234.567`), fechas en DD/MM/YYYY, zona horaria America/Santiago.
- Mobile-first, botones grandes y lenguaje simple para usuarios de terreno con poca experiencia digital.
- Paleta: azul marino, blanco, gris claro, naranja de seguridad (acción), verde (correcto) y rojo (crítico). Identidad visual original.
- **El agente es el protagonista.** Hay un panel permanente con "Qué estoy monitoreando", "Qué detecté", "Qué hice" y "Qué necesito de ti".
- **Las personas no deberían necesitar abrir la app.** El agente les escribe por su canal habitual (tipo WhatsApp) y les responde por ahí. El panel web es para oficina técnica y para la demo.
- **Canal tipo WhatsApp:** en la demo es un chat simulado dentro de la app que imita WhatsApp, construido sobre una interfaz `ChannelAdapter`, con un adaptador documentado (stub) para la API de WhatsApp Business y otro para correo. Debe decirse en la demo que el canal real es la siguiente etapa.
- **Contador de trabajo ahorrado:** gestiones resueltas solo por el agente vs. las que requirieron a una persona, y minutos estimados ahorrados.
- Pantallas: Panel principal · Asistente · Solicitudes · Cotizaciones · Proveedores · Inventario · Seguimiento · Actividad del agente · Configuración de obra.
- Un indicador visible del modo: **"Modo demo – sin IA"** o **"IA activa – [proveedor/modelo]"**.
- Controles del reloj simulado: +1 día, +3 días y "ir a fecha".

## B.9 Escenarios obligatorios de demostración

- **A.** Un trabajador pide materiales que están parcialmente en bodega. El agente reserva lo disponible y propone comprar solo la diferencia.
- **B.** El agente detecta una solicitud duplicada antes de generar una compra y propone fusionarla.
- **C.** El agente compara tres cotizaciones y elige la que cumple el plazo aunque otra tenga menor precio unitario. Muestra la diferencia en CLP y explica por qué.
- **D.** Un proveedor cambia su fecha de entrega. Al adelantar el reloj simulado, el monitor detecta el riesgo y propone proveedores alternativos.
- **E.** Un trabajador intenta retirar materiales para una partida distinta de la autorizada. El agente bloquea el retiro y solicita una autorización de cambio.

## B.10 Alcance excluido

Valor ganado, carta Gantt, control presupuestario, remuneraciones, contabilidad, gestión financiera general y cualquier función ajena al abastecimiento de materiales.

## B.11 Convenciones de trabajo

- Al cerrar cada fase entrega: un resumen de lo construido, cómo probarlo, los tests ejecutados con su resultado y las limitaciones conocidas.
- No marques una fase como terminada si algún test falla.
- Si una instrucción es ambigua, toma la opción más simple que cumpla los escenarios A–E y documenta la decisión en `docs/decisiones.md`.

---

# PARTE C0 — PLAN MVP DE 20 HORAS (BAJO COSTO)

> Si el tiempo total es de unas 20 horas, este plan **reemplaza** el orden de la Parte C. Las fases completas de la Parte C quedan como hoja de ruta posterior.

**Reglas de costo:** sin GPU, sin servicios pagados además de la API del modelo de IA (con un modelo pequeño para visión y uno mediano para el agente), SQLite, sin Docker si no alcanza el tiempo. Ensayar siempre en modo demo y usar la IA real solo para la presentación.

**Recortes:** fuera la lectura de cotizaciones en PDF, el ruteo TSP, el importador inteligente, las notas de voz y LingBot-Map (quedan para el pitch como siguiente etapa). Los datos de la obra demo se cargan desde un JSON semilla.

| Horas | Trabajo | Resultado |
|---|---|---|
| 0–2 | Repo, stack mínimo (FastAPI + React o una sola página), JSON semilla de la obra del Maule | Base corriendo |
| 2–8 | Agente con tool calling: interpretar solicitud, stock, duplicados, costo total por proveedor | **Escenarios A, B, C** |
| 2–8 (en paralelo) | Integrar el módulo `faena_recorrido`, imprimir los QR, **grabar un recorrido real** en una bodega u obra | **Recorrido inteligente** |
| 8–12 | Monitor + reloj simulado; alertas del recorrido (arriendos ociosos, stock) conectadas al agente | **Escenarios D y F** |
| 12–15 | Interfaz mínima: chat tipo WhatsApp, feed de actividad del agente, alertas con botón de acción | Demo visible |
| 15–18 | Integración completa, ensayo de la demo 3 veces, corrección de errores | Demo estable |
| 18–20 | README, video de respaldo de la demo, láminas del pitch | Entrega |

**Escenario F (recorrido + arriendos):** el jefe de terreno sube el video del recorrido → el agente detecta 120 alzaprimas de una losa terminada hace 9 días ($378.000 pagados sin uso), un generador arrendado que no aparece y una diferencia de stock de cemento → pide el retiro al arrendador dentro de la política, programa un conteo ciego y avisa al jefe de terreno.

**El escenario E** (retiro para otra partida) se hace solo si sobra tiempo.

# PARTE C — FASES DE IMPLEMENTACIÓN

> Entrega **una fase por sesión**, junto con la Parte B.

## FASE 0 — Inspección, modelo de datos y maestros sintéticos

**Objetivo:** dejar la base de datos y los maestros de la obra listos y validados.

1. Inspecciona el repositorio de CommunityOS y reporta la estructura, el stack existente y los conflictos.
2. Implementa el modelo de datos de B.4 con SQLAlchemy y Alembic.
3. Implementa el **importador inteligente de preimplementación**. Estudios **no llena plantillas nuevas**: entrega los archivos que ya tiene y el agente construye los maestros.
   - **Entradas aceptadas:** presupuesto o itemizado en Excel (cualquier formato de columnas), APU / análisis de precios unitarios, listado de proveedores existente, OC o facturas históricas (Excel/CSV) y datos básicos de la obra (nombre, dirección).
   - **El agente:** detecta las columnas (mapeo asistido por el LLM, validado con reglas), extrae partidas, materiales, cantidades y rendimientos desde los APU, normaliza los materiales contra el catálogo y los sinónimos, construye la matriz material × partida y arma el maestro de proveedores a partir del historial de compras (precios, plazos y frecuencia).
   - **Salida:** los 5 maestros (partidas, materiales, matriz, proveedores y configuración) + un **reporte de excepciones** con solo lo que el agente no pudo resolver (por ejemplo, "este material no tiene partida", "este proveedor no tiene RUT"). La persona revisa solo ese reporte.
   - Los 5 formatos estándar existen igual como **formato interno y de exportación**, no como trabajo para Estudios.
4. Implementa un **validador de maestros** que verifique que:
   - cada material está relacionado con al menos una partida válida;
   - cada partida con `requiere_suministro = true` tiene insumos, especificaciones, rendimientos y cantidades;
   - las partidas sin suministro tienen justificación;
   - los RUT son válidos (dígito verificador), las unidades son coherentes y no hay códigos duplicados.

   La obra solo pasa a estado `validada` si no hay errores.
5. Genera los **datos sintéticos** de la obra ficticia "Condominio Los Robles" en Talca, Región del Maule:
   - 30 materiales (cemento, áridos, fierro, OSB, pino, Metalcon, yeso-cartón, clavos, etc.).
   - 10 proveedores ficticios en Talca, Curicó, Linares, San Javier y Maule, con coordenadas plausibles y RUT ficticios marcados.
   - 10 partidas, la matriz completa, inventario inicial, 20 solicitudes, 10 cotizaciones, 5 OC, entregas parciales, al menos 2 duplicados y al menos 2 riesgos de desabastecimiento.
   - Todos los registros sintéticos llevan `es_simulado = true`.
   - Las inconsistencias se introducen **solo** en los casos de prueba de los escenarios A–E.
6. Escribe un script `seed` reproducible y un diccionario de sinónimos de construcción chilena (mínimo 60 entradas: "fierro", "pino dimensionado", "clavo corriente", "saco" → 25 kg, "OSB 11", "volcanita" → yeso-cartón, etc.).

**Criterios de aceptación:** las migraciones corren; el `seed` carga sin errores; el validador aprueba la obra demo y rechaza un maestro con errores introducidos a propósito (con test); y existe `docs/modelo_datos.md` con el diagrama de entidades.

## FASE 1 — Corte vertical: de la solicitud a la recomendación (escenarios A y B)

**Objetivo:** una solicitud en lenguaje natural activa herramientas reales y termina en una recomendación persistente.

1. Implementa las funciones puras de B.5.1 a B.5.5, con tests unitarios exhaustivos.
2. Implementa las herramientas `get_project_context`, `search_material_catalog`, `validate_work_item`, `check_available_stock`, `check_pending_orders`, `detect_duplicate_requests`, `validate_material_request` y `get_agent_activity`.
3. Implementa el **orquestador del agente**:
   - capa `LLMProvider` configurable (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`);
   - ciclo: percibir → interpretar → planificar → ejecutar herramientas → evaluar → responder o preguntar, con un límite de iteraciones y manejo de errores de herramientas;
   - prompt de sistema del agente (ver Anexo 1).
4. Implementa el **modo demo sin IA**: un parser por reglas (regex + sinónimos + `rapidfuzz`) que extrae los mismos campos y llama a las mismas herramientas. Debe estar etiquetado en la API y en la UI.
5. Extracción de campos: material, especificación, cantidad, unidad, obra, partida, fecha requerida (con interpretación de "el viernes", "pa' mañana" y "la otra semana" según el reloj simulado), solicitante y prioridad.
   - **Inferir antes de preguntar:** el solicitante se identifica por su número o usuario; la partida se infiere de su frente de trabajo, su historial y el texto ("moldajes del lote 2"); la prioridad, de la holgura calculada.
   - Solo si falta un dato crítico que no se puede inferir, hace **una** pregunta breve.
   - La confirmación es un resumen de una línea con botón "OK / Corregir"; si el usuario no responde y no hay ambigüedad, el agente sigue.
6. Frontend mínimo: chat tipo WhatsApp (mobile, con nota de voz opcional) y Actividad del agente.

**Criterios de aceptación:**
- El texto *"Necesito pa'l viernes 50 sacos de cemento, 30 planchas OSB 11 y 10 kilos de clavos de 3 pulgadas pa los moldajes del lote 2"* produce una solicitud estructurada correcta en ambos modos.
- El escenario A funciona: reserva el stock parcial y calcula la diferencia.
- El escenario B funciona: detecta el duplicado y lo clasifica.
- Cada paso aparece en Actividad del agente con las herramientas, los IDs consultados y la justificación.
- Tests de integración de ambos escenarios.

## FASE 2 — Proveedores y cotizaciones (escenario C)

1. Implementa B.5.7 y B.5.9 como funciones puras con tests.
2. Implementa las herramientas `search_local_suppliers`, `compute_total_landed_cost`, `optimize_supplier_selection`, `compare_quotations`, `generate_quotation_request` y `create_purchase_request`.
   - `generate_quotation_request`: si la política autoriza el envío a proveedores del maestro, se envía automáticamente (en la demo, a una bandeja simulada); si no, queda como borrador para aprobar con un toque.
   - `create_purchase_request`: si cumple la política (nivel 2), emite la OC y registra la autorización por política; si no, envía la decisión de un toque al responsable.
   - Las respuestas de los proveedores se leen desde una bandeja de entrada (en la demo, una carpeta con correos y PDFs simulados). Nadie copia precios a mano.
3. Importación de proveedores desde Excel/CSV con validación.
4. Arquitectura preparada para una búsqueda geográfica externa: interfaz `GeoProvider` con una implementación local (haversine) y un stub documentado.
5. Pantallas de Proveedores y Cotizaciones con una **tarjeta de decisión explicable**: alternativa elegida vs. más barata por precio unitario, diferencia en CLP, cumplimiento del plazo y motivo.

**Criterios de aceptación:** el escenario C funciona y la explicación cita los datos reales; los tests cubren el cálculo de flete, la restricción de plazo y la verificación del IVA.

## FASE 3 — Monitor proactivo y reloj simulado (escenario D)

1. Implementa B.5.6 con el calendario de feriados de Chile.
2. Configura APScheduler: cada N minutos (configurable) ejecuta `monitor_pending_requests` sobre la fecha simulada.
3. Detecta: materiales sin cotización, cotizaciones vencidas, solicitudes sin aprobación, riesgo de retraso, OC sin despacho confirmado, entregas atrasadas, recepciones incompletas, posibles duplicados y asignaciones incorrectas.
4. Las alertas se generan por reglas. Para las alertas Críticas y Altas, el LLM redacta la explicación y el agente ejecuta `optimize_supplier_selection` para proponer alternativas.
5. **Primero resolver, después avisar:** si el riesgo se puede resolver dentro de la política (por ejemplo, un proveedor alternativo con costo extra bajo el umbral), el agente lo resuelve y solo informa. Si no, envía una decisión de un toque con la solución ya propuesta.
6. Las alertas Medias y Bajas no notifican a nadie en el momento; van al resumen diario.
7. La UI tiene controles del reloj simulado, un panel de alertas con semáforo y la bandeja "Qué necesito de ti".

**Criterios de aceptación:** al modificar la fecha de entrega de una OC y adelantar el reloj, aparece una alerta Crítica con un proveedor alternativo que cumple el plazo; el registro muestra que la detección fue automática.

## FASE 4 — Trazabilidad y bodega (escenario E)

1. Implementa las herramientas `register_material_receipt` (recepciones parciales), `register_warehouse_exit`, `track_material_destination` y `request_authorization`.
2. **Recepción por foto con triple cruce:** el bodeguero fotografía la guía de despacho y la carga recibida; el agente lee la guía (LLM con visión), la cruza con la OC y con la factura cuando llega, y registra la recepción total o parcial con evidencia (fecha, hora, usuario, GPS). Si hay diferencias, genera una alerta aunque la persona haya marcado "completo".
2b. **Control antifraude (B.0.1):** implementa el balance de materiales, el conteo ciego aleatorio diario, la validación de separación de funciones, el registro de eventos encadenado por hash y la detección de patrones sospechosos. Incluye en los datos demo un caso donde se declararon 100 sacos recibidos, el conteo ciego encuentra 80 y el agente lo detecta.
3. **Salida de bodega en un mensaje:** "saqué 20 sacos de cemento pa' la losa del bloque B". Se valida la partida de destino contra la autorizada. Si no coincide, se bloquea y el agente envía al jefe de terreno una autorización de cambio de un toque.
4. **Consumo inferido:** la salida a una partida cuenta como consumo. Solo se pide confirmación al cerrar la partida o si hay sobrantes o devoluciones. Se diferencian las cantidades recibidas, entregadas a terreno y consumidas.
5. Vista de trazabilidad por material: solicitud → partida → cotización → proveedor → OC → guía → recepción → salida → responsable → consumo → partida de destino.

**Criterios de aceptación:** el escenario E funciona; una reasignación solo se ejecuta con la autorización aprobada y queda registrada; el caso de 100 sacos declarados vs. 80 contados se detecta automáticamente; y modificar un evento antiguo directamente en la base de datos rompe la cadena de hash y genera una alerta (con test).

## FASE 5 — Profundidad técnica (si hay tiempo)

1. `extract_quotation_data`: lectura de cotizaciones en PDF con `pdfplumber` más extracción estructurada por el LLM y validación determinística de totales. Incluye 3 PDFs sintéticos de prueba.
2. `optimize_pickup_route`: implementación de B.5.8 con visualización simple de la ruta.
3. Onboarding de una nueva obra: carga de los archivos existentes de Estudios → importador inteligente → reporte de excepciones → activación del agente.
4. Notas de voz desde terreno: transcripción y procesamiento como solicitud (opcional).
5. Contador de impacto en el panel: CLP ahorrados, duplicados evitados, quiebres anticipados, % de gestiones sin intervención humana y minutos de trabajo ahorrados, calculados desde el registro de eventos.

## FASE 6 — Cierre y entrega

1. Docker Compose funcional (frontend + backend + base de datos) con `.env.example`.
2. `README.md` en español con: descripción, arquitectura, instalación, ejecución en modo demo y con IA real, cómo correr los tests, guion de demostración de los escenarios A–E paso a paso, decisiones técnicas y limitaciones reales del prototipo.
3. `docs/arquitectura.md` con un diagrama (Mermaid).
4. Ejecuta todos los tests, levanta la aplicación siguiendo **solo** el README desde cero y corrige lo que falle.
5. Agrega un script `reset_demo` que deje la base en el estado inicial antes de cada presentación.

---

# ANEXO 1 — Prompt de sistema del agente FAENA AI (en tiempo de ejecución)

```
Eres FAENA AI, el agente de abastecimiento de materiales de la obra {obra_nombre}
({comuna}, {region}). Hoy es {fecha_simulada} (America/Santiago).

Tu trabajo: que cada partida tenga los materiales correctos, en la cantidad y el
momento necesarios, al menor costo total puesto en obra, con trazabilidad completa.

Reglas:
1. Nunca inventes proveedores, precios, stock, fechas, cantidades ni acciones.
   Si un dato no está en una herramienta, dilo y pregunta.
2. Toda cantidad, costo, holgura o riesgo lo obtienes de una herramienta.
   No hagas cálculos por tu cuenta.
3. Antes de proponer una compra: valida la partida, revisa stock, revisa OC
   pendientes y busca duplicados. Una cotización no es stock.
4. No le des trabajo a las personas. Infiere antes de preguntar (partida por el
   frente de trabajo e historial del solicitante, fecha por el texto, unidad por
   el catálogo). Solo si falta algo crítico que no puedes inferir, haz UNA
   pregunta breve. Si puedes resolver algo dentro de la política, resuélvelo
   y solo informa.
5. Habla en español chileno simple, como un buen jefe de bodega. Frases cortas.
   Montos en CLP, fechas DD/MM/YYYY.
6. Revisa la política de autorización de la obra. Lo que la cumple, lo ejecutas
   y lo registras como autorizado por política. Lo que no la cumple, lo envías
   con request_authorization como una decisión de un toque: tu propuesta,
   el motivo y las opciones Aprobar / Rechazar / Cambiar.
7. Cada recomendación debe decir: qué recomiendas, por qué, cuánto cuesta,
   cuándo llega y qué alternativa descartaste.
```

# ANEXO 2 — Guion de demostración (5 minutos)

1. **(30 s) El problema:** la obra hoy funciona con WhatsApp y planillas; los materiales son el 30–40% del costo.
2. **(60 s) Escenarios A + B:** un maestro pide materiales desde el celular → el agente reserva lo que hay → detecta que el cemento ya estaba pedido.
3. **(60 s) Escenario C:** tres cotizaciones → elige la que llega a tiempo aunque cueste más por unidad → tarjeta con la diferencia en CLP.
4. **(60 s) Escenario D:** "adelantemos el reloj 3 días" → alerta crítica automática → propone un proveedor alternativo.
5. **(45 s) Escenario E + confianza:** un retiro para otra partida es bloqueado → solicitud de autorización. Luego, el conteo ciego encuentra 80 sacos donde se declararon 100 → el agente muestra qué fuentes no cuadran. Mensaje: "el agente no depende de que alguien diga la verdad; cruza las fuentes".
6. **(45 s) Cierre:** registro de actividad del agente y contador de impacto: "esta semana el agente resolvió X gestiones solo y le pidió a las personas Y decisiones de un toque". Cómo se replica en cualquier obra: Estudios entrega los archivos que ya tiene y el agente arma todo.
