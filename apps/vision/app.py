import os, io, json, hashlib, threading, webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image, ImageOps
os.chdir(Path(__file__).resolve().parent)
addr=('127.0.0.1',8875)
host='%s:%d'%addr
lock=threading.Lock()
cache=Path('.vision')
cache.mkdir(exist_ok=True)
_muestra=Path(os.environ.get('FAENA_VISION_MUESTRA','muestras/obra-01.jpeg'))
sample=_muestra.read_bytes() if _muestra.is_file() else b''   # opcional: la foto no va en el repositorio
def analyze(raw, amplio=False):
    key=hashlib.sha256(raw).hexdigest()
    with Image.open(io.BytesIO(raw),formats=['JPEG','PNG','WEBP']) as src:
        if src.width*src.height>24000000: raise ValueError()
        im=ImageOps.exif_transpose(src).convert('RGB')
    with lock:
        path=cache/(key+('-v3' if amplio else '')+'.json')
        if not path.exists():
            from detector import detectar
            if amplio:
                import materiales
                items=detectar(im,.15,materiales.CLASES)
            else:items=detectar(im,.15)
            path.with_suffix('.tmp').write_text(json.dumps(items))
            path.with_suffix('.tmp').replace(path)
        data=dict(id=key,items=json.loads(path.read_text()),size=im.size)
        if amplio:
            from materiales import revisar
            data['items']=revisar(data['items'])
        if sample and raw==sample and Path('muestras/observaciones-01.json').is_file():
            data['nova']=json.loads(Path('muestras/observaciones-01.json').read_text())['materiales']
        return json.dumps(data).encode()

class Handler(BaseHTTPRequestHandler):
    def send(self,body,mime):
        self.send_response(200)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self' blob:; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        if self.headers.get('Host')!=host:return self.send_error(403)
        if self.path=='/':self.send(Path('index.html').read_bytes(),'text/html; charset=utf-8')
        elif self.path=='/health':self.send(b'{"service":"faena-vision","version":"1.0"}','application/json')
        elif self.path=='/sample' and sample:self.send(sample,'image/jpeg')
        else:self.send_error(404)
    def do_POST(self):
        if self.path not in ('/detect','/segment','/api/v1/count','/recorridos','/fotograma') or self.headers.get('Host')!=host or self.headers.get('X-Vision')!='local':
            return self.send_error(403)
        try:
            if self.path=='/recorridos':
                from recorridos import catalogo
                return self.send(json.dumps(catalogo()).encode(),'application/json')
            if self.path=='/fotograma':
                from recorridos import foto
                from urllib.parse import unquote
                return self.send(foto(unquote(self.headers.get('X-Frame',''))),'image/jpeg')
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<=16000000:return self.send_error(413)
            raw=self.rfile.read(n)
            if self.path=='/api/v1/count':
                from conteo import contar
                data=json.loads(analyze(raw))
                box=list(map(int,self.headers['X-Box'].split(','))) if 'X-Box' in self.headers else None
                with lock:result=json.dumps(contar(raw,data,box)).encode()
            elif self.path=='/segment':
                from segment_api import segment
                with lock:result=segment(raw,tuple(map(int,self.headers.get('X-Box','').split(','))),self.headers.get('X-Stack')=='wood')
            else:result=analyze(raw,self.headers.get('X-Catalog')=='v3')
        except (OSError,ValueError,Image.DecompressionBombError):return self.send_error(422)
        except Exception:
            import traceback
            traceback.print_exc()
            return self.send_error(500)
        self.send(result,'application/json')
if __name__=='__main__':
    import sys
    from portal import start
    server=start(Handler,addr,lock)
    print('http://'+host,flush=True)
    if '--abrir' in sys.argv:webbrowser.open('http://'+host)
    server.serve_forever()
