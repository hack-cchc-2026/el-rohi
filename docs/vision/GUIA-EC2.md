# FAENA Vision en EC2 · prueba opcional de CPU

La aplicación ya funciona en el Mac. EC2 traslada el procesamiento a AWS y genera cargos. No mejora por sí solo la precisión. No ejecutes estos pasos hasta aprobar el presupuesto.

1. En AWS Settings → Billing comprueba el crédito y el límite de gasto. En View all projects → Overview → Additional Info → Region confirma Ohio. En la consola EC2 selecciona us-east-2.
2. En EC2 → Instancias → Lanzar instancias usa Ubuntu Server 24.04 LTS oficial de Canonical, x86_64, m6i.xlarge como candidato de 4 vCPU y 16 GiB si el proyecto lo permite. Revisa precio, cuota estándar, EBS e IPv4. Elige bajo demanda y 30 GiB gp3 cifrado con eliminación al terminar. Crea un par de claves llamado faena-prueba en formato PEM y guárdalo en Descargas. No compartas la clave.
3. Selecciona una subred pública con salida a Internet e IPv4 pública temporal. Crea un grupo de seguridad con una única entrada SSH TCP 22 desde Mi IP (/32). No abras 8765, HTTP ni HTTPS. Esta variante usa los archivos locales, sin claves AWS ni rol de acceso a S3. Solo si aceptas los cargos, lanza la instancia y espera las comprobaciones.
4. En Terminal del Mac sustituye la dirección IP. Comprueba la huella del host SSH con la salida del sistema de la instancia antes de aceptar la conexión. Se transfiere una copia de la foto, las observaciones y los pesos. No se transfieren credenciales, entornos virtuales ni la caché de máscaras.

```bash
cd ~/Documents/ChatGPT/FAENA.AI
IP="REEMPLAZAR_POR_IP_PUBLICA"
KEY="$HOME/Downloads/faena-prueba.pem"
chmod 400 "$KEY"
ssh -i "$KEY" ubuntu@"$IP" 'mkdir -p faena/modelo/sam'
scp -i "$KEY" app.py index.html detector.py segmentos.py segment_api.py preparar-ec2.sh obra-01.jpeg observaciones-01.json ubuntu@"$IP":faena/
scp -i "$KEY" modelo/*.json modelo/model.safetensors ubuntu@"$IP":faena/modelo/
scp -i "$KEY" modelo/sam/*.json modelo/sam/model.safetensors ubuntu@"$IP":faena/modelo/sam/
ssh -i "$KEY" -L 127.0.0.1:8767:127.0.0.1:8765 ubuntu@"$IP" 'cd faena && bash preparar-ec2.sh'
```

5. Mantén Terminal abierta. En el Mac abre http://127.0.0.1:8767 y espera el detector. Pulsa Contar extremos de tablas. La primera segmentación se calcula desde cero. Revisa y exporta el JSON antes de cerrar. Las correcciones del navegador son independientes en cada puerto.
6. Para finalizar, Control+C y EC2 → Instancias → seleccionar únicamente la instancia de prueba → Estado de la instancia → Terminar (elimina sus datos). Comprueba que no queden volúmenes ni direcciones reservadas de esta prueba. Detener mantiene cargos de almacenamiento. Conserva el bucket original.

Guía preparada para CPU, sin probar en EC2. Si no hay capacidad o plan compatible, no cambies de región. Para producción habrá que separar permisos por obra, conectar S3 privado y limitar el tiempo de ejecución.
