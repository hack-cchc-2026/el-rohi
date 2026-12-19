import corinto
import time,secrets,subprocess,ipaddress,re,tempfile,threading,json,sqlite3,io,os
from pathlib import Path
from urllib.parse import unquote
import qrcode
from seguimiento import ROOT,digest,process,sources,previous
from clasificador import catalog
from http.server import ThreadingHTTPServer

def start(base,addr,lock):
    os.environ.setdefault('VISION_PY',str((Path('../plataforma/.venv')/('Scripts/python.exe' if os.name=='nt' else 'bin/python')).absolute()))
    token=secrets.token_urlsafe(24)
    mobile=set()
    link=''
    db='.vision/anotaciones.db'
    with sqlite3.connect(db) as c:
        c.execute('create table if not exists ejemplos(id text,frame int,track int,clase text,unidades int,caja text,primary key(id,frame,track))')
    active=set()
    def source(k):
        path=ROOT/k/'original.mp4'
        for ext in ['.mp4','.mov','.m4v']:
            if path.with_suffix(ext).exists():return path.with_suffix(ext)
        return next(iter(sources().get(k,[])),None)
    def run(k,path):
        folder=ROOT/k
        try:
            proc=subprocess.run([os.environ['VISION_PY'],'bedrock_real.py',str(path),k,'--autorizar-'+k],capture_output=True)
            if proc.returncode:
                (folder/'aws.error').write_text('Error de Bedrock o video inválido. Comprueba el perfil faena y la duración. No hay conteo confirmado.')
        except Exception:
            (folder/'aws.error').write_text('No se pudo iniciar el cliente AWS.')
        finally:active.discard(k)
    def data(k):
        j=json.loads((ROOT/k/'result.json').read_text())
        with sqlite3.connect(db) as c:
            for i,tr,name,n in c.execute('select frame,track,clase,unidades from ejemplos where id=?',(k,)):
                for t in j['frames'][i]['items']:
                    if t['track']==tr:t.update(manual=name,n=n)
        for i,frame in enumerate(j['frames']):
            for t in frame['items']:
                cache=ROOT/k/f"piezas-{i}-{t['track']}.json"
                if cache.exists():
                    t['piezas']=len(json.loads(cache.read_text())['figuras']) or None
        if j['video']:
            d=ROOT/k
            if (d/'aws.json').is_file():j['aws']=json.loads((d/'aws.json').read_text())
            elif k in active:j['procesando']=True
            elif (d/'aws.error').exists():j['fallo']=(d/'aws.error').read_text()
        return j
    class Web(base):
        def valid(self):
            return self.headers.get('Host')=='%s:%d'%self.server.server_address
        def do_GET(self):
            if not self.valid():return self.send_error(403)
            if self.path in ('/','/camara'):return self.send(Path('plataforma.html').read_bytes(),'text/html; charset=utf-8')
            if self.server.server_address!=addr:return self.send_error(403)
            if self.path=='/laboratorio':self.path='/'
            elif self.path=='/qr' and link:return self.send(qr,'image/png')
            super().do_GET()
        def do_POST(self):
            local=self.server.server_address==addr
            if not self.valid():return self.send_error(403)
            if local and not self.path.startswith('/v2/'):return super().do_POST()
            if not secrets.compare_digest(self.headers.get('X-Vision','').encode(),('local' if local else token).encode()):return self.send_error(403)
            def reply(j):return self.send(json.dumps(j).encode(),'application/json')
            try:
                if self.path=='/v2/list':
                    jobs=[]
                    for p in ROOT.glob('*/result.json'):
                        if local or p.parent.name in mobile:
                            j=json.loads(p.read_text())
                            jobs.append({x:j[x] for x in ['id','title','fecha','video']})
                    with sqlite3.connect('modelo/referencias/texturas.db') as c:
                        num=c.execute('select count(*) from fotos').fetchone()[0]
                    return reply(dict(materiales=corinto.catalogo(),jobs=sorted(jobs,key=lambda x:-x['fecha']),link=link if local else '',refs=num,labels=len(catalog)))
                n=int(self.headers.get('Content-Length',0))
                if self.path=='/v2/upload':
                    title=Path(unquote(self.headers.get('X-Name',''))).name[:200]
                    ext=Path(title).suffix.lower()
                    video=ext in ('.mp4','.mov','.m4v')
                    if not video and ext not in ('.heic','.heif','.jpg','.jpeg','.png','.webp'):return self.send_error(415)
                    if not 0<n<=(350000000 if video else 32000000):return self.send_error(413)
                    with tempfile.NamedTemporaryFile(suffix=ext,dir='.vision') as f:
                        while n:
                            b=self.rfile.read(min(n,1048576))
                            if not b:raise ValueError()
                            f.write(b);n-=len(b)
                        f.flush()
                        src=Path(f.name);k=digest(src)
                        with lock:
                            if not (ROOT/k/'result.json').exists():process(src,video,title)
                            if video and not (ROOT/k/'original.mp4').exists():
                                import shutil
                                shutil.copyfile(src,ROOT/k/('original'+ext))
                        if not local:mobile.add(k)
                    return reply(dict(id=k))
                k=self.headers.get('X-Id','')
                if not re.fullmatch('[0-9a-f]{64}',k) or (not local and k not in mobile):return self.send_error(403)
                i=int(self.headers.get('X-Frame',0))
                if self.path=='/v2/plan' and 0<n<200:
                    obj=json.loads(self.rfile.read(n))
                    return reply(corinto.plan(data(k),obj['fecha'],obj.get('semana')))
                if self.path=='/v2/piezas' and i>=0 and 0<n<100:
                    track=json.loads(self.rfile.read(n))['track']
                    with lock:
                        f=data(k)['frames'][i]
                        t=next(x for x in f['items'] if x['track']==track)
                        cache=ROOT/k/f"piezas-{i}-{t['track']}.json"
                        if not cache.exists():
                            res=corinto.piezas(ROOT/k/f'{i}.jpg',f,t)
                            tmp=cache.with_suffix('.tmp')
                            tmp.write_text(json.dumps(res))
                            tmp.replace(cache)
                        return reply(json.loads(cache.read_text()))
                if self.path=='/v2/frame':return self.send((ROOT/k/f'{i}.jpg').read_bytes(),'image/jpeg')
                if self.path=='/v2/aws':
                    if not local or self.headers.get('X-Name')!='autorizar-'+k or 'VISION_PY' not in os.environ:return self.send_error(403)
                    with lock:
                        if k not in active and not (ROOT/k/'aws.json').exists():
                            src=source(k)
                            if not src:return self.send_error(404)
                            active.add(k)
                            threading.Thread(target=run,args=(k,src),daemon=True).start()
                    return reply(data(k))
                if self.path=='/v2/job':return reply(data(k))
                if self.path=='/v2/edit' and 0<n<1024 and i>=0:
                    obj=json.loads(self.rfile.read(n))
                    t=next(t for t in data(k)['frames'][i]['items'] if t['track']==obj['track'])
                    name=obj['name'].strip()
                    if not re.fullmatch(r'[\w][\w ./()-]{0,59}',name) or not 0<=int(obj['n'])<=9999:raise ValueError()
                    with sqlite3.connect(db) as c:
                        c.execute('insert or replace into ejemplos values(?,?,?,?,?,?)',(k,i,t['track'],name,int(obj['n']),json.dumps(t['caja'])))
                    return reply(data(k))
                self.send_error(404)
            except Exception:
                import traceback
                traceback.print_exc()
                self.send_error(422)
    server=ThreadingHTTPServer(addr,Web)
    try:
        if os.environ.get('FAENA_VISION_LAN')!='1':raise OSError('LAN desactivada')
        ip=subprocess.check_output(['ipconfig','getifaddr','en0'],text=True).strip()
        if ipaddress.ip_address(ip).is_private:
            lan=ThreadingHTTPServer((ip,8877),Web)
            link=f'http://{ip}:8877/camara'
            buf=io.BytesIO();qrcode.make(link+'#'+token).save(buf,format='PNG');qr=buf.getvalue()
            threading.Thread(target=lan.serve_forever,daemon=True).start()
    except (OSError,subprocess.CalledProcessError):pass
    def sync():
        known={}
        folder=Path(os.environ.get('FAENA_INVENTARIOS_DIR','../plataforma/datos/inventarios'))
        while True:
            current={p:(p.stat().st_size,p.stat().st_mtime_ns) for p in folder.glob('INV-*/video.*') if p.is_file()}
            if current!=known:
                try:
                    from motor import write
                    for k,paths in sources().items():
                        with lock:
                            dst=ROOT/k/'result.json'
                            prior=[]
                            if not dst.exists():process(paths[0],True,'Recorrido · '+paths[0].parent.name,prior)
                            elif prior:
                                j=json.loads(dst.read_text())
                                if prior!=j['previo']:
                                    j['previo']=prior
                                    write(dst,j)
                    known=current
                except Exception:
                    import traceback
                    traceback.print_exc()
            time.sleep(20)
    threading.Thread(target=sync,daemon=True).start()
    return server
