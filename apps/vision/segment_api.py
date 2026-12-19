import hashlib,json,io
from pathlib import Path
from PIL import Image,ImageOps

def segment(raw,box,tablas=False):
    with Image.open(io.BytesIO(raw),formats=['JPEG','PNG','WEBP']) as src:
        if src.width*src.height>24000000:raise ValueError()
        im=ImageOps.exif_transpose(src).convert('RGB')
    x,y,r,b=box
    if not (0<=x<r<=im.width and 0<=y<b<=im.height and min(r-x,b-y)>=32 and max(r-x,b-y)<=6*min(r-x,b-y)):raise ValueError()
    key=hashlib.sha256(raw+str((box,tablas)).encode()).hexdigest()
    path=Path('.vision')/('sam-'+key+'.json')
    if not path.exists():
        from segmentos import masks, select, polygons
        roi=im.crop(box)
        roi.thumbnail((1024,1024))
        items=polygons(select(masks(roi),tablas))
        for item in items:
            item['p']=[[round(i*(r-x)/roi.width),round(j*(b-y)/roi.height)] for i,j in item['p']]
        path.with_suffix('.tmp').write_text(json.dumps(items))
        path.with_suffix('.tmp').replace(path)
    return path.read_bytes()
