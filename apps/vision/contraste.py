"""Segunda lectura en Bedrock para recortes locales. No escribe inventario."""
import json
from pathlib import Path
from evaluar_bedrock import prueba, FOCO


def cantidad(respuesta, clave):
    if respuesta.get('fin') != 'end_turn':
        return None
    texto = respuesta.get('texto','').strip()
    if texto.startswith('```json') and texto.endswith('```'):
        texto = texto[7:-3].strip()
    try:
        datos = json.loads(texto)
    except ValueError:
        return None
    valor = datos.get(clave) if isinstance(datos,dict) else None
    return valor if type(valor) is int and 0 <= valor <= 9999 else None


def contrastar(client, zona, clave, carpeta, local=None):
    """Una zona JPEG sin anotaciones. Una coincidencia nunca valida stock."""
    if clave not in FOCO:
        raise ValueError('Categoría sin protocolo de conteo')
    def leer(modelo):
        respuesta = prueba(client,modelo,clave,[zona],carpeta,clave)
        return cantidad(respuesta,clave),respuesta.get('id')
    nova, id_nova = leer('nova')
    registros = dict(nova=nova,local=local,solicitudes=[id_nova],estado='revisar',propuesta=None)
    if nova is None or nova == 0:
        return registros
    if type(local) is int and local == nova:
        return dict(registros,estado='coincidencia provisional',propuesta=nova)
    qwen,id_qwen = leer('qwen')
    registros['qwen'] = qwen
    registros['solicitudes'].append(id_qwen)
    if nova == qwen and local is None:
        registros.update(estado='coincidencia provisional',propuesta=nova)
    return registros


if __name__ == '__main__':
    import argparse
    import boto3
    from botocore.config import Config
    parser = argparse.ArgumentParser()
    parser.add_argument('--autorizar-bedrock',action='store_true',required=True)
    parser.add_argument('clave',choices=FOCO)
    parser.add_argument('zona',type=Path)
    parser.add_argument('--local',type=int)
    args = parser.parse_args()
    cache = Path('.vision/evaluacion')
    cache.mkdir(exist_ok=True,parents=True)
    cliente = boto3.Session(profile_name='faena',region_name='us-east-2').client(
        'bedrock-runtime',config=Config(retries={'total_max_attempts':1}))
    print(json.dumps(contrastar(cliente,args.zona,args.clave,cache,args.local)))
