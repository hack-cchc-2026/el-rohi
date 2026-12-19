CLASES = [
    ("Tablas","wooden planks","#087E69"),
    ("Acero","steel reinforcing bars","#145DCC"),
    ("Sacos","cement bags","#8E38A2"),
    ("Bloques","concrete blocks","#B45D00"),
    ("Ladrillos","red bricks","#C32B36"),
    ("Tubería","black corrugated drainage pipes","#006E89"),
    ("Malla","rusty wire mesh rolls","#99411B"),
    ("Paneles","stacked formwork panels","#6354AE"),
    ("Maquinaria","yellow wheel loader","#8A6200"),
    ("Cucharón","excavator bucket","#934668"),
    ("Poste","metal poles","#54646C"),
]

def revisar(items):
    # Una caja coincidente con otra etiqueta es una hipótesis, nunca otra unidad.
    out=[]
    for t in items:
        x,y,r,b=t['caja']
        for u in out:
            l,a,h,k=u['caja']
            inter=max(0,min(r,h)-max(x,l))*max(0,min(b,k)-max(y,a))
            union=(r-x)*(b-y)+(h-l)*(k-a)-inter
            if union>0 and inter/union>.60:
                u['alternativas'].append(t['clase'])
                if t['puntaje']>=.30 and u['puntaje']-t['puntaje']<.09:
                    u['clase']='Revisar'
                break
        else:
            out.append(dict(t,clase=t['clase'] if t['puntaje']>=.35 else 'Revisar',
                            alternativas=[t['clase']],estado='PENDIENTE_REVISION'))
    return out
