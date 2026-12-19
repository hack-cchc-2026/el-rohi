# Arquitectura de FAENA AI v0.1

```mermaid
flowchart LR
  subgraph Terreno
    W[Chat tipo WhatsApp<br/>panel web] -->|mensaje| API
    C[iPhone / casco<br/>/captura o video] -->|cuadros o video| API
  end
  subgraph Servidor["Servidor (Starlette)"]
    API[API REST] --> AG[Orquestador del agente<br/>IA real o modo demo]
    API --> REC[Recorrido inteligente<br/>QR por zona + visión]
    MON[Monitor proactivo<br/>reloj simulado] --> H
    AG -->|tool calling| H[Herramientas<br/>Python determinístico]
    REC --> H
    H --> F[Fórmulas puras<br/>dominio.py]
    H --> DB[(SQLite por obra)]
    H --> EV[(Registro de eventos<br/>encadenado por hash)]
  end
  LLM[[Modelo de lenguaje<br/>tool calling]] <-.-> AG
  VIS[[Modelo de visión]] <-.-> REC
  H -->|decisiones de un toque| P[Panel: Qué necesito de ti]
```

## Ciclo del agente

1. **Percibe**: mensaje de terreno, correo de proveedor (simulado), video o cuadros del recorrido, cambio del reloj.
2. **Interpreta**: el LLM (o el intérprete por reglas del modo demo) extrae material, cantidad, partida y fecha, e infiere lo que falta.
3. **Planifica**: decide qué herramientas usar y en qué orden (en modo IA lo decide el modelo).
4. **Ejecuta**: las herramientas consultan y modifican la base con reglas fijas. Ninguna cifra la calcula el LLM.
5. **Evalúa**: riesgo, holgura y política. Lo que cumple la política se ejecuta (nivel 2); el resto se convierte en una decisión de un toque (nivel 3).
6. **Sigue y corrige**: el monitor revisa periódicamente y, ante un atraso, busca una alternativa y la propone.

## Niveles de autonomía

| Nivel | Qué | Ejemplo en la demo |
|---|---|---|
| 1 · Automático | Consultar, reservar stock, detectar duplicados, alertar | Escenarios A y B |
| 2 · Por política | OC bajo $1.000.000, retiro de arriendos confirmados ociosos | OC-0006, retiro de ARR-012 |
| 3 · Un toque humano | OC sobre el umbral, cambio de proveedor, reasignación | Escenarios C, D y E |

## Confianza: verificar, no creer

- El registro de eventos es solo de agregar y está encadenado por hash (`/api/auditoria`).
- El recorrido cruza lo que se ve con lo que dice el sistema; las diferencias generan un conteo ciego, no un ajuste automático.
- `create_material_request` vuelve a revisar duplicados aunque el llamador ya lo haya hecho.
