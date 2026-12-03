"""Lectura conservadora de fichas heterogéneas de laboratorios derivados.

Cada etiqueta/valor es una unidad. Se conservan continuaciones documentadas
hasta el siguiente encabezado; no se infieren campos sin etiqueta verificable.
La fuente seleccionada y las discrepancias se resuelven en app.py, no aquí.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict


def normalizar(texto):
    t = unicodedata.normalize('NFKD', str(texto or '').casefold())
    t = ''.join(ch for ch in t if not unicodedata.combining(ch))
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', t).split())


# Sin marcas comerciales: equivalencias conceptuales de laboratorios derivados.
# No asociar códigos internos ni FONASA al Código de la ficha (LIS/CRS).
_ETIQUETAS = {
    'plazo': ('tiempo de respuesta', 'plazo de entrega', 'plazo entrega resultados',
              'tiempo de entrega', 'tiempo de respuesta del examen', 'tiempo de informe', 'tiempo realizacion', 'tiempo de realizacion', 'tiempo de entrega de resultados'),
    'metodo': ('metodo de procesamiento', 'principio del metodo', 'principio del ensayo', 'metodo', 'metodologia',
               'metodo analitico', 'tecnica analitica', 'tecnica de analisis',
               'metodo utilizado', 'metodos', 'tecnologia utilizada', 'metodo de analisis',
               'metodo de determinacion', 'metodologia analitica', 'tecnica utilizada',
               'tecnica de procesamiento', 'tecnica de determinacion', 'metodo de ensayo',
               'metodo de medicion', 'metodo analitico utilizado', 'principio analitico'),
    'clinica': ('proposito del examen', 'proposito de la prueba', 'utilidad clinica',
                'informacion clinica', 'indicacion clinica', 'finalidad del examen',
                'significado clinico', 'caracteristicas del examen', 'descripcion',
                'uso preferente de la prueba', 'caracteristicas', 'interpretacion clinica',
                'indicaciones clinicas', 'utilidad diagnostica', 'aplicacion clinica',
                'relevancia clinica', 'uso clinico', 'informacion clinica del examen',
                'fundamento clinico', 'descripcion clinica'),
    'muestra': ('tipo de muestra requerida', 'muestra requerida', 'tipo de muestra',
                'material biologico', 'tipo de especimen', 'especimen requerido'),
    'muestra_primaria': ('tipo de muestra primaria', 'muestra primaria'),
    'volumen': ('volumen minimo', 'volumen requerido', 'cantidad minima de muestra', 'volumen muestra', 'volumen requerido'),
    'preparacion': ('preparacion del paciente', 'indicaciones al paciente',
                    'preparacion de paciente', 'requisitos del paciente', 'preparacion paciente', 'preparacion'),
    'toma': ('indicaciones toma de muestra', 'indicaciones para la toma de muestra',
             'procedimiento de toma de muestra', 'obtencion de la muestra',
             'recoleccion de la muestra', 'toma de muestra'),
    'estabilidad': ('estabilidad de la muestra', 'estabilidad', 'conservacion de la muestra',
                    'tiempo de estabilidad', 'almacenamiento de muestra', 'estabilidad muestra'),
    'transporte': ('condiciones de transporte', 'temperatura de transporte',
                   'condiciones de envio', 'transporte de muestra', 'transporte de muestras',
                   'condiciones de traslado', 'condiciones de envio al laboratorio',
                   'almacenamiento y transporte', 'condiciones de envio de la muestra',
                   'condiciones de envio de muestras', 'condiciones de transporte de la muestra',
                   'condiciones de transporte de muestras', 'condiciones de traslado de muestras',
                   'envio de muestras', 'envio al laboratorio', 'transporte al laboratorio',
                   'traslado de muestra', 'traslado de muestras', 'transporte',
                   'requisitos de transporte', 'requisitos de envio', 'temperatura de envio',
                   'condiciones de envio al laboratorio de referencia'),
    'rechazo': ('criterios de rechazo', 'criterios de no aceptacion',
                'causales de rechazo', 'muestras no conformes'),
    'referencia': ('valores de referencia', 'intervalos de referencia',
                   'rangos de referencia', 'valor de referencia', 'intervalo de referencia',
                   'rango de referencia', 'valores normales', 'rangos normales',
                   'intervalos biologicos de referencia', 'intervalo biologico de referencia',
                   'valor referencial', 'valores referenciales', 'valores de normalidad',
                   'limites de referencia', 'intervalo de valores de referencia',
                   'valores de referencia del laboratorio', 'valores esperados',
                   'rango normal', 'valor normal', 'rangos laboratorio de referencia'),
    'critico': ('valor critico', 'valores criticos', 'valores de alerta', 'umbral critico',
                'resultados criticos', 'resultado critico', 'nivel critico', 'niveles criticos',
                'valor de panico', 'valores de panico', 'limite critico', 'limites criticos',
                'umbral de alerta', 'umbrales de alerta', 'valor de alarma', 'valores de alarma',
                'valor de alerta', 'limites de alerta', 'limite de alerta', 'resultados de alerta',
                'umbral de alarma', 'umbrales criticos', 'valores criticos de alarma',
                'valor critico del examen', 'rango critico', 'rangos criticos'),
    'procesamiento_muestra': ('procesamiento de muestras', 'procesamiento de la muestra',
                            'preparacion de muestras', 'preparacion de la muestra',
                            'tratamiento de la muestra', 'pretratamiento de muestras'),
    'equipamiento': ('equipo utilizado', 'equipamiento utilizado', 'analizador',
                     'instrumento utilizado', 'plataforma analitica'),
}
_LABEL_TO_KEY = {normalizar(alias): key for key, aliases in _ETIQUETAS.items() for alias in aliases}
# Etiquetas frecuentes que SI deben frenar un campo, pero no son fuente de ese campo.
_ETIQUETAS_SIN_DESTINO = frozenset(map(normalizar, (
    'codigo bk', 'codigo fonasa', 'codigo interno', 'codigo de prestacion',
    'unidad de medida', 'unidad de medicion', 'unidades', 'dias y hora de proceso',
    'dias de proceso', 'medio de transporte', 'observaciones adicionales',
    'componentes/alergeno', 'componentes alergeno', 'informacion general',
    'nombre del tramite', 'nombre del examen', 'nombres del examen',
    'codigo del examen', 'codigo examen', 'codigo', 'laboratorio derivado',
    'muestra y transporte', 'observaciones', 'requisitos administrativos',
    'tabla de temperaturas', 'tabla de temperatura', 'rangos de temperaturas',
    'bibliografia', 'referencias bibliograficas', 'referencias', 'contacto', 'direccion',
    'telefono', 'telefono de contacto', 'fecha de actualizacion', 'fecha actualizacion', 'version',
    'costo', 'arancel', 'documentos requeridos', 'tiempo de transporte',
    'limite de deteccion', 'test incluidos', 'rotulacion', 'recepcion de muestras',
    'laboratorio de procesamiento', 'nombre lis', 'actualizado por', 'autorizado por',
)))
_ALIASES_ORDENADOS = sorted(_LABEL_TO_KEY, key=len, reverse=True)


def _valor_valido(valor, clave=None):
    t = str(valor or '').strip()
    n = normalizar(t)
    return bool(t and len(t) <= (12000 if clave == "referencia" else 2600) and n not in ('nan', 'null', 'none', 'pendiente', 'sin informacion', '-')
                and (not re.fullmatch(r'[\W\d_]+', t) or
                     clave in ('referencia', 'critico') and bool(re.search(r'\d', t))))


def _etiqueta_sin_citas(texto):
    etiqueta = normalizar(texto)
    if etiqueta in _LABEL_TO_KEY or etiqueta in _ETIQUETAS_SIN_DESTINO:
        return etiqueta
    # Los números finales pertenecen al rótulo únicamente si al retirarlos
    # queda una etiqueta exacta del catálogo, nunca en un valor clínico.
    limpia = re.sub(r'\s+\d{1,2}(?:\s+\d{1,2})*$', '', etiqueta)
    return limpia if limpia in _LABEL_TO_KEY or limpia in _ETIQUETAS_SIN_DESTINO else etiqueta


def _separar_prefijo(linea):
    """Etiquetas completas, con o sin separación de columnas (no dentro de prosa)."""
    s = str(linea or '').strip()
    if not s:
        return None
    n = normalizar(s)
    if n in _LABEL_TO_KEY or n in _ETIQUETAS_SIN_DESTINO:
        return n, ''
    # Incluye encabezados sin destino: delimitan, pero nunca aportan datos.
    m = re.match(r'^(.+?)(?:\s*[:：|]\s*|\t+| {2,}|\s+[-–—]\s+)(.*)$', s)
    if m:
        etiqueta = _etiqueta_sin_citas(m[1])
        if etiqueta in _LABEL_TO_KEY or etiqueta in _ETIQUETAS_SIN_DESTINO:
            return etiqueta, m[2].strip()
    # OCR puede perder el separador. Solo encabezados específicos de varias
    # palabras al comienzo; evitar interpretar prosa con «Método» o «Transporte».
    tokens = s.split()
    for etiqueta in _ALIASES_ORDENADOS:
        cantidad = len(etiqueta.split())
        if (cantidad < 3 and etiqueta not in ('informacion clinica', 'valor critico',
                'valores criticos', 'valor referencial', 'valores referenciales',
                'valores normales', 'rangos normales', 'rango normal', 'valor normal')) or len(tokens) <= cantidad:
            continue
        if normalizar(' '.join(tokens[:cantidad])) == etiqueta:
            resto = ' '.join(tokens[cantidad:]).strip(' :：\t|')
            if resto:
                return etiqueta, resto
    return None


def _unir_etiquetas_partidas(texto):
    """Reunir exclusivamente fragmentos que formen una etiqueta del catálogo."""
    lineas = str(texto or '').replace('\f', '\n').splitlines()
    salida = []
    i = 0
    while i < len(lineas):
        s = lineas[i].strip()
        # OCR visual: el valor puede aparecer a la derecha de la primera
        # mitad de una etiqueta. Reunir la columna izquierda antes del valor.
        celdas = re.split(r'\t+| {2,}', s, maxsplit=1)
        if len(celdas) == 2 and celdas[1].strip():
            prefijo = normalizar(celdas[0])
            if any(k.startswith(prefijo+' ') for k in _LABEL_TO_KEY):
                izquierda = celdas[0].strip()
                derecha = [celdas[1].strip()]
                for j in range(i+1,min(i+3,len(lineas))):
                    sig = re.split(r'\t+| {2,}', lineas[j].strip(), maxsplit=1)
                    if not sig[0]:
                        break
                    izquierda += ' ' + sig[0].strip()
                    if len(sig)==2 and sig[1].strip():
                        derecha.append(sig[1].strip())
                    completa = normalizar(izquierda)
                    if completa in _LABEL_TO_KEY:
                        s = izquierda.rstrip(' :：') + ': ' + ' '.join(derecha)
                        i = j
                        break
                    if not any(k.startswith(completa+' ') for k in _LABEL_TO_KEY):
                        break
        n = normalizar(s)
        if n and (not _separar_prefijo(s) or _separar_prefijo(s)[1] == ''):
            # Una etiqueta de varias líneas puede terminar con su propio valor.
            for j in range(i + 1, min(i + 4, len(lineas))):
                if not lineas[j].strip() or es_membrete_referencia(lineas[j]):
                    break
                candidato = ' '.join(x.strip() for x in lineas[i:j+1])
                par = _separar_prefijo(candidato)
                if par and (par[0].startswith(n + ' ')):
                    s = candidato
                    i = j
                    break
        salida.append(s)
        i += 1
    return salida

def normalizar_acentos_sin_espacios(texto):
    t = unicodedata.normalize('NFKD', str(texto))
    return ''.join(c for c in t if not unicodedata.combining(c)).casefold()



# Un bloque referencial puede continuar en la página siguiente sin repetir
# su encabezado. Las edades, categorías y rangos son contenido, no campos.
_GRUPO_REFERENCIA = re.compile(
    r'^(?:mujer(?:es)?|hombres?|var[oó]n(?:es)?|niñ[oa]s?|adultos?|adultas?|'
    r'pedi[aá]tricos?|neonatos?|lactantes?|embarazadas?|reci[eé]n nacidos?)'
    r'(?:\s*\([^()]+\))?\s*:?$', re.I)
_EDAD_REFERENCIA = re.compile(
    r'^[<>≤≥]?\s*\d+(?:\s*[-–—]\s*\d+)?\s*(?:a[nñ]os?|mes(?:es)?|d[ií]as?|semanas?)\s*:', re.I)
_MEDIDA_REFERENCIA = re.compile(
    r'^(?:[<>≤≥≈=]\s*)?[−-]?\d+(?:[.,]\d+)?'
    r'(?:\s*(?:[-–—−]|a|hasta)\s*[−-]?\d+(?:[.,]\d+)?)?'
    r'(?:\s*[^\d\s][^\n]{0,45})?$', re.I)


def es_membrete_referencia(linea):
    """Solo marcas completas y paginación, nunca términos dentro de un valor."""
    n = normalizar(linea)
    return (n in {'redlab', 'redlab laboratorio clinico', 'laboratorio clinico'}
            or bool(re.fullmatch(r'(?:pagina\s+)?\d+\s*(?:de|/)\s*\d+', str(linea).strip(), re.I))
            or bool(re.fullmatch(r'version\s*\d+', n)))


def _referencia_multilinea(texto):
    """Recupera grupos y rangos consecutivos de una sección explícita.

    Solo sustituye un resultado parcial si existen varias medidas documentadas.
    Un encabezado de otro campo cierra el bloque; no se combinan secciones.
    """
    activo = False
    lineas = []
    medidas = 0
    for raw in str(texto or '').replace('\f', '\n').splitlines():
        s = raw.strip()
        if not s or es_membrete_referencia(s):
            continue
        par = _separar_prefijo(s)
        if par:
            if _LABEL_TO_KEY.get(par[0]) == 'referencia' and not activo:
                activo = True
                if par[1]:
                    lineas.append(par[1])
                    medidas += bool(_MEDIDA_REFERENCIA.fullmatch(par[1]))
                continue
            if activo:
                break
            continue
        if not activo:
            continue
        if _GRUPO_REFERENCIA.fullmatch(s):
            if lineas and not _GRUPO_REFERENCIA.fullmatch(lineas[-1]):
                lineas.append('')
            lineas.append(s)
            continue
        # Las edades pueden incluir comparadores (p. ej. >40 años).
        # Otros subgrupos se aceptan si su valor es un rango explícito.
        if ':' in s:
            etiqueta, valor = s.split(':', 1)
            n = normalizar(etiqueta)
            if (n in _ETIQUETAS_SIN_DESTINO or n in _LABEL_TO_KEY or
                n.startswith(('tiempo de ', 'dia de ', 'dias de ', 'costo', 'arancel',
                              'documentos', 'fecha ', 'codigo ', 'bibliografia', 'referencias bibliograficas'))):
                break
            if (_EDAD_REFERENCIA.match(s) or
                (not etiqueta.isupper() and 1 <= len(etiqueta.split()) <= 8
                 and _MEDIDA_REFERENCIA.fullmatch(valor.strip()))):
                if _MEDIDA_REFERENCIA.fullmatch(valor.strip()):
                    lineas.append(s)
                    medidas += 1
                    continue
            break
        if _MEDIDA_REFERENCIA.fullmatch(s):
            lineas.append(s)
            medidas += 1
            continue
        # No atravesar un encabezado desconocido o un párrafo administrativo.
        break
    return '\n'.join(lineas).strip() if medidas >= 2 else ''

_VALOR_CUALITATIVO = re.compile(
    r'^(?:no aplica|no aplicable|no corresponde|no establecido[s]?|no definido[s]?|'
    r'no se ha establecido|no se ha definido|sin valor(?:es)? critico[s]?|'
    r'negativ[oa]s?|positiv[oa]s?|indetectable|detectable|no detectable|'
    r'no reactivo|reactivo|normal|anormal|indeterminado|ausente|presente)\b', re.I)


def _subetiqueta_valor(s, clave):
    """Subencabezados documentados, no comienzos de otra sección."""
    if clave in ('referencia', 'critico'):
        if _GRUPO_REFERENCIA.fullmatch(s) or _EDAD_REFERENCIA.match(s):
            return True
        if ':' in s or '：' in s:
            etiqueta, valor = re.split('[:：]', s, maxsplit=1)
            n = normalizar(etiqueta)
            if (n in _LABEL_TO_KEY or n in _ETIQUETAS_SIN_DESTINO or
                    n.startswith(('tiempo de ', 'dia de ', 'dias de ', 'fecha ', 'codigo ',
                                  'bibliografia', 'documentos', 'costo', 'arancel'))):
                return False
            return bool(1 <= len(etiqueta.split()) <= 12 and
                        (_MEDIDA_REFERENCIA.fullmatch(valor.strip()) or
                         _VALOR_CUALITATIVO.match(normalizar(valor)) or
                         re.search(r'\d', valor) and re.match(r'(?i)^\s*(?:inferior|superior|mayor|menor|entre|hasta|desde)', valor)))
    if clave == 'transporte' and (':' in s or '：' in s):
        etiqueta = normalizar(re.split('[:：]', s, maxsplit=1)[0])
        return etiqueta in {'temperatura', 'embalaje', 'condicion', 'condiciones',
                            'tipo de embalaje', 'plazo', 'transporte', 'envase',
                            'medio', 'refrigerada', 'refrigerado', 'congelada',
                            'congelado', 'ambiente', 'temperatura ambiente', 'muestra'}
    return False


def _unir_valor(partes, clave):
    if clave == 'referencia':
        # Separar edades inequívocas pegadas por OCR; no alterar sus cifras,
        # comparadores, unidades ni las palabras de otros campos.
        partes = [re.sub(r'^(\s*\d+)\s*a\s*(\d+)\s*(a[nñ]os?|mes(?:es)?|d[ií]as?|semanas?)(?=\s*[:：])',
                         r'\1 a \2 \3', p, flags=re.I) for p in partes]
    if clave == 'referencia' or any(re.match(r'^\s*(?:[•●▪◦∙−–-]|\d+[.)])\s+', p) or
                                 _subetiqueta_valor(p, clave) for p in partes):
        return '\n'.join(partes).strip()
    return ' '.join(partes).strip()


def _filas_textuales(texto):
    filas = []
    etiqueta = None
    valor = []

    def cerrar():
        nonlocal etiqueta, valor
        if etiqueta is not None:
            filas.append((etiqueta, _unir_valor(valor, _LABEL_TO_KEY.get(etiqueta))))
        etiqueta, valor = None, []

    for s in _unir_etiquetas_partidas(texto):
        if not s or es_membrete_referencia(s):
            continue
        par = _separar_prefijo(s)
        clave = _LABEL_TO_KEY.get(etiqueta)
        if par:
            if clave and _LABEL_TO_KEY.get(par[0]) == clave and clave == 'referencia':
                if par[1]:
                    valor.append(par[1])
                continue
            cerrar()
            etiqueta, primer = par
            valor = [primer] if primer else []
        elif etiqueta is not None:
            n = normalizar(s)
            subetiqueta = _subetiqueta_valor(s, clave)
            cualitativo = bool(_VALOR_CUALITATIVO.match(n))
            # En encabezados específicos un valor en mayúsculas puede ser un
            # resultado, método o instrucción legítimos, no una nueva ficha.
            mayusculas_valor = (not valor and clave in ('referencia', 'critico', 'metodo', 'clinica', 'transporte'))
            encabezado = (n in _ETIQUETAS_SIN_DESTINO or n in _LABEL_TO_KEY or
                          n.startswith(('tabla de temperaturas', 'rangos de temperaturas')) or
                          (':' in s and 2 <= s.index(':') <= 55 and len(s[:s.index(':')].split()) <= 7) or
                          (len(s) <= 60 and s.endswith(':')) or
                          (len(s) <= 54 and len(s.split()) <= 6 and s.isupper()
                           and not (cualitativo or mayusculas_valor)))
            if encabezado and not subetiqueta:
                cerrar()
            elif sum(map(len, valor)) + len(s) <= 12000 and len(s) <= 3000:
                valor.append(s)
            else:
                cerrar()
    cerrar()
    return filas

def _filas_geometricas(pdf_bytes):
    """Agrupa palabras por su altura; detecta separación entre columnas y fin de fila.

    El candidato a etiqueta puede ser desconocido: aun así corta la celda previa.
    """
    try:
        import fitz
        documento = fitz.open(stream=pdf_bytes, filetype='pdf')
    except Exception:
        return []
    resultado = []
    try:
        for pagina in documento:
            palabras = [w for w in pagina.get_text('words') if str(w[4]).strip()]
            if not palabras:
                continue
            palabras.sort(key=lambda w: ((w[1] + w[3])/2, w[0]))
            lineas = []
            for w in palabras:
                centro = (w[1] + w[3]) / 2
                if lineas and abs(centro - lineas[-1][0]) < max(2.7, (w[3]-w[1])*0.25):
                    lineas[-1][1].append(w)
                else:
                    lineas.append([centro, [w]])
            pivot = float(pagina.rect.width) * 0.365
            etiqueta = None
            partes = []

            def cerrar():
                nonlocal etiqueta, partes
                if etiqueta is not None:
                    resultado.append((etiqueta, ' '.join(partes).strip()))
                etiqueta, partes = None, []

            for _, palabras_linea in lineas:
                palabras_linea.sort(key=lambda w: w[0])
                # Normalmente la columna derecha empieza después del 36,5 %.
                izq = [w for w in palabras_linea if w[0] < pivot]
                der = [w for w in palabras_linea if w[0] >= pivot]
                t_izq = ' '.join(w[4] for w in izq).strip()
                t_der = ' '.join(w[4] for w in der).strip()
                # Si el límite atraviesa una etiqueta, tomar el mayor espacio
                # horizontal como delimitador solo cuando parezca una tabla.
                if t_izq and not t_der and len(palabras_linea) > 2:
                    huecos = [(palabras_linea[i+1][0]-palabras_linea[i][2], i)
                               for i in range(len(palabras_linea)-1)]
                    hueco, indice = max(huecos)
                    if hueco > 26 and 0 < indice < len(palabras_linea)-1:
                        izq_alt = ' '.join(w[4] for w in palabras_linea[:indice+1])
                        der_alt = ' '.join(w[4] for w in palabras_linea[indice+1:])
                        if normalizar(izq_alt) in _LABEL_TO_KEY or normalizar(izq_alt) in _ETIQUETAS_SIN_DESTINO:
                            t_izq, t_der = izq_alt, der_alt
                clave = _etiqueta_sin_citas(t_izq)
                if clave in _LABEL_TO_KEY or clave in _ETIQUETAS_SIN_DESTINO:
                    cerrar()
                    etiqueta, partes = clave, ([t_der] if t_der else [])
                elif t_izq and t_der:
                    # Fila no conocida, aun así constituye un límite real.
                    cerrar()
                elif not t_izq and t_der and etiqueta is not None:
                    # La columna derecha puede abarcar múltiples renglones.
                    if len(' '.join(partes)) < 2300:
                        partes.append(t_der)
                elif t_izq:
                    # Encabezado de tabla, otra celda o párrafo separado.
                    # Nunca continuar arrastrando el valor anterior.
                    cerrar()
            cerrar()
    finally:
        documento.close()
    return resultado



def _filas_rotuladas_pdf(pdf_bytes, texto):
    """Pares etiqueta/valor con dos puntos en una columna propia.

    Reconstruye etiquetas multilínea con los bloques nativos de cada página.
    El separador real determina el comienzo del valor, no un porcentaje fijo
    del ancho de página. Las etiquetas desconocidas también delimitan filas.
    """
    if not pdf_bytes:
        return []
    filas = []
    alcance = " " + normalizar(texto) + " "
    try:
        import fitz
        with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
            for pagina in doc:
                palabras = pagina.get_text('words')
                bloques = defaultdict(list)
                for w in palabras:
                    bloques[w[5]].append(w)
                anclas = []
                for separador in palabras:
                    if separador[4] not in (':', '：'):
                        continue
                    x, y, derecha, fondo = separador[:4]
                    altura = fondo - y
                    if not (pagina.rect.width * .08 < x < pagina.rect.width * .65):
                        continue
                    # Un bloque a la izquierda, alineado verticalmente con
                    # el separador, puede contener varias líneas de etiqueta.
                    candidatos = []
                    for grupo in bloques.values():
                        izq = [w for w in grupo if w[2] <= x - 3]
                        if not izq or len(izq) != len(grupo):
                            continue
                        y0, y1 = min(w[1] for w in izq), max(w[3] for w in izq)
                        if not (y0 - 2 <= y <= y1 + 2) or y1-y0 > 4*altura:
                            continue
                        etiqueta = _etiqueta_sin_citas(' '.join(w[4] for w in sorted(izq, key=lambda w: (w[6], w[7]))))
                        if 1 <= len(etiqueta.split()) <= 9:
                            candidatos.append((max(w[2] for w in izq), y0, etiqueta, min(w[0] for w in izq)))
                    if candidatos:
                        _, y0, etiqueta, izquierda = max(candidatos)
                        anclas.append((y0, y, derecha, altura, etiqueta, izquierda))
                anclas.sort()
                for i, (inicio, y, derecha, altura, etiqueta, izquierda) in enumerate(anclas):
                    if etiqueta not in _LABEL_TO_KEY:
                        continue
                    # Las tablas con matrices se interpretan en su lector
                    # estructural, no como prosa delimitada por dos puntos.
                    if _LABEL_TO_KEY[etiqueta] == 'estabilidad':
                        continue
                    fin = min((a[0] for a in anclas[i+1:] if a[0] > inicio + 2), default=pagina.rect.height)
                    # También cortar ante otra etiqueta alineada a la izquierda,
                    # aunque no tenga separador visible.
                    for grupo in bloques.values():
                        gy = min(w[1] for w in grupo)
                        gx = min(w[0] for w in grupo)
                        if gy > inicio + altura * 1.5 and abs(gx-izquierda) <= 8 and max(w[2] for w in grupo) < derecha:
                            fin = min(fin, gy)
                    ws = sorted((w for w in palabras if w[0] >= derecha + 2 and inicio-2 <= w[1] < fin-2), key=lambda w: (w[1],w[0]))
                    lineas = []
                    for w in ws:
                        if not lineas or abs(w[1]-lineas[-1][0]) > 3:
                            if lineas and w[1]-lineas[-1][0] > 2.8*altura:
                                break
                            if not lineas and w[1]-y > 2.8*altura:
                                break
                            lineas.append((w[1], []))
                        lineas[-1][1].append(w)
                    renglones = [' '.join(w[4] for w in sorted(l, key=lambda w: w[0])) for _,l in lineas]
                    valor = ' '.join(renglones).strip()
                    # No rescatar desde otra sección de la misma página.
                    if _valor_valido(valor, _LABEL_TO_KEY[etiqueta]) and all(' ' + normalizar(l) + ' ' in alcance for l in renglones if normalizar(l)):
                        filas.append((etiqueta, valor))
    except (ValueError, RuntimeError, TypeError):
        return []
    return filas


# «Tabla de temperaturas» es una leyenda REFERENCIAL, no un nuevo plazo de
# estabilidad. Solo se adjunta el rango de la condición mencionada para ese
# examen, sin inferir que el tiempo corresponda necesariamente al transporte.
_TEMP_RE = re.compile(
    r'(?<![\w\d])(?P<desde>[−-]?\d{1,3})\s*(?:[–—−-]|\ba\b|\bhasta\b)\s*'
    r'(?P<hasta>[−-]?\d{1,3})\s*[°º]?\s*C\b'
    r'|(?<![\w\d])(?P<unico>[−-]?\d{1,3})\s*[°º]?\s*C\b', re.I)
_TEMP_ETIQUETA_RE = re.compile(r'\b(ambiente|refrigerad[ao]s?|congelad[ao]s?)\b', re.I)
_TEMP_TITULO_RE = re.compile(r'\b(?:tabla\s+de\s+temperaturas|rangos?\s+de\s+temperaturas)\b', re.I)
_TEMP_NOMBRES = {'ambiente': 'ambiente', 'refrigerada': 'refrigerada',
                 'congelada': 'congelada'}


def _tipo_temperatura(etiqueta):
    n = normalizar(etiqueta)
    if 'refrigerad' in n:
        return 'refrigerada'
    if 'congelad' in n:
        return 'congelada'
    if n == 'ambiente':
        return 'ambiente'
    return None


def _temperaturas_en_fragmento(fragmento):
    """Devuelve los rangos explícitos (posición, rango) sin interpolar valores."""
    encontrados = []
    for m in _TEMP_RE.finditer(fragmento):
        def numero(n):
            return int(n.replace('−', '-'))
        try:
            lo = numero(m.group('desde') or m.group('unico'))
            hi = numero(m.group('hasta')) if m.group('hasta') is not None else lo
        except (TypeError, ValueError):
            continue
        if not (-80 <= lo <= hi <= 80):
            continue
        fmt = lambda x: str(x).replace('-', '−')
        valor = (f'{fmt(lo)}–{fmt(hi)} °C' if lo != hi else f'{fmt(lo)} °C')
        encontrados.append((m.start(), valor))
    return encontrados


def _tabla_temperaturas_en_texto(texto):
    """Reconoce tablas de tres columnas y pares verticales etiqueta/temperatura.

    Requiere un encabezado de tabla explícito. No asigna temperaturas encontradas
    por azar en otras secciones de la ficha técnica.
    """
    texto = str(texto or '')
    sin_tildes = normalizar_acentos_sin_espacios(texto)
    for titulo in _TEMP_TITULO_RE.finditer(sin_tildes):
        # Limitar el análisis a la tabla y su nota, no a páginas posteriores.
        region = sin_tildes[titulo.end():titulo.end() + 480]
        etiquetas = [(m.start(), _tipo_temperatura(m.group()))
                     for m in _TEMP_ETIQUETA_RE.finditer(region)]
        etiquetas = [(pos, nom) for pos, nom in etiquetas if nom]
        temperaturas = _temperaturas_en_fragmento(region)
        if not etiquetas or not temperaturas:
            continue
        # Tabla horizontal: primero todos los nombres, luego todos los rangos.
        if (len(etiquetas) >= 2 and len(temperaturas) >= len(etiquetas)
                and etiquetas[-1][0] < temperaturas[0][0]):
            asignadas = {}
            for (_, nom), (_, rango) in zip(etiquetas[:3], temperaturas[:3]):
                asignadas.setdefault(nom, rango)
            if asignadas:
                return asignadas
        # Tabla vertical: ambiente -> valor, refrigerada -> valor, etc.
        asignadas = {}
        for indice, (pos, nom) in enumerate(etiquetas):
            limite = etiquetas[indice + 1][0] if indice + 1 < len(etiquetas) else len(region)
            opciones = [rango for posicion, rango in temperaturas if pos < posicion < limite]
            if len(opciones) == 1:
                asignadas.setdefault(nom, opciones[0])
        if asignadas:
            return asignadas
    return {}


def _tabla_temperaturas_en_pdf(pdf_bytes):
    """Lee rangos de una tabla digital por columna, aun si el orden del texto
    interno del PDF no coincide con el orden visual."""
    if not pdf_bytes:
        return {}
    try:
        import fitz
        doc = fitz.open(stream=pdf_bytes, filetype='pdf')
    except Exception:
        return {}
    try:
        for page in doc:
            if not _TEMP_TITULO_RE.search(
                    normalizar_acentos_sin_espacios(page.get_text('text'))):
                continue
            palabras = page.get_text('words')
            # Palabras de títulos, altura y x son fiables en PDFs digitales.
            etiquetas = []
            for w in palabras:
                key = _tipo_temperatura(w[4])
                if key:
                    etiquetas.append((key, (w[0] + w[2])/2, w[3]))
            if len(etiquetas) < 2:
                continue
            # Agrupar los encabezados de una misma fila horizontal, sin
            # confundir menciones posteriores en la nota explicativa.
            candidatas = []
            for etiq in etiquetas:
                grupo = [e for e in etiquetas if abs(e[2]-etiq[2]) < 8]
                if len({g[0] for g in grupo}) >= 2:
                    candidatas = sorted(grupo, key=lambda g: g[1])
                    break
            if not candidatas:
                continue
            asignadas = {}
            for i, (key, x, y) in enumerate(candidatas):
                izq = (x + candidatas[i-1][1])/2 if i else max(0, x-100)
                der = (x + candidatas[i+1][1])/2 if i+1 < len(candidatas) else min(page.rect.width, x+150)
                rect = fitz.Rect(izq, y+1, der, min(page.rect.height, y+75))
                rangos = _temperaturas_en_fragmento(page.get_text('text', clip=rect))
                if len(rangos) == 1:
                    asignadas[key] = rangos[0][1]
            if asignadas:
                return asignadas
    finally:
        doc.close()
    return {}


def _complementar_estabilidad_con_tabla(datos, tabla):
    """Añade una referencia explícita, sin convertir el transporte en estabilidad.

    Si la ficha dice «48 horas» y el transporte es «ambiente», el rango viene
    de la tabla pero NO se afirma «48 horas a 18–28 °C» (no documentado).
    """
    estabilidad = str(datos.get('Estabilidad de la muestra', '') or '').strip()
    if not estabilidad or not tabla or _temperaturas_en_fragmento(estabilidad):
        return
    condiciones = str(datos.get('Condiciones de envío al Laboratorio', '') or '')

    def tipos_indicados(texto):
        encontrados = []
        for m in _TEMP_ETIQUETA_RE.finditer(normalizar(texto)):
            tipo = _tipo_temperatura(m.group())
            if tipo in tabla and tipo not in encontrados:
                encontrados.append(tipo)
        return encontrados

    tipos = tipos_indicados(estabilidad)
    en_estabilidad = bool(tipos)
    if not tipos:
        tipos = tipos_indicados(condiciones)
    if not tipos:
        return
    equivalencias = '; '.join(f'{tipo}: {tabla[tipo]}' for tipo in tipos)
    if en_estabilidad:
        nota = f'Referencia de temperatura según tabla del documento: {equivalencias}.'
    else:
        nota = (f'Referencia de temperatura para las condiciones de transporte '
                f'indicadas (tabla del documento): {equivalencias}.')
    datos['Estabilidad de la muestra'] = estabilidad + '\n' + nota

def _convertir_campos(filas):
    crudos = defaultdict(list)
    for etiqueta, valor in filas:
        valor = re.sub(r'^\s*[:：]\s*', '', str(valor or '')).strip()
        if etiqueta not in _LABEL_TO_KEY or not _valor_valido(valor, _LABEL_TO_KEY.get(etiqueta)):
            continue
        key = _LABEL_TO_KEY[etiqueta]
        if valor not in crudos[key]:
            crudos[key].append(valor)
    if not crudos:
        return {}
    datos = {}
    simples = {
        'plazo':'Plazo entrega resultados', 'metodo':'Método de procesamiento',
        'clinica':'Información clínica', 'preparacion':'Preparación del paciente',
        'toma':'Procedimiento de toma de muestras',
        'estabilidad':'Estabilidad de la muestra',
        'transporte':'Condiciones de envío al Laboratorio',
        'rechazo':'Criterios de rechazo', 'referencia':'Valores de referencia',
        'equipamiento':'Equipamiento utilizado',
        'procesamiento_muestra':'Procesamiento de muestras',
        'critico':'Valor crítico',
    }
    for clave, campo in simples.items():
        if crudos.get(clave):
            datos[campo] = crudos[clave][0]
    muestras = crudos.get('muestra') or crudos.get('muestra_primaria')
    if muestras:
        piezas = [muestras[0]]
        if crudos.get('volumen'):
            piezas.append('Volumen mínimo: ' + crudos['volumen'][0])
        datos['Muestra requerida y recipiente'] = '\n'.join(piezas)
    return datos



def _filas_columnas_pdf(pdf_bytes, texto):
    """Asociar etiquetas y valores por su posición, no por un pivote fijo.

    Solo aceptar anclas de una etiqueta completa con un hueco horizontal
    verificable. Una etiqueta partida puede compartir la primera línea con
    el valor: leer su continuación exclusivamente desde la columna izquierda.
    """
    if not pdf_bytes:
        return []
    filas = []
    alcance = ' ' + normalizar(texto) + ' '
    try:
        import fitz
        with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
            for pagina in doc:
                palabras = sorted(pagina.get_text('words'), key=lambda w: ((w[1]+w[3])/2, w[0]))
                lineas = []
                for w in palabras:
                    y = (w[1]+w[3])/2
                    if lineas and abs(y-lineas[-1][0]) <= 3:
                        lineas[-1][1].append(w)
                    else:
                        lineas.append((y,[w]))
                # Los huecos entre palabras delimitan columnas, no la anchura de página.
                corridas = []
                for y, ws in lineas:
                    grupos = []
                    for w in sorted(ws,key=lambda w:w[0]):
                        if not grupos or w[0]-grupos[-1][-1][2] >= max(11, (w[3]-w[1])*.85):
                            grupos.append([w])
                        else:
                            grupos[-1].append(w)
                    corridas.append((y,grupos))
                def leer(ws):
                    return ' '.join(w[4] for w in ws).strip()
                anclas = []
                omitidos = set()
                for i,(y,grupos) in enumerate(corridas):
                    if i in omitidos or not grupos or grupos[0][0][0] > pagina.rect.width*.48:
                        continue
                    izquierdo = grupos[0][0][0]
                    altura = max(8, grupos[0][0][3]-grupos[0][0][1])
                    trozos = [leer(grupos[0])]
                    opciones = []
                    for j in range(i,min(i+3,len(corridas))):
                        yy, gg = corridas[j]
                        if j>i:
                            if yy-corridas[j-1][0] > 1.65*altura or abs(gg[0][0][0]-izquierdo)>12:
                                break
                            trozos.append(leer(gg[0]))
                        etiqueta = _etiqueta_sin_citas(' '.join(trozos))
                        if etiqueta in _LABEL_TO_KEY or etiqueta in _ETIQUETAS_SIN_DESTINO:
                            # Exigir al menos un grupo a la derecha de la etiqueta.
                            derechas = [g for _,ggg in corridas[i:j+1] for g in ggg[1:]
                                       if leer(g) not in (':','：')]
                            if derechas:
                                xvalor = min(g[0][0] for g in derechas)
                                opciones.append((j,etiqueta,xvalor))
                        if not any(k.startswith(etiqueta+' ') for k in (*_LABEL_TO_KEY,*_ETIQUETAS_SIN_DESTINO)):
                            break
                    if opciones:
                        j,etiqueta,xvalor = opciones[-1]
                        anclas.append((i,j,etiqueta,izquierdo,xvalor,altura))
                        omitidos.update(range(i+1,j+1))
                # Una ancla puede pertenecer a una matriz interna; exigir una
                # etiqueta conocida y valores dentro del alcance seleccionado.
                for k,(i,j,etiqueta,xizq,xval,h) in enumerate(anclas):
                    clave = _LABEL_TO_KEY.get(etiqueta)
                    if clave not in ('referencia','critico','clinica','metodo','transporte'):
                        continue
                    fin = anclas[k+1][0] if k+1<len(anclas) else len(corridas)
                    partes = []
                    yprev = corridas[i][0]
                    for n in range(i,fin):
                        y, grupos = corridas[n]
                        if n>j and y-yprev>3.1*h:
                            break
                        if n>j and grupos[0][0][0] < xval-12:
                            # Etiqueta/cabecera ajena en columna izquierda.
                            break
                        linea = ' '.join(leer(g) for g in grupos if g[0][0]>=xval-8).lstrip(' :：').strip()
                        if linea and not es_membrete_referencia(linea):
                            partes.append(linea)
                            yprev=y
                    valor = _unir_valor(partes,clave)
                    if (_valor_valido(valor,clave) and partes and all(
                            ' '+normalizar(l)+' ' in alcance for l in partes if normalizar(l))):
                        filas.append((etiqueta,valor))
    except (ValueError, RuntimeError, TypeError, IndexError):
        return []
    return filas


def _campos_en_celdas(pdf_bytes, texto):
    """Pares explícitos en tablas de ficha, no en catálogos de prestaciones."""
    valores = defaultdict(list)
    alcance = ' ' + normalizar(texto) + ' '
    try:
        import fitz
        with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
            for pagina in doc:
                try:
                    tablas = pagina.find_tables().tables
                except Exception:
                    continue
                for tabla in tablas:
                    filas = tabla.extract()
                    pares = []
                    for fila in filas:
                        celdas = [str(c or '').strip() for c in fila]
                        if len(celdas) not in (2, 3):
                            continue
                        if len(celdas) == 3 and celdas[1] not in (':', '：', ''):
                            continue
                        etiqueta = normalizar(celdas[0])
                        clave = _LABEL_TO_KEY.get(etiqueta)
                        valor = celdas[-1]
                        if (clave and _valor_valido(valor, clave) and
                                normalizar(valor) not in _LABEL_TO_KEY and
                                ' ' + normalizar(valor) + ' ' in alcance):
                            pares.append((etiqueta, valor))
                    # Una única pareja clínica también es válida (página de
                    # continuación); otras parejas necesitan contexto de ficha.
                    if len({e for e, _ in pares}) < 2:
                        pares = [(e, v) for e, v in pares if _LABEL_TO_KEY[e] == 'clinica']
                    for etiqueta, valor in pares:
                        clave = _LABEL_TO_KEY[etiqueta]
                        if clave in ('referencia', 'critico', 'clinica', 'metodo', 'transporte') and valor not in valores[clave]:
                            valores[clave].append(valor)
    except Exception:
        return {}
    return _convertir_campos((next(e for e, k in _LABEL_TO_KEY.items() if k == clave), vals[0])
                             for clave, vals in valores.items() if len(vals) == 1)


def _clinica_en_celdas(pdf_bytes, texto):
    """Recuperar una pareja explícita etiqueta/valor, sin depender del ancho.

    Solo tablas delimitadas y filas de dos celdas reales; no buscar dentro
    de párrafos ni extender la fila a encabezados o prestaciones vecinas.
    El PDF recibido ya está limitado a las páginas seleccionadas.
    """
    try:
        import fitz
        alcance = normalizar(texto)
        with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
            valores = []
            for pagina in doc:
                if 'informacion clinica' not in normalizar(pagina.get_text('text')):
                    continue
                try:
                    tablas = pagina.find_tables().tables
                except Exception:
                    continue
                for tabla in tablas:
                    for fila in tabla.extract():
                        celdas = [str(c or '').strip() for c in fila]
                        # No interpretar como etiqueta una columna de una tabla
                        # horizontal de múltiples prestaciones.
                        if len(celdas) != 2 or normalizar(celdas[0]) != 'informacion clinica':
                            continue
                        valor = celdas[1]
                        if (_valor_valido(valor) and normalizar(valor) not in _LABEL_TO_KEY
                                and normalizar(valor) in alcance):
                            if valor not in valores:
                                valores.append(valor)
            return valores[0] if len(valores) == 1 else ''
    except Exception:
        return ''

def extraer_ficha_derivados(texto, pdf_bytes=None):
    """Valores estructurados verificables; no decide entre PDF y Cartera.

    Preferir geometría en PDF digital. El texto es el respaldo para OCR cuando
    el PDF no tiene palabras seleccionables. Sin pares fiables, no inferir.
    """
    filas = _filas_geometricas(pdf_bytes) if pdf_bytes else []
    resultados = _convertir_campos(filas)
    # Las filas con separador explícito preservan incluso etiquetas partidas.
    filas_rotuladas = _filas_rotuladas_pdf(pdf_bytes, texto)
    por_campo = defaultdict(set)
    for etiqueta, valor in filas_rotuladas:
        por_campo[_LABEL_TO_KEY[etiqueta]].add(valor)
    rotuladas = _convertir_campos((e,v) for e,v in filas_rotuladas
                                  if len(por_campo[_LABEL_TO_KEY[e]]) == 1)
    for campo, valor in rotuladas.items():
        anterior = str(resultados.get(campo, '') or '')
        if not anterior or normalizar(anterior) in normalizar(valor) or campo == 'Información clínica':
            resultados[campo] = valor
    # Una tabla parcial no invalida la lectura textual de otros campos.
    # Preferir celdas explícitas o una continuación probada del mismo valor.
    textuales = _convertir_campos(_filas_textuales(texto))
    celdas = _campos_en_celdas(pdf_bytes, texto) if pdf_bytes else {}
    columnas = _convertir_campos(_filas_columnas_pdf(pdf_bytes, texto)) if pdf_bytes else {}
    # El valor de una celda delimitada prevalece sobre columnas inferidas.
    for campo, valor in {**columnas, **celdas}.items():
        resultados[campo] = valor
    for campo, valor in textuales.items():
        anterior = str(resultados.get(campo, '') or '')
        if (not anterior or (campo in ('Valores de referencia', 'Valor crítico', 'Información clínica',
                                      'Método de procesamiento', 'Condiciones de envío al Laboratorio')
                and campo not in celdas and (campo not in columnas or campo == 'Valores de referencia')
                and normalizar(anterior) in normalizar(valor)
                and len(normalizar(valor)) > len(normalizar(anterior)))):
            resultados[campo] = valor
    # La etiqueta literal en una celda ofrece evidencia más fuerte que el
    # pivote geométrico fijo, que puede cortar o mezclar columnas estrechas.
    if pdf_bytes:
        clinica = _clinica_en_celdas(pdf_bytes, texto)
        if clinica:
            resultados['Información clínica'] = clinica
    # La tabla general solo aporta la equivalencia del rango señalado para el
    # examen; no reemplaza la duración ni las fuentes institucionales.
    # En PDFs digitales las coordenadas conservan la asociación de cada
    # encabezado con su columna, incluso si el texto plano se reordena.
    # Para documentos escaneados (sin capa textual), leer la tabla del texto
    # obtenido por lectura óptica.
    tabla = _tabla_temperaturas_en_pdf(pdf_bytes) if pdf_bytes else {}
    if not tabla:
        tabla = _tabla_temperaturas_en_texto(texto)
    _complementar_estabilidad_con_tabla(resultados, tabla)
    # El lector de pares puede detenerse ante el primer «edad: valor».
    # Recuperar el bloque antes de perder sus límites y saltos originales.
    referencia = _referencia_multilinea(texto)
    anterior = str(resultados.get('Valores de referencia', '') or '')
    if referencia and (not anterior or normalizar(anterior) in normalizar(referencia)
                       or len(referencia.splitlines()) > len(anterior.splitlines())
                       and len(referencia) > len(anterior)):
        resultados['Valores de referencia'] = referencia
    return resultados


def son_valores_distintos(campo, uno, otro):
    clave = {'Valores de referencia': 'referencia', 'Valor crítico': 'critico'}.get(campo)
    if not _valor_valido(uno, clave) or not _valor_valido(otro, clave):
        return False
    if campo == 'Equipamiento utilizado':
        import equipamientos as eq
        return not eq.equipamientos_equivalentes(uno, otro)
    return normalizar(uno) != normalizar(otro)
