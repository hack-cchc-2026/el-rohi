# Catálogo técnico de materiales · FAENA Dataset Studio

Versión 0.1.0 · **138 clases** propuestas en 20 familias · estado: PROPUESTA (por validar con terreno y con el equipo Windows).

Archivos: `catalogo/catalogo_materiales.json`, `.csv` (UTF-8 con BOM, abre en Excel) y `.xlsx` (hojas Clases, Prioritarias, Familias, Métodos de conteo). API: `GET /api/v1/classes` (filtros `familia`, `prioritaria`, `q`, `formato=csv`) y `GET /api/v1/classes/{id o código}`. Fuente única: `app/catalogo.py`; los archivos se regeneran con `python -m app.exportar_catalogo`.

## Principios

1. **Una clase es lo que se distingue en una foto.** "Barra corrugada" es una clase; "barra Ø12 A630" no: el diámetro y la calidad no se ven con certeza en una foto de obra.
2. **No se inventan especificaciones.** Diámetros, espesores, resistencias, grados, presiones y marcas están en `atributos_no_visuales` y se toman del presupuesto, la OC o la guía. Un test impide que un nombre de clase lleve medidas.
3. **Mapeo a la plataforma** (`mapeo_faena_mat`): lista de códigos `MAT-xxx` de FAENA AI (`faena/catalogo_obra.py`, demo). Una clase visual puede corresponder a varios MAT (p. ej. `ACE-BCO` → 7 códigos de fierro estriado). Hoy quedan mapeados los **108 de 108** MAT de la demo. Si Windows crea o renumera materiales, se actualiza aquí.
4. **Método de conteo según la geometría** (prisma alargado, cilindro, plancha, saco, bloque, unidad, envase, rollo, granel, equipo, estructura). Los áridos y el hormigón fresco no se cuentan por unidades: se estiman en m³ o salen de la guía.
5. **Dificultad visual** baja · media · alta · muy alta: cuánto cuesta distinguir y contar la clase en condiciones reales.

## Grupo prioritario (validar y entrenar primero)

| Código | Clase | Geometría | Dificultad | MAT |
|---|---|---|---|---|
| `MAD-TAB` | Tabla de madera aserrada | prisma_alargado | media | MAT-081 |
| `MAD-CUA` | Cuartón de madera | prisma_alargado | media | MAT-013, MAT-080 |
| `MAD-OSB` | Tablero de hebras orientadas (OSB) | plancha | media | MAT-010, MAT-011 |
| `ACE-BCO` | Barra de acero corrugada | cilindro_alargado | alta | MAT-005, MAT-006, MAT-007, MAT-041, MAT-042, MAT-043, MAT-044 |
| `ACE-MAL` | Malla electrosoldada | plancha | alta | MAT-008, MAT-045, MAT-046 |
| `CEM-SCE` | Saco de cemento | saco | media | MAT-001 |
| `ALB-LAD` | Ladrillo cerámico | bloque | alta | MAT-023 |
| `ALB-BLO` | Bloque de hormigón | bloque | media | — |
| `TUB-PVS` | Tubo de PVC sanitario | cilindro_alargado | media | MAT-025, MAT-089 |
| `TUB-PVH` | Tubo de PVC hidráulico | cilindro_alargado | alta | MAT-026, MAT-094 |
| `AND-ALZ` | Alzaprima metálica telescópica | cilindro_alargado | media | — |
| `AND-MAR` | Marco de andamio | estructura | media | — |

Criterio: materiales de alto movimiento o alto valor en obra, que se apilan y se cuentan a mano hoy, y que cubren las geometrías difíciles (cantos de tablas, extremos de barras y tubos, sacos, bloques, planchas, equipos de arriendo).

## Clases por familia

### 01. Maderas y moldajes (`MAD`, 10 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0001 | `MAD-TAB` | Tabla de madera aserrada ⭐ | Tabla de pino | unidad | prisma_alargado | media | MAT-081 |
| FDS-0002 | `MAD-CUA` | Cuartón de madera ⭐ | Pino dimensionado 2×4 | unidad | prisma_alargado | media | MAT-013, MAT-080 |
| FDS-0003 | `MAD-LIS` | Listón de madera | Listón de pino | unidad | prisma_alargado | alta | MAT-014 |
| FDS-0004 | `MAD-VIG` | Viga de madera | Viga de pino | unidad | prisma_alargado | media | — |
| FDS-0005 | `MAD-OSB` | Tablero de hebras orientadas (OSB) ⭐ | Plancha OSB | plancha | plancha | media | MAT-010, MAT-011 |
| FDS-0006 | `MAD-TER` | Tablero contrachapado (terciado) | Terciado estructural | plancha | plancha | media | MAT-082 |
| FDS-0007 | `MAD-TMO` | Tablero de moldaje fenólico | Terciado moldaje | plancha | plancha | media | MAT-012 |
| FDS-0008 | `MAD-PMO` | Panel de moldaje modular | Moldaje de muro | unidad | plancha | media | — |
| FDS-0009 | `MAD-PDE` | Pie derecho de madera (puntal) | Pie derecho | unidad | prisma_alargado | media | — |
| FDS-0010 | `MAD-ROL` | Polín / rollizo de madera | Polín impregnado | unidad | cilindro_alargado | media | — |

### 02. Acero y enfierradura (`ACE`, 8 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0011 | `ACE-BCO` | Barra de acero corrugada ⭐ | Fierro estriado | barra | cilindro_alargado | alta | MAT-005, MAT-006, MAT-007, MAT-041, MAT-042, MAT-043, MAT-044 |
| FDS-0012 | `ACE-BLI` | Barra de acero lisa | Fierro liso | barra | cilindro_alargado | alta | — |
| FDS-0013 | `ACE-EST` | Estribo de acero | Estribo | unidad | unidad | alta | — |
| FDS-0014 | `ACE-MAL` | Malla electrosoldada ⭐ | Malla Acma | plancha | plancha | alta | MAT-008, MAT-045, MAT-046 |
| FDS-0015 | `ACE-ESC` | Escalerilla de refuerzo | Escalerilla Acma | unidad | prisma_alargado | alta | MAT-047 |
| FDS-0016 | `ACE-ALA` | Alambre de amarra | Alambre negro | kg | rollo | media | MAT-009 |
| FDS-0017 | `ACE-ARM` | Armadura prearmada | Enfierradura armada | unidad | estructura | alta | — |
| FDS-0018 | `ACE-SEP` | Separador de armadura | Separador / calugas | bolsa | unidad | muy alta | MAT-048 |

### 03. Cementos y conglomerantes (`CEM`, 7 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0019 | `CEM-SCE` | Saco de cemento ⭐ | Cemento saco 25 kg | saco | saco | media | MAT-001 |
| FDS-0020 | `CEM-SMO` | Saco de mortero predosificado | Mortero de pega | saco | saco | alta | MAT-024 |
| FDS-0021 | `CEM-SGR` | Saco de grout | Mortero grout | saco | saco | alta | MAT-037 |
| FDS-0022 | `CEM-SYE` | Saco de yeso | Yeso | saco | saco | alta | — |
| FDS-0023 | `CEM-SCA` | Saco de cal | Cal hidratada | saco | saco | alta | — |
| FDS-0024 | `CEM-MXS` | Maxisaco (big bag) | Maxisaco | unidad | unidad | baja | MAT-075 |
| FDS-0025 | `CEM-ADI` | Envase de aditivo | Aditivo | envase | envase | media | MAT-028, MAT-083 |

### 04. Hormigones (`HOR`, 5 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0026 | `HOR-FRE` | Hormigón fresco (vaciado) | Hormigón premezclado | m3 | liquido_fresco | muy alta | MAT-002, MAT-031, MAT-032, MAT-033, MAT-034, MAT-035, MAT-036 |
| FDS-0027 | `HOR-PRE` | Elemento prefabricado de hormigón | Prefabricado | unidad | unidad | media | — |
| FDS-0028 | `HOR-SOL` | Solera de hormigón | Solera | unidad | prisma_alargado | media | — |
| FDS-0029 | `HOR-ADO` | Adoquín de hormigón | Adoquín | unidad | bloque | alta | — |
| FDS-0030 | `HOR-PRO` | Probeta de hormigón | Probeta | unidad | unidad | media | — |

### 05. Albañilería (`ALB`, 4 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0031 | `ALB-LAD` | Ladrillo cerámico ⭐ | Ladrillo fiscal / princesa | unidad | bloque | alta | MAT-023 |
| FDS-0032 | `ALB-BLO` | Bloque de hormigón ⭐ | Bloque | unidad | bloque | media | — |
| FDS-0033 | `ALB-BCE` | Bloque de hormigón celular | Bloque celular | unidad | bloque | media | — |
| FDS-0034 | `ALB-BVI` | Bloque de vidrio | Bloque de vidrio | unidad | bloque | media | — |

### 06. Áridos (`ARI`, 4 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0035 | `ARI-ARE` | Arena | Arena gruesa / fina | m3 | granel | muy alta | MAT-003 |
| FDS-0036 | `ARI-GRA` | Gravilla | Gravilla | m3 | granel | muy alta | MAT-004 |
| FDS-0037 | `ARI-RIP` | Ripio / integral | Integral | m3 | granel | muy alta | MAT-038, MAT-039 |
| FDS-0038 | `ARI-BOL` | Bolón | Bolón desplazador | m3 | granel | alta | MAT-040 |

### 07. Tuberías y conexiones (`TUB`, 8 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0039 | `TUB-PVS` | Tubo de PVC sanitario ⭐ | Tubo PVC sanitario | unidad | cilindro_alargado | media | MAT-025, MAT-089 |
| FDS-0040 | `TUB-PVH` | Tubo de PVC hidráulico ⭐ | Tubo PVC presión | unidad | cilindro_alargado | alta | MAT-026, MAT-094 |
| FDS-0041 | `TUB-PPR` | Tubo de polipropileno (PPR) | Tubo PPR | unidad | cilindro_alargado | alta | MAT-091 |
| FDS-0042 | `TUB-HDP` | Tubería de polietileno de alta densidad (HDPE) | HDPE | m | rollo | alta | MAT-093 |
| FDS-0043 | `TUB-COB` | Cañería de cobre | Cañería de cobre | m | cilindro_alargado | alta | MAT-092 |
| FDS-0044 | `TUB-ACG` | Cañería de acero galvanizado | Cañería galvanizada | unidad | cilindro_alargado | alta | — |
| FDS-0045 | `TUB-CON` | Conexión de tubería (codo, tee, copla) | Fittings | unidad | unidad | muy alta | MAT-090 |
| FDS-0046 | `TUB-COR` | Tubería corrugada de drenaje | Tubo corrugado | m | rollo | media | — |

### 08. Instalaciones sanitarias (`SAN`, 7 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0047 | `SAN-WC` | Inodoro | WC | unidad | unidad | baja | — |
| FDS-0048 | `SAN-LAV` | Lavamanos | Lavamanos | unidad | unidad | baja | — |
| FDS-0049 | `SAN-LVP` | Lavaplatos | Lavaplatos | unidad | unidad | media | — |
| FDS-0050 | `SAN-GRI` | Grifería | Llave / monomando | unidad | unidad | alta | — |
| FDS-0051 | `SAN-VAL` | Válvula | Llave de paso | unidad | unidad | alta | — |
| FDS-0052 | `SAN-CAM` | Cámara de inspección | Cámara / registro | unidad | unidad | media | — |
| FDS-0053 | `SAN-CAL` | Calefont / termo | Calefont | unidad | unidad | baja | — |

### 09. Instalaciones eléctricas (`ELE`, 6 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0054 | `ELE-CBL` | Cable eléctrico en carrete | Cable | m | rollo | media | — |
| FDS-0055 | `ELE-COD` | Cordón eléctrico | Cordón / extensión | m | rollo | media | MAT-103 |
| FDS-0056 | `ELE-DUC` | Ducto / conduit eléctrico | Conduit | unidad | cilindro_alargado | alta | — |
| FDS-0057 | `ELE-TAB` | Tablero eléctrico | Tablero | unidad | unidad | media | — |
| FDS-0058 | `ELE-ENC` | Enchufe / interruptor | Enchufe | unidad | unidad | muy alta | MAT-104 |
| FDS-0059 | `ELE-LUM` | Luminaria / foco de faena | Foco LED | unidad | unidad | media | — |

### 10. Aislaciones (`AIS`, 4 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0060 | `AIS-LMI` | Lana mineral / lana de vidrio | Lana mineral | rollo | rollo | media | MAT-022 |
| FDS-0061 | `AIS-EPS` | Poliestireno expandido | Plumavit | plancha | plancha | media | — |
| FDS-0062 | `AIS-PUR` | Panel aislado (poliuretano) | Panel sándwich | unidad | plancha | media | MAT-087 |
| FDS-0063 | `AIS-CBU` | Cinta de butilo / sello | Cinta butilo | rollo | rollo | alta | MAT-088 |

### 11. Impermeabilizaciones (`IMP`, 5 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0064 | `IMP-MAS` | Membrana asfáltica | Membrana asfáltica | rollo | rollo | media | — |
| FDS-0065 | `IMP-FIE` | Fieltro asfáltico | Fieltro | rollo | rollo | alta | MAT-030 |
| FDS-0066 | `IMP-POL` | Lámina de polietileno | Polietileno | rollo | rollo | alta | MAT-027 |
| FDS-0067 | `IMP-IML` | Impermeabilizante líquido | Impermeabilizante | envase | envase | alta | — |
| FDS-0068 | `IMP-GEO` | Geotextil | Geotextil | rollo | rollo | media | — |

### 12. Planchas y revestimientos (`PLA`, 8 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0069 | `PLA-YCS` | Plancha de yeso-cartón | Volcanita | plancha | plancha | alta | MAT-020, MAT-021 |
| FDS-0070 | `PLA-FIB` | Plancha de fibrocemento | Fibrocemento | plancha | plancha | alta | — |
| FDS-0071 | `PLA-ZIN` | Plancha de zinc / acero prepintado | Zinc | plancha | plancha | media | MAT-085, MAT-086 |
| FDS-0072 | `PLA-TAS` | Teja asfáltica | Teja asfáltica | paquete | bloque | alta | MAT-029 |
| FDS-0073 | `PLA-TEC` | Teja cerámica / de hormigón | Teja | unidad | bloque | alta | — |
| FDS-0074 | `PLA-CER` | Cerámica / porcelanato en caja | Cerámica | caja | bloque | alta | — |
| FDS-0075 | `PLA-SID` | Revestimiento siding | Siding | unidad | prisma_alargado | alta | — |
| FDS-0076 | `PLA-PAC` | Plancha de acero lisa | Plancha de acero | plancha | plancha | alta | MAT-060, MAT-061, MAT-062 |

### 13. Perfiles metálicos (`PER`, 6 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0077 | `PER-MTC` | Perfil Metalcon (acero galvanizado liviano) | Metalcon | unidad | prisma_alargado | alta | MAT-018, MAT-019 |
| FDS-0078 | `PER-TUC` | Perfil tubular cuadrado/rectangular | Perfil tubular | tira | prisma_alargado | media | MAT-049, MAT-050, MAT-051, MAT-052, MAT-053 |
| FDS-0079 | `PER-ANG` | Perfil ángulo (L) | Ángulo | tira | prisma_alargado | alta | MAT-054, MAT-055, MAT-056, MAT-057 |
| FDS-0080 | `PER-COS` | Costanera (perfil C) | Costanera | tira | prisma_alargado | alta | MAT-058 |
| FDS-0081 | `PER-PLE` | Pletina | Pletina | tira | prisma_alargado | alta | MAT-059 |
| FDS-0082 | `PER-IHE` | Perfil I / H laminado | Viga IPE / HEA | tira | prisma_alargado | media | — |

### 14. Terminaciones (`TER`, 7 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0083 | `TER-PIN` | Tineta / galón de pintura | Pintura | envase | envase | media | MAT-076, MAT-077, MAT-078 |
| FDS-0084 | `TER-SPR` | Aerosol / spray | Spray | unidad | unidad | alta | MAT-079 |
| FDS-0085 | `TER-PAS` | Pasta / masilla | Pasta muro | envase | envase | alta | — |
| FDS-0086 | `TER-PUE` | Puerta | Puerta | unidad | plancha | media | — |
| FDS-0087 | `TER-VEN` | Ventana | Ventana de aluminio / PVC | unidad | unidad | media | — |
| FDS-0088 | `TER-PIS` | Piso flotante / vinílico en caja | Piso flotante | caja | bloque | alta | — |
| FDS-0089 | `TER-MUE` | Mueble / cubierta de cocina | Mueble | unidad | unidad | media | — |

### 15. Herramientas (`HER`, 10 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0090 | `HER-TAL` | Taladro / atornillador | Taladro | unidad | unidad | media | — |
| FDS-0091 | `HER-ESM` | Esmeril angular | Galletera | unidad | unidad | media | — |
| FDS-0092 | `HER-SCI` | Sierra circular / ingleteadora | Sierra | unidad | unidad | media | — |
| FDS-0093 | `HER-DIS` | Disco de corte / desbaste | Disco | unidad | unidad | muy alta | MAT-073, MAT-074 |
| FDS-0094 | `HER-BRO` | Broca | Broca | unidad | unidad | muy alta | MAT-106 |
| FDS-0095 | `HER-CAR` | Carretilla | Carretilla | unidad | unidad | baja | — |
| FDS-0096 | `HER-PAL` | Pala / chuzo | Pala | unidad | unidad | media | — |
| FDS-0097 | `HER-MED` | Instrumento de medición | Huincha / nivel | unidad | unidad | alta | MAT-107 |
| FDS-0098 | `HER-SOL` | Equipo de soldar | Soldadora | unidad | unidad | media | — |
| FDS-0099 | `HER-ELC` | Electrodo / soldadura en caja | Electrodos | kg | envase | alta | MAT-071, MAT-072 |

### 16. Maquinaria (`MAQ`, 7 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0100 | `MAQ-EXC` | Excavadora | Excavadora | unidad | equipo | baja | — |
| FDS-0101 | `MAQ-RET` | Retroexcavadora | Retro | unidad | equipo | baja | — |
| FDS-0102 | `MAQ-MIN` | Minicargador | Bobcat | unidad | equipo | baja | — |
| FDS-0103 | `MAQ-GRU` | Grúa | Grúa torre / grúa móvil | unidad | equipo | baja | — |
| FDS-0104 | `MAQ-HOR` | Grúa horquilla | Grúa horquilla | unidad | equipo | baja | — |
| FDS-0105 | `MAQ-CAM` | Camión | Camión tolva / mixer | unidad | equipo | baja | — |
| FDS-0106 | `MAQ-BOM` | Bomba de hormigón | Bomba | unidad | equipo | baja | — |

### 17. Equipos de arriendo (`ARR`, 9 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0107 | `ARR-GEN` | Generador eléctrico | Generador | unidad | equipo | baja | — |
| FDS-0108 | `ARR-PCO` | Placa compactadora | Placa vibradora | unidad | equipo | media | — |
| FDS-0109 | `ARR-VPI` | Vibropisón (canguro) | Canguro | unidad | equipo | media | — |
| FDS-0110 | `ARR-BET` | Betonera | Betonera | unidad | equipo | baja | — |
| FDS-0111 | `ARR-VIB` | Vibrador de inmersión | Sonda vibradora | unidad | equipo | alta | — |
| FDS-0112 | `ARR-COM` | Compresor | Compresor | unidad | equipo | media | — |
| FDS-0113 | `ARR-TIL` | Torre de iluminación | Torre de luz | unidad | equipo | baja | — |
| FDS-0114 | `ARR-BAN` | Baño químico | Baño químico | unidad | equipo | baja | — |
| FDS-0115 | `ARR-CON` | Contenedor / módulo de faena | Contenedor | unidad | equipo | baja | — |

### 18. Elementos de protección personal (`EPP`, 8 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0116 | `EPP-CAS` | Casco de seguridad | Casco | unidad | unidad | media | MAT-098 |
| FDS-0117 | `EPP-CHA` | Chaleco reflectante | Chaleco geólogo | unidad | unidad | media | MAT-099 |
| FDS-0118 | `EPP-GUA` | Guantes de seguridad | Guantes | par | unidad | muy alta | MAT-095, MAT-096 |
| FDS-0119 | `EPP-LEN` | Lentes de seguridad | Lentes | unidad | unidad | muy alta | MAT-097 |
| FDS-0120 | `EPP-ARN` | Arnés de seguridad | Arnés | unidad | unidad | alta | — |
| FDS-0121 | `EPP-ZAP` | Calzado de seguridad | Zapato de seguridad | par | unidad | muy alta | MAT-101 |
| FDS-0122 | `EPP-RES` | Respirador / mascarilla | Respirador | unidad | unidad | muy alta | MAT-100 |
| FDS-0123 | `EPP-ROP` | Ropa de trabajo / traje de agua | Traje de agua | unidad | unidad | muy alta | MAT-102 |

### 19. Andamios y apuntalamientos (`AND`, 7 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0124 | `AND-ALZ` | Alzaprima metálica telescópica ⭐ | Alzaprima / puntal | unidad | cilindro_alargado | media | — |
| FDS-0125 | `AND-MAR` | Marco de andamio ⭐ | Andamio europeo / marco | unidad | estructura | media | — |
| FDS-0126 | `AND-TAN` | Tubo de andamio | Tubo andamio | unidad | cilindro_alargado | alta | — |
| FDS-0127 | `AND-PLT` | Plataforma de andamio | Tablón / plataforma | unidad | plancha | alta | — |
| FDS-0128 | `AND-DIA` | Diagonal / cruceta de andamio | Cruceta | unidad | prisma_alargado | alta | — |
| FDS-0129 | `AND-ESC` | Escalera | Escalera tijera / extensible | unidad | unidad | media | — |
| FDS-0130 | `AND-VIA` | Viga de moldaje / vigueta | Viga de moldaje | unidad | prisma_alargado | media | — |

### 20. Materiales de ferretería (`FER`, 8 clases)

| ID | Código | Nombre técnico | Comercial | Unidad inv. | Conteo | Dificultad | MAT |
|---|---|---|---|---|---|---|---|
| FDS-0131 | `FER-CLA` | Clavos | Clavo corriente | kg | envase | alta | MAT-015, MAT-016 |
| FDS-0132 | `FER-TOR` | Tornillos | Tornillo autoperforante / volcanita | caja | envase | alta | MAT-017 |
| FDS-0133 | `FER-PER` | Pernos, tuercas y golillas | Perno | unidad | unidad | muy alta | MAT-063, MAT-064, MAT-065, MAT-066, MAT-067, MAT-068, MAT-069, MAT-070 |
| FDS-0134 | `FER-TAR` | Tarugos / anclajes | Tarugo | caja | envase | muy alta | — |
| FDS-0135 | `FER-CIN` | Cinta adhesiva | Cinta de papel / aisladora | rollo | rollo | alta | MAT-105 |
| FDS-0136 | `FER-SIL` | Silicona / sellante en cartucho | Silicona | unidad | unidad | alta | — |
| FDS-0137 | `FER-MRA` | Malla raschel | Malla raschel | rollo | rollo | media | MAT-108 |
| FDS-0138 | `FER-CON` | Cono / separador de moldaje | Cono plástico | bolsa | unidad | muy alta | MAT-084 |

## Métodos de conteo por geometría

| Geometría | Método |
|---|---|
| prisma_alargado | Pila: contar caras/extremos visibles en foto FRONTAL perpendicular a la pila (un objeto = una cara). Unidades sueltas: caja o punto por unidad. Confirmar con foto lateral si hay filas ocultas. |
| cilindro_alargado | Atado o pila: contar extremos (secciones circulares) en foto frontal a los extremos; unidades sueltas: caja por unidad. Paquete cerrado: cantidad de la etiqueta como dato no visual. |
| plancha | Pila: contar cantos en foto lateral a la altura de la pila (difícil si son delgadas); paquete de fábrica: cantidad de la etiqueta. Plancha suelta o instalada: polígono por unidad. |
| saco | Pila ordenada: capas × sacos por capa visibles (registrar como estimada si hay ocultos); pila desordenada: punto por saco visible. Pallet: unidades por pallet como dato no visual. |
| bloque | Pallet o pila: contar caras visibles por cara de la pila y estimar el volumen (filas × columnas × capas); unidades sueltas: caja por unidad. |
| unidad | Detección individual: una caja (bbox) por unidad. |
| envase | Contar envases (caja por envase). El contenido (litros, kg) es dato no visual. |
| rollo | Detección individual: una caja por rollo; rollos apilados: contar extremos circulares. |
| granel | No contable por unidades: estimar volumen (m³) con referencia métrica en la foto o topografía; registrar como estimación, nunca como conteo exacto. |
| equipo | Detección individual (caja) + identificación por placa, código o número interno (dato no visual). |
| estructura | Contar componentes repetitivos (marcos, pies derechos) con puntos; la estructura armada como polígono. |
| liquido_fresco | No se cuenta en foto: el volumen sale de la guía de despacho (m³). La foto solo evidencia el vaciado. |
| lineal_instalado | Medir longitud (m) con referencia métrica o plano; no contar unidades. |

## Campos de cada clase

`id`, `codigo`, `familia_num`, `categoria`, `subcategoria`, `nombre_tecnico`, `nombre_comercial`, `sinonimos_cl`, `nombre_en`, `unidad_inventario`, `unidad_compra`, `unidad_consumo`, `caracteristicas_visuales`, `geometria`, `metodo_conteo`, `atributos_no_visuales`, `confusiones`, `dificultad_visual`, `dificultad_nivel` (1–4), `mapeo_faena_mat`, `prioritaria`, `estado`, `version`.

## Pendiente

- Revisar sinónimos y unidades con bodegueros y jefes de terreno.
- Acordar con Windows si los `MAT-xxx` serán los códigos definitivos o habrá un maestro de materiales nuevo.
- Las clases no prioritarias quedan como PROPUESTA hasta tener imágenes etiquetadas.
