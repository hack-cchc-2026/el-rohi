"""Catálogo técnico de clases visuales de materiales y equipos de construcción (Chile).

Reglas del catálogo:
- Una CLASE es lo que se puede distinguir en una foto. Las especificaciones que la foto NO muestra
  (diámetro, espesor, resistencia, grado, presión nominal, marca…) van en `atributos_no_visuales`: se toman del
  presupuesto, la OC o la guía de despacho, nunca de la imagen. Ninguna clase lleva valores técnicos inventados.
- `mapeo_faena_mat`: códigos MAT-xxx de la plataforma FAENA AI (faena/catalogo_obra.py, datos de demo) con los que la
  clase se corresponde. Una clase puede mapear a varios MAT (p. ej. barra corrugada → todos los diámetros). null si no hay.
- `prioritaria`: grupo reducido con el que se valida y entrena primero.
- `estado`: PROPUESTA (catálogo inicial, por revisar con terreno y con el equipo Windows).
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

VERSION_CATALOGO = "0.1.0"

FAMILIAS = {
    "01": ("MAD", "Maderas y moldajes"), "02": ("ACE", "Acero y enfierradura"),
    "03": ("CEM", "Cementos y conglomerantes"), "04": ("HOR", "Hormigones"), "05": ("ALB", "Albañilería"),
    "06": ("ARI", "Áridos"), "07": ("TUB", "Tuberías y conexiones"), "08": ("SAN", "Instalaciones sanitarias"),
    "09": ("ELE", "Instalaciones eléctricas"), "10": ("AIS", "Aislaciones"), "11": ("IMP", "Impermeabilizaciones"),
    "12": ("PLA", "Planchas y revestimientos"), "13": ("PER", "Perfiles metálicos"), "14": ("TER", "Terminaciones"),
    "15": ("HER", "Herramientas"), "16": ("MAQ", "Maquinaria"), "17": ("ARR", "Equipos de arriendo"),
    "18": ("EPP", "Elementos de protección personal"), "19": ("AND", "Andamios y apuntalamientos"),
    "20": ("FER", "Materiales de ferretería"),
}

# Geometría predominante → método de conteo recomendado (se puede sobreescribir por clase).
METODOS = {
    "prisma_alargado": "Pila: contar caras/extremos visibles en foto FRONTAL perpendicular a la pila (un objeto = una cara). "
                       "Unidades sueltas: caja o punto por unidad. Confirmar con foto lateral si hay filas ocultas.",
    "cilindro_alargado": "Atado o pila: contar extremos (secciones circulares) en foto frontal a los extremos; "
                         "unidades sueltas: caja por unidad. Paquete cerrado: cantidad de la etiqueta como dato no visual.",
    "plancha": "Pila: contar cantos en foto lateral a la altura de la pila (difícil si son delgadas); "
               "paquete de fábrica: cantidad de la etiqueta. Plancha suelta o instalada: polígono por unidad.",
    "saco": "Pila ordenada: capas × sacos por capa visibles (registrar como estimada si hay ocultos); "
            "pila desordenada: punto por saco visible. Pallet: unidades por pallet como dato no visual.",
    "bloque": "Pallet o pila: contar caras visibles por cara de la pila y estimar el volumen (filas × columnas × capas); "
              "unidades sueltas: caja por unidad.",
    "unidad": "Detección individual: una caja (bbox) por unidad.",
    "envase": "Contar envases (caja por envase). El contenido (litros, kg) es dato no visual.",
    "rollo": "Detección individual: una caja por rollo; rollos apilados: contar extremos circulares.",
    "granel": "No contable por unidades: estimar volumen (m³) con referencia métrica en la foto o topografía; "
              "registrar como estimación, nunca como conteo exacto.",
    "equipo": "Detección individual (caja) + identificación por placa, código o número interno (dato no visual).",
    "estructura": "Contar componentes repetitivos (marcos, pies derechos) con puntos; la estructura armada como polígono.",
    "liquido_fresco": "No se cuenta en foto: el volumen sale de la guía de despacho (m³). La foto solo evidencia el vaciado.",
    "lineal_instalado": "Medir longitud (m) con referencia métrica o plano; no contar unidades.",
}

DIFICULTAD = {1: "baja", 2: "media", 3: "alta", 4: "muy alta"}

# (sufijo, nombre_tecnico, nombre_comercial, sinonimos, ingles, subcategoria, u_inv, u_compra, u_consumo,
#  caracteristicas_visuales, geometria, atributos_no_visuales, confusiones, dificultad, mapeo_mat, prioritaria)
_C = {
"01": [
 ("TAB", "Tabla de madera aserrada", "Tabla de pino", ["tabla", "tablas", "tabla de pino", "madera"], "Lumber board", "Madera aserrada",
  "unidad", "unidad", "unidad", "Pieza plana alargada, sección rectangular delgada; en pila se ven cantos claros con vetas y anillos.",
  "prisma_alargado", ["espesor", "ancho", "largo", "especie", "grado (bruto/cepillado)", "humedad"], ["Listón", "Cuartón", "Tablero OSB de canto"], 2, ["MAT-081"], True),
 ("CUA", "Cuartón de madera", "Pino dimensionado 2×4", ["cuarton", "pino 2x4", "pino dimensionado", "vigueta"], "Stud / 2x4 timber", "Madera aserrada",
  "unidad", "unidad", "unidad", "Pieza alargada de sección casi cuadrada o rectangular gruesa; extremos con anillos de crecimiento.",
  "prisma_alargado", ["escuadría", "largo", "cepillado o bruto", "impregnación"], ["Tabla gruesa", "Viga", "Listón"], 2, ["MAT-013", "MAT-080"], True),
 ("LIS", "Listón de madera", "Listón de pino", ["liston", "pino 2x2", "pino 1x2", "regla"], "Batten / furring strip", "Madera aserrada",
  "unidad", "unidad", "unidad", "Pieza alargada de sección pequeña; muy delgada frente a tablas y cuartones.",
  "prisma_alargado", ["escuadría", "largo"], ["Cuartón pequeño", "Tabla angosta"], 3, ["MAT-014"], False),
 ("VIG", "Viga de madera", "Viga de pino", ["viga", "viga laminada", "pino 2x8", "pino 2x10"], "Timber beam", "Madera aserrada",
  "unidad", "unidad", "unidad", "Pieza alargada de gran altura de sección; puede ser laminada (capas visibles en el extremo).",
  "prisma_alargado", ["escuadría", "largo", "laminada o maciza", "clase estructural"], ["Cuartón", "Tabla de canto"], 2, None, False),
 ("OSB", "Tablero de hebras orientadas (OSB)", "Plancha OSB", ["osb", "plancha osb", "tablero osb", "aglomerado"], "OSB board", "Tableros",
  "plancha", "plancha", "m2", "Superficie con hebras/virutas grandes orientadas, tono dorado; canto con capas irregulares.",
  "plancha", ["espesor", "formato", "uso estructural"], ["Terciado", "Aglomerado de partículas", "MDF"], 2, ["MAT-010", "MAT-011"], True),
 ("TER", "Tablero contrachapado (terciado)", "Terciado estructural", ["terciado", "contrachapado", "plywood", "terciado estructural"], "Plywood", "Tableros",
  "plancha", "plancha", "m2", "Superficie de chapa continua con veta; canto con láminas alternadas visibles.",
  "plancha", ["espesor", "número de chapas", "grado", "uso estructural"], ["Terciado moldaje", "OSB"], 2, ["MAT-082"], False),
 ("TMO", "Tablero de moldaje fenólico", "Terciado moldaje", ["terciado moldaje", "fenolico", "placa moldaje", "film faced"], "Film-faced formwork plywood", "Moldajes",
  "plancha", "plancha", "m2", "Terciado con cara lisa de film oscuro (café/negro), cantos sellados de color.",
  "plancha", ["espesor", "número de usos", "formato"], ["Terciado estructural", "Panel de moldaje metálico"], 2, ["MAT-012"], False),
 ("PMO", "Panel de moldaje modular", "Moldaje de muro", ["moldaje", "panel de moldaje", "moldaje metalico", "encofrado"], "Formwork panel", "Moldajes",
  "unidad", "unidad (arriendo)", "m2 de uso", "Marco metálico (acero/aluminio) con placa de cara; perforaciones para tensores.",
  "plancha", ["sistema y fabricante", "dimensiones", "propietario (arriendo o propio)"], ["Terciado moldaje", "Malla"], 2, None, False),
 ("PDE", "Pie derecho de madera (puntal)", "Pie derecho", ["pie derecho", "puntal de madera", "rollizo"], "Timber prop", "Moldajes",
  "unidad", "unidad", "unidad", "Pieza vertical de madera (cuartón o rollizo) bajo losas o moldajes.",
  "prisma_alargado", ["escuadría o diámetro", "largo"], ["Alzaprima metálica", "Cuartón"], 2, None, False),
 ("ROL", "Polín / rollizo de madera", "Polín impregnado", ["polin", "rollizo", "poste de madera", "estaca"], "Round timber post", "Madera redonda",
  "unidad", "unidad", "unidad", "Pieza cilíndrica de madera, a menudo verde (impregnada); extremo circular con anillos.",
  "cilindro_alargado", ["diámetro", "largo", "impregnación"], ["Tubo", "Cuartón"], 2, None, False),
],
"02": [
 ("BCO", "Barra de acero corrugada", "Fierro estriado", ["fierro", "fierro estriado", "barra de refuerzo", "enfierradura", "fe"], "Rebar (deformed bar)", "Barras",
  "barra", "barra o kg", "kg", "Barra larga gris oscuro/óxido con resaltes transversales; en atado, extremos circulares pequeños.",
  "cilindro_alargado", ["diámetro", "calidad del acero (p. ej. A630)", "largo", "peso"], ["Barra lisa", "Tubo de pequeño diámetro", "Estribo enderezado"], 3,
  ["MAT-005", "MAT-006", "MAT-007", "MAT-041", "MAT-042", "MAT-043", "MAT-044"], True),
 ("BLI", "Barra de acero lisa", "Fierro liso", ["fierro liso", "barra lisa", "redondo liso"], "Plain round bar", "Barras",
  "barra", "barra o kg", "kg", "Barra larga de superficie lisa, sin resaltes.", "cilindro_alargado",
  ["diámetro", "calidad", "largo"], ["Barra corrugada (de lejos)", "Barra roscada"], 3, None, False),
 ("EST", "Estribo de acero", "Estribo", ["estribo", "amarra", "zuncho"], "Stirrup", "Armaduras",
  "unidad", "unidad o kg", "unidad", "Barra delgada doblada en forma cerrada (rectángulo, círculo), suele venir en paquetes.",
  "unidad", ["diámetro", "dimensiones", "forma"], ["Malla", "Alambre en rollo"], 3, None, False),
 ("MAL", "Malla electrosoldada", "Malla Acma", ["malla acma", "malla", "acma", "malla electrosoldada"], "Welded wire mesh", "Mallas",
  "plancha", "plancha o kg", "m2", "Cuadrícula de barras soldadas en planchas; pila de mallas se ve como capas de cuadrícula.",
  "plancha", ["tipo/denominación", "diámetro", "abertura", "formato"], ["Escalerilla", "Malla raschel enrollada", "Reja"], 3, ["MAT-008", "MAT-045", "MAT-046"], True),
 ("ESC", "Escalerilla de refuerzo", "Escalerilla Acma", ["escalerilla", "refuerzo de albañileria"], "Masonry ladder reinforcement", "Mallas",
  "unidad", "unidad", "unidad", "Dos alambres paralelos unidos por travesaños, en tiras largas.", "prisma_alargado",
  ["diámetro", "ancho", "largo"], ["Malla", "Estribo"], 3, ["MAT-047"], False),
 ("ALA", "Alambre de amarra", "Alambre negro", ["alambre", "alambre negro", "alambre de amarre"], "Tie wire", "Alambres",
  "kg", "rollo o kg", "kg", "Rollo de alambre delgado oscuro.", "rollo", ["calibre", "peso del rollo"], ["Cordón eléctrico enrollado", "Alambre galvanizado"], 2, ["MAT-009"], False),
 ("ARM", "Armadura prearmada", "Enfierradura armada", ["armadura", "pilar armado", "viga armada", "canasto"], "Prefabricated rebar cage", "Armaduras",
  "unidad", "kg", "kg", "Conjunto de barras longitudinales y estribos amarrados (canasto).", "estructura",
  ["planilla de armadura", "peso", "elemento de destino"], ["Andamio", "Malla doblada"], 3, None, False),
 ("SEP", "Separador de armadura", "Separador / calugas", ["separador", "caluga", "dado", "silleta"], "Rebar spacer", "Accesorios",
  "bolsa", "bolsa", "unidad", "Pieza pequeña plástica (rueda, silla) o de mortero bajo las barras.", "unidad",
  ["recubrimiento", "cantidad por bolsa"], ["Cono de moldaje"], 4, ["MAT-048"], False),
],
"03": [
 ("SCE", "Saco de cemento", "Cemento saco 25 kg", ["cemento", "saco de cemento", "bolsa de cemento"], "Cement bag", "Cemento ensacado",
  "saco", "saco o pallet", "saco", "Saco de papel rectangular con impresión de marca; pilas en capas, a menudo sobre pallet con film.",
  "saco", ["tipo de cemento", "peso del saco", "fecha de fabricación"], ["Saco de mortero", "Saco de yeso", "Saco de cal"], 2, ["MAT-001"], True),
 ("SMO", "Saco de mortero predosificado", "Mortero de pega", ["mortero", "mortero de pega", "mortero predosificado"], "Premixed mortar bag", "Morteros",
  "saco", "saco", "saco", "Saco similar al de cemento con impresión distinta (color/marca).", "saco",
  ["tipo de mortero", "peso"], ["Saco de cemento", "Saco de grout"], 3, ["MAT-024"], False),
 ("SGR", "Saco de grout", "Mortero grout", ["grout", "mortero grout"], "Grout bag", "Morteros", "saco", "saco", "saco",
  "Saco de papel o plástico con impresión del fabricante.", "saco", ["resistencia", "peso"], ["Mortero", "Cemento"], 3, ["MAT-037"], False),
 ("SYE", "Saco de yeso", "Yeso", ["yeso", "saco de yeso", "estuco"], "Gypsum plaster bag", "Yesos", "saco", "saco", "saco",
  "Saco de papel claro con marca.", "saco", ["tipo", "peso"], ["Cemento", "Cal"], 3, None, False),
 ("SCA", "Saco de cal", "Cal hidratada", ["cal", "cal hidratada"], "Hydrated lime bag", "Cales", "saco", "saco", "saco",
  "Saco de papel claro con marca.", "saco", ["tipo", "peso"], ["Yeso", "Cemento"], 3, None, False),
 ("MXS", "Maxisaco (big bag)", "Maxisaco", ["maxisaco", "big bag", "jumbo"], "Bulk bag (FIBC)", "Granel ensacado", "unidad", "unidad", "kg",
  "Saco textil grande con asas, cúbico.", "unidad", ["contenido", "peso"], ["Pallet con film"], 1, ["MAT-075"], False),
 ("ADI", "Envase de aditivo", "Aditivo", ["aditivo", "plastificante", "acelerante", "desmoldante"], "Admixture container", "Aditivos",
  "envase", "envase", "litro", "Bidón o tambor plástico con etiqueta.", "envase", ["producto", "volumen"], ["Bidón de pintura", "Tambor de combustible"], 2, ["MAT-028", "MAT-083"], False),
],
"04": [
 ("FRE", "Hormigón fresco (vaciado)", "Hormigón premezclado", ["hormigon", "hormigón", "premezclado", "concreto"], "Fresh concrete", "Hormigón premezclado",
  "m3", "m3", "m3", "Masa gris en camión mixer, bomba o elemento recién vaciado.", "liquido_fresco",
  ["grado y resistencia", "tamaño máximo de árido", "asentamiento", "volumen (guía)"], ["Mortero", "Lechada"], 4,
  ["MAT-002", "MAT-031", "MAT-032", "MAT-033", "MAT-034", "MAT-035", "MAT-036"], False),
 ("PRE", "Elemento prefabricado de hormigón", "Prefabricado", ["prefabricado", "viga prefabricada", "losa alveolar"], "Precast concrete element", "Prefabricados",
  "unidad", "unidad", "unidad", "Pieza de hormigón de forma regular con marcas de izaje.", "unidad", ["tipo", "dimensiones", "armadura"], ["Bloque", "Solera"], 2, None, False),
 ("SOL", "Solera de hormigón", "Solera", ["solera", "solerilla"], "Concrete curb", "Prefabricados", "unidad", "unidad", "ml",
  "Pieza alargada de hormigón con canto redondeado o biselado.", "prisma_alargado", ["tipo", "largo"], ["Bloque", "Viga prefabricada"], 2, None, False),
 ("ADO", "Adoquín de hormigón", "Adoquín", ["adoquin", "adocreto"], "Concrete paver", "Pavimentos", "unidad", "m2 o pallet", "m2",
  "Pieza pequeña de hormigón, en pallets o instalada en patrón.", "bloque", ["formato", "espesor", "resistencia"], ["Ladrillo", "Bloque"], 3, None, False),
 ("PRO", "Probeta de hormigón", "Probeta", ["probeta", "cilindro de ensayo", "cubo de ensayo"], "Concrete test specimen", "Control de calidad",
  "unidad", "unidad", "unidad", "Cilindro o cubo pequeño de hormigón, a menudo en molde.", "unidad", ["fecha de toma", "elemento"], ["Tubo", "Bloque"], 2, None, False),
],
"05": [
 ("LAD", "Ladrillo cerámico", "Ladrillo fiscal / princesa", ["ladrillo", "ladrillo fiscal", "princesa", "titan", "ladrillo hecho a maquina"], "Clay brick", "Ladrillos",
  "unidad", "unidad o pallet", "unidad", "Pieza rojiza rectangular; puede tener perforaciones; en pallet con zunchos.",
  "bloque", ["tipo", "dimensiones", "grado"], ["Bloque de hormigón", "Adoquín", "Teja"], 3, ["MAT-023"], True),
 ("BLO", "Bloque de hormigón", "Bloque", ["bloque", "bloque de cemento", "bloque estructural"], "Concrete block (CMU)", "Bloques",
  "unidad", "unidad o pallet", "unidad", "Pieza gris rectangular con huecos grandes; en pallets o pilas.",
  "bloque", ["dimensiones", "tipo (estructural/tabique)"], ["Ladrillo", "Adoquín", "Bloque de hormigón celular"], 2, None, True),
 ("BCE", "Bloque de hormigón celular", "Bloque celular", ["hormigon celular", "bloque celular", "aac"], "Aerated concrete block", "Bloques",
  "unidad", "unidad o pallet", "unidad", "Pieza blanca liviana de aristas vivas, sin huecos.", "bloque", ["dimensiones", "densidad"], ["Bloque de hormigón", "Plumavit"], 2, None, False),
 ("BVI", "Bloque de vidrio", "Bloque de vidrio", ["bloque de vidrio", "vitroblock"], "Glass block", "Bloques", "unidad", "unidad", "unidad",
  "Pieza translúcida cuadrada.", "bloque", ["dimensiones", "diseño"], ["Cerámica"], 2, None, False),
],
"06": [
 ("ARE", "Arena", "Arena gruesa / fina", ["arena", "arena gruesa", "arena fina"], "Sand", "Áridos finos", "m3", "m3", "m3",
  "Acopio granular fino de color beige/gris.", "granel", ["granulometría", "volumen"], ["Ripio fino", "Tierra"], 4, ["MAT-003"], False),
 ("GRA", "Gravilla", "Gravilla", ["gravilla", "grava", "chancado"], "Gravel", "Áridos gruesos", "m3", "m3", "m3",
  "Acopio de piedras pequeñas.", "granel", ["tamaño", "volumen"], ["Ripio", "Bolón"], 4, ["MAT-004"], False),
 ("RIP", "Ripio / integral", "Integral", ["ripio", "integral", "estabilizado", "base estabilizada"], "Aggregate base", "Áridos mezclados", "m3", "m3", "m3",
  "Acopio de árido mezclado.", "granel", ["tipo", "volumen", "compactación"], ["Gravilla", "Tierra"], 4, ["MAT-038", "MAT-039"], False),
 ("BOL", "Bolón", "Bolón desplazador", ["bolon", "piedra bolon", "bolon desplazador"], "Cobblestone / boulder", "Áridos gruesos", "m3", "m3", "m3",
  "Piedras grandes redondeadas.", "granel", ["tamaño", "volumen"], ["Gravilla"], 3, ["MAT-040"], False),
],
"07": [
 ("PVS", "Tubo de PVC sanitario", "Tubo PVC sanitario", ["pvc sanitario", "tubo de desague", "alcantarillado", "tubo naranjo"], "PVC sewer pipe", "PVC",
  "unidad", "unidad", "m", "Tubo de pared gruesa, típicamente naranjo o gris, con campana en un extremo.",
  "cilindro_alargado", ["diámetro", "largo", "clase/espesor"], ["PVC hidráulico", "HDPE", "Ducto eléctrico"], 2, ["MAT-025", "MAT-089"], True),
 ("PVH", "Tubo de PVC hidráulico", "Tubo PVC presión", ["pvc hidraulico", "pvc presion", "tubo blanco", "tubo de agua"], "PVC pressure pipe", "PVC",
  "unidad", "unidad", "m", "Tubo blanco o gris de pared delgada, con o sin campana.",
  "cilindro_alargado", ["diámetro", "presión nominal", "largo"], ["PVC sanitario", "PPR", "Conduit"], 3, ["MAT-026", "MAT-094"], True),
 ("PPR", "Tubo de polipropileno (PPR)", "Tubo PPR", ["ppr", "termofusion", "polipropileno"], "PPR pipe", "Termofusión",
  "unidad", "unidad", "m", "Tubo verde o blanco de pared gruesa, a menudo con franjas de color.", "cilindro_alargado",
  ["diámetro", "PN", "largo"], ["PVC hidráulico", "PEX"], 3, ["MAT-091"], False),
 ("HDP", "Tubería de polietileno de alta densidad (HDPE)", "HDPE", ["hdpe", "polietileno", "pead", "tuberia negra"], "HDPE pipe", "Polietileno",
  "m", "rollo o tira", "m", "Tubo negro (a veces con franja azul), en rollos o tiras.", "rollo",
  ["diámetro", "PN", "SDR", "largo"], ["Manguera", "Conduit corrugado"], 3, ["MAT-093"], False),
 ("COB", "Cañería de cobre", "Cañería de cobre", ["cobre", "cañeria de cobre", "tubo de cobre"], "Copper pipe", "Metálicas",
  "m", "tira o rollo", "m", "Tubo delgado de color cobrizo brillante.", "cilindro_alargado", ["diámetro", "tipo (K/L/M)", "largo"], ["Tubo de bronce", "Perfil pintado"], 3, ["MAT-092"], False),
 ("ACG", "Cañería de acero galvanizado", "Cañería galvanizada", ["galvanizado", "cañeria de fierro", "tubo galvanizado"], "Galvanized steel pipe", "Metálicas",
  "unidad", "tira", "m", "Tubo metálico gris claro con hilo en los extremos.", "cilindro_alargado", ["diámetro", "schedule", "largo"], ["Perfil tubular", "Barra lisa"], 3, None, False),
 ("CON", "Conexión de tubería (codo, tee, copla)", "Fittings", ["codo", "tee", "copla", "terminal", "reduccion", "fitting"], "Pipe fitting", "Conexiones",
  "unidad", "unidad", "unidad", "Pieza corta con ángulos o derivaciones, del mismo material que el tubo.", "unidad",
  ["tipo", "diámetro", "material"], ["Válvula", "Ferretería menor"], 4, ["MAT-090"], False),
 ("COR", "Tubería corrugada de drenaje", "Tubo corrugado", ["corrugado", "dren", "tubo drenaje"], "Corrugated drainage pipe", "Drenaje",
  "m", "rollo o tira", "m", "Tubo con anillos corrugados, negro o amarillo.", "rollo", ["diámetro", "perforado o no"], ["Conduit eléctrico", "HDPE"], 2, None, False),
],
"08": [
 ("WC", "Inodoro", "WC", ["wc", "inodoro", "taza"], "Toilet", "Artefactos", "unidad", "unidad", "unidad",
  "Artefacto cerámico blanco, embalado en caja o instalado.", "unidad", ["modelo", "tipo de descarga"], ["Lavamanos en caja"], 1, None, False),
 ("LAV", "Lavamanos", "Lavamanos", ["lavamanos", "lavatorio"], "Washbasin", "Artefactos", "unidad", "unidad", "unidad",
  "Artefacto cerámico cóncavo.", "unidad", ["modelo", "con o sin pedestal"], ["Lavaplatos", "Inodoro en caja"], 1, None, False),
 ("LVP", "Lavaplatos", "Lavaplatos", ["lavaplatos", "lavaplato", "cubierta"], "Kitchen sink", "Artefactos", "unidad", "unidad", "unidad",
  "Cubeta metálica o de resina.", "unidad", ["medidas", "número de cubetas"], ["Lavamanos"], 2, None, False),
 ("GRI", "Grifería", "Llave / monomando", ["griferia", "llave", "monomando", "llave de paso"], "Faucet", "Grifería", "unidad", "unidad", "unidad",
  "Pieza metálica cromada pequeña, normalmente en caja.", "unidad", ["modelo", "tipo"], ["Válvula", "Conexión"], 3, None, False),
 ("VAL", "Válvula", "Llave de paso", ["valvula", "llave de paso", "llave de bola"], "Valve", "Válvulas", "unidad", "unidad", "unidad",
  "Cuerpo metálico o plástico con manilla.", "unidad", ["tipo", "diámetro"], ["Grifería", "Conexión"], 3, None, False),
 ("CAM", "Cámara de inspección", "Cámara / registro", ["camara", "camara de inspeccion", "registro", "tapa de camara"], "Inspection chamber", "Alcantarillado",
  "unidad", "unidad", "unidad", "Caja plástica o de hormigón, o tapa circular/cuadrada en el suelo.", "unidad", ["tipo", "dimensiones"], ["Tapa eléctrica", "Prefabricado"], 2, None, False),
 ("CAL", "Calefont / termo", "Calefont", ["calefont", "termo", "calentador"], "Water heater", "Equipos", "unidad", "unidad", "unidad",
  "Equipo rectangular blanco, en caja o instalado.", "unidad", ["capacidad", "combustible"], ["Tablero eléctrico"], 1, None, False),
],
"09": [
 ("CBL", "Cable eléctrico en carrete", "Cable", ["cable", "carrete", "conductor", "thhn"], "Electrical cable reel", "Conductores",
  "m", "carrete o rollo", "m", "Rollo o carrete de cable con aislación de color.", "rollo", ["sección", "tipo", "largo"], ["Manguera", "Alambre"], 2, None, False),
 ("COD", "Cordón eléctrico", "Cordón / extensión", ["cordon", "alargador", "extension", "cordon electrico"], "Power cord", "Conductores",
  "m", "rollo", "m", "Cable flexible con chaqueta, enrollado.", "rollo", ["sección", "número de conductores"], ["Cable", "Manguera"], 2, ["MAT-103"], False),
 ("DUC", "Ducto / conduit eléctrico", "Conduit", ["conduit", "ducto", "tubo electrico", "emt", "corrugado electrico"], "Electrical conduit", "Canalizaciones",
  "unidad", "tira o rollo", "m", "Tubo delgado (PVC, metálico o corrugado flexible).", "cilindro_alargado", ["diámetro", "material"], ["PVC hidráulico", "Corrugado de drenaje"], 3, None, False),
 ("TAB", "Tablero eléctrico", "Tablero", ["tablero", "tablero electrico", "tablero de faena", "caja de distribucion"], "Electrical panel", "Tableros",
  "unidad", "unidad", "unidad", "Caja metálica o plástica con puerta y protecciones.", "unidad", ["capacidad", "número de circuitos"], ["Calefont", "Caja de herramientas"], 2, None, False),
 ("ENC", "Enchufe / interruptor", "Enchufe", ["enchufe", "interruptor", "toma", "enchufe industrial"], "Socket / switch", "Accesorios", "unidad", "unidad", "unidad",
  "Pieza pequeña plástica, en caja o instalada.", "unidad", ["tipo", "amperaje"], ["Caja de derivación"], 4, ["MAT-104"], False),
 ("LUM", "Luminaria / foco de faena", "Foco LED", ["foco", "reflector", "luminaria", "foco led"], "Work light", "Iluminación", "unidad", "unidad", "unidad",
  "Foco o reflector, a veces en trípode.", "unidad", ["potencia"], ["Torre de iluminación"], 2, None, False),
],
"10": [
 ("LMI", "Lana mineral / lana de vidrio", "Lana mineral", ["lana mineral", "lana de vidrio", "aislanglass", "lana"], "Mineral wool", "Aislación térmica",
  "rollo", "rollo o paquete", "m2", "Rollo o panel fibroso amarillo/gris, embalado en plástico.", "rollo", ["espesor", "densidad", "m² por rollo"], ["Plumavit", "Espuma"], 2, ["MAT-022"], False),
 ("EPS", "Poliestireno expandido", "Plumavit", ["plumavit", "aislapol", "poliestireno", "eps"], "Expanded polystyrene (EPS)", "Aislación térmica",
  "plancha", "plancha o paquete", "m2", "Plancha blanca de perlas visibles.", "plancha", ["espesor", "densidad"], ["Hormigón celular", "Poliuretano"], 2, None, False),
 ("PUR", "Panel aislado (poliuretano)", "Panel sándwich", ["panel sandwich", "panel aislado", "pir", "poliuretano"], "Insulated sandwich panel", "Aislación térmica",
  "unidad", "ml o unidad", "m2", "Panel con dos caras metálicas y núcleo de espuma visible en el canto.", "plancha", ["espesor", "largo"], ["Plancha de zinc", "Plancha de acero"], 2, ["MAT-087"], False),
 ("CBU", "Cinta de butilo / sello", "Cinta butilo", ["butilo", "cinta selladora", "sello"], "Butyl tape", "Sellos", "rollo", "rollo", "m",
  "Rollo pequeño de cinta gris o negra.", "rollo", ["dimensiones"], ["Cinta de papel", "Cinta aisladora"], 3, ["MAT-088"], False),
],
"11": [
 ("MAS", "Membrana asfáltica", "Membrana asfáltica", ["membrana", "membrana asfaltica", "rollo asfaltico"], "Bituminous membrane", "Membranas",
  "rollo", "rollo", "m2", "Rollo negro con terminación de aluminio, gravilla o film.", "rollo", ["espesor", "terminación", "m² por rollo"], ["Fieltro", "Polietileno negro"], 2, None, False),
 ("FIE", "Fieltro asfáltico", "Fieltro", ["fieltro", "papel fieltro", "fieltro 15 lb"], "Asphalt felt", "Membranas", "rollo", "rollo", "m2",
  "Rollo negro delgado, de papel impregnado.", "rollo", ["gramaje", "m² por rollo"], ["Membrana asfáltica"], 3, ["MAT-030"], False),
 ("POL", "Lámina de polietileno", "Polietileno", ["polietileno", "nylon", "film", "plastico"], "Polyethylene sheet", "Barreras", "rollo", "rollo", "m2",
  "Rollo de film plástico transparente o negro.", "rollo", ["espesor", "m² por rollo"], ["Malla raschel", "Membrana"], 3, ["MAT-027"], False),
 ("IML", "Impermeabilizante líquido", "Impermeabilizante", ["impermeabilizante", "hidrorepelente", "pintura asfaltica"], "Liquid waterproofing", "Líquidos",
  "envase", "tineta o bidón", "litro", "Tineta o bidón con etiqueta.", "envase", ["producto", "volumen"], ["Pintura", "Aditivo"], 3, None, False),
 ("GEO", "Geotextil", "Geotextil", ["geotextil", "geomembrana"], "Geotextile", "Geosintéticos", "rollo", "rollo", "m2",
  "Rollo grande de tela sintética blanca o negra.", "rollo", ["gramaje", "ancho"], ["Polietileno", "Malla raschel"], 2, None, False),
],
"12": [
 ("YCS", "Plancha de yeso-cartón", "Volcanita", ["volcanita", "yeso carton", "drywall", "plancha de yeso"], "Gypsum board", "Tabiquería",
  "plancha", "plancha", "m2", "Plancha blanca, gris o verde con papel en la cara; pila de cantos lisos.", "plancha",
  ["espesor", "tipo (estándar/RH/RF)", "formato"], ["Fibrocemento", "OSB pintado"], 3, ["MAT-020", "MAT-021"], False),
 ("FIB", "Plancha de fibrocemento", "Fibrocemento", ["fibrocemento", "internit", "permanit", "superboard"], "Fiber cement board", "Revestimientos",
  "plancha", "plancha", "m2", "Plancha gris claro rígida, superficie lisa o texturada.", "plancha", ["espesor", "formato"], ["Yeso-cartón", "Hormigón"], 3, None, False),
 ("ZIN", "Plancha de zinc / acero prepintado", "Zinc", ["zinc", "plancha de zinc", "calamina", "zinc alum", "pv4"], "Metal roofing sheet", "Cubiertas",
  "plancha", "plancha o ml", "m2", "Plancha metálica ondulada o trapezoidal, brillante o prepintada.", "plancha", ["espesor", "perfil", "largo", "color"], ["Panel aislado", "Plancha lisa de acero"], 2, ["MAT-085", "MAT-086"], False),
 ("TAS", "Teja asfáltica", "Teja asfáltica", ["teja asfaltica", "shingle"], "Asphalt shingle", "Cubiertas", "paquete", "paquete", "m2",
  "Paquetes rectangulares de tejas con gravilla de color.", "bloque", ["modelo", "m² por paquete"], ["Membrana", "Cerámica"], 3, ["MAT-029"], False),
 ("TEC", "Teja cerámica / de hormigón", "Teja", ["teja", "teja colonial", "teja de hormigon"], "Roof tile", "Cubiertas", "unidad", "unidad o pallet", "m2",
  "Pieza curva o plana rojiza/gris, apilada.", "bloque", ["modelo"], ["Ladrillo", "Teja asfáltica"], 3, None, False),
 ("CER", "Cerámica / porcelanato en caja", "Cerámica", ["ceramica", "porcelanato", "baldosa", "palmeta"], "Ceramic tile (boxed)", "Revestimientos",
  "caja", "caja o m2", "m2", "Cajas de cartón planas con imagen del producto, apiladas.", "bloque", ["formato", "m² por caja", "modelo"], ["Teja asfáltica en paquete"], 3, None, False),
 ("SID", "Revestimiento siding", "Siding", ["siding", "tinglado", "revestimiento"], "Siding", "Revestimientos", "unidad", "unidad", "m2",
  "Tablas largas de PVC, fibrocemento o madera.", "prisma_alargado", ["material", "largo"], ["Tabla de madera", "Perfil"], 3, None, False),
 ("PAC", "Plancha de acero lisa", "Plancha de acero", ["plancha de acero", "plancha lac", "plancha laf", "chapa"], "Steel plate", "Planchas metálicas",
  "plancha", "plancha", "kg", "Plancha metálica plana gris oscuro o brillante.", "plancha", ["espesor", "formato", "calidad"], ["Zinc liso", "Panel de moldaje"], 3, ["MAT-060", "MAT-061", "MAT-062"], False),
],
"13": [
 ("MTC", "Perfil Metalcon (acero galvanizado liviano)", "Metalcon", ["metalcon", "montante", "canal", "perfil galvanizado"], "Light gauge steel stud", "Perfiles livianos",
  "unidad", "unidad o paquete", "unidad", "Perfil delgado galvanizado en C o U, en paquetes.", "prisma_alargado",
  ["tipo (montante/canal)", "dimensiones", "espesor", "largo"], ["Costanera", "Ángulo"], 3, ["MAT-018", "MAT-019"], False),
 ("TUC", "Perfil tubular cuadrado/rectangular", "Perfil tubular", ["perfil cuadrado", "perfil rectangular", "tubular", "cajon"], "Hollow structural section", "Perfiles estructurales",
  "tira", "tira", "kg", "Tubo de sección cuadrada o rectangular; extremos huecos visibles.", "prisma_alargado",
  ["dimensiones", "espesor", "largo", "calidad"], ["Tubo galvanizado", "Costanera"], 2, ["MAT-049", "MAT-050", "MAT-051", "MAT-052", "MAT-053"], False),
 ("ANG", "Perfil ángulo (L)", "Ángulo", ["angulo", "perfil L", "esquinero metalico"], "Steel angle", "Perfiles estructurales",
  "tira", "tira", "kg", "Perfil en L, extremos en forma de L.", "prisma_alargado", ["alas", "espesor", "largo"], ["Metalcon canal", "Pletina"], 3, ["MAT-054", "MAT-055", "MAT-056", "MAT-057"], False),
 ("COS", "Costanera (perfil C)", "Costanera", ["costanera", "perfil c", "canal atiesado"], "C purlin", "Perfiles estructurales",
  "tira", "tira", "kg", "Perfil en C con labios, de acero.", "prisma_alargado", ["dimensiones", "espesor", "largo"], ["Metalcon", "Perfil U"], 3, ["MAT-058"], False),
 ("PLE", "Pletina", "Pletina", ["pletina", "platina", "fleje"], "Flat bar", "Perfiles estructurales", "tira", "tira", "kg",
  "Barra plana rectangular delgada.", "prisma_alargado", ["ancho", "espesor", "largo"], ["Ángulo", "Barra lisa"], 3, ["MAT-059"], False),
 ("IHE", "Perfil I / H laminado", "Viga IPE / HEA", ["viga i", "ipe", "hea", "doble t", "perfil h"], "I-beam / H-beam", "Perfiles estructurales",
  "tira", "tira", "kg", "Perfil con alma y dos alas, sección en I o H.", "prisma_alargado", ["denominación", "largo", "calidad"], ["Costanera doble", "Viga armada"], 2, None, False),
],
"14": [
 ("PIN", "Tineta / galón de pintura", "Pintura", ["pintura", "tineta", "galon", "esmalte", "latex", "anticorrosivo"], "Paint can / bucket", "Pinturas",
  "envase", "envase", "litro", "Envase cilíndrico metálico o plástico con etiqueta.", "envase", ["producto", "color", "volumen"], ["Impermeabilizante", "Pasta muro"], 2, ["MAT-076", "MAT-077", "MAT-078"], False),
 ("SPR", "Aerosol / spray", "Spray", ["spray", "aerosol", "pintura spray"], "Spray can", "Pinturas", "unidad", "unidad", "unidad",
  "Lata pequeña cilíndrica con tapa.", "unidad", ["color", "volumen"], ["Envase de silicona"], 3, ["MAT-079"], False),
 ("PAS", "Pasta / masilla", "Pasta muro", ["pasta muro", "masilla", "huincha de junta"], "Joint compound", "Preparación", "envase", "tineta o caja", "kg",
  "Tineta o caja.", "envase", ["producto", "peso"], ["Pintura"], 3, None, False),
 ("PUE", "Puerta", "Puerta", ["puerta", "hoja de puerta", "marco"], "Door", "Carpintería", "unidad", "unidad", "unidad",
  "Hoja rectangular (madera, MDF, metálica), apilada de canto o instalada.", "plancha", ["medidas", "tipo", "cerradura"], ["Tablero", "Panel"], 2, None, False),
 ("VEN", "Ventana", "Ventana de aluminio / PVC", ["ventana", "termopanel", "marco de ventana"], "Window", "Carpintería", "unidad", "unidad", "unidad",
  "Marco con vidrio, apoyado de canto en caballetes.", "unidad", ["medidas", "material", "tipo de vidrio"], ["Vidrio suelto", "Puerta vidriada"], 2, None, False),
 ("PIS", "Piso flotante / vinílico en caja", "Piso flotante", ["piso flotante", "piso vinilico", "spc", "laminado"], "Laminate flooring (boxed)", "Pisos",
  "caja", "caja o m2", "m2", "Cajas planas alargadas apiladas.", "bloque", ["modelo", "m² por caja"], ["Cerámica en caja"], 3, None, False),
 ("MUE", "Mueble / cubierta de cocina", "Mueble", ["mueble", "cubierta", "closet", "vanitorio"], "Cabinet / countertop", "Muebles", "unidad", "unidad", "unidad",
  "Caja o módulo de melamina, embalado o instalado.", "unidad", ["modelo", "medidas"], ["Puerta", "Caja de cartón"], 2, None, False),
],
"15": [
 ("TAL", "Taladro / atornillador", "Taladro", ["taladro", "atornillador", "rotomartillo", "percutor"], "Drill / driver", "Herramientas eléctricas",
  "unidad", "unidad", "unidad", "Herramienta con empuñadura de pistola y mandril; con o sin batería.", "unidad", ["marca y modelo", "número de serie"], ["Esmeril", "Sierra"], 2, None, False),
 ("ESM", "Esmeril angular", "Galletera", ["esmeril", "galletera", "amoladora"], "Angle grinder", "Herramientas eléctricas", "unidad", "unidad", "unidad",
  "Herramienta alargada con disco en ángulo y protector.", "unidad", ["diámetro de disco", "número de serie"], ["Taladro", "Sierra circular"], 2, None, False),
 ("SCI", "Sierra circular / ingleteadora", "Sierra", ["sierra circular", "ingleteadora", "tronzadora"], "Circular / miter saw", "Herramientas eléctricas",
  "unidad", "unidad", "unidad", "Herramienta con disco dentado grande y protector.", "unidad", ["diámetro", "número de serie"], ["Esmeril"], 2, None, False),
 ("DIS", "Disco de corte / desbaste", "Disco", ["disco de corte", "disco de desbaste", "disco diamantado"], "Cutting disc", "Consumibles", "unidad", "unidad o caja", "unidad",
  "Disco plano delgado con etiqueta central.", "unidad", ["diámetro", "material a cortar"], ["Lija", "Tapa"], 4, ["MAT-073", "MAT-074"], False),
 ("BRO", "Broca", "Broca", ["broca", "broca sds", "mecha"], "Drill bit", "Consumibles", "unidad", "unidad", "unidad",
  "Pieza metálica delgada helicoidal.", "unidad", ["diámetro", "tipo"], ["Tornillo largo", "Clavo"], 4, ["MAT-106"], False),
 ("CAR", "Carretilla", "Carretilla", ["carretilla", "carro", "buggy"], "Wheelbarrow", "Herramientas manuales", "unidad", "unidad", "unidad",
  "Batea metálica con una rueda y dos mangos.", "unidad", ["capacidad"], ["Betonera pequeña"], 1, None, False),
 ("PAL", "Pala / chuzo", "Pala", ["pala", "chuzo", "picota", "rastrillo"], "Shovel / pickaxe", "Herramientas manuales", "unidad", "unidad", "unidad",
  "Herramienta de mango largo con hoja o punta.", "unidad", [], ["Escoba", "Rastrillo"], 2, None, False),
 ("MED", "Instrumento de medición", "Huincha / nivel", ["huincha", "nivel", "nivel laser", "flexometro"], "Measuring tool", "Instrumentos", "unidad", "unidad", "unidad",
  "Huincha enrollable, nivel de burbuja o equipo láser.", "unidad", ["tipo", "número de serie"], ["Herramienta menor"], 3, ["MAT-107"], False),
 ("SOL", "Equipo de soldar", "Soldadora", ["soldadora", "maquina de soldar", "inverter"], "Welding machine", "Herramientas eléctricas", "unidad", "unidad", "unidad",
  "Caja metálica con cables y pinza.", "unidad", ["tipo", "amperaje", "número de serie"], ["Generador pequeño", "Compresor"], 2, None, False),
 ("ELC", "Electrodo / soldadura en caja", "Electrodos", ["electrodo", "soldadura", "varilla de soldar"], "Welding electrodes", "Consumibles", "kg", "caja", "kg",
  "Caja o paquete con varillas delgadas recubiertas.", "envase", ["tipo", "diámetro", "peso"], ["Paquete de clavos"], 3, ["MAT-071", "MAT-072"], False),
],
"16": [
 ("EXC", "Excavadora", "Excavadora", ["excavadora", "retroexcavadora oruga", "maquina excavadora"], "Excavator", "Movimiento de tierra",
  "unidad", "arriendo (hora/día)", "hora", "Máquina con brazo articulado y balde, sobre orugas.", "equipo", ["modelo", "patente/ID", "horómetro"], ["Retroexcavadora"], 1, None, False),
 ("RET", "Retroexcavadora", "Retro", ["retroexcavadora", "retro", "jcb"], "Backhoe loader", "Movimiento de tierra", "unidad", "arriendo", "hora",
  "Tractor con pala frontal y brazo trasero, sobre ruedas.", "equipo", ["modelo", "ID", "horómetro"], ["Excavadora", "Cargador frontal"], 1, None, False),
 ("MIN", "Minicargador", "Bobcat", ["minicargador", "bobcat", "skid steer"], "Skid steer loader", "Movimiento de tierra", "unidad", "arriendo", "hora",
  "Máquina compacta con pala frontal y cabina central.", "equipo", ["modelo", "ID"], ["Retroexcavadora"], 1, None, False),
 ("GRU", "Grúa", "Grúa torre / grúa móvil", ["grua", "grua torre", "pluma", "grua horquilla"], "Crane", "Izaje", "unidad", "arriendo", "día",
  "Estructura alta reticulada (torre) o brazo telescópico sobre camión.", "equipo", ["tipo", "capacidad", "ID"], ["Andamio alto", "Torre de iluminación"], 1, None, False),
 ("HOR", "Grúa horquilla", "Grúa horquilla", ["grua horquilla", "montacargas", "yale"], "Forklift", "Izaje", "unidad", "arriendo", "hora",
  "Vehículo con mástil vertical y horquillas delanteras.", "equipo", ["modelo", "capacidad", "ID"], ["Manipulador telescópico"], 1, None, False),
 ("CAM", "Camión", "Camión tolva / mixer", ["camion", "tolva", "mixer", "camion pluma"], "Truck", "Transporte", "unidad", "servicio", "viaje",
  "Vehículo pesado; tolva, tambor giratorio (mixer) o pluma.", "equipo", ["tipo", "patente"], ["Bomba de hormigón"], 1, None, False),
 ("BOM", "Bomba de hormigón", "Bomba", ["bomba de hormigon", "bomba pluma", "bomba estacionaria"], "Concrete pump", "Hormigonado", "unidad", "servicio", "m3",
  "Camión con pluma articulada o equipo remolcado con tolva.", "equipo", ["tipo", "ID"], ["Grúa", "Camión pluma"], 1, None, False),
],
"17": [
 ("GEN", "Generador eléctrico", "Generador", ["generador", "grupo electrogeno"], "Generator", "Energía", "unidad", "arriendo (día)", "día",
  "Caja metálica insonorizada o equipo abierto con motor y tanque.", "equipo", ["potencia", "ID del arrendador", "horómetro"], ["Compresor", "Soldadora"], 1, None, False),
 ("PCO", "Placa compactadora", "Placa vibradora", ["placa compactadora", "placa vibradora", "compactadora"], "Plate compactor", "Compactación", "unidad", "arriendo", "día",
  "Equipo con placa metálica inferior, motor y manillar.", "equipo", ["modelo", "ID"], ["Vibropisón"], 2, None, False),
 ("VPI", "Vibropisón (canguro)", "Canguro", ["vibropison", "canguro", "apisonador"], "Rammer", "Compactación", "unidad", "arriendo", "día",
  "Equipo vertical con zapata pequeña inferior y manillar.", "equipo", ["modelo", "ID"], ["Placa compactadora"], 2, None, False),
 ("BET", "Betonera", "Betonera", ["betonera", "trompo", "mezcladora"], "Concrete mixer", "Hormigonado", "unidad", "arriendo", "día",
  "Tambor giratorio inclinado sobre bastidor con ruedas.", "equipo", ["capacidad", "ID"], ["Carretilla", "Mixer"], 1, None, False),
 ("VIB", "Vibrador de inmersión", "Sonda vibradora", ["vibrador", "sonda", "vibrador de hormigon"], "Concrete vibrator", "Hormigonado", "unidad", "arriendo", "día",
  "Motor pequeño con manguera flexible y sonda.", "equipo", ["modelo", "ID"], ["Manguera", "Cordón"], 3, None, False),
 ("COM", "Compresor", "Compresor", ["compresor", "compresor de aire"], "Air compressor", "Aire comprimido", "unidad", "arriendo", "día",
  "Equipo con tanque o carro remolcable y mangueras.", "equipo", ["capacidad", "ID"], ["Generador"], 2, None, False),
 ("TIL", "Torre de iluminación", "Torre de luz", ["torre de iluminacion", "torre de luz"], "Light tower", "Iluminación", "unidad", "arriendo", "día",
  "Remolque con mástil y focos.", "equipo", ["ID"], ["Grúa pequeña"], 1, None, False),
 ("BAN", "Baño químico", "Baño químico", ["baño quimico", "baño portatil"], "Portable toilet", "Instalación de faenas", "unidad", "arriendo (mes)", "mes",
  "Cabina plástica de color con puerta.", "equipo", ["ID del arrendador"], ["Caseta"], 1, None, False),
 ("CON", "Contenedor / módulo de faena", "Contenedor", ["contenedor", "container", "modulo", "oficina de faena"], "Site container", "Instalación de faenas", "unidad", "arriendo (mes)", "mes",
  "Caja metálica grande corrugada o módulo con ventanas.", "equipo", ["tipo", "ID"], ["Camión"], 1, None, False),
],
"18": [
 ("CAS", "Casco de seguridad", "Casco", ["casco", "casco de seguridad"], "Safety helmet", "Protección de cabeza", "unidad", "unidad", "unidad",
  "Casco rígido de color, con o sin barbiquejo.", "unidad", ["clase", "fecha de fabricación"], ["Gorro", "Balde"], 2, ["MAT-098"], False),
 ("CHA", "Chaleco reflectante", "Chaleco geólogo", ["chaleco", "chaleco reflectante", "geologo"], "High-visibility vest", "Ropa", "unidad", "unidad", "unidad",
  "Prenda de color flúor con bandas reflectantes.", "unidad", ["talla"], ["Polera", "Malla raschel"], 2, ["MAT-099"], False),
 ("GUA", "Guantes de seguridad", "Guantes", ["guantes", "guante cabritilla", "guante soldador"], "Work gloves", "Protección de manos", "par", "par", "par",
  "Guantes de cuero, nitrilo o tela.", "unidad", ["tipo", "talla"], ["Paño", "Bolsa"], 4, ["MAT-095", "MAT-096"], False),
 ("LEN", "Lentes de seguridad", "Lentes", ["lentes", "antiparras", "gafas"], "Safety glasses", "Protección visual", "unidad", "unidad", "unidad",
  "Gafas transparentes u oscuras.", "unidad", ["tipo"], [], 4, ["MAT-097"], False),
 ("ARN", "Arnés de seguridad", "Arnés", ["arnes", "arnes de seguridad", "cola de vida", "linea de vida"], "Safety harness", "Trabajo en altura", "unidad", "unidad", "unidad",
  "Correas con argollas metálicas; con cuerda/estrobo.", "unidad", ["certificación", "fecha de inspección"], ["Eslinga", "Cuerda"], 3, None, False),
 ("ZAP", "Calzado de seguridad", "Zapato de seguridad", ["zapato de seguridad", "botin", "bota de goma"], "Safety boots", "Calzado", "par", "par", "par",
  "Calzado con puntera reforzada.", "unidad", ["talla", "tipo de puntera"], [], 4, ["MAT-101"], False),
 ("RES", "Respirador / mascarilla", "Respirador", ["respirador", "mascarilla", "medio rostro"], "Respirator", "Protección respiratoria", "unidad", "unidad", "unidad",
  "Máscara con filtros laterales o mascarilla desechable.", "unidad", ["tipo de filtro"], [], 4, ["MAT-100"], False),
 ("ROP", "Ropa de trabajo / traje de agua", "Traje de agua", ["traje de agua", "overol", "ropa de trabajo", "impermeable"], "Workwear / rain suit", "Ropa",
  "unidad", "unidad", "unidad", "Prenda doblada en bolsa o colgada; amarilla o naranja si es de agua.", "unidad", ["talla", "tipo"], ["Chaleco reflectante", "Polietileno"], 4, ["MAT-102"], False),
],
"19": [
 ("ALZ", "Alzaprima metálica telescópica", "Alzaprima / puntal", ["alzaprima", "puntal", "puntal metalico"], "Steel shoring prop", "Apuntalamiento",
  "unidad", "unidad (arriendo)", "día", "Tubo metálico vertical telescópico con placas en los extremos y pasador.",
  "cilindro_alargado", ["altura regulable", "capacidad", "propietario (arriendo o propio)"], ["Pie derecho de madera", "Tubo de andamio"], 2, None, True),
 ("MAR", "Marco de andamio", "Andamio europeo / marco", ["andamio", "marco de andamio", "cuerpo de andamio"], "Scaffold frame", "Andamios",
  "unidad", "cuerpo o unidad (arriendo)", "día", "Marco tubular en H o escalera; en pila o armado.", "estructura",
  ["sistema", "dimensiones", "certificación"], ["Escalera", "Armadura prearmada"], 2, None, True),
 ("TAN", "Tubo de andamio", "Tubo andamio", ["tubo de andamio", "tubo y abrazadera"], "Scaffold tube", "Andamios", "unidad", "unidad", "día",
  "Tubo metálico galvanizado recto.", "cilindro_alargado", ["largo"], ["Alzaprima", "Cañería galvanizada"], 3, None, False),
 ("PLT", "Plataforma de andamio", "Tablón / plataforma", ["plataforma", "tablon", "plataforma metalica"], "Scaffold platform", "Andamios", "unidad", "unidad", "día",
  "Plancha metálica perforada o tablón con ganchos en los extremos.", "plancha", ["largo", "capacidad"], ["Tabla", "Plancha de acero"], 3, None, False),
 ("DIA", "Diagonal / cruceta de andamio", "Cruceta", ["diagonal", "cruceta", "arriostramiento"], "Scaffold brace", "Andamios", "unidad", "unidad", "día",
  "Barra delgada con ganchos o pasadores en los extremos.", "prisma_alargado", ["largo"], ["Tubo", "Barra lisa"], 3, None, False),
 ("ESC", "Escalera", "Escalera tijera / extensible", ["escalera", "escalera tijera", "escalera de aluminio"], "Ladder", "Acceso", "unidad", "unidad", "unidad",
  "Dos largueros paralelos con peldaños.", "unidad", ["altura", "material"], ["Marco de andamio", "Escalerilla"], 2, None, False),
 ("VIA", "Viga de moldaje / vigueta", "Viga de moldaje", ["viga de moldaje", "vigueta", "viga h20"], "Formwork beam", "Apuntalamiento", "unidad", "unidad (arriendo)", "día",
  "Viga de madera (alma y alas) o aluminio, color amarillo frecuente.", "prisma_alargado", ["largo", "sistema"], ["Viga de madera", "Cuartón"], 2, None, False),
],
"20": [
 ("CLA", "Clavos", "Clavo corriente", ["clavo", "clavos", "puntas"], "Nails", "Fijaciones", "kg", "caja o kg", "kg",
  "Caja, bolsa o paquete con clavos (en foto se cuentan envases, no clavos).", "envase", ["largo", "tipo", "peso"], ["Tornillos", "Electrodos"], 3, ["MAT-015", "MAT-016"], False),
 ("TOR", "Tornillos", "Tornillo autoperforante / volcanita", ["tornillo", "autoperforante", "tornillo volcanita"], "Screws", "Fijaciones", "caja", "caja", "unidad",
  "Caja pequeña de cartón o plástico.", "envase", ["tipo", "medida", "unidades por caja"], ["Clavos", "Pernos"], 3, ["MAT-017"], False),
 ("PER", "Pernos, tuercas y golillas", "Perno", ["perno", "tuerca", "golilla", "barra roscada", "anclaje"], "Bolts, nuts and washers", "Fijaciones", "unidad", "caja o unidad", "unidad",
  "Piezas metálicas roscadas pequeñas, en cajas o bolsas.", "unidad", ["diámetro", "largo", "grado", "terminación"], ["Tornillo", "Barra corrugada corta"], 4,
  ["MAT-063", "MAT-064", "MAT-065", "MAT-066", "MAT-067", "MAT-068", "MAT-069", "MAT-070"], False),
 ("TAR", "Tarugos / anclajes", "Tarugo", ["tarugo", "anclaje quimico", "expansion"], "Wall plugs / anchors", "Fijaciones", "caja", "caja", "unidad",
  "Piezas plásticas o metálicas pequeñas en caja.", "envase", ["tipo", "medida"], ["Tornillos"], 4, None, False),
 ("CIN", "Cinta adhesiva", "Cinta de papel / aisladora", ["cinta", "masking", "cinta de papel", "cinta aisladora", "huincha"], "Adhesive tape", "Consumibles", "rollo", "rollo", "rollo",
  "Rollo pequeño de cinta.", "rollo", ["ancho", "tipo"], ["Cinta butilo", "Huincha de medir"], 3, ["MAT-105"], False),
 ("SIL", "Silicona / sellante en cartucho", "Silicona", ["silicona", "sellante", "poliuretano", "cartucho"], "Sealant cartridge", "Sellos", "unidad", "unidad o caja", "unidad",
  "Cartucho cilíndrico con boquilla.", "unidad", ["tipo", "color"], ["Spray"], 3, None, False),
 ("MRA", "Malla raschel", "Malla raschel", ["malla raschel", "malla sombra", "malla de cierre"], "Shade net", "Cierres", "rollo", "rollo", "m2",
  "Rollo de malla tejida (verde, negra o blanca) o instalada en cierros.", "rollo", ["porcentaje de sombra", "dimensiones"], ["Polietileno", "Geotextil", "Malla electrosoldada (enrollada)"], 2, ["MAT-108"], False),
 ("CON", "Cono / separador de moldaje", "Cono plástico", ["cono", "cono de moldaje", "distanciador"], "Formwork cone / spacer", "Accesorios de moldaje", "bolsa", "bolsa", "unidad",
  "Pieza plástica cónica pequeña.", "unidad", ["medida", "cantidad por bolsa"], ["Separador de armadura"], 4, ["MAT-084"], False),
],
}


def construir() -> list[dict]:
    clases, n = [], 0
    for num, filas in _C.items():
        pref, familia = FAMILIAS[num]
        for (suf, tecnico, comercial, sin, en, sub, ui, uc, uco, visual, geom, novis, conf, dif, mats, prio) in filas:
            n += 1
            clases.append({
                "id": f"FDS-{n:04d}", "codigo": f"{pref}-{suf}", "familia_num": num, "categoria": familia,
                "subcategoria": sub, "nombre_tecnico": tecnico, "nombre_comercial": comercial,
                "sinonimos_cl": sin, "nombre_en": en,
                "unidad_inventario": ui, "unidad_compra": uc, "unidad_consumo": uco,
                "caracteristicas_visuales": visual, "geometria": geom, "metodo_conteo": METODOS[geom],
                "atributos_no_visuales": novis, "confusiones": conf,
                "dificultad_visual": DIFICULTAD[dif], "dificultad_nivel": dif,
                "mapeo_faena_mat": mats, "prioritaria": prio, "estado": "PROPUESTA", "version": VERSION_CATALOGO,
            })
    return clases


CLASES = construir()
POR_ID = {c["id"]: c for c in CLASES}
POR_CODIGO = {c["codigo"]: c for c in CLASES}


def buscar(clase: str | None) -> dict | None:
    """Acepta id (FDS-0001) o código (MAD-TAB)."""
    if not clase:
        return None
    return POR_ID.get(clase) or POR_CODIGO.get(clase.upper())


def _plano(c: dict) -> dict:
    return {k: (" | ".join(v) if isinstance(v, list) else ("" if v is None else v)) for k, v in c.items()}


def a_csv(clases: list[dict] = CLASES) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(clases[0].keys()))
    w.writeheader()
    for c in clases:
        w.writerow(_plano(c))
    return "\ufeff" + buf.getvalue()


def exportar(carpeta: Path) -> dict[str, Path]:
    """Escribe catalogo_materiales.json / .csv / .xlsx."""
    import pandas as pd
    carpeta.mkdir(parents=True, exist_ok=True)
    rutas = {"json": carpeta / "catalogo_materiales.json", "csv": carpeta / "catalogo_materiales.csv",
             "xlsx": carpeta / "catalogo_materiales.xlsx"}
    rutas["json"].write_text(json.dumps({"version": VERSION_CATALOGO, "total": len(CLASES), "familias":
                                         {k: v[1] for k, v in FAMILIAS.items()}, "clases": CLASES},
                                        ensure_ascii=False, indent=2), encoding="utf-8")
    rutas["csv"].write_text(a_csv(), encoding="utf-8")
    df = pd.DataFrame([_plano(c) for c in CLASES])
    with pd.ExcelWriter(rutas["xlsx"], engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="Clases", index=False)
        df[df["prioritaria"] == True].to_excel(xw, sheet_name="Prioritarias", index=False)  # noqa: E712
        pd.DataFrame([{"familia": k, "prefijo": v[0], "nombre": v[1], "clases": sum(1 for c in CLASES if c["familia_num"] == k)}
                      for k, v in FAMILIAS.items()]).to_excel(xw, sheet_name="Familias", index=False)
        pd.DataFrame([{"geometria": k, "metodo_conteo": v} for k, v in METODOS.items()]).to_excel(xw, sheet_name="Métodos de conteo", index=False)
        for ws in xw.book.worksheets:
            ws.freeze_panes = "A2"
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in col[:40]) + 2))
    return rutas
