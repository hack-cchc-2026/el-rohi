"""Adapta la consolidación del PR 11 a las filas del HTML del PR 7."""
from apps.plataforma.faena import obra_corinto as obra
from apps.vision import corinto


def informe(job, fecha, semana):
    plan = obra.plan(fecha, semana)
    productos = {m['codigo']:m['producto'] for m in corinto.leer('materiales')}
    alias = {'Tablas':'pino', 'Malla':'malla_acma', 'Plancha de acero':'plancha_acero',
             'Tubería PVC':'tubo_pvc', 'Paneles':'plancha_yeso_fibrocemento'}
    fotos = []
    for i, frame in enumerate(job['frames']):
        obs = []
        for t in frame['items']:
            if t.get('n') == 0:
                continue
            nombre = t.get('manual') or t['clase']
            producto = productos.get(nombre,nombre)
            fam = alias.get(producto) or obra.familia_de(producto)
            if producto.startswith('Sacos'):
                fam = 'sacos'
            if producto == 'Hormigón':
                fam = 'hormigon'
            # No agrupar bidones, fierros y bloques en un único conteo de "otros".
            if not fam:
                continue
            item = obra.validar_observacion(dict(
                familia=fam, cantidad=t.get('n',t.get('piezas')),
                confianza=1 if t.get('manual') or t['acuerdo'] else 0,
                evidencia=f"{nombre} · {frame['t']} s · {t['caja']}",
                detalle=nombre,cantidad_aproximada=not t.get('manual')))
            if item:
                obs.append(item)
        fotos.append(dict(indice=i,segundo=frame['t'],observaciones=obs))
    consolidado = obra.consolidar(fotos)
    reporte = obra.informe(plan,consolidado)
    vista = corinto.plan(job,fecha,semana)
    por_codigo = {(r['item'],r['codigo']):r for r in reporte['filas']}
    for row in vista['filas']:
        clave = (row['partida'].split(' · ')[0],row['material'].split(' · ')[0])
        r = por_codigo.get(clave)
        if not r or row['estado']=='Sí · manual':
            continue
        if r['evidencia']:
            row['frame'] = r['evidencia']['indice']
            row['cantidad'] = None
            row['estado'] = 'Revisar tipo'
            if r['estado']=='Está' and r['contado'] is not None and r['unidad'] not in obra.NO_CONTABLES:
                row['estado'] = 'Sí · provisional'
                row['cantidad'] = r['contado']
            if r['material'].startswith(('CEMENTO','MORTERO')):
                row['estado'] = 'Revisar etiqueta'
                row['cantidad'] = None
    vista['informe'] = reporte
    return vista
