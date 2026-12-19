# FAENA AI — Reglas del repositorio

Agente de IA para solicitudes y abastecimiento de materiales en obras de construcción (Hackathon CChC 2026, track "Agentes para La Obra"). La especificación completa está en `docs/FAENA_AI_Prompt_por_fases.md`.

## ES UN AGENTE DE IA, NO UNA PLATAFORMA
- El LLM planifica qué herramientas usar y en qué orden. Prohibido codificar el flujo como una secuencia fija disfrazada de agente.
- Debe percibir, planificar, actuar, ser proactivo, recordar, evaluar y corregirse.
- Prueba: si al quitar el LLM funciona igual, no es un agente. El modo demo sin IA es solo respaldo.
- La UI muestra en vivo el plan y los pasos del agente. Las pantallas de datos son para auditar, no para trabajar.

## Principio rector: CERO TRABAJO ADICIONAL
El agente trabaja; las personas solo deciden excepciones. Ninguna función puede exigir a terreno, bodega o Estudios un paso que hoy no hacen.
- Usar los documentos que ya existen (presupuesto, APU, OC históricas, guías, correos). Nadie llena plantillas nuevas.
- Usar el canal que ya usan (chat tipo WhatsApp, nota de voz). Detrás de `ChannelAdapter`.
- Inferir antes de preguntar; como máximo UNA pregunta y solo por un dato crítico.
- Autorizar por política (nivel 2) y dejarlo registrado; solo las excepciones (nivel 3) van a una persona, como decisión de un toque.
- Recepción por foto de la guía; consumo inferido desde la salida de bodega.
- Alertas con la solución propuesta; si se puede resolver dentro de la política, resolver y solo informar.

## Principio de confianza: VERIFICAR, NO CREER
Ningún dato físico se da por cierto si viene de una sola persona.
- Triple cruce en recepción: OC vs guía del proveedor vs foto/registro de bodega vs factura.
- Evidencia con fecha, hora, usuario y GPS.
- Balance: stock_teórico = recibido_verificado − avance × cantidad_presupuestada_por_unidad × (1 + % pérdida); comparar con el conteo.
- Conteo ciego aleatorio diario (2–3 materiales, sin mostrar la cantidad esperada).
- Separación de funciones: quien pide ≠ quien recibe ≠ quien aprueba la diferencia.
- `agent_events` solo de agregar, encadenado por hash; las correcciones son eventos nuevos.
- El agente informa diferencias y patrones; no acusa.

## Reglas no negociables
- El agente NUNCA inventa proveedores, precios, stock, cotizaciones, fechas, cantidades ni acciones ejecutadas. Todo sale de la base de datos o de un documento procesado, con los IDs de los registros consultados.
- El LLM interpreta, planifica y explica. Python calcula: stock, disponible neto, holgura, riesgo, costo total, duplicados. Todo cálculo es una función pura con tests en `tests/`.
- Una cotización NO es stock. Solo suman las OC con fecha de entrega confirmada.
- Cada línea de solicitud vive en UN solo estado (máquina de estados). Nunca se cuenta dos veces.
- Toda llamada a una herramienta registra un `AgentEvent` (entrada, salida, IDs, justificación).
- Emitir OC, enviar correos externos, reasignar materiales y confirmar recepciones o consumos: si cumple la política de la obra, se ejecuta y se registra `Autorizacion(tipo=politica)`; si no, `request_authorization` como decisión de un toque. Nunca sin registro.
- El modo demo sin IA usa las mismas herramientas reales y se etiqueta "Modo demo – sin IA" en la API y en la UI.
- Toda consulta filtra por `obra_id` y valida el rol del usuario.

## Fórmulas clave
- disponible_neto = stock_físico − reservado + OC pendientes con entrega confirmada ≤ fecha_requerida − 1 día hábil
- cantidad_a_comprar = max(0, solicitada − disponible_neto_asignable)
- holgura = fecha_requerida − (hoy_simulado + días_aprobación + plazo_proveedor + transporte), en días hábiles de Chile
- Riesgo: holgura < 0 Crítico · 0–2 Alto · 3–5 Medio · > 5 Bajo
- costo_total = Σ(precio × cantidad) + flete por proveedor usado; restricciones duras: especificación, plazo, capacidad, vigencia
- distancia = haversine × 1,3 · IVA 19% · verificar neto + IVA + flete = total (±$1)
- Duplicado: mismo material + misma partida + fechas < 7 días + solicitud previa no terminal. Si la cantidad supera lo pendiente → ADICIONAL_LEGITIMO por el excedente.

## Stack (v0.1)
Starlette + uvicorn (el motor de FastAPI; migrar a FastAPI es directo) · sqlite3 estándar (SQLite demo; esquema en `faena/db.py`, migrable a PostgreSQL) · hilo de monitor + reloj simulado · OpenCV para video y QR · panel HTML/JS sin dependencias (mobile-first) · pytest · Docker Compose.
LLM configurable por `.env` (`FAENA_MODO`, `ANTHROPIC_API_KEY`, `FAENA_LLM_MODEL`, `FAENA_VISION_*`). Ciclo del agente propio en `faena/agente.py`, sin frameworks pesados.
Mapa del código: `dominio.py` (fórmulas puras) · `herramientas.py` (tools + decisiones) · `agente.py` (IA y modo demo) · `monitor.py` · `recorrido_svc.py` + `recorrido/` · `app.py` (API) · `web/` (panel y captura).

## Convenciones
- Español de Chile en UI y mensajes. CLP con formato `$1.234.567`. Fechas DD/MM/YYYY. Zona horaria America/Santiago.
- Datos sintéticos con `es_simulado = true`. No usar información empresarial real.
- Fuera de alcance: valor ganado, Gantt, control presupuestario, remuneraciones, contabilidad, finanzas.
- Trabajar fase por fase. No cerrar una fase con tests fallando. Las decisiones ambiguas se documentan en `docs/decisiones.md`.
- Antes de terminar una tarea: correr `pytest` y verificar que la app levanta con `docker compose up`.
