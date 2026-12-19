# FAENA Vision en AWS · Corinto, lote 2

La referencia para este despliegue es el HTML de Vision en main con PR 7.
El paquete incluye sin modificaciones plataforma.html, corinto.py y los cuatro CSV.
Se reutilizan plan, validar_observacion, consolidar e informe de obra_corinto.py del PR 11. El orquestador es Step Functions con los tres modelos regionales solicitados. No se despliega el planificador Nova Pro ni Dataset Studio.

## Operación

Abrir el enlace privado /acceso#<secreto> en Safari o Chrome con HTTPS y almacenamiento
de sesión habilitado. El fragmento queda en el navegador. No compartir el acceso en
GitHub, capturas o tickets. Todos los titulares del enlace pueden ver y corregir
todas las inspecciones. Solo usar con el equipo de la demo. No es autenticación por usuario.
El service worker divide cargas en partes de 4 MB. Si el móvil suspende la pestaña,
recargar al terminar y abrir el historial. Si el archivo no terminó de subir se debe repetir.
El servidor conserva las partes originales privadas, las vistas y los resultados en S3.
Los archivos no se borran al quitar la pila. Revisar su retención después de la demo.

El límite de la interfaz es de 30 arranques por despliegue en la tabla de DynamoDB,
incluidos errores y pruebas desde la web. No es un límite de facturación en dólares.
Cada carga reserva un arranque. No hay reintentos automáticos del flujo.
El rol de Lambda solo permite Nova Lite, Qwen3 VL 235B y Gemma 3 27B en Ohio.
Los logs en CloudWatch se conservan 7 días. Revisar errores en Step Functions
y cargos en AWS Settings. La URL de API es pública con datos protegidos por token.

## Evidencia

Nova revisa una copia de video de hasta 15 minutos sin audio a 3 fps.
Qwen examina hasta cinco vistas originales seleccionadas por Nova y por intervalo.
Con fotos se contrasta la escena con Nova. Gemma recibe el recorte y Qwen propone puntos.
Se procesan como máximo 20 zonas por trabajo. Las marcas son centros propuestos, no
máscaras. Cualquier desacuerdo exige revisión. Una coincidencia es provisional.
No se suman tomas sucesivas ni se convierten bultos a kg. La fecha inicial es la
de carga. Elegir la fecha de obra para consultar la Gantt propuesta.
El HTML heredado conserva textos de laboratorio como CLIP y procesamiento local.
La detección de esta versión ocurre exclusivamente en AWS. Los rótulos de modelos
y sus cantidades se encuentran en el detalle de la detección y en la traza del trabajo.
El porcentaje de coincidencia de clase es binario y no representa precisión calibrada.
El registro de peticiones no sustituye al registro encadenado del agente de plataforma.

## Despliegue

Desde este directorio usar un perfil autorizado del proyecto en us-east-2.
El empaquetado descarga ruedas binarias Linux para AWS sin ejecutar los modelos.
Conservar un secreto aleatorio de 32 bytes en un gestor privado y suministrar su
SHA-256 hexadecimal como DIGEST. Para rotar el acceso, actualizar este parámetro.
No pasar el secreto en claro a CloudFormation.

    export AWS_PROFILE=faena AWS_REGION=us-east-2
    KEY=$(bash empaquetar.sh | tail -1)
    aws cloudformation deploy --stack-name faena-corinto --template-file demo.yml --capabilities CAPABILITY_IAM --parameter-overrides "CodeKey=$KEY" "Digest=$DIGEST"

La salida URL de CloudFormation es la base HTTPS. El bucket existente se conserva.
Eliminar la pila borra la tabla de índices y las correcciones manuales. Exportar primero.


## Pruebas de integración

Ejecutar con AWS CLI, curl y jq. Esta comprobación lee la API desplegada.
No ejecuta inferencia. Verifica la igualdad binaria del HTML y del transporte de
cargas, el rechazo sin credencial, los 41 materiales, las propuestas con marcas,
la lectura de imágenes y la OC de ladrillos en la semana del 22 de marzo de 2027.

    TOKEN_FILE=/ruta/privada/token bash verificar.sh

Los grupos se verifican con un conteo independiente de Gemma y marcas de Qwen.
Si la lectura inicial proporciona una cantidad, también debe coincidir.
Para bidones se contrastan dos zonas con Nova. Este contraste adicional queda
registrado y se muestra al revisor. Si falta la cantidad inicial y la de Gemma,
la concordancia de ambas zonas con las marcas puede dar una propuesta provisional.
Los tiempos del video son segundos de captura. Sin acopios en las vistas seleccionadas
no se puede concluir que el stock físico es cero. La estimación visual no valida
marca, presentación, resistencia ni medidas sin revisión. El demo no está entrenado
ni validado con conteos independientes. No utilizar para descontar stock.
