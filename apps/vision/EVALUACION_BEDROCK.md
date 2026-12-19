# FAENA · Banco de prueba regional

Perfil faena, us-east-2, Converse bajo demanda, temperatura cero, 300 tokens de salida.
Dos fotos, un recorrido interior de 42 segundos, 26 respuestas. Sin ajuste de pesos.
La selección es provisional. No hay conteos independientes validados por Studio.

| Modelo | Bidones en foto | Solo tapas | Dos zonas | Cantos de tablas | Media de 6 consultas de imagen | Tokens entrada / salida totales |
|---|---:|---:|---:|---:|---:|---:|
| Nova Lite | 10 | 10 | 6 + 5 | 10 | 2,32 s | 20388 / 241 |
| Qwen3 VL 235B | 10 | 10 | 6 + 5 | 8 | 1,13 s | 5542 / 256 |
| Gemma 3 27B | 11 | 13 | 7 + 6 | 16 | 1,54 s | 1999 / 241 |
| Mistral Large 3 | 10 | 8 | 6 + 3 | 10 | 0,92 s | 5363 / 216 |

Las latencias excluyen el video y la lectura de seis cuadros. Los tokens sí los incluyen.
La imagen de bodega permite distinguir 11 bidones incluyendo uno parcialmente tapado.
La referencia del usuario marca 22 tablones. El recorte sin marcas tiene menor resolución
y puede diferir en encuadre. Ninguna cantidad debe tomarse como verdad de terreno.
Los recortes fueron manuales. No extrapolar a zonas generadas automáticamente.

Nova Lite procesó el MP4 completo y no informó acopios. Qwen vio seis cuadros y
marcó un bidón azul. Hay un envase junto a una cafetería, sin evidencia de stock de obra.
Estas entradas diferentes no permiten comparar precisión de video entre modelos.

## Repetición

Desde apps/vision con el Python de plataforma y boto3. Las solicitudes nuevas tienen costo.
Usar únicamente JPEG autorizados y MP4 del proyecto. La caché privada en .vision/evaluacion
guarda respuesta, consumo y solicitud. Nunca subirla. Los comandos requieren autorización explícita.

    python evaluar_bedrock.py --autorizar-bedrock --fotos patio.jpg bodega.jpg --recorte pila.jpg --zonas izq.jpg der.jpg --video recorrido.mp4 --vistas 0.jpg 16.jpg 32.jpg 48.jpg 64.jpg 80.jpg

Patio de 740 × 416, recorte (184,215,320,354) ampliado a 544 × 556.
Bodega de 960 × 1280, izquierda (0,740,420,1280) y derecha (420,685,960,1280).
Las vistas corresponden a índices de fotogramas extraídos por Vision.

## Flujo experimental por zona

    python contraste.py --autorizar-bedrock tablas pila.jpg --local 20

Nova Lite lee la zona. Si su conteo positivo coincide con el local, se evita una segunda
llamada. Si falta el local o discrepa se consulta Qwen. Una discrepancia no se resuelve
por mayoría. Cero, respuestas inválidas y desacuerdos quedan por revisar.
La salida es provisional. No suma fotogramas ni escribe inventario.
Categorías de prueba disponibles en este comando: tablas y bidones_azules.
Antes de integrar a la web, medir contra conteos ciegos por escena y por unidad de OC.
