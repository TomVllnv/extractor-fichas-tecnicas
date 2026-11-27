"""Selección conservadora de contenido en documentos de laboratorios derivados.

Una fuente puede ser una ficha individual, un tomo con varias fichas o un manual
con tablas de centenares de exámenes. Nunca se consideran equivalentes el código
LIS institucional y los códigos del laboratorio emisor sin un vínculo confirmado.

Este módulo no guarda en SQLite ni decide prioridades; devuelve solamente
candidatos documentales asociados al examen que seleccionó el encargado.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
import re
import unicodedata

import derivados_estructurado as de
import derivados_perfiles as perfiles
import formato_tablas as fmt


@dataclass
class Seleccion:
    texto: str = ""
    paginas: tuple[int, ...] = ()
    estado: str = "sin_coincidencia"
    detalle: str = ""
    campos: dict[str, str] = field(default_factory=dict)
    tipo: str = "desconocido"
    # Campos que un perfil documental no debe proponer desde este PDF.
    campos_excluidos: tuple[str, ...] = ()


def _normal(texto):
    texto = unicodedata.normalize("NFKD", str(texto or "").casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"\b(cariograma|cariotipo)\b", "cariotipo", texto)
    texto = re.sub(r"\b(pcr\s*-?\s*rt|reaccion de la polimerasa en tiempo real)\b", "pcr tiempo real", texto)
    texto = re.sub(r"\b(anticuerpos anti\s*-?|determinacion de anticuerpos)\b", "anticuerpos", texto)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def _tokens(s):
    return {t for t in _normal(s).split() if t not in {
        "en", "de", "del", "la", "el", "para", "por", "con", "examen", "examenes", "prueba", "test", "un", "una", "y"}}


def _tipo_muestra_citogenetica(texto):
    n = _normal(texto)
    if 'cariotipo' not in n and 'fish' not in n:
        return None
    for tipo, palabras in (
        ('corial', ('vellosidad', 'corial')),
        ('cordon', ('cordon', 'umbilical')),
        ('amniotico', ('amniotico',)),
        ('periferica', ('periferica',)),
        ('fetal', ('fetal',)),
    ):
        if any(t in n.split() for t in palabras):
            return tipo
    return 'no_especificada'


def _similar(nombre, candidato):
    a, b = _normal(nombre), _normal(candidato)
    if not a or not b:
        return 0.0
    tipo_a = _tipo_muestra_citogenetica(nombre)
    tipo_b = _tipo_muestra_citogenetica(candidato)
    # Los cariotipos en muestras distintas NO son equivalentes.
    if tipo_a and tipo_b and tipo_a != tipo_b:
        return 0.0
    if a == b:
        return 1.0
    at, bt = _tokens(a), _tokens(b)
    if not at or not bt:
        return 0.0
    # La correspondencia parcial debe conservar al menos un término distintivo.
    comunes = at & bt
    if not comunes:
        return 0.0
    cobertura = len(comunes) / max(1, len(at))
    similitud = SequenceMatcher(None, a, b).ratio()
    if cobertura == 1 and len(at) >= 2 and len(bt) <= len(at) + 3:
        return max(similitud, 0.92)
    if similitud >= 0.88 and cobertura >= 0.66:
        return similitud
    return min(0.79, (cobertura + similitud) / 2)


def _similar_titulo_bk(nombre, candidato, perfil=None):
    """Respaldo acotado para variantes documentadas en el perfil BK.

    Primero consulta equivalencias EXPLÍCITAS del JSON, sin aprender nuevas
    asociaciones ni aceptar siglas ambiguas en otras áreas o laboratorios.
    Las sugerencias siempre se presentan al encargado para revisión.
    """
    score = _similar(nombre, candidato)
    if perfil:
        for grupo in perfil.get('equivalencias_examenes', ()):
            # Una prestación puede aparecer con títulos institucionales
            # distintos: «grupo B (Agalactiae)» y «agalactiae» en BK.
            # Las variantes deben estar declaradas explícitamente en el
            # perfil, no se deducen por similitud difusa.
            titulos_pdf = { _normal(t) for t in (
                [grupo.get('nombre_documento', '')] +
                list(grupo.get('titulos_documento', ()))
            ) if t }
            nombres_lis = {_normal(alias) for alias in grupo.get('nombres_lis', ())}
            if _normal(candidato) in titulos_pdf and _normal(nombre) in nombres_lis:
                return 0.95
    if score >= 0.88:
        return score
    a, b = _tokens(nombre), _tokens(candidato)
    metodos = {'pcr', 'cultivo', 'elisa', 'igg', 'igm', 'iga',
               'anticuerpos', 'antigeno', 'fish', 'secuenciacion'}
    # Si hay dos modalidades explícitas distintas, no asumir equivalencia.
    metodo_a, metodo_b = a & metodos, b & metodos
    if metodo_a and metodo_b and metodo_a != metodo_b:
        return score
    suprimibles = {'bk', 'bklab', 'barnafi', 'krause', 'laboratorio',
                   'clinico', 'adn', 'pcr', 'rt', 'tiempo', 'real'}
    clinicos_a, clinicos_b = a - suprimibles, b - suprimibles
    if len(clinicos_a) >= 2 and clinicos_a == clinicos_b:
        return 0.90
    return score


def _limpio_texto(texto):
    """Conserva el texto probatorio pero elimina identificadores editoriales evidentes."""
    lineas = []
    for l in str(texto or "").splitlines():
        t = l.strip()
        if not t:
            continue
        if re.match(r"^(?:p[aá]gina\s+\d+\s+de\s+\d+|\d+\s*/\s*\d+|versi[oó]n\s*:\s*\d+)$", t, re.I):
            continue
        lineas.append(t)
    return "\n".join(lineas)


def _encabezado_examen(linea):
    """Títulos de exámenes de tomos; no confundir con encabezados de campos."""
    s = str(linea or "").strip()
    if not 7 <= len(s) <= 115 or len(s.split()) > 18 or s.endswith(":"):
        return False
    n = _normal(s)
    if any(n.startswith(x) for x in (
        "ficha tecnica", "manual de", "laboratorio", "codigo", "pagina", "version",
        "nombre", "estabilidad", "preparacion", "muestra", "condiciones", "informacion",
        "metodo", "valores", "valor", "intervalos", "intervalo", "referencia", "criterios", "resultados", "plazo",
        "tomo", "protocolo", "uso", "caracteristicas", "instructivo", "contacto", "tipos", "tiempo", "dias", "estudio", "sistema", "parametros", "tabla", "apartado", "resumen", "notas")):
        return False
    letras = [c for c in s if c.isalpha()]
    return len(letras) >= 6 and sum(c.isupper() for c in letras) / len(letras) > 0.86


def _buscar_titulos(texto):
    lines = [l.strip() for l in texto.splitlines() if l.strip()]
    nombres = []
    for i, linea in enumerate(lines):
        if re.search(r'\.{4,}|…{2,}', linea):
            # Renglón del índice, no título del procedimiento.
            continue
        n = _normal(linea)
        if n in ("nombres del examen", "nombre del examen", "ficha tecnica", "nombre del tramite"):
            if i + 1 < len(lines):
                nombres.append(lines[i + 1])
        elif _encabezado_examen(linea):
            nombres.append(linea)
        else:
            m = re.match(r"(?i)^\s*(?:nombres?\s+del\s+examen|nombre\s+del\s+tr[aá]mite)\s*(?::|\s{2,})\s*(\S.*)", linea)
            if m:
                nombres.append(m.group(1).strip())
    return list(dict.fromkeys(nombres))


def _examen_en_tabla(pagina, nombre):
    """Solo importa filas cuya primera columna identifica la prestación.

    Respeta las filas sucesivas con nombre vacío de celdas fusionadas para un
    mismo examen, pero se detiene ante otro examen explícito.
    """
    try:
        tablas = pagina.find_tables().tables
    except Exception:
        return []
    resultados = []
    for tabla in tablas:
        filas = tabla.extract()
        cabecera = None
        for i, row in enumerate(filas[:5]):
            cab = [_normal(x) for x in row]
            if any(x in ("examen", "examenes", "prestacion", "prestaciones") for x in cab):
                cabecera = i
                break
        if cabecera is None:
            continue
        titulos = [_normal(x) for x in filas[cabecera]]
        idx = next((i for i, x in enumerate(titulos) if x in ("examen", "examenes", "prestacion", "prestaciones")), None)
        if idx is None:
            continue
        filas_act = []
        mejor = 0
        for row in filas[cabecera + 1:]:
            nombre_fila = str(row[idx] or '').strip()
            puntaje = _similar(nombre, nombre_fila) if nombre_fila else 0
            if nombre_fila:
                if puntaje >= 0.88:
                    if filas_act and _normal(nombre_fila) != _normal(filas_act[0][idx]):
                        # dos prestaciones diferentes no comparten información
                        break
                    mejor = max(puntaje, mejor)
                    filas_act.append(row)
                elif filas_act:
                    break
            elif filas_act and any(str(x or '').strip() for x in row):
                filas_act.append(row)
        if filas_act:
            resultados.append((mejor, titulos, filas_act))
    return resultados


def _campos_tabla(titulos, filas):
    """Unir filas solo con sus columnas explícitas; nunca inventar duración."""
    def valor(row, *keys):
        for n, titulo in enumerate(titulos):
            if any(key in titulo for key in keys):
                return ' '.join(str(row[n] or '').split()) if n < len(row) else ''
        return ''
    muestras, transportes, conservaciones, preparaciones, notas, clinicas = [], [], [], [], [], []
    for row in filas:
        muestra = valor(row, 'tipo de muestra', 'muestra requerida')
        recipiente = valor(row, 'contenedor primario', 'recipiente')
        volumen = valor(row, 'volumen minimo', 'volumen requerido')
        partes = [(('Muestra: ' + muestra) if muestra else ''),
                  (('Recipiente: ' + recipiente) if recipiente else ''),
                  (('Volumen mínimo: ' + volumen) if volumen else '')]
        descripcion = '\n'.join(x for x in partes if x)
        if descripcion and descripcion not in muestras:
            muestras.append(descripcion)
        contexto = f'{muestra}: ' if muestra else ''
        transporte = valor(row, 'transporte')
        conservacion = valor(row, 'conservacion', 'estabilidad')
        preparacion = valor(row, 'preparacion del paciente')
        nota = valor(row, 'observaciones')
        clinica = next((str(row[i] or '').strip() for i, titulo in enumerate(titulos)
                        if titulo == 'informacion clinica' and i < len(row)), '')
        if clinica and clinica not in clinicas:
            clinicas.append(clinica)
        if transporte and contexto + transporte not in transportes:
            transportes.append(contexto + transporte)
        if conservacion and contexto + conservacion not in conservaciones:
            conservaciones.append(contexto + conservacion)
        if preparacion and preparacion.lower() not in ('no aplica', '') and contexto + preparacion not in preparaciones:
            preparaciones.append(contexto + preparacion)
        if nota and nota.lower() != 'no aplica' and contexto + nota not in notas:
            notas.append(contexto + nota)
    campos = {}
    if muestras:
        campos['Muestra requerida y recipiente'] = '\n'.join(muestras)
    if transportes:
        campos['Condiciones de envío al Laboratorio'] = '\n'.join(transportes)
    if conservaciones:
        campos['Estabilidad de la muestra'] = '\n'.join('Conservación (laboratorio): ' + s for s in conservaciones)
    if preparaciones:
        campos['Preparación del paciente'] = '\n'.join(preparaciones)
    if clinicas:
        campos['Información clínica'] = '\n'.join(clinicas)
    # Nota general es evidencia auxiliar, no se asigna a un campo arbitrario.
    return fmt.campos_verticales(campos)


def _texto_celda_estabilidad(valor, *, encabezado=False):
    """Limpia espacios de la matriz sin alterar cantidades ni signos clínicos.

    Evita las uniones habituales del lector PDF/OCR, pero NO deduce rangos ni
    convierte una temperatura positiva en negativa por el tipo de conservación.
    """
    texto = ' '.join(str(valor or '').replace('\r', ' ').replace('\n', ' ').split())
    if not texto:
        return ''
    # También se aplica a las celdas extraídas directamente del PDF.
    # Ej.: «Ciclosde descongelación» -> «Ciclos de descongelación».
    import lenguaje_ocr
    texto = lenguaje_ocr.separar_uniones_evidentes(texto)
    # Subíndices de OCR en los encabezados de temperaturas: «2a₈°C».
    if encabezado:
        texto = texto.translate(str.maketrans('₀₁₂₃₄₅₆₇₈₉', '0123456789'))
        texto = re.sub(r'(?i)\bT\s*[°º]\s*Ambiente\b', 'T° Ambiente', texto)
        texto = re.sub(r'(?<=\d)\s*a\s*(?=\d)', ' a ', texto, flags=re.I)
        texto = re.sub(r'\s*±\s*', ' ± ', texto)
        texto = re.sub(r'(?<!\w)[−-]\s+(?=\d)', '-', texto)
        texto = re.sub(r'(?<=\d)\s*[°º]\s*C\b', ' °C', texto, flags=re.I)
        texto = re.sub(r'\b(?i:Ciclos)\s+de\s+(?i:descongelaci[oó]n)\b',
                       'Ciclos de descongelación', texto)
    else:
        texto = re.sub(r'(?i)\bSin\s*informaci[oó]n\b', 'Sin información', texto)
        texto = re.sub(r'(?i)(?<=\d)\s*(?=hrs?\b|horas?\b|meses?\b|d[ií]as?\b)',
                       ' ', texto)
    return ' '.join(texto.split())


def _tipo_columna_estabilidad(encabezado):
    """La etiqueta identifica la columna; no depende de un examen ni de Redlab."""
    n = _normal(encabezado)
    if 'descongelacion' in n and 'ciclo' in n:
        return 'ciclos'
    if 'refrigerad' in n:
        return 'refrigerada'
    if 'congelad' in n:
        return 'congelada'
    if 'ambiente' in n:
        return 'ambiente'
    return ''


def _matriz_estabilidad(filas):
    """Reconstruye filas de estabilidad en formato vertical, por columna real.

    Las celdas vacías NO se quitan antes de emparejar valores; de lo contrario
    la columna del ciclo puede terminar bajo otra temperatura. En cabeceras
    fusionadas se acepta UNA celda en la franja geométrica de la etiqueta.
    """
    if len(filas) < 2:
        return ''
    for cabecera_idx, fila in enumerate(filas[:min(len(filas) - 1, 4)]):
        if not fila:
            continue
        cab = [_texto_celda_estabilidad(v, encabezado=True) for v in fila]
        if _normal(cab[0]).strip() not in ('muestra', 'tipo de muestra'):
            continue
        columnas = [(j, _tipo_columna_estabilidad(h)) for j, h in enumerate(cab[1:], 1)
                    if _tipo_columna_estabilidad(h)]
        if len({tipo for _, tipo in columnas}) < 2:
            continue
        datos_inicio = cabecera_idx + 1
        # Algunos PDFs separan los rangos de temperatura en una segunda fila
        # del encabezado. Conservar su índice original y no correr columnas.
        if datos_inicio < len(filas) and not str(filas[datos_inicio][0] or '').strip():
            linea_extra = [_texto_celda_estabilidad(v, encabezado=True)
                           for v in filas[datos_inicio]]
            if sum(bool(re.search(r'\d\s*(?:a|±|[-–])\s*\d|[°º]\s*C', t, re.I))
                   for t in linea_extra[1:]) >= 1:
                cab = [cab[j] + (' ' + linea_extra[j] if j < len(linea_extra)
                                     and linea_extra[j] else '')
                       for j in range(len(cab))]
                datos_inicio += 1

        lineas_muestra = []
        for fila_dato in filas[datos_inicio:]:
            if not fila_dato:
                continue
            muestra = _texto_celda_estabilidad(fila_dato[0])
            if not muestra or _normal(muestra) in ('muestra', 'tipo de muestra'):
                continue
            # Una fila sin muestras no es evidencia para unir los datos a la
            # fila anterior. Otros tipos de muestra permanecen independientes.
            partes = []
            for pos, (j, _) in enumerate(columnas):
                etiqueta = cab[j]
                limite = columnas[pos + 1][0] if pos + 1 < len(columnas) else len(cab)
                # Directa o, si una cabecera ocupa varias columnas, única
                # celda no vacía debajo de ella. Ambigüedad -> dejar vacío.
                opciones = [(_texto_celda_estabilidad(fila_dato[k]), k)
                            for k in range(j, min(limite, len(fila_dato)))
                            if str(fila_dato[k] or '').strip()]
                if len(opciones) != 1:
                    continue
                valor = opciones[0][0]
                if valor:
                    partes.append(f'{etiqueta}: {valor}')
            if partes:
                lineas_muestra.append('Muestra: ' + muestra + '\n' + '\n'.join(partes))
        if lineas_muestra:
            return '\n\n'.join(lineas_muestra)
    return ''


def _tablas_valores(pagina):
    """Leer matrices de estabilidad conservando cada encabezado y su valor.

    Se presentan verticalmente con saltos de línea reales, para la tabla
    final de SIGIP y las celdas de Excel; se incluyen ciclos de descongelación.
    """
    try:
        tablas = pagina.find_tables().tables
    except Exception:
        return {}
    resultados = []
    for tabla in tablas:
        matriz = _matriz_estabilidad(tabla.extract())
        if matriz:
            resultados.append(matriz)
    if resultados:
        return {'Estabilidad de la muestra': '\n\n'.join(dict.fromkeys(resultados))}
    return {}


def _tablas_referencia(pagina):
    """Devolver parámetros y valores, no cifras sueltas fuera de contexto.

    Admite límites cualitativos y citogenéticos, incluso sin unidades.
    """
    try:
        tablas = pagina.find_tables().tables
    except Exception:
        return {}
    pagina_referencias = 'referencia' in _normal(pagina.get_text('text')).split()
    for tabla in tablas:
        rows = tabla.extract()
        if len(rows) < 2:
            continue
        # Tablas cualitativas de citogenética, p.ej. hombre 46,XY;
        # no asumir que cualquier tabla numérica es referencia.
        if pagina_referencias and all(len(row) == 2 for row in rows) and len(rows) <= 12:
            pares = [(' '.join(str(a or '').split()), ' '.join(str(b or '').split())) for a,b in rows]
            if all(re.search(r'(?i)^(?:cariotipo|cariograma)\s+normal\b', a) and
                   re.fullmatch(r'\d{2},\s*(?:XX|XY)', b, re.I) for a,b in pares):
                return {'Valores de referencia': '\n'.join(a + ': ' + b for a,b in pares)}
        titulos = [_normal(x) for x in rows[0]]
        if not any('parametro' in h or h == 'edad' for h in titulos):
            continue
        if not any(('limites inferiores' in h or 'referencia' in h or
                    h.startswith('cd3') or h == 'ratio') for h in titulos):
            continue
        agrupados = []
        cabezas = [str(c or '').strip() for c in rows[0]]
        num = 1
        if len(rows) > 2 and not str(rows[1][0] or '').strip():
            # Subencabezado de unidades de una tabla por edades.
            unidades = [str(x or '').strip() for x in rows[1]]
            cabezas = [((h + ' ' + unidades[i]).strip() if unidades[i] else h)
                       for i,h in enumerate(cabezas)]
            num = 2
        for fila in rows[num:]:
            etiqueta = ' '.join(str(fila[0] or '').split())
            if not etiqueta:
                continue
            valores = []
            for i, c in enumerate(fila[1:], 1):
                v = ' '.join(str(c or '').split())
                if not v:
                    continue
                h = ' '.join(cabezas[i].split()) if i < len(cabezas) else ''
                # Si el encabezado solo dice «Límites inferiores de
                # referencia», la columna izquierda ya identifica unidad y
                # parámetro: no repetir el encabezado en todas las filas.
                if _normal(h) in ('limites inferiores de referencia','limites de referencia'):
                    h = ''
                valores.append((h + ': ' if h else '') + v)
            if valores:
                agrupados.append(etiqueta + ':\n' + '\n'.join(valores))
        if agrupados and len('\n'.join(agrupados)) <= 4000:
            return {'Valores de referencia':'\n'.join(agrupados)}
    return {}


def _texto_seccion(texto, nombre):
    """En tomos, extraer la sección desde el título propio hasta la siguiente ficha."""
    lineas = str(texto or '').splitlines()
    indices = [i for i, line in enumerate(lineas) if _encabezado_examen(line.strip())]
    candidatos = [(i, _similar(nombre, lineas[i])) for i in indices]
    candidates = [(i,s) for i,s in candidatos if s >= 0.88]
    if not candidates:
        return None
    if len({i for i,_ in candidates}) > 1:
        # Múltiples títulos con mismo nombre: no elegir a ciegas.
        return None
    start, _ = candidates[0]
    end = next((i for i in indices if i > start), len(lineas))
    return '\n'.join(lineas[start:end])




def _contiene_tablas_de_varios_examenes(documento, permitido):
    """Distinguir catálogos tabulares breves de fichas individuales.

    Un documento con varias prestaciones en una columna «Examen» nunca debe
    pasar por la ruta sin verificación del nombre, aunque tenga pocas páginas.
    """
    for numero, pagina in enumerate(documento, 1):
        if not permitido(numero):
            continue
        try:
            tablas = pagina.find_tables().tables
        except Exception:
            continue
        for tabla in tablas:
            filas = tabla.extract()
            for i, fila in enumerate(filas[:5]):
                titulos = [_normal(celda) for celda in fila]
                indices = [j for j, t in enumerate(titulos)
                           if t in ('examen', 'examenes', 'prestacion', 'prestaciones')]
                if not indices:
                    continue
                indice = indices[0]
                nombres = {_normal(row[indice]) for row in filas[i+1:]
                           if indice < len(row) and str(row[indice] or '').strip()}
                if len(nombres) > 1:
                    return True
    return False


def _es_ficha_individual(texto, paginas_documento=0):
    """Identificar una ficha AUTÓNOMA por su estructura, nunca por el nombre LIS.

    Esta comprobación solo libera de la coincidencia de título a documentos
    breves con un único identificador de prestación y campos propios de una
    ficha. Los tomos, manuales y catálogos siguen requiriendo una delimitación
    por examen (o fila) antes de extraer valores.
    """
    if paginas_documento > 8:
        return False
    original = str(texto or '')
    if len(original.strip()) < 160:
        return False
    n = _normal(original)
    encabezado = _normal(original[:4000])
    # Los manuales generales no se convierten en fichas individuales por
    # contener casualmente uno o varios rótulos de examen.
    if any(marca in encabezado for marca in (
        'manual de toma de muestras', 'manual de procedimientos',
        'cartera de prestaciones', 'catalogo de examenes',
        'tomo iv fichas tecnicas de examenes',
    )):
        return False
    # No combinar dos prestaciones que compartan archivo, aunque este tenga
    # una o dos páginas. Un rótulo de portada no acredita una única ficha.
    rotulos = (
        r'\bcodigo bk\b', r'\bcodigo (?:del )?examen\b',
        r'\bnombres? del examen\b', r'\bnombre del tramite\b',
        r'\bficha tecnica\b',
    )
    for patron in rotulos:
        if len(re.findall(patron, n)) > 1:
            return False
    # Comprobar que el documento describe una prestación concreta y no una
    # página de instrucciones genéricas o un índice.
    identificador = any(re.search(patron, encabezado) for patron in (
        r'\bcodigo bk\b', r'\bcodigo (?:del )?examen\b',
        r'\bnombres? del examen\b', r'\bnombre del tramite\b',
        r'\bficha tecnica\b',
    ))
    # Algunos hospitales fragmentan el rótulo «Nombres del Examen» por la
    # disposición de las columnas (Nombres del : ... Examen).
    if not identificador and re.search(r'\bnombres del\b', encabezado):
        identificador = bool(re.search(r'\bexamen\b', encabezado))
    if not identificador:
        return False
    campos = (
        ('estabilidad de la muestra', 'estabilidad muestra', 'conservacion'),
        ('muestra requerida', 'tipo de muestra', 'muestra y transporte'),
        ('preparacion del paciente', 'preparacion paciente'),
        ('metodo utilizado', 'principio del metodo', 'metodo de procesamiento', 'metodos'),
        ('valor de referencia', 'valores de referencia', 'rango de referencia', 'intervalos de referencia'),
        ('tiempo de respuesta', 'plazo de entrega', 'tiempo de entrega'),
        ('informacion clinica', 'proposito del examen', 'uso preferente', 'descripcion'),
        ('condiciones de envio', 'condiciones de transporte'),
    )
    return sum(any(alias in n for alias in grupo) for grupo in campos) >= 2


def seleccionar(texto, pdf_bytes, nombre_examen, paginas_permitidas=None):
    """Extraer fichas individuales sin exigir coincidencia del nombre LIS.

    Manuales y tomos con varias prestaciones siguen obligados a delimitar
    inequívocamente su sección o fila antes de extraer información.
    """
    if not nombre_examen or not str(nombre_examen).strip():
        return Seleccion(detalle='Selecciona un examen antes de analizar el documento.')
    if paginas_permitidas:
        try:
            inicio, fin_permitido = map(int, paginas_permitidas)
            if inicio < 1 or fin_permitido < inicio:
                raise ValueError()
            permitido = lambda num: inicio <= num <= fin_permitido
        except (TypeError, ValueError):
            return Seleccion(detalle='El rango de páginas no es válido.')
    else:
        permitido = lambda num: True
    try:
        import fitz
        doc = fitz.open(stream=pdf_bytes, filetype='pdf') if pdf_bytes else None
    except Exception:
        doc = None
    pdf_num_paginas = len(doc) if doc is not None else 0
    if doc:
        try:
            # PDFs con tablas de múltiples prestaciones: precisión por fila.
            tabla_encontrada = []
            paginas_mencion = []
            for numero, page in enumerate(doc, 1):
                if not permitido(numero):
                    continue
                page_text = page.get_text('text')
                if not page_text:
                    continue
                if _normal(nombre_examen) in _normal(page_text):
                    paginas_mencion.append(numero)
                # Filtro rápido: descartar páginas que no mencionan al menos el
                # token distintivo del examen. Evita analizar 198 páginas con find_tables.
                if not (_tokens(nombre_examen) & _tokens(page_text)):
                    continue
                for puntaje, titulos, filas in _examen_en_tabla(page, nombre_examen):
                    tabla_encontrada.append((puntaje, numero, titulos, filas))
            if tabla_encontrada:
                tabla_encontrada.sort(key=lambda x:x[0],reverse=True)
                puntuacion = tabla_encontrada[0][0]
                elegidas = [x for x in tabla_encontrada if x[0] >= max(0.88,puntuacion - 0.025)]
                if len(elegidas) > 4:
                    return Seleccion(estado='ambiguo', detalle='Múltiples tablas parecen corresponder al examen; revisa la sección.')
                # Si una prestación aparece en tablas de laboratorios o
                # capítulos distintos, no combinar su información como si
                # fuera una sola ficha. La selección de páginas resolverá la
                # procedencia sin modificar códigos institucionales.
                if len({e[1] for e in elegidas}) > 1:
                    contextos = {str(_campos_tabla(e[2],e[3])) for e in elegidas}
                    if len(contextos) > 1:
                        return Seleccion(estado='ambiguo',
                                         paginas=tuple(sorted({e[1] for e in elegidas})),
                                         detalle='El examen aparece en varias tablas con datos diferentes. '
                                                 'Selecciona la sección o páginas del laboratorio correcto.')
                textos, campos = [], {}
                for _, num, titulos, filas in elegidas:
                    for row in filas:
                        textos.append('\n'.join(f'{k}: {str(v or "").strip()}' for k, v in zip(titulos,row) if v))
                    nuevos = _campos_tabla(titulos, filas)
                    for campo, valor in nuevos.items():
                        if campo not in campos:
                            campos[campo] = valor
                        elif valor not in campos[campo]:
                            campos[campo] += '\n' + valor
                return Seleccion(texto='\n'.join(textos), paginas=tuple(sorted({x[1] for x in elegidas})),
                                 estado='coincidencia', tipo='tabla_multi_examen', campos=campos)

            # Fichas individuales / tomos: preferir títulos completos, no la
            # aparición incidental del nombre en un párrafo o en el índice.
            candidatos = []
            paginas = []
            for numero, page in enumerate(doc,1):
                raw = page.get_text('text', sort=True) if permitido(numero) else '' 
                paginas.append(raw)
                titulos = _buscar_titulos(raw)
                # Algunas fichas (p. ej. Barnafi Krause) imprimen el nombre
                # del ensayo como título mixto, sin «Nombre del examen».
                if numero <= 3 and len(doc) <= 3:
                    cabecera = [l.strip() for l in raw.splitlines()[:18] if l.strip()]
                    titulos.extend(l for l in cabecera if 8 <= len(l) <= 110
                                   and len(l.split()) >= 2)
                # La variante de nombre del LIS puede incluir «ADN» o «BK».
                # La tolerancia extra se limita a fichas BK de pocas páginas
                # cuya procedencia se valida por marcas del propio documento.
                perfil_corto, _, _ = (perfiles.seleccionar_perfil(None, raw)
                                      if len(doc) <= 3 and numero == 1 else (None, '', False))
                es_bk_corto = bool(perfil_corto and
                                    perfil_corto.get('id') == 'barnafi_krause_ficha')
                comparar = (lambda nombre, titulo: _similar_titulo_bk(
                    nombre, titulo, perfil_corto)) if es_bk_corto else _similar
                score = max((comparar(nombre_examen, titulo) for titulo in titulos), default=0)
                # Los títulos cortos sin contexto se consideran candidatos, no
                # identificadores por sí solos en manuales extensos.
                if score >= 0.88:
                    candidatos.append((numero, score, raw))
            # Una ficha autónoma fue seleccionada explícitamente por el
            # encargado. No bloquearla porque el título PDF sea distinto al LIS.
            # En documentos con varias prestaciones la protección permanece.
            if (not candidatos and _es_ficha_individual("\n".join(paginas), len(doc))
                    and not _contiene_tablas_de_varios_examenes(doc, permitido)):
                paginas_escogidas = tuple(i for i in range(1, len(doc) + 1)
                                          if permitido(i) and paginas[i-1].strip())
                if paginas_escogidas:
                    fragmento = "\n".join(
                        _limpio_texto(paginas[i-1]) for i in paginas_escogidas)
                    campos_tablas = {}
                    for i in paginas_escogidas:
                        tablas = _tablas_valores(doc[i-1])
                        tablas.update(_tablas_referencia(doc[i-1]))
                        for campo, valor in tablas.items():
                            campos_tablas.setdefault(campo, valor)
                    return Seleccion(
                        texto=fragmento, paginas=paginas_escogidas,
                        estado='coincidencia', tipo='ficha_individual',
                        campos=campos_tablas,
                    )
            if candidatos:
                top = max(c[1] for c in candidatos)
                primero = next(c[0] for c in candidatos if c[1] >= top - 0.02)
                # Tomos cortos: las páginas siguientes pertenecen a la ficha
                # mientras no empiece otro examen.
                fin = primero
                if len(doc) <= 16:
                    for numero in range(primero + 1, len(doc)+1):
                        if not permitido(numero):
                            break
                        # Fichas de dos o tres páginas habitualmente reservan
                        # la última a referencias y notas sin repetir el título.
                        if len(doc) <= 3 and primero == 1:
                            # Fichas BK de dos páginas: la segunda solo contiene
                            # restricciones/referencias y una tabla referencial.
                            # Un rango explícito (1, N) no debe truncarlas.
                            perfil_bk, _, _ = perfiles.seleccionar_perfil(None, paginas[0])
                            if (perfil_bk and perfil_bk.get('id') == 'barnafi_krause_ficha'
                                    and 'codigo bk' not in _normal(paginas[numero-1])):
                                fin = numero
                                continue
                            otros = [t for t in _buscar_titulos(paginas[numero-1])
                                     if _encabezado_examen(t) and
                                     _similar(nombre_examen, t) < 0.80]
                            if otros:
                                break
                            fin = numero
                            continue
                        next_titles = _buscar_titulos(paginas[numero-1])
                        if any(_similar(nombre_examen, tit) < 0.80 for tit in next_titles
                               if _encabezado_examen(tit) or 'nombre' in _normal(tit).split()):
                            break
                        # Si la página empieza con otra FICHA TÉCNICA, parar.
                        if 'FICHA TÉCNICA' in paginas[numero-1][:1000].upper() and any(
                                _similar(nombre_examen,t)<0.80 for t in next_titles):
                            break
                        fin = numero
                paginas_escogidas = tuple(range(primero, fin + 1))
                fragmento = '\n'.join(_limpio_texto(paginas[i-1]) for i in paginas_escogidas)
                # Si un mismo PDF contiene varias fichas en una página, recortar
                # explícitamente al título y próximo título.
                seccion = _texto_seccion(fragmento, nombre_examen)
                if seccion:
                    fragmento = seccion
                # Evitar incluir portada/referencias de manuales completos.
                campos_tablas = {}
                for i in paginas_escogidas:
                    t = _tablas_valores(doc[i-1])
                    t.update(_tablas_referencia(doc[i-1]))
                    for campo, valor in t.items():
                        campos_tablas.setdefault(campo, valor)
                return Seleccion(texto=fragmento, paginas=paginas_escogidas,
                                 estado='coincidencia', tipo='ficha', campos=campos_tablas)
        finally:
            doc.close()
        if paginas_mencion:
            return Seleccion(estado='sin_coincidencia',
                             paginas=tuple(paginas_mencion[:25]),
                             detalle='El nombre del examen aparece en las páginas '
                                     + ', '.join(map(str, paginas_mencion[:25]))
                                     + ', pero no se pudo delimitar una ficha o fila exclusiva. '
                                       'Revisa el apartado y evita mezclar instrucciones de otros exámenes.')

    # OCR: solo utilizar un encabezado de examen reconocible. Si se desconoce
    # el alcance, no copiar arbitrariamente desde otras fichas del manual.
    seccion = _texto_seccion(texto, nombre_examen)
    if seccion:
        return Seleccion(texto=_limpio_texto(seccion), estado='coincidencia', tipo='texto_escaneado')
    # Respaldo para fichas individuales escaneadas: solo cuando el documento
    # digital tiene pocos folios y el texto OCR presenta una única prestación.
    # No desactivar la delimitación en manuales extensos.
    if _es_ficha_individual(texto, pdf_num_paginas):
        return Seleccion(texto=_limpio_texto(texto), estado='coincidencia', tipo='ficha_individual')
    return Seleccion(estado='sin_coincidencia',
                     detalle='No se identificó una ficha individual ni una sección exclusiva para analizar. '
                             'Si el documento contiene varias prestaciones, delimita sus páginas.')


def extraer(texto, pdf_bytes, nombre_examen, paginas_permitidas=None, laboratorio=None):
    """Resultado y diagnóstico, sin mezclar prestaciones ajenas ni inventar datos."""
    # Los parámetros del laboratorio sirven para todos sus exámenes. La
    # asociación con la prestación activa es responsabilidad del encargado.
    # El título y el código del documento NO pueden anular su selección.
    perfil_especifico, aviso_especifico, incompatible = perfiles.seleccionar_perfil(
        laboratorio, texto, pdf_bytes)
    if incompatible:
        return {}, Seleccion(estado='laboratorio_incompatible', detalle=aviso_especifico)
    if perfil_especifico and perfil_especifico.get('tipo') == 'instructivo_institucional':
        from instructivos_institucionales import verificar_alcance_documental
        if not str(nombre_examen or '').strip():
            return {}, Seleccion(estado='sin_coincidencia', detalle=(
                'Selecciona un examen desde Administrar exámenes antes de analizar.'))
        try:
            import fitz
            with fitz.open(stream=pdf_bytes, filetype='pdf') as fuente:
                numero_paginas = len(fuente)
                # El lector de la interfaz ya limita el texto, tanto OCR
                # como digital, a las páginas indicadas por el encargado.
        except Exception:
            numero_paginas = 1
        seguro, razon = verificar_alcance_documental(texto)
        if not seguro:
            return {}, Seleccion(estado='varias_prestaciones', detalle=razon)
        campos = perfiles.extraer_perfil(perfil_especifico, texto, pdf_bytes)
        if not campos:
            return {}, Seleccion(estado='sin_datos', detalle=(
                'El documento se leyó, pero no se encontraron datos explícitos '
                'para los campos de la ficha. Revisa la lectura y el formato.'))
        paginas = (tuple(range(max(1, paginas_permitidas[0]),
                                     min(numero_paginas, paginas_permitidas[1]) + 1))
                   if paginas_permitidas else tuple(range(1, numero_paginas + 1)))
        return campos, Seleccion(texto=_limpio_texto(texto),
                                 paginas=paginas if pdf_bytes else (),
                                 estado='coincidencia', tipo='instructivo_perfil',
                                 detalle=aviso_especifico)
    s = seleccionar(texto, pdf_bytes, nombre_examen, paginas_permitidas)
    if s.estado != 'coincidencia':
        return {}, s
    # El encargado elige laboratorio; el contenido comprueba el perfil.
    perfil, aviso, incompatible = perfiles.seleccionar_perfil(laboratorio, s.texto, pdf_bytes)
    if incompatible:
        s.estado = 'laboratorio_incompatible'
        s.detalle = aviso
        return {}, s
    if aviso:
        s.detalle = aviso
    if perfil is not None:
        # El alcance de un rótulo del PDF puede diferir del campo de SIGIP.
        # Estas exclusiones se aplican también al analizador general en app.py.
        s.campos_excluidos = tuple(perfil.get("campos_no_extraer", ()))
    # En tablas generales, las filas ya están delimitadas por examen.
    if s.tipo == 'tabla_multi_examen':
        resultado = dict(s.campos)
    else:
        b = None
        if pdf_bytes and s.paginas and len(s.paginas) <= 8:
            try:
                import fitz
                with fitz.open(stream=pdf_bytes, filetype='pdf') as fuente:
                    with fitz.open() as seleccionado:
                        for p in s.paginas:
                            seleccionado.insert_pdf(fuente, from_page=p-1, to_page=p-1)
                        b = seleccionado.tobytes()
            except Exception:
                b = None
        if perfil is not None:
            resultado = perfiles.extraer_perfil(perfil, s.texto, b)
        else:
            resultado = de.extraer_ficha_derivados(s.texto, b)
            faltantes = de.extraer_ficha_derivados(s.texto)
            for campo, val in faltantes.items():
                anterior = str(resultado.get(campo, '') or '')
                # No sustituir una celda clínica explícita por una versión
                # textual más larga que puede haber arrastrado otra fila.
                if (campo == 'Información clínica' and anterior and b
                        and len(val) > len(anterior) + 15
                        and de._clinica_en_celdas(b, s.texto) == anterior):
                    continue
                if campo not in resultado or (campo in (
                        'Información clínica', 'Estabilidad de la muestra',
                        'Criterios de rechazo', 'Preparación del paciente',
                        'Condiciones de envío al Laboratorio',
                        'Procedimiento de toma de muestras')
                        and len(val) > len(anterior) + 15 and len(val) <= 2600):
                    resultado[campo] = val
        for campo, val in s.campos.items():
            resultado[campo] = val
    # El OCR puede unir el encabezado siguiente al método analítico cuando
    # su etiqueta se divide en dos líneas. Cortar solo encabezados explícitos.
    for campo in ('Método de procesamiento', 'Plazo entrega resultados'):
        if campo in resultado:
            valor = str(resultado[campo])
            valor = re.split(r'\s{2,}(?:Intervalos? de|Valores? de|Información Clínica|Preparación del)\s*:',
                             valor, maxsplit=1, flags=re.I)[0]
            valor = re.split(r'\s+(?:Intervalos?\s+de(?:\s+Referencia)?|Valor\s+Cr[ií]tico|Informaci[oó]n\s+Cl[ií]nica)\s*:',
                             valor, maxsplit=1, flags=re.I)[0]
            resultado[campo] = valor.strip()
    # «: Indetectable» puede venir de etiquetas separadas visualmente.
    if 'Valores de referencia' in resultado:
        resultado['Valores de referencia'] = re.sub(
            r'^\s*:\s*', '', str(resultado['Valores de referencia'])).strip()
    # Solo los campos institucionales/administrativos permanecen reservados.
    # Procesamiento de muestras y Valor crítico pueden venir del PDF en Derivados.
    for campo in ('Recepción de muestras', 'Referencias', 'Código'):
        resultado.pop(campo, None)
    for campo in s.campos_excluidos:
        resultado.pop(campo, None)
    return resultado, s
