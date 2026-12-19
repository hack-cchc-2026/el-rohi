"""Interfaz de transporte para el HTML existente de FAENA Vision."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from pathlib import Path
from urllib.parse import unquote

import boto3
from apps.vision import corinto

s3 = boto3.client('s3')
db = boto3.resource('dynamodb').Table(os.environ['TABLE'])
bucket = os.environ['BUCKET']
prefix = 'demo-aws/data/'


def save(key, data):
    s3.put_object(Bucket=bucket, Key=prefix+key, Body=data if isinstance(data, bytes) else json.dumps(data).encode())


def read(key):
    return s3.get_object(Bucket=bucket, Key=prefix+key)['Body'].read()


def reply(value, code=200, mime='application/json'):
    binary = isinstance(value, bytes)
    return dict(statusCode=code, headers={'Content-Type':mime,'Cache-Control':'no-store',
                'Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff',
                'Content-Security-Policy':"default-src 'self'; img-src 'self' blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"},
                isBase64Encoded=binary, body=base64.b64encode(value).decode() if binary else json.dumps(value))


def handler(event, context):
    if 'requestContext' not in event:
        key = event['id']
        if 'error' in event:
            db.update_item(Key={'id':key},UpdateExpression='SET phase=:p',ExpressionAttributeValues={':p':'error'})
            return {}
        from analizar import process
        meta = db.get_item(Key={'id':key},ConsistentRead=True)['Item']
        result = process(meta,read,save)
        save(key+'/result',result)
        db.update_item(Key={'id':key},UpdateExpression='SET phase=:p',ExpressionAttributeValues={':p':'done'})
        return {'id':key,'frames':len(result['frames'])}
    path = event['rawPath']
    if event['requestContext']['http']['method']=='GET':
        if path=='/sw.js':
            return reply(Path('sw.js').read_bytes(),200,'application/javascript')
        if path in ('/acceso','/','/camara') and not (
                path=='/camara' and event.get('rawQueryString')=='ready=1'):
            return reply(b"""<!doctype html><meta charset=utf-8>
            <meta name="viewport" content="width=device-width,initial-scale=1">
            <title>FAENA Vision</title>
            <main style="font:18px system-ui;color:#102838;margin:10vh auto;max-width:30em;padding:1em">
            <h2>FAENA Vision</h2><p role="status">Conectando con AWS...</p>
            <form hidden><label>Enlace privado de FAENA
            <input type=password required autocomplete=off style="font:inherit;width:95%"></label>
            <button style="background:#006e64;color:white;padding:1em;margin-top:1em;border:0">Ingresar</button></form></main>
            <script>
            const form=document.querySelector('form'), msg=document.querySelector('p')
            const initial=location.hash.slice(1)
            history.replaceState(null,'','/camara')
            async function enter(value){
              form.hidden=true
              try {
                const token=value||sessionStorage.access||''
                if(!/^[a-f0-9]{64}$/.test(token))throw Error('Abre o pega el enlace privado completo para subir archivos.')
                msg.textContent='Verificando acceso y preparando la carga...'
                const response=await fetch('/v2/session',{method:'POST',headers:{'X-Vision':token}})
                if(!response.ok)throw Error(response.status===403?'Enlace no vigente. Usa el enlace privado actual.':'AWS no responde. Intenta nuevamente.')
                if(!navigator.serviceWorker)throw Error('Abre el enlace privado en Safari o Chrome.')
                await navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'})
                await Promise.race([navigator.serviceWorker.ready,new Promise((_,reject)=>
                  setTimeout(()=>reject(Error('Carga no disponible. Abre el enlace en Safari o Chrome.')),15000))])
                sessionStorage.access=token
                location.replace('/camara?ready=1#'+token)
              } catch(e){msg.textContent=e.message;form.hidden=false}
            }
            form.onsubmit=e=>{e.preventDefault();const field=form.querySelector('input')
              const value=field.value.trim().split('#').pop();field.value='';enter(value)}
            enter(initial)
            </script>""",200,'text/html; charset=utf-8')
        if path=='/camara':
            return reply(Path('plataforma.html').read_bytes(),200,'text/html; charset=utf-8')
        return reply({},404)
    h = event['headers']
    if not hmac.compare_digest(hashlib.sha256(h.get('x-vision','').encode()).hexdigest(),os.environ['DIGEST']):
        return reply({},403)
    if path=='/v2/session':
        return reply({'ready':True})
    body = event.get('body') or ''
    raw = base64.b64decode(body) if event.get('isBase64Encoded') else body.encode()
    if path=='/v2/list':
        jobs = [dict(id=x['id'],fecha=int(x['fecha']),title=x['title'],video=x['video'])
                for x in db.scan()['Items'] if x.get('phase')=='done']
        return reply(dict(jobs=sorted(jobs,key=lambda x:-x['fecha']),materiales=corinto.catalogo(),labels=41,refs=0,link=''))
    if path=='/v2/begin':
        name = Path(unquote(h.get('x-name',''))).name[:200]
        ext = Path(name).suffix.lower()
        video = ext in ('.mp4','.mov','.m4v')
        if not video and ext not in ('.jpeg','.jpg','.png','.heic','.heif','.webp'):
            return reply({},415)
        if not raw.isdigit() or not 0<int(raw)<=(350000000 if video else 32000000):
            return reply({},413)
        key = secrets.token_hex(32)
        db.put_item(Item=dict(id=key,title=name,fecha=int(time.time()),video=video,phase='upload',size=int(raw)))
        return reply(dict(id=key))
    key = h.get('x-id','')
    if not re.fullmatch('[a-f0-9]{64}',key):
        return reply({},400)
    meta = db.get_item(Key={'id':key},ConsistentRead=True).get('Item')
    if not meta:
        return reply({},404)
    i = int(h.get('x-frame','0'))
    if path=='/v2/chunk' and meta['phase']=='upload':
        if i<0 or len(raw)!=min(4000000,int(meta['size'])-i*4000000) or not raw:
            return reply({},400)
        save(f'{key}/part/{i}',raw)
        return reply({})
    if path=='/v2/start' and meta['phase']=='upload':
        try:
            db.update_item(Key={'id':'limit'},UpdateExpression='ADD runs :one',
                ConditionExpression='attribute_not_exists(runs) OR runs < :cap',
                ExpressionAttributeValues={':one':1,':cap':30})
        except db.meta.client.exceptions.ConditionalCheckFailedException:
            return reply({},429)
        db.update_item(Key={'id':key},UpdateExpression='SET phase=:p',ConditionExpression='phase=:u',
                       ExpressionAttributeValues={':p':'running',':u':'upload'})
        boto3.client('stepfunctions').start_execution(stateMachineArn=os.environ['FLOW'],name=key,input=json.dumps(dict(id=key)))
        return reply(dict(id=key))
    if path=='/v2/status':
        return reply(dict(id=key,phase=meta['phase']),{'done':200,'error':422}.get(meta['phase'],202))
    if meta['phase']!='done':
        return reply({},409)
    if path=='/v2/frame' and 0<=i<100:
        return reply(read(f'{key}/{i}.jpg'),200,'image/jpeg')
    job = json.loads(read(key+'/result'))
    if path=='/v2/edit':
        edit = json.loads(raw)
        track = int(edit['track'])
        if not (0<=i<len(job['frames']) and any(t['track']==track for t in job['frames'][i]['items'])
                and re.fullmatch(r'[\w][\w ./()-]{0,59}',edit['name']) and 0<=int(edit['n'])<=9999):
            return reply({},400)
        attr = f'edit_{i}_{track}'
        meta = db.update_item(Key={'id':key},UpdateExpression='SET #a=:v',ExpressionAttributeNames={'#a':attr},
                ExpressionAttributeValues={':v':dict(manual=edit['name'],n=int(edit['n']))},ReturnValues='ALL_NEW')['Attributes']
    for index,frame in enumerate(job['frames']):
        for t in frame['items']:
            edit = meta.get(f"edit_{index}_{t['track']}")
            if edit:
                t.update(manual=edit['manual'],n=int(edit['n']))
    if path in ('/v2/job','/v2/edit'):
        return reply(job)
    if path=='/v2/plan':
        q = json.loads(raw)
        from partidas import informe
        return reply(informe(job,q['fecha'],q.get('semana',False)))
    if path=='/v2/piezas':
        track = json.loads(raw)['track']
        for t in job['frames'][i]['items']:
            if t['track']==track:
                return reply(dict(zona=t['caja'],figuras=t['figuras']))
    return reply({},404)
