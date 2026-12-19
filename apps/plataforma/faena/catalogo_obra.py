"""
Catálogo ampliado de la obra demo: materiales del PRESUPUESTO (lo que Estudios ya tiene por partida).

Los productos y sus especificaciones se tomaron de un listado típico de órdenes de compra de obra
(hormigones, fierro, perfiles de acero, pernos, EPP, sanitario, techumbre…). Los precios son REFERENCIALES
y redondeados; los proveedores de la demo siguen siendo ficticios. No se carga ninguna razón social, RUT
ni condición comercial real (es_simulado = 1).

En una obra real esta lista sale del presupuesto/APU de Estudios: cada material con su partida y su
cantidad presupuestada. FAENA no pide llenar nada nuevo; importa lo que ya existe.
"""
from __future__ import annotations

# Partidas nuevas: código, nombre, unidad, requiere_suministro, justificación, estado, fecha_término, zona, alias
PARTIDAS_EXTRA = [
    ("P-11", "Estructura metálica bloque C", "kg", 1, None, "en_ejecucion", None, "BLOQUE-C",
     ["estructura", "estructura metalica", "estructura bloque c", "estructura del bloque c", "galpon", "porton", "estructura de acero"]),
    ("P-12", "Urbanización y pavimentos", "m2", 1, None, "en_ejecucion", None, "GENERAL",
     ["urbanizacion", "pavimento", "pavimentos", "base estabilizada", "sub base", "subbase", "urba", "agua potable exterior"]),
    ("P-13", "Prevención de riesgos (EPP)", "gl", 1, None, "en_ejecucion", None, "BODEGA",
     ["epp", "seguridad", "prevencion", "prevencion de riesgos", "elementos de seguridad"]),
    ("P-14", "Instalación de faenas y trazado", "gl", 1, None, "en_ejecucion", None, "GENERAL",
     ["trazado", "niveles", "trazado y niveles", "instalacion de faenas", "faenas", "aseo de faena"]),
]

# codigo, nombre, especificación, unidad, categoría, sinónimos, precio referencia, controlar en recorrido
MATERIALES_EXTRA = [
    # --- Hormigones premezclados (nomenclatura NCh: grado (fracción defectuosa) tamaño máximo / asentamiento)
    ("MAT-031", "Hormigón G05 (emplantillado) 40/06", "GN05.0(10)40/06", "m3", "hormigon",
     ["g05", "hormigon g05", "emplantillado", "hormigon pobre", "gn05", "gn05.0", "h5", "hormigon de emplantillado"], 76400, 0),
    ("MAT-032", "Hormigón G20 20/08", "GN20.0(10)20/08", "m3", "hormigon",
     ["g20 20/08", "gn20 20/08", "g20 de 8", "hormigon g20 asentamiento 8"], 83700, 0),
    ("MAT-033", "Hormigón G20 20/10", "GN20.0(10)20/10", "m3", "hormigon",
     ["g20 20/10", "gn20 20/10", "g20 de 10", "hormigon g20 asentamiento 10"], 84300, 0),
    ("MAT-034", "Hormigón G20 40/06 (fundaciones)", "GN20.0(10)40/06", "m3", "hormigon",
     ["g20", "hormigon g20", "gn20", "g20 40/06", "hormigon fundaciones", "hormigon de fundaciones", "h20"], 82600, 0),
    ("MAT-035", "Hormigón G25 20/10", "GB25.0(10)20/10", "m3", "hormigon", ["g25", "hormigon g25", "gb25", "h25"], 88600, 0),
    ("MAT-036", "Hormigón HF 4,5 (pavimentos) 20/08", "HF04.5(10)20/08", "m3", "hormigon",
     ["hf 4.5", "hf4.5", "hf 4,5", "hf04.5", "hormigon pavimento", "hormigon de pavimento", "hormigon hf"], 89100, 0),
    ("MAT-037", "Mortero grout 600 saco 25 kg", "Grout cementicio de nivelación, saco 25 kg", "saco", "hormigon",
     ["grout", "grout 600", "mortero grout", "mortero tecnico", "sacos de grout"], 9400, 0),

    # --- Áridos y rellenos
    ("MAT-038", "Integral (relleno)", "Material integral para rellenos compactados", "m3", "aridos",
     ["integral", "material integral", "relleno integral", "estabilizado integral"], 10500, 0),
    ("MAT-039", "Base estabilizada", "Base granular estabilizada CBR ≥ 80%", "m3", "aridos",
     ["base estabilizada", "base granular", "estabilizado"], 12000, 0),
    ("MAT-040", "Bolón desplazador", "Bolón para hormigón ciclópeo", "m3", "aridos", ["bolon", "bolones", "bolon desplazador"], 13000, 0),

    # --- Fierro de refuerzo (compra por kg en barras de 12 m)
    ("MAT-041", "Fierro estriado A630 Ø8 mm × 12 m (kg)", "A630-420H, Ø8 mm, barra 12 m, venta por kg", "kg", "fierro",
     ["fierro 8 por kilo", "fierro 8 mm 12 m", "fierro 8 x 12", "kilos de fierro 8", "kg de fierro 8"], 800, 0),
    ("MAT-042", "Fierro estriado A630 Ø10 mm × 12 m (kg)", "A630-420H, Ø10 mm, barra 12 m, venta por kg", "kg", "fierro",
     ["fierro 10 por kilo", "fierro 10 mm 12 m", "fierro 10 x 12", "kilos de fierro 10", "kg de fierro 10"], 800, 0),
    ("MAT-043", "Fierro estriado A630 Ø12 mm × 12 m (kg)", "A630-420H, Ø12 mm, barra 12 m, venta por kg", "kg", "fierro",
     ["fierro 12 por kilo", "fierro 12 mm 12 m", "fierro 12 x 12", "kilos de fierro 12", "kg de fierro 12"], 800, 0),
    ("MAT-044", "Fierro estriado A630 Ø16 mm × 12 m (kg)", "A630-420H, Ø16 mm, barra 12 m, venta por kg", "kg", "fierro",
     ["fierro 16", "fierro del 16", "fierro de 16", "fe 16", "fierro 16 mm", "kilos de fierro 16", "kg de fierro 16"], 800, 0),
    ("MAT-045", "Malla Acma C-188 2,6×5 m (kg)", "Malla electrosoldada C-188 EB, 2,6×5 m, venta por kg", "kg", "fierro",
     ["c-188", "c188", "malla c188", "malla c-188", "acma c188"], 870, 0),
    ("MAT-046", "Malla Acma C-221 2,6×5 m (kg)", "Malla electrosoldada C-221, 2,6×5 m, venta por kg", "kg", "fierro",
     ["c-221", "c221", "malla c221", "malla c-221", "acma c221"], 870, 0),
    ("MAT-047", "Escalerilla Acma 4,2 mm × 5 m", "Escalerilla electrosoldada para albañilería", "unidad", "fierro",
     ["escalerilla", "escalerillas", "escalerilla acma"], 1400, 0),
    ("MAT-048", "Separador rueda 20 mm (bolsa)", "Separador plástico tipo rueda 20 mm, bolsa 500", "bolsa", "fierro",
     ["separador", "separadores", "separador rueda", "ruedas separadoras", "calugas"], 14800, 0),

    # --- Perfiles y planchas de acero
    ("MAT-049", "Perfil cuadrado 100×100×3 mm × 6 m", "Tubular cuadrado negro 100×100×3 mm, tira 6 m", "tira", "acero",
     ["perfil cuadrado 100x100x3", "cuadrado 100x100x3", "tubo cuadrado 100x100x3", "perfil 100x100x3", "100x100x3",
      "cuadrado 100", "perfil cuadrado de 100", "tubo cuadrado de 100", "perfiles cuadrados 100x100x3", "tubular 100x100x3"], 38000, 0),
    ("MAT-050", "Perfil cuadrado 150×150×3 mm × 6 m", "Tubular cuadrado negro 150×150×3 mm, tira 6 m", "tira", "acero",
     ["perfil cuadrado 150x150x3", "cuadrado 150x150x3", "tubo cuadrado 150x150x3", "perfil 150x150x3", "150x150x3",
      "cuadrado 150", "perfil cuadrado de 150", "tubo cuadrado de 150", "tubular 150x150x3", "tub cuad 150"], 81000, 0),
    ("MAT-051", "Perfil rectangular 150×100×3 mm × 6 m", "Tubular rectangular negro 150×100×3 mm", "tira", "acero",
     ["rectangular 150x100x3", "tubular 150x100x3", "perfil 150x100x3", "150x100x3", "tubo rectangular 150x100"], 64000, 0),
    ("MAT-052", "Perfil rectangular 80×40×2 mm × 6 m", "Tubular rectangular negro 80×40×2 mm", "tira", "acero",
     ["rectangular 80x40x2", "tubular 80x40x2", "perfil 80x40x2", "80x40x2", "80x40"], 20000, 0),
    ("MAT-053", "Perfil rectangular 60×40×2 mm × 6 m", "Tubular rectangular negro 60×40×2 mm", "tira", "acero",
     ["rectangular 60x40x2", "tubular 60x40x2", "perfil 60x40x2", "60x40x2", "60x40"], 16500, 0),
    ("MAT-054", "Ángulo 50×50×3 mm × 6 m", "Perfil ángulo laminado 50×50×3 mm", "tira", "acero",
     ["angulo 50x50x3", "angulo 50", "perfil angulo 50x50x3", "50x50x3", "l 50x50x3"], 10200, 0),
    ("MAT-055", "Ángulo 40×40×2 mm × 6 m", "Perfil ángulo 40×40×2 mm", "tira", "acero",
     ["angulo 40x40x2", "angulo 40", "perfil angulo 40x40x2", "40x40x2", "l 40x40x2"], 5100, 0),
    ("MAT-056", "Ángulo 30×30×3 mm × 6 m", "Perfil ángulo 30×30×3 mm", "tira", "acero",
     ["angulo 30x30x3", "angulo 30", "perfil angulo 30x30x3", "30x30x3", "l 30x30x3"], 6300, 0),
    ("MAT-057", "Ángulo laminado 100×100×6 mm × 6 m", "Perfil ángulo laminado 100×100×6 mm", "tira", "acero",
     ["angulo 100x100x6", "angulo 100", "perfil angulo 100x100x6", "100x100x6", "l 100x100x6"], 51600, 0),
    ("MAT-058", "Costanera 125×50×15×2 mm × 6 m", "Perfil C costanera 125×50×15×2 mm", "tira", "acero",
     ["costanera", "costaneras", "costanera 125", "costanera 125x50x15x2", "perfil c 125"], 16900, 0),
    ("MAT-059", "Pletina 32×3 mm × 6 m", "Pletina A270ES 32×3 mm", "tira", "acero", ["pletina", "pletinas", "pletina 32x3", "32x3"], 4000, 0),
    ("MAT-060", "Plancha acero LAC 3×1000×3000 mm", "Plancha laminada en caliente A36 e=3 mm", "plancha", "acero",
     ["plancha de fierro 3 mm", "plancha fierro 3", "plancha lac 3", "plancha acero 3 mm", "plancha 3x1000x3000", "pl 3 mm"], 54000, 0),
    ("MAT-061", "Plancha acero LAC 5×1000×3000 mm", "Plancha laminada en caliente A36 e=5 mm", "plancha", "acero",
     ["plancha de fierro 5 mm", "plancha fierro 5", "plancha lac 5", "plancha acero 5 mm", "plancha 5x1000x3000", "pl 5 mm"], 96000, 0),
    ("MAT-062", "Plancha acero LAF 1,2×1000×3000 mm", "Plancha laminada en frío e=1,2 mm", "plancha", "acero",
     ["plancha laf", "plancha fierro 1.2", "plancha 1,2 mm", "plancha laminada en frio", "pl 1.2"], 27200, 0),

    # --- Pernos y fijaciones estructurales
    ("MAT-063", "Perno hexagonal A325 3/4\"×2\" galv.", "Perno estructural A325 NC 3/4\"×2\" galvanizado", "unidad", "pernos",
     ["perno 3/4", "pernos 3/4", "perno a325 3/4", "perno de 3/4", "perno hexagonal 3/4"], 480, 0),
    ("MAT-064", "Perno hexagonal A325 5/8\"×2\" galv.", "Perno estructural A325 NC 5/8\"×2\" galvanizado", "unidad", "pernos",
     ["perno 5/8", "pernos 5/8", "perno a325 5/8", "perno de 5/8"], 280, 0),
    ("MAT-065", "Perno hexagonal A325 1\"×2 1/2\" galv.", "Perno estructural A325 NC 1\"×2 1/2\" galvanizado", "unidad", "pernos",
     ["perno 1 pulgada", "perno de 1 pulgada", "perno a325 1", "pernos de 1 pulgada"], 920, 0),
    ("MAT-066", "Perno hexagonal A325 1/2\"×1 1/2\" galv.", "Perno estructural A325 NC 1/2\"×1 1/2\" galvanizado", "unidad", "pernos",
     ["perno 1/2", "pernos 1/2", "perno a325 1/2", "perno de 1/2"], 170, 0),
    ("MAT-067", "Tuerca hexagonal A194 3/4\" galv.", "Tuerca A194 NC 3/4\" galvanizada", "unidad", "pernos",
     ["tuerca 3/4", "tuercas 3/4", "tuerca de 3/4"], 220, 0),
    ("MAT-068", "Tuerca hexagonal A194 1\" galv.", "Tuerca A194 NC 1\" galvanizada", "unidad", "pernos",
     ["tuerca 1 pulgada", "tuercas de 1 pulgada", "tuerca de 1 pulgada"], 490, 0),
    ("MAT-069", "Golilla plana F-436 3/4\" galv.", "Golilla plana endurecida F-436 3/4\"", "unidad", "pernos",
     ["golilla 3/4", "golillas 3/4", "golilla de 3/4", "arandela 3/4"], 95, 0),
    ("MAT-070", "Barra roscada A193 B7 1\" × 1 m", "Hilo de anclaje A193 B7 1\"-8, tira 1 m", "unidad", "pernos",
     ["barra roscada", "hilo de anclaje", "hilo anclaje", "barra roscada 1 pulgada", "espárrago", "esparrago"], 11400, 0),

    # --- Soldadura y consumibles de taller
    ("MAT-071", "Electrodo E6011 1/8\" (kg)", "Electrodo celulósico 6011 1/8\", caja 20 kg", "kg", "soldadura",
     ["electrodo 6011", "soldadura 6011", "6011", "electrodos 6011"], 2500, 0),
    ("MAT-072", "Electrodo E7018 3/32\" (kg)", "Electrodo bajo hidrógeno 7018 3/32\", caja 20 kg", "kg", "soldadura",
     ["electrodo 7018", "soldadura 7018", "7018", "electrodos 7018"], 2500, 0),
    ("MAT-073", "Disco de corte metal 4 1/2\"", "Disco de corte para acero/inox 4 1/2\" × 1 mm", "unidad", "soldadura",
     ["disco corte 4 1/2", "disco de corte 4 1/2", "disco 4 1/2", "discos de corte", "disco chico"], 380, 0),
    ("MAT-074", "Disco de corte metal 9\"", "Disco de corte para acero/inox 9\" × 1,9 mm", "unidad", "soldadura",
     ["disco corte 9", "disco de corte 9", "disco 9", "disco grande"], 1400, 0),
    ("MAT-075", "Granalla silicato de hierro (maxisaco)", "Abrasivo para arenado de estructura", "saco", "soldadura",
     ["granalla", "maxisaco granalla", "arena de granallado"], 120000, 0),

    # --- Pinturas y protección
    ("MAT-076", "Anticorrosivo alquídico (tineta)", "Anticorrosivo alquídico, tineta 4 gl", "tineta", "pintura",
     ["anticorrosivo", "anticorrosivo gris", "anticorrosivo rojo", "anticorrosivo blanco", "tinetas de anticorrosivo"], 54500, 0),
    ("MAT-077", "Diluyente sintético (bidón)", "Diluyente sintético, bidón 5 L", "bidon", "pintura",
     ["diluyente", "diluyente sintetico", "aguarras", "bidones de diluyente"], 10500, 0),
    ("MAT-078", "Pintura intumescente (tineta 5 gl)", "Pintura intumescente para protección al fuego de estructura", "tineta", "pintura",
     ["intumescente", "pintura intumescente", "firetex", "pintura contra fuego"], 261000, 0),
    ("MAT-079", "Spray de marcación 400 ml", "Pintura spray de marcación (amarillo/rojo)", "unidad", "pintura",
     ["spray", "sprays", "spray amarillo", "spray rojo", "pintura spray"], 1800, 0),

    # --- Moldaje y madera
    ("MAT-080", "Pino bruto 2×3\" × 3,2 m", "Pino radiata bruto 2×3\"", "unidad", "madera", ["pino 2x3", "2x3", "pino bruto 2x3", "tiras 2x3"], 2400, 0),
    ("MAT-081", "Pino bruto 1×4\" × 3,2 m", "Pino radiata bruto 1×4\"", "unidad", "madera", ["pino 1x4", "1x4", "pino bruto 1x4", "tiras 1x4"], 1650, 0),
    ("MAT-082", "Terciado estructural 15 mm", "Terciado pino estructural 15 mm 1,22×2,44 m", "plancha", "madera",
     ["terciado 15", "terciado estructural", "terciado de 15", "terciado estructural 15"], 16900, 0),
    ("MAT-083", "Desmoldante para madera (tambor 200 L)", "Desmoldante base agua para moldaje de madera, tambor 200 L", "tambor", "varios",
     ["tambor desmoldante", "desmoldante tambor", "sikaform", "desmoldante 200"], 774000, 0),
    ("MAT-084", "Cono plástico para moldaje 5/8\" (bolsa 50)", "Cono para perno de anclaje de moldaje", "bolsa", "varios",
     ["conos", "cono moldaje", "conos de moldaje", "cono 5/8"], 2450, 0),

    # --- Techumbre y revestimientos
    ("MAT-085", "Plancha zinc lisa prepintada 0,5 mm con anticondensante", "Plancha lisa gris pizarra e=0,5 mm, venta por ml", "ml", "techumbre",
     ["zinc con anticondensante", "plancha lisa anticondensante", "zinc anticondensante", "plancha zinc anticondensante"], 7900, 0),
    ("MAT-086", "Plancha zinc lisa prepintada 0,5 mm", "Plancha lisa gris pizarra e=0,5 mm, venta por ml", "ml", "techumbre",
     ["zinc", "plancha zinc", "plancha de zinc", "plancha lisa", "zinc liso", "planchas de zinc"], 5900, 0),
    ("MAT-087", "Panel aislado de muro 50 mm (frigorífico)", "Panel tipo sándwich 50×1150 mm, ext. 0,5 / int. 0,4", "ml", "techumbre",
     ["panel", "panel aislado", "panel frigorifico", "panel sandwich", "frigoprof"], 16700, 0),
    ("MAT-088", "Cinta butilo 3×9×15 mm (rollo)", "Sello butílico para traslapos", "rollo", "aislacion", ["butilo", "cinta butilo", "sello butilo"], 5200, 0),

    # --- Sanitario y agua potable
    ("MAT-089", "Tubo PVC sanitario 160 mm × 6 m reforzado", "PVC sanitario blanco 160 mm", "unidad", "sanitario",
     ["pvc 160", "tubo 160", "pvc sanitario 160", "tubo pvc 160"], 47000, 0),
    ("MAT-090", "Copla PVC sanitario 160 mm", "Copla PVC sanitario 160 mm", "unidad", "sanitario", ["copla 160", "coplas 160", "copla pvc 160"], 8500, 0),
    ("MAT-091", "Tubo PPR PN16 20 mm × 6 m", "Tubo polipropileno termofusión 20 mm", "unidad", "sanitario", ["ppr", "tubo ppr", "ppr 20", "termofusion"], 5300, 0),
    ("MAT-092", "Cañería cobre tipo L 3/4\"", "Cañería cobre tipo L 3/4\", venta por metro", "m", "sanitario",
     ["cobre 3/4", "caneria de cobre", "caneria cobre", "cobre tipo l"], 13400, 0),
    ("MAT-093", "Tubería HDPE PE100 PN12,5 25 mm", "Tubería HDPE 25 mm, venta por metro", "m", "sanitario", ["hdpe", "hdpe 25", "tuberia hdpe", "polietileno de alta"], 650, 0),
    ("MAT-094", "Tubo PVC hidráulico PN6 63 mm × 6 m", "PVC presión 63 mm", "unidad", "sanitario", ["pvc 63", "tubo 63", "pvc hidraulico 63"], 11200, 0),

    # --- Elementos de protección personal (EPP)
    ("MAT-095", "Guante cabritilla", "Guante de cabritilla corto", "par", "epp", ["guante", "guantes", "guante cabritilla", "guantes de cabritilla"], 900, 0),
    ("MAT-096", "Guante soldador", "Guante de soldador largo", "par", "epp", ["guante soldador", "guantes de soldador"], 2400, 0),
    ("MAT-097", "Lente de seguridad", "Lente de seguridad claro/gris", "unidad", "epp", ["lente", "lentes", "lentes de seguridad", "antiparras"], 1000, 0),
    ("MAT-098", "Casco de seguridad", "Casco de seguridad plástico", "unidad", "epp", ["casco", "cascos", "casco de seguridad"], 2000, 0),
    ("MAT-099", "Chaleco reflectante", "Chaleco reflectante", "unidad", "epp", ["chaleco", "chalecos", "chaleco reflectante"], 2200, 0),
    ("MAT-100", "Respirador medio rostro 2 vías", "Respirador medio rostro con filtros", "unidad", "epp", ["respirador", "respiradores", "mascarilla"], 4600, 0),
    ("MAT-101", "Botín de seguridad", "Botín de seguridad con puntera", "par", "epp", ["botin", "botines", "zapato de seguridad", "zapatos de seguridad"], 37000, 0),
    ("MAT-102", "Traje de agua", "Traje de agua con cinta reflectante", "unidad", "epp", ["traje de agua", "trajes de agua", "impermeable"], 6900, 0),

    # --- Eléctrico de faena y herramientas menores
    ("MAT-103", "Cordón eléctrico 3×2,5 mm", "Cordón VF 3×2,5 mm², venta por metro", "m", "electrico", ["cordon", "cordon electrico", "cable 2.5", "extension"], 1600, 0),
    ("MAT-104", "Enchufe industrial 2P+T 16 A IP44", "Enchufe macho/hembra 2P+T 16 A IP44", "unidad", "electrico", ["enchufe", "enchufes", "enchufe industrial"], 1300, 0),
    ("MAT-105", "Cinta de papel 2\" (rollo)", "Cinta de enmascarar 2\"", "rollo", "herramientas", ["cinta de papel", "masking", "cinta papel"], 1450, 0),
    ("MAT-106", "Broca SDS-Plus 10 mm", "Broca SDS-Plus 10 mm 150/210 mm", "unidad", "herramientas", ["broca 10", "broca sds 10", "brocas de 10"], 1800, 0),
    ("MAT-107", "Huincha de medir 8 m", "Huincha de medir 8 m × 25 mm", "unidad", "herramientas", ["huincha", "huinchas", "huincha de medir"], 2900, 0),
    ("MAT-108", "Malla raschel 80% 2,1×100 m", "Malla sombra negra 80%", "rollo", "varios", ["malla raschel", "malla sombra", "raschel"], 64000, 0),
]

# Presupuesto por partida (cantidad presupuestada) para los materiales nuevos — es la "matriz" de Estudios
MATRIZ_EXTRA = {
    "P-01": [("MAT-031", 40), ("MAT-034", 200), ("MAT-040", 30), ("MAT-041", 2500), ("MAT-042", 3000), ("MAT-043", 3600),
             ("MAT-044", 3000), ("MAT-048", 10), ("MAT-084", 20)],
    "P-02": [("MAT-080", 400), ("MAT-081", 200), ("MAT-082", 80), ("MAT-083", 1), ("MAT-084", 30)],
    "P-03": [("MAT-032", 60), ("MAT-033", 80), ("MAT-035", 5)],
    "P-05": [("MAT-041", 3500), ("MAT-042", 9500), ("MAT-043", 2500), ("MAT-044", 5200), ("MAT-045", 9000),
             ("MAT-046", 2600), ("MAT-048", 12)],
    "P-06": [("MAT-047", 280)],
    "P-08": [("MAT-089", 12), ("MAT-090", 12), ("MAT-091", 10), ("MAT-092", 30)],
    "P-09": [("MAT-085", 130), ("MAT-086", 140), ("MAT-087", 500), ("MAT-088", 70)],
    "P-11": [("MAT-037", 120), ("MAT-049", 20), ("MAT-050", 30), ("MAT-051", 6), ("MAT-052", 6), ("MAT-053", 6),
             ("MAT-054", 12), ("MAT-055", 60), ("MAT-056", 20), ("MAT-057", 6), ("MAT-058", 10), ("MAT-059", 10),
             ("MAT-060", 4), ("MAT-061", 2), ("MAT-062", 12), ("MAT-063", 1400), ("MAT-064", 160), ("MAT-065", 420),
             ("MAT-066", 220), ("MAT-067", 1400), ("MAT-068", 720), ("MAT-069", 1500), ("MAT-070", 90),
             ("MAT-071", 300), ("MAT-072", 200), ("MAT-073", 250), ("MAT-074", 80), ("MAT-075", 5),
             ("MAT-076", 40), ("MAT-077", 70), ("MAT-078", 32), ("MAT-106", 20)],
    "P-12": [("MAT-036", 1200), ("MAT-038", 3500), ("MAT-039", 2200), ("MAT-040", 50), ("MAT-093", 40), ("MAT-094", 60)],
    "P-13": [("MAT-095", 300), ("MAT-096", 60), ("MAT-097", 150), ("MAT-098", 40), ("MAT-099", 60), ("MAT-100", 20),
             ("MAT-101", 40), ("MAT-102", 30)],
    "P-14": [("MAT-079", 60), ("MAT-080", 120), ("MAT-081", 80), ("MAT-103", 120), ("MAT-104", 30), ("MAT-105", 40),
             ("MAT-107", 6), ("MAT-108", 2)],
}

# Stock inicial en bodega de algunos materiales nuevos (para que el agente pueda reservar)
STOCK_EXTRA = {"MAT-049": 2, "MAT-055": 10, "MAT-063": 200, "MAT-067": 200, "MAT-069": 300, "MAT-071": 40,
               "MAT-073": 30, "MAT-076": 3, "MAT-095": 40, "MAT-097": 20, "MAT-098": 6, "MAT-079": 10, "MAT-080": 60}

# Proveedores ficticios nuevos para las categorías nuevas (mismo formato que semilla.PROVEEDORES)
PROVEEDORES_EXTRA = [
    ("PRV-11", "Perfiles y Aceros del Maule SpA", 77200300, "Talca", -35.4320, -71.6720, ["acero", "pernos", "soldadura", "pintura"],
     20000, 1000, 700000, 2, 0.93, 1.00),
    ("PRV-12", "Seguridad Industrial Lircay Ltda.", 77300400, "Talca", -35.4280, -71.6550, ["epp", "herramientas", "electrico"],
     8000, 600, 150000, 1, 0.95, 1.00),
]

# Categorías nuevas que también venden proveedores ficticios existentes
CATEGORIAS_EXTRA = {
    "PRV-01": ["pintura", "herramientas", "electrico", "soldadura"],
    "PRV-03": ["acero", "pernos", "soldadura"],
    "PRV-05": ["acero", "pintura"],
    "PRV-08": ["pintura", "herramientas", "epp"],
}
