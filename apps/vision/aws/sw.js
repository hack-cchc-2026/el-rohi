// El navegador solo transporta bytes. El análisis ocurre dentro de AWS.
self.addEventListener('install', e => e.waitUntil(self.skipWaiting()))
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()))
self.addEventListener('fetch', e => {
  const url = new URL(e.request.url)
  if (url.origin === self.location.origin && url.pathname === '/v2/upload' && e.request.method === 'POST')
    e.respondWith(upload(e.request))
})

async function upload(request) {
  const blob = await request.blob()
  if (blob.size > 350000000) return new Response('', {status:413})
  const headers = new Headers({'X-Vision':request.headers.get('X-Vision'),
    'X-Name':request.headers.get('X-Name'), 'Content-Type':'application/octet-stream'})
  const post = (route,body) => fetch('/v2/'+route,{method:'POST',headers,body})
  let res = await post('begin',String(blob.size))
  if (!res.ok) return res
  headers.set('X-Id',(await res.json()).id)
  for (let pos=0;pos<blob.size;pos+=4000000) {
    headers.set('X-Frame',String(pos/4000000))
    res = await post('chunk',blob.slice(pos,pos+4000000))
    if (!res.ok) return res
  }
  res = await post('start','')
  if (!res.ok) return res
  for (let n=0;n<300;n++) {
    await new Promise(resolve=>setTimeout(resolve,3000))
    res = await post('status','')
    if (res.status!==202) return res
  }
  return new Response('',{status:504})
}
