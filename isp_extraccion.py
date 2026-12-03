"""Ficha de trámites ISP: extraer contenido explícito por rótulo, no por examen.
Los datos administrativos no son campos clínicos. El código del trámite no es LIS.
"""
from __future__ import annotations
import re
from derivados_perfiles import normalizar

def _etiquetas_configuradas(perfil=None):
    """El motor lee las equivalencias del perfil, no una lista en Python."""
    if perfil is None:
        from derivados_perfiles import perfiles
        perfil = next(p for p in perfiles() if p['id'] == 'isp_ficha_tramite')
    return {normalizar(k): v for k, v in perfil['etiquetas'].items()}

# Rótulos con valor en la misma fila, o en la línea siguiente. Los espacios
# múltiples son evidencia de columnas; los dos puntos de un valor no lo son.
def _etiqueta_con_rotulo(linea, etiquetas):
    s = re.sub(r'^\s*(?:[•●▪◦−–—-]\s+)', '', linea).strip()
    if normalizar(s) in etiquetas:
        return etiquetas[normalizar(s)], '', s
    for m in re.finditer(r':\s*|\t+| {2,}', s):
        k = normalizar(s[:m.start()])
        if k in etiquetas:
            return etiquetas[k], s[m.end():].strip(), s[:m.start()].strip()
    # OCR o la extracción de una celda pueden dejar un solo espacio en
    # lugar del separador. Solo rótulos específicos de muestra; no convertir
    # «Muestra sin formulario» ni «Tubo rotulado» en rótulos de una lista.
    palabras = list(re.finditer(r'\S+', s))
    for m in reversed(palabras[:-1]):
        k = normalizar(s[:m.end()])
        if (k in etiquetas and etiquetas[k] in ('@muestra', '@volumen', '@recipiente')
                and len(k.split()) >= 2):
            return etiquetas[k], s[m.end():].strip(), s[:m.end()].strip()
    return None, s, None


def _etiqueta(linea, etiquetas):
    campo, valor, _ = _etiqueta_con_rotulo(linea, etiquetas)
    return campo, valor


def _unir_rotulos_partidos(texto, etiquetas):
    """Reunir únicamente prefijos inequívocos de rótulos conocidos."""
    lineas = str(texto or '').splitlines()
    i = 0
    while i < len(lineas):
        linea = lineas[i]
        prefijo = normalizar(linea)
        if prefijo and any(k.startswith(prefijo + ' ') for k in etiquetas):
            for n in range(1, min(2, len(lineas)-i-1)+1):
                siguientes = lineas[i+1:i+n+1]
                if any(not l.strip() or re.match(r'^\s*[•●▪◦−–—-]', l) for l in siguientes):
                    continue
                unido = ' '.join(l.strip() for l in [linea, *siguientes])
                campo, valor = _etiqueta(unido, etiquetas)
                # No unir un rótulo completo con su valor o con otro rótulo.
                # Exigir que el prefijo sea parte del rótulo más largo.
                if campo and any(k.startswith(prefijo+' ') and
                                 etiquetas[k] == campo and
                                 (normalizar(unido) == k or normalizar(unido).startswith(k+' '))
                                 for k in etiquetas):
                    linea = unido
                    i += n
                    break
        yield linea
        i += 1


def _bloques(texto, etiquetas, grupos_muestra=None):
    datos = {}; actual = None; marcador = ''; grupo = None
    for bruto in _unir_rotulos_partidos(texto, etiquetas):
        linea = bruto.strip()
        if not linea: continue
        if re.match(r'(?i)^(?:versi[oó]n\s*\d|fecha de actualizaci[oó]n\b|gobierno de chile\b|ministerio de salud\b|instituto de salud p[uú]blica(?: de chile)?\s*$)', linea):
            continue
        # «Detalles» es una celda combinada que puede quedar junto a otra etiqueta.
        linea = re.sub(r'(?i)^Detalles\s{2,}(?=\S)', '', linea)
        if normalizar(linea) == 'paso a paso como realizar el':
            actual = '@administrativo'; continue
        if linea in ('•','●','▪','◦','−','–','—','-'):
            marcador = linea + ' '; continue
        linea = marcador + linea; marcador = ''
        campo, valor, rotulo = _etiqueta_con_rotulo(linea, etiquetas)
        if campo:
            actual = campo
            grupo = None
            if grupos_muestra is not None and campo in ('@muestra', '@volumen', '@recipiente'):
                grupo = []
                grupos_muestra.append((rotulo, grupo))
            if valor:
                if campo in ('Condiciones de envío al Laboratorio', '@almacenamiento') and re.match(r'^[•●▪◦−–—-]\s+', linea):
                    etiqueta = 'Transporte' if campo == 'Condiciones de envío al Laboratorio' else 'Almacenamiento'
                    valor = linea[0] + ' ' + etiqueta + ': ' + valor
                datos.setdefault(campo, []).append(valor)
                if grupo is not None: grupo.append(valor)
            continue
        if re.match(r'(?i)^(?:\d+\.\s*tr[aá]mite|usuarios p[uú]blicos y privados\b|[−–•-]\s*(?:acceso al sistema|solicitud de clave|instrucciones de uso))', linea):
            actual = '@administrativo'; continue
        if actual and actual != '@administrativo':
            # Rótulos administrativos de segundo nivel delimitan el bloque.
            if re.match(r'(?i)^(?:[−–•-]\s*)?(?:consultas\s+online|retiro presencial|retiro por|env[ií]o desde oficina|descarga en l[ií]nea)\b', linea):
                actual = '@administrativo'; continue
            datos.setdefault(actual, []).append(linea)
            if grupo is not None: grupo.append(linea)
    return datos


def _items(lineas):
    items = []
    for l in lineas:
        l = re.sub(r'\s+', ' ', l).strip()
        if not l: continue
        if re.match(r'^[•●▪◦−–—-]\s+', l) or not items:
            items.append(l)
        else:
            items[-1] += ' ' + l
    return items


def _con_rotulo(rotulo, valores):
    """Preservar el encabezado documental y los marcadores de la lista."""
    if not valores:
        return []
    rotulo = ' '.join(rotulo.split()).rstrip(':').strip()
    # Uniformar solo la capitalización de esta etiqueta frecuente; conservar
    # el significado y las variantes de rótulo configuradas por el usuario.
    if normalizar(rotulo) == 'tipo de muestra':
        rotulo = 'Tipo de muestra'
    else:
        rotulo = rotulo[:1].upper() + rotulo[1:]
    if len(valores) == 1 and not re.match(r'^[•●▪◦−–—-]\s+', valores[0]):
        return [rotulo + ': ' + valores[0]]
    return [rotulo + ':', *valores]


def extraer_ficha_isp(texto, perfil=None):
    grupos = []
    b = _bloques(texto, _etiquetas_configuradas(perfil), grupos)
    out = {k:'\n'.join(_items(v)) for k,v in b.items() if not k.startswith('@') and v}
    def items(k): return _items(b.get(k, []))
    def agregar(k, valores):
        if valores:
            out[k] = '\n'.join(dict.fromkeys(([out[k]] if out.get(k) else []) + valores))
    con_rotulos = ['\n'.join(bloque) for rotulo, valores in grupos
                   if (bloque := _con_rotulo(rotulo, _items(valores)))]
    acepta = items('@aceptacion')
    recipiente = [v for v in acepta if re.search(r'(?i)\b(?:tubos?|frascos?|recipientes?|contenedores?|envases?)\b', v) and not re.search(r'(?i)rotul|identific', v)]
    # Los recipientes declarados por su propio rótulo no dependen de que
    # el documento también incluya una sección de criterios de aceptación.
    # Si el recipiente se describe en una viñeta de aceptación, el encabezado
    # es una etiqueta de presentación del campo, no un dato clínico nuevo.
    recipiente = _con_rotulo('Recipiente', recipiente)
    rotulacion = [v for v in acepta if re.search(r'(?i)rotul|identific', v)]
    # Mantener el orden documental, incluso cuando haya varios tipos de
    # muestra con sus respectivos volúmenes. No deduplicar sus rótulos.
    muestra = con_rotulos + recipiente
    if muestra:
        campo = 'Muestra requerida y recipiente'
        out[campo] = '\n'.join(([out[campo]] if out.get(campo) else []) + muestra)
    agregar('Rotulación', rotulacion)
    # La conservación documentada no implica una duración de estabilidad.
    agregar('Estabilidad de la muestra', [v if re.search(r'(?i)\balmacenamiento:', v) else 'Almacenamiento: ' + v for v in items('@almacenamiento')])
    agregar('Recepción de muestras', ['Documentos requeridos: ' + v for v in items('@documentos')])
    # Requisitos previos describen la indicación, no necesariamente la preparación del paciente.
    agregar('Información clínica', ['Requisitos previos: ' + v for v in items('@requisitos')])
    return {k:v for k,v in out.items() if v.strip()}


def texto_tabular_isp(texto, pdf_bytes, paginas_permitidas=None, perfil=None):
    """Conservar filas sin sustituir una lectura completa por una tabla parcial.

    La geometría es preferible cuando conserva los rótulos y sus valores.
    Si una tabla pierde una celda, se usa la lectura visual de esa página,
    no se completan los datos mediante otra fuente. Las páginas sin capa
    textual suficiente conservan la lectura OCR original del documento.
    """
    if not pdf_bytes:
        return texto
    etiquetas = _etiquetas_configuradas(perfil)
    # Secciones con datos clínicos explícitos; las administrativas no deciden
    # si una tabla es completa. Incluir título para delimitar prestaciones.
    relevantes = {v for v in etiquetas.values() if not v.startswith('@')}
    relevantes.update(('@titulo', '@muestra', '@volumen', '@recipiente',
                       '@aceptacion', '@almacenamiento', '@requisitos', '@documentos'))

    def bloques_utiles(lectura):
        return {k: normalizar(' '.join(v)) for k, v in _bloques(lectura, etiquetas).items()
                if k in relevantes and normalizar(' '.join(v))}

    def pierde_datos(tabular, visual):
        a, b = bloques_utiles(tabular), bloques_utiles(visual)
        for k, valor in b.items():
            previo = a.get(k, '')
            if not previo:
                return True
            # Detectar una celda truncada cuando la lectura visual contiene
            # íntegramente el valor tabular y aporta texto adicional.
            if previo != valor and (' ' + previo + ' ') in (' ' + valor + ' '):
                return True
        return False

    try:
        import fitz
        bloques = []
        with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
            desde, hasta = paginas_permitidas or (1, len(doc))
            for i in range(max(1, desde)-1, min(len(doc), hasta)):
                pagina = doc[i]
                visual = pagina.get_text('text', sort=True)
                if len(re.sub(r'\s', '', visual)) < 50:
                    # La lectura de la interfaz puede contener OCR que no
                    # existe en la capa de texto de una página mixta.
                    return texto
                try:
                    tablas = [t for t in pagina.find_tables().tables if t.col_count == 2]
                    filas = []
                    for tabla in tablas:
                        for fila in tabla.extract():
                            izq, der = (str(v or '').strip() for v in fila)
                            izq = ' '.join(izq.split())
                            if izq: filas.append(izq)
                            if der: filas.append(der)
                    tabular = '\n'.join(filas)
                except (ValueError, RuntimeError, TypeError, AttributeError):
                    tabular = ''
                bloques.append(visual if not tabular or pierde_datos(tabular, visual) else tabular)
        elegido = '\n'.join(bloques)
        # La lectura de entrada puede contener datos OCR no presentes en las
        # tablas/capa textual (p. ej. una página parcialmente escaneada).
        if not elegido or pierde_datos(elegido, texto):
            return texto
        return elegido
    except (ValueError, RuntimeError, TypeError, AttributeError):
        return texto


def varias_prestaciones(texto, perfil=None):
    """No comparar con el LIS: solo detectar títulos distintos en el archivo."""
    etiquetas = _etiquetas_configuradas(perfil)
    titulos, actual = [], None
    for linea in _unir_rotulos_partidos(texto, etiquetas):
        campo, valor = _etiqueta(linea, etiquetas)
        if campo:
            if actual is not None:
                titulos.append(' '.join(actual))
            actual = [valor] if campo == '@titulo' else None
        elif actual is not None and linea.strip():
            actual.append(linea.strip())
    if actual is not None:
        titulos.append(' '.join(actual))
    return len({normalizar(t) for t in titulos if normalizar(t)}) > 1
