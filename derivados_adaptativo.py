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
    manual_delimitado: bool = False
    discrepancias_internas: dict[str, list[str]] = field(default_factory=dict)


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
    if (de.es_membrete_referencia(s) or de._GRUPO_REFERENCIA.fullmatch(s) or de._EDAD_REFERENCIA.match(s)
            or de._separar_prefijo(s) or de._VALOR_CUALITATIVO.match(n)) :
        return False
    if any(n.startswith(x) for x in (
        "ficha tecnica", "manual de", "laboratorio", "codigo", "pagina", "version",
        "nombre", "estabilidad", "preparacion", "muestra", "condiciones", "informacion",
        "metodo", "valores", "valor", "intervalos", "intervalo", "referencia", "criterios", "resultados", "plazo",
        "tomo", "protocolo", "uso", "caracteristicas", "instructivo", "contacto", "tipos", "tiempo", "dias", "estudio", "sistema", "parametros", "tabla", "apartado", "resumen", "notas")):
        return False
    letras = [c for c in s if c.isalpha()]
    return len(letras) >= 6 and sum(c.isupper() for c in letras) / len(letras) > 0.86


def _indices_titulos(lineas):
    """Distinguir un título de prestación de un valor escrito en mayúsculas.

    Una palabra en mayúsculas dentro de una sección no abre otra ficha por sí
    sola: debe preceder un nuevo conjunto de campos (o un identificador explícito).
    """
    indices = []
    vistos = set()
    for i, linea in enumerate(lineas):
        par = de._separar_prefijo(linea)
        clave = de._LABEL_TO_KEY.get(par[0]) if par else None
        if clave:
            vistos.add(clave)
            continue
        if not _encabezado_examen(linea):
            continue
        if not vistos:
            indices.append(i)
            continue
        # Los valores aislados tras una etiqueta vacía pertenecen a ella.
        prev = de._separar_prefijo(lineas[i-1]) if i else None
        if prev and de._LABEL_TO_KEY.get(prev[0]) and not prev[1]:
            continue
        # Otro título debe ir seguido por una nueva sección con campos
        # ya vistos, o un identificador explícito de prestación.
        proximos = [de._separar_prefijo(x) for x in lineas[i+1:i+7]]
        claves = {de._LABEL_TO_KEY.get(p[0]) for p in proximos if p}
        claves.discard(None)
        if len(claves & vistos) >= 2 or any(p and p[0] in (
                'nombre del examen', 'nombres del examen', 'nombre del tramite', 'codigo del examen')
                for p in proximos):
            indices.append(i)
            vistos.clear()
    return indices


def _buscar_titulos(texto):
    lines = [l.strip() for l in texto.splitlines() if l.strip()]
    nombres = []
    titulos_contextuales = set(_indices_titulos(lines))
    for i, linea in enumerate(lines):
        if re.search(r'\.{4,}|…{2,}', linea):
            # Renglón del índice, no título del procedimiento.
            continue
        n = _normal(linea)
        if n in ("nombres del examen", "nombre del examen", "ficha tecnica", "nombre del tramite"):
            if i + 1 < len(lines):
                nombres.append(lines[i + 1])
        elif i in titulos_contextuales:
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
    especificos = {}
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
        for etiqueta, celda in zip(titulos, row):
            clave = de._LABEL_TO_KEY.get(de.normalizar(etiqueta))
            if clave not in ('referencia', 'critico', 'clinica', 'metodo', 'transporte'):
                continue
            for campo, v in de._convertir_campos([(de.normalizar(etiqueta), celda)]).items():
                lista = especificos.setdefault(campo, [])
                if v not in lista:
                    lista.append(v)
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
    for campo, valores in especificos.items():
        campos.setdefault(campo, "\n".join(valores))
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
    lineas = [l.strip() for l in str(texto or '').splitlines() if l.strip()]
    indices = _indices_titulos(lineas)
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
        lineas = [l.strip() for l in de._unir_etiquetas_partidas(original)
                  if l.strip() and not de.es_membrete_referencia(l)]
        pares = [(i, de._separar_prefijo(l)) for i, l in enumerate(lineas)]
        etiquetas = [(i, de._LABEL_TO_KEY[p[0]]) for i, p in pares
                     if p and p[0] in de._LABEL_TO_KEY]
        if len({k for _, k in etiquetas}) < 3:
            return False
        primera = etiquetas[0][0]
        cabecera = lineas[:primera]
        # Un título visible, sin exigir coincidencia con el nombre LIS.
        titulos = [l for l in cabecera if _encabezado_examen(l) or
                   (re.fullmatch(r'[A-ZÁÉÍÓÚÑ0-9][A-ZÁÉÍÓÚÑ0-9 /()+.-]{2,30}', l)
                    and any(c.isalpha() for c in l) and not de._separar_prefijo(l))]
        if not titulos or len(_indices_titulos(lineas)) > 1:
            return False
        claves = [k for _, k in etiquetas if k != 'referencia']
        if len(claves) != len(set(claves)):
            return False
        identificador = True
    lineas_validacion = [l.strip() for l in de._unir_etiquetas_partidas(original)
                         if l.strip() and not de.es_membrete_referencia(l)]
    primera_etiqueta = next((i for i, linea in enumerate(lineas_validacion)
                             if (par := de._separar_prefijo(linea)) and par[0] in de._LABEL_TO_KEY),
                            len(lineas_validacion))
    titulos_validados = _indices_titulos(lineas_validacion)
    titulos_cabecera = {de.normalizar(lineas_validacion[i]) for i in titulos_validados
                        if i < primera_etiqueta}
    if any(i >= primera_etiqueta and de.normalizar(lineas_validacion[i]) not in titulos_cabecera
           for i in titulos_validados):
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
    return (sum(any(alias in n for alias in grupo) for grupo in campos) >= 2 or
            len({de._LABEL_TO_KEY[p[0]] for linea in de._unir_etiquetas_partidas(original)
                 if (p := de._separar_prefijo(linea)) and p[0] in de._LABEL_TO_KEY}) >= 2)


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
            if (_es_ficha_individual("\n".join(paginas), len(doc))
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
    if _es_ficha_individual(texto, pdf_num_paginas):
        return Seleccion(texto=_limpio_texto(texto), estado='coincidencia', tipo='ficha_individual')
    seccion = _texto_seccion(texto, nombre_examen)
    if seccion:
        return Seleccion(texto=_limpio_texto(seccion), estado='coincidencia', tipo='texto_escaneado')
    return Seleccion(estado='sin_coincidencia',
                     detalle='No se identificó una ficha individual ni una sección exclusiva para analizar. '
                             'Si el documento contiene varias prestaciones, delimita sus páginas.')


def _extraer_manual_secciones(texto, pdf_bytes, nombre_examen, paginas_permitidas, perfil):
    """Seleccionar una sección antes de leer sus campos, nunca todo el manual."""
    if not str(nombre_examen or '').strip():
        return {}, Seleccion(detalle='Selecciona un examen desde Administrar exámenes.')
    paginas = []
    if pdf_bytes:
        try:
            import fitz
            with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
                desde, hasta = paginas_permitidas or (1, len(doc))
                if not 1 <= desde <= hasta <= len(doc):
                    return {}, Seleccion(detalle='El rango de páginas no es válido.')
                paginas = [(n, doc[n-1].get_text('text', sort=True))
                           for n in range(desde, hasta+1)]
        except (ValueError, RuntimeError, TypeError):
            paginas = []
    # Preferir la lectura geométrica para preservar tablas y los títulos.
    # Si una página carece de texto, utilizar la lectura OCR del llamador.
    nativas = bool(paginas and all(len(t.strip()) >= 50 for _, t in paginas))
    fuente = '\n'.join(t for _, t in paginas) if nativas else texto
    secciones = perfiles.secciones_manual(fuente, perfil)
    if not secciones:
        return {}, Seleccion(detalle='No se pudo delimitar una prestación del manual. '
                             'Selecciona las páginas completas de la ficha, incluido su título y código documental.')
    if len(secciones) == 1:
        # La selección manual de un documento/rango individual prevalece.
        titulo, fragmento = secciones[0]
    else:
        # En un manual completo solo localizar el apartado. Nunca validar
        # el nombre LIS como condición de extracción de una ficha individual.
        candidatos = sorted(((_similar(nombre_examen, t), i)
                             for i, (t, _) in enumerate(secciones)), reverse=True)
        if candidatos[0][0] < .88 or candidatos[0][0] - candidatos[1][0] < .08:
            return {}, Seleccion(estado='ambiguo', detalle=(
                'El manual contiene varias prestaciones. Selecciona las páginas de la ficha correspondiente: '
                + '; '.join(t for t, _ in secciones)))
        titulo, fragmento = secciones[candidatos[0][1]]
    campos = perfiles.extraer_manual_seccion(fragmento, perfil)
    if not campos:
        return {}, Seleccion(estado='sin_datos', detalle='La sección se delimitó pero no contiene campos reconocibles.')
    origen = ()
    if nativas:
        # Las páginas de continuación se identifican mediante los límites
        # reales de la sección, no mediante un número fijo de páginas.
        inicio = next((i for i, (_, t) in enumerate(paginas)
                       if any(_normal(titulo) == _normal(x) for x in t.splitlines())), None)
        if inicio is not None:
            fin = inicio + 1
            while fin < len(paginas):
                t = paginas[fin][1]
                if (perfiles.secciones_manual(t, perfil) or
                        any(perfiles.normalizar(x) in {perfiles.normalizar(y) for y in perfil.get('delimitacion', {}).get('fin', [])}
                            for x in t.splitlines())):
                    break
                fin += 1
            origen = tuple(n for n, _ in paginas[inicio:fin])
    return campos, Seleccion(texto=fragmento, paginas=origen, estado='coincidencia',
                             tipo='instructivo_perfil', detalle='', campos=campos,
                             manual_delimitado=True)


def _extraer_fichas_tabulares(texto, pdf_bytes, nombre_examen, paginas_permitidas, perfil):
    """Indexar títulos y alias nativos antes de leer tablas de una sola ficha."""
    def sin_campos(estado, detalle):
        return {}, Seleccion(estado=estado, detalle=detalle,
                             tipo='instructivo_perfil', manual_delimitado=True)
    if not str(nombre_examen or '').strip():
        return sin_campos('sin_coincidencia', 'Selecciona un examen desde Administrar exámenes.')
    if not pdf_bytes:
        return sin_campos('sin_datos', 'Se requiere el PDF para comprobar las columnas de las fichas.')
    import fitz
    try:
        with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
            desde,hasta=paginas_permitidas or (1,len(doc))
            if not 1<=desde<=hasta<=len(doc):
                return sin_campos('sin_coincidencia','El rango de páginas no es válido.')
            secciones=[]
            marcas = {perfiles.normalizar(x) for x in perfil.get('delimitacion', {}).get('titulos', [])}
            # Leer el índice completo para reconocer una continuación y detectar
            # ambigüedades entre títulos incluso si se limita el rango de páginas.
            for n in range(1,len(doc)+1):
                t=doc[n-1].get_text(sort=True)
                if sum(perfiles.normalizar(l.rstrip(': ')) in marcas for l in t.splitlines()) > 1:
                    return sin_campos('ambiguo','Hay varias fichas en una misma página. Delimita el documento a una prestación.')
                titulo=perfiles.titulo_ficha_tabular(t,perfil)
                if titulo:
                    secciones.append([titulo,[],[],perfiles.alias_ficha_tabular(t,perfil)])
                if secciones:
                    secciones[-1][1].append(n)
                    secciones[-1][2].append(t)
            if not secciones:
                return sin_campos('sin_datos','No se identificó ninguna ficha con su título en el PDF digital.')
            disponibles=[s for s in secciones if any(desde<=n<=hasta for n in s[1])]
            if not disponibles:
                return sin_campos('sin_coincidencia','El rango seleccionado no incluye páginas de una ficha identificable.')
            nombre = _nombre_lis_anexo(nombre_examen,perfil)
            exactos=[s for s in secciones if nombre in {perfiles.normalizar(x) for x in [s[0],*s[3]]}]
            puntuaciones=sorted(((max(_puntaje_examen_anexo(nombre_examen,x,perfil) for x in [s[0],*s[3]]),i)
                                 for i,s in enumerate(secciones)), reverse=True)
            mejor, i = puntuaciones[0]
            segundo=puntuaciones[1][0] if len(puntuaciones)>1 else 0.0
            manual=False
            no_especifico=nombre in {perfiles.normalizar(x) for x in perfil.get('nombres_no_especificos', ())}
            if len(exactos)==1 and not no_especifico:
                elegida=exactos[0]
            elif len(exactos)>1:
                return sin_campos('ambiguo', f'El examen «{nombre_examen}» coincide con varias fichas: '+ '; '.join(s[0] for s in exactos)+'. No se combinarán.')
            elif not no_especifico and mejor>=.88 and mejor-segundo>=.08:
                elegida=secciones[i]
            elif paginas_permitidas and (desde,hasta)!=(1,len(doc)) and len(disponibles)==1:
                # Mantener el modo manual anterior: el encargado delimita una
                # ficha para un LIS no homologado. No sobrepasar su rango.
                elegida=disponibles[0]
                manual=True
            else:
                estado='ambiguo' if mejor>=.60 else 'sin_coincidencia'
                return sin_campos(estado, f'Se reconocieron {len(secciones)} fichas, pero «{nombre_examen}» no tiene una coincidencia inequívoca. Fichas del documento: '+ '; '.join(s[0] for s in secciones)+'. No se combinarán prestaciones.')
            titulo,nums,textos,aliases=elegida
            seleccionadas=[(n,t) for n,t in zip(nums,textos) if desde<=n<=hasta]
            if not seleccionadas:
                return sin_campos('sin_coincidencia',f'El examen «{nombre_examen}» se encontró en las páginas {nums}, fuera del rango seleccionado.')
            datos={}
            for n,t in seleccionadas:
                nuevos,_=perfiles.leer_ficha_tabular(doc[n-1],perfil)
                for k,v in nuevos.items():
                    if k in datos and datos[k]!=v: datos[k]+='\n'+v
                    else: datos[k]=v
            campos,conflictos=perfiles.completar_ficha_tabular(datos,perfil)
            if not campos:
                return sin_campos('sin_datos','Se encontró la ficha, pero no se recuperó una estructura de columnas verificable.')
            paginas=tuple(n for n,t in seleccionadas)
            detalle=f'Examen LIS: «{nombre_examen}» · {"Selección manual" if manual else "Coincidencia documental"}: «{aliases[0] if aliases else titulo}» · Página(s): '+', '.join(map(str,paginas))+'.'
            return campos, Seleccion(texto='\n'.join(t for n,t in seleccionadas),paginas=paginas,estado='coincidencia',tipo='instructivo_perfil',detalle=detalle,campos=campos,manual_delimitado=True,discrepancias_internas=conflictos)
    except (AttributeError,ValueError,RuntimeError,TypeError):
        return sin_campos('sin_datos','No se pudo interpretar la estructura tabular de la ficha seleccionada; comprueba que sea un PDF digital.')


def _nombre_lis_anexo(nombre_examen, perfil):
    """Quitar solo sufijos institucionales declarados para comparar el nombre LIS.

    Los alias se comparan como palabras completas al final del nombre (con o
    sin guion o paréntesis). No se quitan calificadores clínicos, números ni
    laboratorios ajenos. El nombre LIS original se conserva en ficha y avisos.
    """
    nombre = perfiles.normalizar(nombre_examen)
    sufijos = {perfiles.normalizar(x) for x in perfil.get('sufijos_nombre_lis', ())}
    for sufijo in sorted(sufijos - {''}, key=len, reverse=True):
        if nombre.endswith(' ' + sufijo):
            return nombre[:-(len(sufijo) + 1)]
    return nombre


def _puntaje_examen_anexo(nombre_examen, candidato, perfil):
    """Comparar el examen activo con un rótulo de la matriz, sin elegir por siglas ambiguas."""
    nombre = _nombre_lis_anexo(nombre_examen, perfil)
    titulo = perfiles.normalizar(candidato)
    if not nombre or not titulo:
        return 0.0
    if nombre == titulo:
        return 1.0
    # Una inversión de palabras del mismo rótulo no cambia el analito.
    # Mantener todos los tokens, incluidos números, subtipos y calificadores.
    if sorted(nombre.split()) == sorted(titulo.split()):
        return 0.98
    for equivalencia in perfil.get('equivalencias_examenes', ()):
        documento = [equivalencia.get('nombre_documento', '')] + list(
            equivalencia.get('titulos_documento', ()))
        lis = [equivalencia.get('nombre_lis', '')] + list(equivalencia.get('nombres_lis', ()))
        if nombre in {perfiles.normalizar(x) for x in lis if x} and titulo in {
                perfiles.normalizar(x) for x in documento if x}:
            return 0.97
    if perfil.get('formatos_columnas'):
        # No confundir una técnica genérica o un componente de un panel con el panel.
        if nombre in {'pcr','cultivo','igg','igm','iga','tbc','tuberculosis','vih','antigeno','panel','sars cov 2','t4','t3','anti','anticuerpos'}:
            return min(_similar(nombre,candidato),0.79)
        # Evitar coincidencias parciales entre matrices con calificadores clínicos distintos.
        sensibles=set(perfil.get('calificadores_protegidos', ()))
        comunes=set(nombre.split()) & set(titulo.split())
        genericos={'anti','anticuerpos','ac','antigeno','pcr','cultivo','test','prueba','nivel','niveles','plasmatico','plasmaticos','de','del','la','el','en','por','para','y','o','sangre','orina','suero','examen'}
        if not any(len(t)>=3 and t not in genericos for t in comunes):
            return min(_similar(nombre,candidato),0.79)
        if (set(nombre.split()) & sensibles) - set(titulo.split()):
            return min(_similar(nombre,candidato),0.79)
    # Una sigla compuesta documentada entre paréntesis (p. ej. HCG-B)
    # equivale al rótulo completo, no a una coincidencia aproximada.
    if any(perfiles.normalizar(alias)==nombre for alias in re.findall(r'\(([^()]*)\)',candidato)):
        return 0.97
    tokens_nombre = _tokens(nombre)
    tokens_candidato = _tokens(candidato)
    # Dos analitos distintos no se consideran equivalentes aunque compartan
    # casi toda la frase (p. ej., amikacina/vancomicina o citológico/citoquímico).
    if tokens_nombre - tokens_candidato and tokens_candidato - tokens_nombre:
        return min(_similar(nombre, candidato), 0.79)
    puntaje = _similar(nombre, candidato)
    # Las siglas clínicas se aceptan solo como token completo del nombre de
    # una prestación. Si aparecen en varias, la comparación posterior será
    # ambigua y no se extraerá ninguna fila.
    if len(tokens_nombre) == 1:
        token = next(iter(tokens_nombre))
        if len(token) >= 3 and token in tokens_candidato:
            puntaje = max(puntaje, 0.93)
    return puntaje


def _extraer_anexo_examenes(texto, pdf_bytes, nombre_examen, paginas_permitidas, perfil):
    """Extraer únicamente las filas del examen activo en una matriz institucional."""
    nombre_examen = str(nombre_examen or '').strip()
    def sin_campos(estado, detalle):
        # Incluso si falla el anexo, no aplicar el parser genérico del manual
        # ni reinterpretar los datos de una prestación o laboratorio ajenos.
        return {}, Seleccion(estado=estado, detalle=detalle,
                            tipo='instructivo_perfil', manual_delimitado=True)
    if not nombre_examen:
        return sin_campos('sin_coincidencia','Selecciona un examen desde Administrar exámenes.')
    if not pdf_bytes:
        return sin_campos('sin_datos','Se requiere el PDF para comprobar las filas y columnas del anexo.')
    try:
        grupos, paginas_grupo = perfiles.leer_anexo_examenes(
            pdf_bytes, paginas_permitidas, perfil, nombre_examen)
    except perfiles.ErrorLecturaAnexo as exc:
        return sin_campos('sin_datos',f'Examen seleccionado: «{nombre_examen}». {exc}')
    if not grupos:
        rango = (f' Páginas seleccionadas: {paginas_permitidas[0]}–{paginas_permitidas[1]}.'
                 if paginas_permitidas else '')
        return sin_campos('sin_datos',
            f'Examen seleccionado: «{nombre_examen}». No se recuperaron filas válidas de la sección propia del laboratorio.'
            + rango + ' Comprueba el documento digital y el rango; no se buscará en secciones ajenas.')

    # Priorizar el rótulo literal si existe; luego, el nombre sin el sufijo
    # del laboratorio activo. Ambos conservan todos los calificadores clínicos.
    exactos = [clave for clave in grupos if perfiles.normalizar(nombre_examen) == clave]
    if not exactos:
        exactos = [clave for clave in grupos if _nombre_lis_anexo(nombre_examen, perfil) == clave]
    if len(exactos) == 1:
        elegido = exactos[0]
    else:
        puntuaciones = sorted(((_puntaje_examen_anexo(nombre_examen, g['nombre'], perfil), clave)
                               for clave, g in grupos.items()), reverse=True)
        mejor, clave_mejor = puntuaciones[0]
        segundo = puntuaciones[1][0] if len(puntuaciones) > 1 else 0.0
        if mejor >= 0.88 and mejor - segundo >= 0.08:
            elegido = clave_mejor
        elif mejor >= 0.60 and (mejor - segundo < 0.08 or mejor < 0.88):
            candidatos = [grupos[k]['nombre'] for score, k in puntuaciones[:5]
                          if score >= max(0.60, mejor - 0.08)]
            return sin_campos('ambiguo',
                f'Se reconoció la tabla ({len(grupos)} prestaciones), pero el examen «{nombre_examen}» '
                'no tiene una coincidencia inequívoca: ' + '; '.join(candidatos)
                + '. No se combinarán filas de prestaciones distintas.')
        else:
            cercanos = [grupos[k]['nombre'] for score,k in puntuaciones[:5] if score >= 0.30]
            return sin_campos('sin_coincidencia',
                f'Se reconoció la tabla ({len(grupos)} prestaciones), pero el examen «{nombre_examen}» '
                'no se encontró en la sección propia del laboratorio.'
                + (' Nombres similares del manual: ' + '; '.join(cercanos) + '.' if cercanos else '')
                + ' No se utilizarán filas de las secciones de otros laboratorios.')

    grupo = grupos[elegido]
    filas = grupo.get('filas', [])
    for regla in perfil.get('seleccion_muestras', ()):
        if (_nombre_lis_anexo(nombre_examen, perfil) in {perfiles.normalizar(x) for x in regla['nombres_lis']}
                and perfiles.normalizar(grupo['nombre']) == perfiles.normalizar(regla['nombre_documento'])):
            permitidas = {perfiles.normalizar(x) for x in regla['muestras']}
            filas = [f for f in filas if perfiles.normalizar(f.get('muestra')) in permitidas]
            if not filas:
                return sin_campos('sin_datos','El examen fue reconocido, pero no se confirmó el tipo de muestra solicitado.')
            break
    campos = perfiles.completar_anexo_examenes(filas, perfil)
    if not campos:
        return sin_campos('sin_datos','Se encontró el examen, pero sus celdas no aportaron información suficiente para la ficha.')

    lineas = [f"Examen: {grupo['nombre']}"]
    for fila in filas:
        for clave, etiqueta in (
            ('muestra', 'Tipo de muestra'), ('recipiente', 'Contenedor primario'),
            ('volumen', 'Volumen mínimo'), ('transporte', 'Transporte'),
            ('conservacion', 'Conservación en laboratorio'),
            ('traslado_conservacion', 'Traslado y conservación'),
            ('plazo', 'Tiempo de respuesta'), ('resultado_o_plazo', 'Columna resultado normal (según documento)'),
            ('observaciones', 'Observaciones'), ('preparacion', 'Preparación del paciente')):
            valor = fila.get(clave, '')
            if valor:
                lineas.append(f'{etiqueta}: {valor}')
        lineas.append('')
    paginas = paginas_grupo.get(elegido, ())
    if perfil.get('formatos_columnas') and filas and all(f.get('_paginas') for f in filas):
        paginas = tuple(sorted({n for f in filas for n in f['_paginas']}))
    return campos, Seleccion(texto='\n'.join(lineas).strip(), paginas=paginas,
                             estado='coincidencia', tipo='instructivo_perfil',
                             detalle=f'Examen LIS: «{nombre_examen}» · Coincidencia documental: «{grupo["nombre"]}» · {len(filas)} fila(s).',
                             campos=campos, manual_delimitado=True)


def _puntaje_examen_anexo_optico(nombre_examen, candidato, perfil):
    """Un analito individual puede pertenecer a una fila con requisitos compartidos.

    Solo se admiten miembros y calificadores declarados para este perfil. No se
    eliminan calificadores de muestra, edad, subtipo ni laboratorio ajeno.
    """
    nombre = _nombre_lis_anexo(nombre_examen, perfil)
    titulo = perfiles.normalizar(candidato)
    if nombre == titulo:
        return 1.0
    cfg = perfil.get('prestaciones_agrupadas', {})
    if not cfg:
        return _puntaje_examen_anexo(nombre_examen, candidato, perfil)
    marcadores = {perfiles.normalizar(m) for m in cfg.get('marcadores_documentales', ())}
    es_grupo = any(titulo == m or titulo.startswith(m + ' ') for m in marcadores if m)
    formas = {nombre}
    for calificador in cfg.get('calificadores_lis', ()):
        c = perfiles.normalizar(calificador)
        if not c:
            continue
        if nombre.endswith(' ' + c):
            formas.add(nombre[:-(len(c) + 1)])
        if nombre.startswith(c + ' '):
            formas.add(nombre[len(c) + 1:])
    miembros = []
    for miembro in cfg.get('miembros', ()):
        aliases = {perfiles.normalizar(a) for a in [miembro['nombre'], *miembro.get('nombres_lis', ())]}
        if aliases & formas:
            miembros.append(miembro)
    if es_grupo:
        # El nombre del analito debe figurar completo en la fila OCR, no solo
        # parecerse al de otro fármaco. Las variantes OCR se declaran por perfil.
        if len(miembros) != 1:
            return 0.0
        miembro = miembros[0]
        rotulos = {perfiles.normalizar(a) for a in [miembro['nombre'], *miembro.get('rotulos_documentales', ())]}
        return 0.97 if any(' ' + a + ' ' in ' ' + titulo + ' ' for a in rotulos if a) else 0.0
    if miembros:
        # No dejar que un analito de una familia se vincule por parecido a otra fila.
        return 0.0
    return _puntaje_examen_anexo(nombre_examen, candidato, perfil)


def _extraer_anexo_optico(texto,pdf_bytes,nombre_examen,paginas_permitidas,perfil):
    nombre=str(nombre_examen or '').strip()
    def sin(estado,detalle):
        return {},Seleccion(estado=estado,detalle=detalle,tipo='instructivo_perfil',manual_delimitado=True)
    if not nombre or not pdf_bytes:
        return sin('sin_datos','Selecciona el examen LIS y el manual escaneado.')
    try:
        grupos,paginas=perfiles.leer_anexo_optico(pdf_bytes,paginas_permitidas,perfil)
        if not grupos: return sin('sin_datos','No se encontraron filas válidas en el anexo óptico.')
        exacto=_nombre_lis_anexo(nombre,perfil)
        if exacto in grupos: elegido=exacto
        else:
            puntuaciones=sorted(((_puntaje_examen_anexo_optico(nombre,g['nombre'],perfil),k) for k,g in grupos.items()),reverse=True)
            mejor,elegido=puntuaciones[0]; segundo=puntuaciones[1][0] if len(puntuaciones)>1 else 0
            if mejor<.88 or mejor-segundo<.08:
                cercanos=[grupos[k]['nombre'] for score,k in puntuaciones[:4] if score>=.50]
                return sin('ambiguo' if cercanos else 'sin_coincidencia',
                    f'Examen LIS: «{nombre}». No existe coincidencia inequívoca en el anexo óptico.'+
                    (' Posibles rótulos: '+ '; '.join(cercanos) if cercanos else ''))
        g=grupos[elegido]
        filas=[f for f in g['filas'] if f['pagina'] in paginas and f['propio']]
        if not filas:
            return sin('sin_coincidencia',f'«{g["nombre"]}» no se confirmó como prestación ejecutada por INCA dentro del rango seleccionado.')
        campos,origen,omitidos=perfiles.completar_anexo_optico(pdf_bytes,filas,perfil)
        if not campos: return sin('sin_datos','La fila fue localizada, pero la calidad del OCR no permitió verificar los campos.')
        aviso=(f'Examen LIS: «{nombre}» · Coincidencia documental: «{g["nombre"]}» · {len(filas)} fila(s) OCR. Revisa los valores contra el escaneo antes de guardarlos.')
        if omitidos: aviso+=' Campos omitidos por lectura dudosa: '+', '.join(omitidos)+'.'
        return campos,Seleccion(texto='\n'.join(k+': '+v for k,v in campos.items()),paginas=origen,estado='coincidencia',tipo='instructivo_perfil',detalle=aviso,campos=campos,manual_delimitado=True)
    except perfiles.ErrorLecturaAnexo as exc:
        return sin('sin_datos',f'Examen LIS: «{nombre}». {exc}')


def extraer(texto, pdf_bytes, nombre_examen, paginas_permitidas=None, laboratorio=None, modalidad_optica=None):
    """Resultado y diagnóstico, sin mezclar prestaciones ajenas ni inventar datos."""
    # Los parámetros del laboratorio sirven para todos sus exámenes. La
    # asociación con la prestación activa es responsabilidad del encargado.
    # El título y el código del documento NO pueden anular su selección.
    perfil_optico = perfiles.perfil_anexo_optico(laboratorio)
    if perfil_optico:
        if modalidad_optica is False or perfiles._evidencia(perfil_optico,texto) < perfil_optico.get('senales_minimas',2):
            return {}, Seleccion(estado='sin_datos',tipo='instructivo_perfil',manual_delimitado=True,detalle='Selecciona la modalidad Óptico y carga el manual escaneado de INCA reconocido.')
        return _extraer_anexo_optico(texto,pdf_bytes,nombre_examen,paginas_permitidas,perfil_optico)
    perfil_especifico, aviso_especifico, incompatible = perfiles.seleccionar_perfil(
        laboratorio, texto, pdf_bytes)
    if incompatible:
        return {}, Seleccion(estado='laboratorio_incompatible', detalle=aviso_especifico)
    if perfil_especifico and perfil_especifico.get('motor') == 'fichas_tabulares':
        return _extraer_fichas_tabulares(texto, pdf_bytes, nombre_examen, paginas_permitidas, perfil_especifico)
    if perfil_especifico and perfil_especifico.get('motor') == 'anexo_examenes':
        return _extraer_anexo_examenes(texto, pdf_bytes, nombre_examen, paginas_permitidas, perfil_especifico)
    if perfil_especifico and perfil_especifico.get('motor') == 'manual_secciones':
        return _extraer_manual_secciones(texto, pdf_bytes, nombre_examen, paginas_permitidas, perfil_especifico)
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
        if perfiles.es_perfil_tramite(perfil_especifico):
            from isp_extraccion import texto_tabular_isp, varias_prestaciones
            texto = texto_tabular_isp(texto, pdf_bytes, paginas_permitidas, perfil_especifico)
            if varias_prestaciones(texto, perfil_especifico):
                return {}, Seleccion(estado='varias_prestaciones', detalle=(
                    'El archivo contiene varios nombres de trámite. Delimita las páginas de una prestación.'))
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
        for campo, val in s.campos.items():
            previo = str(resultado.get(campo, '') or '')
            if campo == 'Valores de referencia' and previo:
                # Una tabla parcial de una página no debe sustituir una
                # sección completa recuperada del mismo documento.
                tokens_previos = set(de.normalizar(previo).split())
                tokens_tabla = set(de.normalizar(val).split())
                if not tokens_previos <= tokens_tabla and len(previo) > len(val):
                    continue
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
