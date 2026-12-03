"""Perfiles documentales declarativos de Derivados (JSON, sin un Python por laboratorio).

El perfil se obtiene del laboratorio escogido por el encargado y se valida
contra marcas del documento. La identidad de configuración de cada registro
se conserva en SQLite; no determina prioridades ni convierte códigos del
laboratorio emisor en Código LIS.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import unicodedata
from functools import lru_cache

CAMPOS_MANUALES = frozenset({
    'Código', 'Recepción de muestras',
    'Laboratorio de procesamiento', 'Referencias', 'Nombre LIS',
    'Actualizado por', 'Fecha actualización', 'Autorizado por',
})



def migrar_identidad_laboratorios(con):
    """Conservar una clave de extracción estable por registro, sin cambiar nombres."""
    columnas = {r[1] for r in con.execute('PRAGMA table_info(laboratorios)')}
    if 'clave_extraccion' not in columnas:
        con.execute('ALTER TABLE laboratorios ADD COLUMN clave_extraccion TEXT')
    con.execute("UPDATE laboratorios SET clave_extraccion=nombre "
                "WHERE clave_extraccion IS NULL OR clave_extraccion='' ")


def insertar_laboratorio(con, nombre):
    """Una nueva institución recibe su propia identidad de configuración."""
    con.execute('INSERT INTO laboratorios(nombre, activo, clave_extraccion) VALUES (?,1,?)',
                (nombre, nombre))


def registro_laboratorio(con, nombre=None, identificador=None):
    """Resolver un registro activo por ID o por su nombre visible."""
    if identificador is not None:
        return con.execute('SELECT id,nombre,clave_extraccion FROM laboratorios '
                           'WHERE id=? AND activo=1', (identificador,)).fetchone()
    if not nombre:
        return None
    return con.execute('SELECT id,nombre,clave_extraccion FROM laboratorios '
                       'WHERE nombre=? AND activo=1', (nombre,)).fetchone()


def renombrar_laboratorio(con, identificador, nuevo_nombre):
    """Modificar solo la etiqueta visible; conservar ID, perfil y actividad."""
    nombre = ' '.join(str(nuevo_nombre or '').split())
    if not nombre:
        raise ValueError('El nombre del laboratorio no puede estar vacío.')
    anterior = registro_laboratorio(con, identificador=identificador)
    if anterior is None:
        raise ValueError('El laboratorio seleccionado ya no está activo.')
    if con.execute('SELECT 1 FROM laboratorios WHERE nombre=? AND id<>?',
                   (nombre, identificador)).fetchone():
        raise ValueError('El nombre ya pertenece a otro laboratorio, activo o inactivo.')
    con.execute('UPDATE laboratorios SET nombre=? WHERE id=?', (nombre, identificador))
    return nombre


def normalizar(texto):
    s = unicodedata.normalize('NFKD', str(texto or '').casefold())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', s).split())


@lru_cache(maxsize=1)
def perfiles():
    """Cargar perfiles conocidos; los nuevos laboratorios usan motor universal."""
    ruta = Path(__file__).with_name('perfiles_derivados.json')
    data = json.loads(ruta.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('version') != 1:
        raise ValueError('Versión de perfiles de Derivados no compatible')
    vistos = set()
    salida = []
    for perfil in data.get('perfiles', []):
        identificador = perfil.get('id')
        if not isinstance(identificador, str) or not identificador or identificador in vistos:
            raise ValueError('ID de perfil inválido o duplicado')
        vistos.add(identificador)
        if perfil.get('tipo') not in ('ficha_etiqueta_valor', 'instructivo_institucional'):
            raise ValueError('Tipo de perfil documental no admitido')
        if not isinstance(perfil.get('etiquetas'), dict):
            raise ValueError('Etiquetas del perfil inválidas')
        motor = perfil.get('motor')
        if motor is not None and (motor not in ('tramite_tabular', 'manual_secciones', 'fichas_tabulares', 'anexo_examenes', 'anexo_optico') or
                                  perfil['tipo'] != 'instructivo_institucional'):
            raise ValueError(f'Motor incompatible en {identificador}')
        if not all(isinstance(k, str) and normalizar(k) and isinstance(v, str) and v.strip()
                   for k, v in perfil['etiquetas'].items()):
            raise ValueError(f'Equivalencia de etiquetas inválida en {identificador}')
        claves = {}
        for k, v in perfil['etiquetas'].items():
            clave = normalizar(k)
            if clave in claves and claves[clave] != v:
                raise ValueError(f'Etiquetas contradictorias en {identificador}: {k}')
            claves[clave] = v
        if motor == 'tramite_tabular' and '@titulo' not in claves.values():
            raise ValueError(f'Falta el rótulo de identidad @titulo en {identificador}')
        salida.append(perfil)
    return tuple(salida)


def es_perfil_tramite(perfil):
    """Motor de trámites tabulares reutilizable mediante configuración."""
    return perfil.get('motor') == 'tramite_tabular' or perfil.get('id') == 'isp_ficha_tramite'


def _lab_coincide(perfil, laboratorio):
    """Solo alias declarados o variaciones inequívocas del nombre completo.

    Un rótulo local «BK» puede ser válido, pero exclusivamente cuando el PDF
    también supera la verificación de señales documentales del perfil. No se
    emplea similitud difusa entre laboratorios distintos.
    """
    n = normalizar(laboratorio)
    if not n:
        return False
    alias = {normalizar(nombre) for nombre in perfil.get('laboratorios', ())}
    if n in alias:
        return True
    # «Laboratorio Clínico Barnafi-Krause», «BK - Barnafi Krause», etc.
    # Admitir solo si constan AMBOS nombres distintivos, nunca uno solo.
    tokens = set(n.split())
    return (perfil.get('id') == 'barnafi_krause_ficha'
            and {'barnafi', 'krause'} <= tokens)


def _evidencia(perfil, texto):
    t = normalizar(texto)
    return sum(bool(normalizar(marca) in t) for marca in perfil.get('senales_documentales', ()))


def _texto_fuente(texto, pdf_bytes):
    resultado = str(texto or '')
    if pdf_bytes and len(resultado) < 3000:
        try:
            import fitz
            with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
                resultado += '\n' + '\n'.join(p.get_text('text') for p in doc[:min(len(doc), 3)])
        except Exception:
            pass
    return resultado


def seleccionar_perfil(laboratorio, texto, pdf_bytes=None):
    """(perfil, aviso, conflicto). Selección del encargado nunca se corrige silenciosamente.

    Un documento reconocido de otro laboratorio es un conflicto. Si no se
    identifica perfil en el PDF, se permite el motor universal para no bloquear
    nuevos formatos del laboratorio seleccionado.
    """
    candidatos = tuple(p for p in perfiles() if not (es_perfil_tramite(p) or p.get('motor') in ('manual_secciones', 'fichas_tabulares', 'anexo_examenes', 'anexo_optico')) or _lab_coincide(p, laboratorio))
    fuente = _texto_fuente(texto, pdf_bytes)
    identificados = [p for p in candidatos if _evidencia(p, fuente) >= int(p.get('senales_minimas', 2))]
    asociados = [p for p in candidatos if _lab_coincide(p, laboratorio)]
    if laboratorio and identificados and not any(p in asociados for p in identificados):
        return None, ('El documento se identifica como otro laboratorio, diferente de '
                      f'«{laboratorio}». Comprueba el laboratorio de procesamiento.'), True
    validos = [p for p in asociados if p in identificados] if laboratorio else identificados
    if len(validos) == 1:
        return validos[0], '', False
    if len(validos) > 1:
        return None, 'El documento coincide con varios perfiles. Revisa el formato.', True
    if asociados:
        # En instructivos institucionales nuevos la selección del encargado
        # determina las reglas de extracción aunque el documento aún no use
        # las marcas editoriales conocidas. Se informa esta falta de prueba,
        # La selección manual del examen prevalece sobre el título del archivo.
        institucionales = [p for p in asociados if p.get('tipo') == 'instructivo_institucional' and p.get('motor') not in ('manual_secciones', 'fichas_tabulares', 'anexo_examenes', 'anexo_optico')]
        if len(institucionales) == 1:
            return institucionales[0], (
                'No se encontraron suficientes marcas institucionales en este archivo. '
                'Se utilizará el perfil del laboratorio seleccionado; comprueba '
                'que el documento pertenezca a ese laboratorio.'), False
        return None, ('El documento no presenta suficientes marcas para confirmar el perfil '
                      f'de «{laboratorio}»; se aplicarán las reglas universales.'), False
    return None, '', False


def texto_anexo_digital(pdf_bytes, laboratorio, paginas_permitidas=None):
    """Lectura nativa rápida para un documento multiprestación reconocido.

    Devuelve None para cualquier otro formato/laboratorio; la interfaz conserva
    su flujo habitual. No elimina nombres LIS ni reconstruye columnas de texto.
    El catálogo geométrico, no este texto plano, decide las filas clínicas.
    """
    candidatos = [p for p in perfiles() if (p.get('motor') == 'anexo_examenes'
                  or (p.get('motor') == 'fichas_tabulares' and p.get('lectura_digital_rapida')))
                  and _lab_coincide(p, laboratorio)]
    if not pdf_bytes or len(candidatos) != 1:
        return None
    try:
        import fitz
        with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
            desde,hasta = paginas_permitidas or (1,len(doc))
            if not 1 <= desde <= hasta <= len(doc):
                return None
            portada = doc[0].get_text('text')
            perfil, _, conflicto = seleccionar_perfil(laboratorio, portada, pdf_bytes)
            if conflicto or perfil != candidatos[0]:
                return None
            if perfil.get('formatos_columnas'):
                inicio, fin = _limites_catalogo_multiformato(doc, perfil)
                paginas = range(max(inicio, desde), min(fin, hasta)+1)
                cabecera = '\n'.join(doc[i].get_text('text') for i in range(min(2,len(doc))))
                return cabecera + '\n\n' + '\n\n'.join(doc[n-1].get_text('text') for n in paginas), 'PyMuPDF (catálogo digital por coordenadas)'
            textos = [portada if n == 1 else doc[n-1].get_text('text')
                      for n in range(desde,hasta+1)]
            texto = '\n\n'.join(textos).strip()
            if not texto:
                return None
            # El membrete y la identidad siguen disponibles incluso con rango
            # parcial; no usar la portada para proponer campos de otras filas.
            if desde > 1 and _evidencia(perfil,texto) < perfil.get('senales_minimas',2):
                texto = portada + '\n\n' + texto
            # No sustituir OCR en páginas que carezcan de texto nativo.
            if perfil.get('motor') == 'fichas_tabulares':
                if any(len(t.strip()) < 120 for t in textos):
                    return None
                return texto, 'PyMuPDF (fichas digitales delimitadas)'
            return texto, 'PyMuPDF (anexo digital por coordenadas)'
    except Exception:
        return None


def _etiquetas_normalizadas(perfil):
    return {normalizar(k): v for k, v in perfil.get('etiquetas', {}).items()}


def _leer_filas_pdf(pdf_bytes, etiquetas):
    """Recoger cada columna valor hasta la siguiente etiqueta, incluso desconocida."""
    if not pdf_bytes:
        return {}
    try:
        import fitz
        doc = fitz.open(stream=pdf_bytes, filetype='pdf')
    except Exception:
        return {}
    valores = {}
    try:
        for page in doc:
            izq, der = [], []
            pivot = page.rect.width * 0.36
            for bloque in page.get_text('dict').get('blocks', []):
                for linea in bloque.get('lines', []):
                    texto = ' '.join(''.join(s.get('text','') for s in linea.get('spans',[])).split())
                    if not texto:
                        continue
                    x, y, _, _ = linea['bbox']
                    (izq if x < pivot else der).append((y, texto))
            izq.sort()
            der.sort()
            for i, (y, etiqueta) in enumerate(izq):
                destino = etiquetas.get(normalizar(etiqueta))
                if destino is None:
                    continue
                fin = izq[i+1][0] if i + 1 < len(izq) else page.rect.height
                if fin - y > 230:
                    fin = y + 110
                contenido = [s for y2,s in der if y - 3 <= y2 < fin - 1.5]
                if contenido:
                    valores.setdefault(destino, ' '.join(contenido).strip())
    finally:
        doc.close()
    return valores


def _leer_filas_texto(texto, etiquetas):
    valores = {}
    actual = None
    secciones = {'informacion general', 'muestra y transporte', 'restricciones',
                 'rango de referencia', 'tabla de temperaturas'}
    for raw in str(texto or '').splitlines():
        linea = raw.strip()
        if not linea:
            continue
        n = normalizar(linea)
        if n in etiquetas:
            actual = etiquetas[n]
            continue
        partes = re.split(r'\s{2,}|\s*[:：]\s*|\t+', linea, maxsplit=1)
        if len(partes) == 2 and normalizar(partes[0]) in etiquetas:
            actual = etiquetas[normalizar(partes[0])]
            if partes[1].strip():
                valores.setdefault(actual, partes[1].strip())
            continue
        if (n in secciones or
            re.match(r'^\s*\w[\w\s/]{2,40}\s*:', linea) or
            re.match(r'^\s*(?:[A-ZÁÉÍÓÚ][A-ZÁÉÍÓÚ\s]{3,})$', linea)):
            actual = None
            continue
        if actual and actual not in valores and len(linea) <= 350:
            valores[actual] = linea
            actual = None
    return valores


def _referencias_seccion(texto, config):
    """Leer el apartado documental COMPLETO cuando así lo exige el perfil.

    Para BK el encabezado «Rango de referencia» delimita todo el contenido,
    incluida la sensibilidad y el método que aparecen en esa sección. No se
    aplica a otros laboratorios ni a los extractores de las otras cuatro áreas.
    """
    if config.get('modo') != 'seccion_completa':
        return ''
    titulo = normalizar(config.get('titulo_seccion', ''))
    if not titulo:
        return ''
    cierres = {normalizar(s) for s in config.get('fin_seccion', ())}
    contenido = []
    dentro = False
    for original in str(texto or '').splitlines():
        linea = original.strip()
        if not linea:
            continue
        n = normalizar(linea)
        if not dentro:
            # Evitar empezar en menciones dentro de párrafos o pies de página.
            if n == titulo:
                dentro = True
            continue
        if n in cierres or n == titulo:
            break
        # No incorporar los pies de página editoriales a la ficha.
        if re.match(r'^\d{1,2}/\d{1,2}/\d{4}\s+\d{1,2}:\d{2}\s*[|│]', linea):
            break
        if re.match(r'^(?:p[aá]gina\s+)?\d+\s+de\s+\d+$', linea, re.I):
            break
        if len(contenido) >= 40 or sum(len(x) for x in contenido) + len(linea) > 2600:
            break
        # Preservar etiquetas internas del apartado y sus líneas de continuación.
        contenido.append(linea)
    return '\n'.join(contenido).strip()


def _referencias(texto, config):
    for etiqueta in config.get('etiquetas', ()):
        patron = re.compile(r'(?im)^\s*' + r'\s+'.join(map(re.escape, etiqueta.split())) +
                            r'\s*:\s*([^\r\n]+)')
        m = patron.search(texto)
        if m:
            val = m.group(1).strip(' :')
            # Sin arrastrar la siguiente etiqueta Sensibilidad/Método.
            for siguiente in config.get('excluir_siguientes', ()):
                val = re.split(r'\s{2,}' + re.escape(siguiente) + r'\s*:', val,
                               maxsplit=1, flags=re.I)[0]
            return val[:350]
    return ''


def _tabla_temperaturas(pdf_bytes, texto, titulo):
    tabla = {}
    if pdf_bytes:
        try:
            import fitz
            with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
                for pagina in doc:
                    if normalizar(titulo) not in normalizar(pagina.get_text('text')):
                        continue
                    for t in pagina.find_tables().tables:
                        filas = t.extract()
                        if len(filas) != 2 or len(filas[0]) < 3:
                            continue
                        cabezas = [normalizar(x) for x in filas[0]]
                        if {'ambiente', 'refrigerada', 'congelada'}.issubset(cabezas):
                            tabla = {h: str(filas[1][i] or '').strip()
                                     for i, h in enumerate(cabezas) if i < len(filas[1])}
                            if tabla:
                                return tabla
        except Exception:
            pass
    m = re.search(re.escape(titulo) + r'(.{0,400})', texto, re.I | re.S)
    if m:
        lineas = [x.strip() for x in m.group(1).splitlines() if x.strip()]
        for i, linea in enumerate(lineas[:-1]):
            if all(s in normalizar(linea) for s in ('ambiente', 'refrigerada', 'congelada')):
                vals = re.findall(r'-?\d+\s*(?:[-–]|a)\s*-?\d+\s*[º°]?\s*[cC]|-?\d+\s*[º°]\s*[cC]', lineas[i+1])
                if len(vals) == 3:
                    return dict(zip(('ambiente', 'refrigerada', 'congelada'), vals))
    return {}


def extraer_perfil(perfil, texto, pdf_bytes=None):
    """Extraer solamente valores explícitos. Fuentes y conflictos se deciden fuera."""
    if perfil.get('motor') == 'manual_secciones':
        secciones = secciones_manual(texto, perfil)
        return extraer_manual_seccion(secciones[0][1], perfil) if len(secciones) == 1 else {}
    if es_perfil_tramite(perfil):
        from isp_extraccion import extraer_ficha_isp
        return extraer_ficha_isp(texto, perfil)
    if perfil.get('tipo') == 'instructivo_institucional':
        from instructivos_institucionales import extraer_instructivo
        return extraer_instructivo(texto, perfil)
    etiquetas = _etiquetas_normalizadas(perfil)
    datos = _leer_filas_pdf(pdf_bytes, etiquetas)
    for campo, valor in _leer_filas_texto(texto, etiquetas).items():
        datos.setdefault(campo, valor)
    resultado = {k: str(v).strip() for k,v in datos.items()
                 if not k.startswith('@') and k not in CAMPOS_MANUALES and str(v).strip()}
    config_muestra = perfil.get('muestra') or {}
    principal = datos.get(config_muestra.get('principal', '@muestra')) or datos.get(
        config_muestra.get('alternativa', '@muestra_primaria'))
    partes = [principal] if principal else []
    medio = datos.get(config_muestra.get('medio', '@medio'))
    volumen = datos.get(config_muestra.get('volumen', '@volumen'))
    if medio:
        partes.append('Medio de transporte: ' + medio)
    if volumen:
        partes.append('Volumen mínimo: ' + volumen)
    if partes:
        resultado['Muestra requerida y recipiente'] = '\n'.join(partes)
    config_ref = perfil.get('referencia') or {}
    ref = _referencias_seccion(texto, config_ref)
    if pdf_bytes and (not ref or config_ref.get('modo') == 'seccion_completa'):
        try:
            import fitz
            with fitz.open(stream=pdf_bytes, filetype='pdf') as doc:
                texto_pdf = '\n'.join(p.get_text('text', sort=True) for p in doc)
            seccion_pdf = _referencias_seccion(texto_pdf, config_ref)
            if seccion_pdf:
                ref = seccion_pdf
            elif not ref:
                ref = _referencias(texto_pdf, config_ref)
        except Exception:
            pass
    if not ref:
        # Compatibilidad con perfiles sin sección reconocible.
        ref = _referencias(texto, config_ref)
    if ref:
        resultado['Valores de referencia'] = ref
    config_temp = perfil.get('tabla_temperaturas') or {}
    transporte = resultado.get('Condiciones de envío al Laboratorio', '')
    if transporte and config_temp.get('complementar_transporte'):
        tabla = _tabla_temperaturas(pdf_bytes, texto, config_temp.get('titulo', 'Tabla de Temperaturas'))
        n = normalizar(transporte)
        clave = ('refrigerada' if 'refrigerad' in n else 'congelada' if 'congelad' in n
                 else 'ambiente' if 'ambiente' in n else '')
        temp = tabla.get(clave, '')
        if temp and not re.search(r'[°º]\s*c', transporte, re.I):
            resultado['Condiciones de envío al Laboratorio'] = transporte + ' (' + temp + ')'
    # La tabla genérica nunca debe producir por sí sola estabilidad.
    return {k: v for k,v in resultado.items() if k not in CAMPOS_MANUALES and v}


def secciones_manual(texto, perfil):
    """Delimitar fichas por título seguido de un código documental configurable.

    Los códigos no se vinculan a los códigos LIS; solamente marcan fronteras.
    No se utilizan listas de nombres de exámenes ni números de página fijos.
    """
    lineas = [l.strip() for l in str(texto or '').splitlines() if l.strip()]
    config = perfil.get('delimitacion', {})
    codigos = {normalizar(x) for x in config.get('codigo', [])}
    finales = {normalizar(x) for x in config.get('fin', [])}
    inicios = []
    for i, linea in enumerate(lineas):
        m = re.match(r'^(.+?)\s*[:：]\s*(\d[\d, /.-]*)$', linea)
        if m and normalizar(m.group(1)) in codigos and i:
            titulo = lineas[i-1]
            if normalizar(titulo) not in finales and ':' not in titulo:
                inicios.append((i-1, titulo))
    salida = []
    for j, (inicio, titulo) in enumerate(inicios):
        fin = inicios[j+1][0] if j+1 < len(inicios) else len(lineas)
        fin = next((i for i in range(inicio+1, fin)
                    if normalizar(lineas[i]) in finales), fin)
        salida.append((titulo, '\n'.join(lineas[inicio:fin])))
    return salida


def extraer_manual_seccion(texto, perfil):
    """Leer bloques completos, incluidas viñetas que continúan en otra página."""
    etiquetas = _etiquetas_normalizadas(perfil)
    # Las equivalencias se comparan sin acentos. El valor conserva sus signos.
    bloques = {}
    actual = None
    for raw in str(texto or '').splitlines():
        linea = raw.strip()
        if not linea:
            continue
        par = re.match(r'^(.+?)\s*[:：]\s*(.*)$', linea)
        if par and normalizar(par.group(1)) in etiquetas:
            actual = etiquetas[normalizar(par.group(1))]
            bloques.setdefault(actual, []).append([])
            if par.group(2):
                bloques[actual][-1].append(par.group(2))
            continue
        # Rótulos sin dos puntos (p. ej. condiciones de envío y traslado).
        detectado = False
        palabras = linea.split()
        for n in range(min(10, len(palabras)), 0, -1):
            prefijo = normalizar(' '.join(palabras[:n]))
            if prefijo in etiquetas:
                resto = ' '.join(palabras[n:]).strip(':： ')
                # Sin separador, solo encabezados completos o escritos en mayúsculas.
                if resto and not ' '.join(palabras[:n]).isupper():
                    continue
                actual = etiquetas[prefijo]
                bloques.setdefault(actual, []).append([resto] if resto else [])
                detectado = True
                break
        if detectado:
            continue
        if actual is not None and actual != '@ignorar':
            bloques[actual][-1].append(linea)
    def unir(partes, campo):
        filas = []
        for p in partes:
            p = p.strip()
            if not p:
                continue
            if campo == 'Valores de referencia':
                p = re.sub(r'\s{2,}(?=\S)', ': ', p, count=1)
                filas.append(p)
            elif re.match(r'^(?:[•●▪◦∙−–-]|\d+[.)])\s*', p):
                filas.append(p)
            elif filas and not re.fullmatch(r'[•●▪◦∙−–-]', filas[-1]):
                filas[-1] += ' ' + p
            elif filas:
                filas[-1] += ' ' + p
            else:
                filas.append(p)
        return '\n'.join(re.sub(r'[ \t]+', ' ', l).strip() for l in filas).strip()
    datos = {}
    for campo, grupos in bloques.items():
        if campo == '@ignorar':
            continue
        valores = list(dict.fromkeys(v for partes in grupos if (v := unir(partes, campo))))
        if valores:
            datos[campo] = '\n'.join(valores)
    resultado = {k:v for k,v in datos.items() if not k.startswith('@')}
    for destino, piezas in perfil.get('grupos', {}).items():
        partes = [p['etiqueta'] + ': ' + datos[p['campo']] for p in piezas if datos.get(p['campo'])]
        if partes:
            resultado[destino] = '\n'.join(partes)
    if not resultado.get('Valores de referencia') and datos.get('@rango_general'):
        resultado['Valores de referencia'] = datos['@rango_general']
    for campo in ('Código', 'Nombre LIS', 'Laboratorio de procesamiento', 'Referencias',
                  'Actualizado por', 'Fecha actualización', 'Autorizado por'):
        resultado.pop(campo, None)
    return resultado


def titulo_ficha_tabular(texto, perfil):
    """Un rótulo de inicio de ficha, no el encabezado repetido del tomo."""
    marcas = {normalizar(x) for x in perfil.get('delimitacion', {}).get('titulos', [])}
    lineas = [x.strip() for x in texto.splitlines() if x.strip()]
    for i, linea in enumerate(lineas[:-1]):
        if normalizar(linea.rstrip(':')) in marcas:
            return lineas[i+1].rstrip('.')
    return ''


def alias_ficha_tabular(texto, perfil):
    """Identificar el nombre alternativo rotulado; nunca buscar en texto clínico."""
    etiquetas = [k for k, v in perfil.get('etiquetas', {}).items() if v == '@alias']
    if not etiquetas:
        return []
    patron = r'(?im)^\s*(?:' + '|'.join(re.escape(k) for k in etiquetas) + r')\s*:\s*([^\n]+)'
    return [m.group(1).strip().rstrip('.') for m in re.finditer(patron, texto)]


def leer_ficha_tabular(pagina, perfil):
    """Extraer etiquetas y celdas usando separadores y bordes reales del PDF."""
    import formato_tablas as fmt
    etiquetas = _etiquetas_normalizadas(perfil)
    columnas = {normalizar(k): v for k,v in perfil.get('columnas', {}).items()}
    lineas = []
    for b in pagina.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            t = ''.join(x['text'] for x in l['spans']).strip()
            if t:
                lineas.append((*l['bbox'], t))
    pagina_norm = normalizar(' '.join(l[4] for l in lineas))
    grupos_esperados = [grupo for grupo in perfil.get('encabezados_tablas', ())
                        if all(normalizar(x) in pagina_norm for x in grupo)]
    matrices_todas = _matrices_ficha_tabular(pagina, perfil, grupos_esperados)
    # La tabla de membrete se reconoce por sus propios rótulos editoriales.
    cabecera_fin = 0
    matrices = []
    for bbox, filas in matrices_todas:
        huella = normalizar(' '.join(str(x or '') for f in filas for x in f))
        if ('codigo' in huella and 'pagina' in huella and
                ('vigencia' in huella or 'edicion' in huella)):
            cabecera_fin = max(cabecera_fin, bbox[3])
            continue
        matrices.append((bbox, filas))
    # Si el documento declara una tabla clínica, no aplanar sus valores
    # cuando los bordes no se han podido recuperar.
    if not _matrices_ficha_verificadas(matrices, grupos_esperados):
        raise ValueError('No se recuperó una tabla clínica documentada.')
    lineas = [l for l in lineas if l[1] >= cabecera_fin-1]
    # Los dos puntos forman una columna repetida; agrupar por coordenada X.
    separadores = [l for l in lineas if l[4] in (':','：') and l[0] < pagina.rect.width*.65]
    if not separadores:
        return {}, {}
    pivote = max(separadores, key=lambda l: sum(abs(l[0]-s[0]) <= 3 for s in separadores))[0]
    anclas = sorted((l for l in separadores if abs(l[0]-pivote)<=3), key=lambda l:l[1])
    datos = {}
    extras = {}
    for i, a in enumerate(anclas):
        inicio = a[1]; fin = anclas[i+1][1] if i+1<len(anclas) else pagina.rect.height
        izquierda = sorted((l for l in lineas if l[2] < pivote-2 and inicio-2 <= l[1] < min(fin-2,inicio+35)), key=lambda l:l[1])
        primeras = [l for l in izquierda if abs(l[1]-inicio)<=2]
        if not primeras:
            continue
        x_etiqueta = min(l[0] for l in primeras)
        izquierda = [l for l in izquierda if abs(l[0]-x_etiqueta)<=3]
        etiqueta = normalizar(' '.join(l[4] for l in izquierda))
        campo = etiquetas.get(etiqueta)
        if not campo or campo == '@ignorar':
            continue
        asociadas = [(t,f) for t,f in matrices if inicio-3 <= t[1] < fin-2]
        valores = sorted((l for l in lineas if l[0]>=a[2]+2 and inicio-2<=l[1]<fin-2 and not any(
            t[0]-2 <= (l[0]+l[2])/2 <= t[2]+2 and t[1]-2 <= (l[1]+l[3])/2 <= t[3]+2 for t,_ in asociadas)), key=lambda l:(l[1],l[0]))
        # Conservar subtítulos y viñetas; unir solamente las líneas de prosa.
        partes=[]
        for l in valores:
            v=l[4]
            if not partes or v.startswith(('*','•','−','–','-')) or v.endswith(':') or partes[-1].endswith(':'):
                partes.append(v)
            else:
                partes[-1]+=' '+v
        texto='\n'.join(partes)
        for tabla, filas in asociadas:
            if not filas: continue
            encabezados=[normalizar(x) for x in filas[0]]
            if any(x in columnas for x in encabezados):
                for j,h in enumerate(encabezados):
                    destino=columnas.get(h)
                    if destino and not destino.startswith('@'):
                        vals=[' '.join(str(f[j] or '').split()) for f in filas[1:] if j<len(f) and f[j]]
                        if vals: extras[destino]='\n'.join(vals)
                continue
            # Tabla jerárquica: conservar unidades, grupos y valores por columna.
            vertical=fmt.matriz_vertical(filas, desde_pdf=True)
            if vertical:
                texto=vertical+('\n'+texto if texto else '')
        if texto:
            datos[campo]=texto
    datos.update(extras)
    return datos, {}


def completar_ficha_tabular(datos, perfil):
    """Consolidar piezas de muestra y detectar indicaciones contradictorias."""
    notas=datos.get('@notas','')
    resultado={k:v for k,v in datos.items() if not k.startswith('@')}
    for destino,piezas in perfil.get('grupos',{}).items():
        valores=[p['etiqueta']+': '+datos[p['campo']] for p in piezas if datos.get(p['campo'])]
        if valores: resultado[destino]='\n'.join(valores)
    conflictos={}
    reglas=perfil.get('notas',{})
    if notas and reglas.get('preparacion'):
        m=re.search(reglas['preparacion'],notas,re.I)
        if m:
            valor=m.group().strip()
            anterior=resultado.get('Preparación del paciente','')
            if normalizar(anterior) in ('no requiere','no requiere preparacion','no requiere preparacion especial'):
                conflictos['Preparación del paciente']=[anterior,valor]
            elif not anterior:
                resultado['Preparación del paciente']=valor
    if notas and reglas.get('rotulacion'):
        m=re.search(reglas['rotulacion'],notas,re.I)
        if m and not resultado.get('Rotulación'): resultado['Rotulación']=m.group().strip()
    estabilidad=resultado.get('Estabilidad de la muestra','')
    if reglas.get('procesamiento') and not resultado.get('Procesamiento de muestras'):
        # Mantener la condición de aplicación de la instrucción completa.
        # No interpretar el método analítico como tratamiento de la muestra.
        adicionales=[]
        for l in estabilidad.splitlines():
            # Una nota puede terminar con instrucciones de transporte;
            # no convertirlas en un procedimiento de procesamiento.
            if re.search(reglas['procesamiento'],l,re.I):
                l = re.split(r'(?i)(?<=\.)\s+(?=La muestra debe ser transportada\b)',l,maxsplit=1)[0]
                adicionales.append(l)
        if adicionales: resultado['Procesamiento de muestras']='\n'.join(adicionales)
    return resultado,conflictos


def _celda_anexo(valor):
    """Normalizar saltos internos de una celda sin duplicar renglones repetidos."""
    if valor is None:
        return ''
    lineas = []
    vistas = set()
    for linea in str(valor).replace('\r', '\n').splitlines():
        linea = ' '.join(linea.split()).strip()
        clave = linea
        if linea and clave not in vistas:
            vistas.add(clave)
            if lineas and lineas[-1].endswith(':'):
                lineas[-1] += ' ' + linea
            else:
                lineas.append(linea)
    if sum(':' in linea for linea in lineas) >= 2:
        return '\n'.join(lineas).strip()
    return ' '.join(lineas).strip()


def _seccion_anexo(texto, perfil):
    """Último encabezado explícito de sección: propia, ajena o desconocida."""
    texto = normalizar(texto)
    titulos = [perfil.get('seccion', '')] + list(perfil.get('alias_seccion', ()))
    marcas = [(m.start(), 1, True) for titulo in titulos if normalizar(titulo)
              for m in re.finditer(r'\b' + re.escape(normalizar(titulo)) + r'\b', texto)]
    for patron in perfil.get('limites_seccion', ()):
        marcas.extend((m.start(), 0, False) for m in re.finditer(patron, texto))
    return max(marcas)[2] if marcas else None


def _solo_seccion_propia(texto, perfil):
    """Eliminar títulos propios antes de comprobar si quedan límites ajenos."""
    normal = normalizar(texto)
    titulos = [perfil.get('seccion',''), *perfil.get('alias_seccion',())]
    for titulo in sorted((normalizar(t) for t in titulos if normalizar(t)),key=len,reverse=True):
        normal = re.sub(r'\b'+re.escape(titulo)+r'\b',' ',normal)
    return not any(re.search(patron,normal) for patron in perfil.get('limites_seccion',()))


def _encabezado_anexo(filas, columnas):
    for i, fila in enumerate(filas):
        encontrados = {normalizar(celda): j for j, celda in enumerate(fila) if celda}
        if set(columnas).issubset(encontrados):
            return i, {destino: encontrados[origen] for origen, destino in columnas.items()}
    return None, {}


def _trazos_anexo(pagina):
    """Leer bordes vectoriales, compatibles con las variantes de PyMuPDF."""
    horizontales, verticales = [], []
    def agregar(x0, y0, x1, y1):
        if abs(y1-y0) <= 1.2 and abs(x1-x0) >= 4:
            horizontales.append(((y0+y1)/2, min(x0,x1), max(x0,x1)))
        elif abs(x1-x0) <= 1.2 and abs(y1-y0) >= 4:
            verticales.append(((x0+x1)/2, min(y0,y1), max(y0,y1)))
    def xy(p):
        return (p.x,p.y) if hasattr(p,'x') else (p[0],p[1])
    def rectangulo(r, tipo):
        x0,y0,x1,y1 = tuple(r)
        if abs(y1-y0) <= 1.2 or abs(x1-x0) <= 1.2:
            agregar(x0,y0,x1,y1)
        elif tipo in ('s','fs'):
            agregar(x0,y0,x1,y0)
            agregar(x0,y1,x1,y1)
            agregar(x0,y0,x0,y1)
            agregar(x1,y0,x1,y1)
    try:
        dibujos = pagina.get_cdrawings()
    except (AttributeError, TypeError, RuntimeError):
        dibujos = pagina.get_drawings()
    for dibujo in dibujos:
        for item in dibujo.get('items', ()):
            if item[0] == 'l':
                agregar(*xy(item[1]),*xy(item[2]))
            elif item[0] == 're':
                rectangulo(item[1], dibujo.get('type'))
            elif item[0] == 'qu':
                q = item[1]
                puntos = [xy(t) for t in q]
                if len(puntos) == 4:
                    xs,ys = zip(*puntos)
                    rectangulo((min(xs),min(ys),max(xs),max(ys)),dibujo.get('type'))
    return horizontales, verticales


def _trazos_svg_anexo(pagina):
    """Respaldo vectorial independiente de get_drawings/find_tables.

    Solo interpreta segmentos rectos de los paths SVG nativos. Las curvas,
    imágenes, máscaras y definiciones se excluyen; la matriz todavía tiene
    que demostrar sus ocho encabezados y los bordes de todas las celdas.
    """
    from xml.etree import ElementTree as ET
    raiz = ET.fromstring(pagina.get_svg_image(text_as_path=False))
    hs, vs = [], []
    numero = r'[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?'
    patron = re.compile(r'[MLHVZ]|'+numero)
    identidad = (1.,0.,0.,1.,0.,0.)

    def transformacion(texto):
        if not texto:
            return identidad
        if not re.fullmatch(r'matrix\(.*\)',texto):
            return None
        valores = tuple(map(float,re.findall(numero,texto)))
        return valores if len(valores)==6 else None

    def combinar(a,b):
        x,y,z,w,u,v=a; A,B,C,D,E,F=b
        return (x*A+z*B,y*A+w*B,x*C+z*D,y*C+w*D,x*E+z*F+u,y*E+w*F+v)

    def segmento(p,q):
        x0,y0=p; x1,y1=q
        if abs(y1-y0)<=1.2 and abs(x1-x0)>=4:
            hs.append(((y0+y1)/2,min(x0,x1),max(x0,x1)))
        elif abs(x1-x0)<=1.2 and abs(y1-y0)>=4:
            vs.append(((x0+x1)/2,min(y0,y1),max(y0,y1)))

    def visitar(nodo, matriz):
        tipo = nodo.tag.rsplit('}',1)[-1]
        if tipo in ('defs','clipPath','mask','symbol','image','text','use'):
            return
        propia = transformacion(nodo.get('transform',''))
        if propia is None:
            return
        m = combinar(matriz,propia)
        if tipo == 'path':
            d = nodo.get('d','')
            tokens = patron.findall(d)
            if re.sub(r'[\s,]+','',''.join(patron.split(d))) or not tokens or tokens[0]!='M':
                return
            puntos=[]; i=0; actual=None; cerrada=False
            try:
                while i<len(tokens):
                    op=tokens[i]; i+=1
                    if op in ('M','L'):
                        actual=(float(tokens[i]),float(tokens[i+1])); i+=2
                        if op=='M' and puntos:
                            return  # No adivinar la conexión entre subpaths.
                    elif op=='H' and actual is not None:
                        actual=(float(tokens[i]),actual[1]); i+=1
                    elif op=='V' and actual is not None:
                        actual=(actual[0],float(tokens[i])); i+=1
                    elif op=='Z' and i==len(tokens):
                        cerrada=True; break
                    else:
                        return
                    puntos.append(actual)
            except (ValueError,IndexError):
                return
            a,b,c,e,f,g=m
            pts=[(a*x+c*y+f,b*x+e*y+g) for x,y in puntos]
            if len(pts)<2:
                return
            xs,ys=zip(*pts); x0,x1=min(xs),max(xs); y0,y1=min(ys),max(ys)
            # Una franja rellena fina representa un único borde, como en
            # el anexo original de HOSMET. No usar rectángulos de fondo.
            if cerrada and (x1-x0<=1.2 or y1-y0<=1.2):
                segmento((x0,y0),(x1,y1))
            elif nodo.get('stroke','none')!='none':
                if cerrada:
                    pts.append(pts[0])
                for p,q in zip(pts,pts[1:]):
                    segmento(p,q)
            return
        for hijo in nodo:
            visitar(hijo,m)
    visitar(raiz,identidad)
    return hs,vs


class _TextoGeometricoAnexo:
    """Una sola lectura nativa por página; los recortes no reinterpretan el PDF.

    El centro de cada palabra determina su celda. Se conservan líneas, signos
    y unidades y se ordena visualmente dentro de cada celda, no entre columnas.
    """
    def __init__(self, pagina):
        self.palabras = [(float(w[0]),float(w[1]),float(w[2]),float(w[3]),str(w[4]),
                         (w[5],w[6]) if len(w)>=7 else None)
                        for w in pagina.get_text('words') if len(w)>=5 and str(w[4]).strip()]
        self.cache = {}

    def texto(self, x0, y0, x1, y1):
        clave = (x0,y0,x1,y1)
        if clave in self.cache:
            return self.cache[clave]
        palabras = [w for w in self.palabras
                    if x0 <= (w[0]+w[2])/2 < x1 and y0 <= (w[1]+w[3])/2 < y1]
        # La pertenencia a la línea se obtiene de las coordenadas nativas;
        # no depende de la implementación de get_text(sort=True) por versión.
        lineas = []
        for w in sorted(palabras,key=lambda w:((w[1]+w[3])/2,w[0])):
            y = (w[1]+w[3])/2
            if lineas and abs(y-lineas[-1][0]) <= 1.5:
                lineas[-1][1].append(w)
            else:
                lineas.append((y,[w]))
        valor = '\n'.join(' '.join(w[4] for w in sorted(ws,key=lambda w:w[0]))
                          for _,ws in lineas)
        self.cache[clave] = valor
        return valor


def _agrupar_coordenadas_anexo(valores, tolerancia=1.0):
    grupos = []
    for v in sorted(set(valores)):
        if grupos and v - grupos[-1][0] <= tolerancia:
            grupos[-1].append(v)
        else:
            grupos.append([v])
    return [sum(g)/len(g) for g in grupos]


def _matrices_ficha_por_trazos(pagina, usar_svg=False, expandir_vertical=False):
    """Reconstruir matrices rectangulares verificando los bordes de cada celda.

    Las uniones sin borde se aceptan solo si forman una celda rectangular;
    las celdas combinadas conservan su valor en la esquina superior izquierda.
    """
    hs,vs = (_trazos_svg_anexo(pagina) if usar_svg else _trazos_anexo(pagina))
    tol = 2.2
    def unificar(trazos):
        coords = _agrupar_coordenadas_anexo((c for c,_,_ in trazos),tolerancia=1.8)
        salida=[]
        for c in coords:
            intervalos=sorted((a,b) for k,a,b in trazos if abs(k-c)<=1.25)
            fusion=[]
            for a,b in intervalos:
                if fusion and a<=fusion[-1][1]+tol:
                    fusion[-1][1]=max(fusion[-1][1],b)
                else: fusion.append([a,b])
            salida.extend((c,a,b) for a,b in fusion)
        return salida
    hs,vs=unificar(hs),unificar(vs)
    # Agrupar segmentos conectados, sin confundir tablas separadas de una página.
    padres=list(range(len(hs)+len(vs)))
    def raiz(i):
        while padres[i]!=i:
            padres[i]=padres[padres[i]]; i=padres[i]
        return i
    def unir(i,j):
        padres[raiz(j)]=raiz(i)
    for i,(y,a,b) in enumerate(hs):
        for j,(x,c,d) in enumerate(vs):
            if a-tol<=x<=b+tol and c-tol<=y<=d+tol:
                unir(i,len(hs)+j)
    grupos={}
    for i,h in enumerate(hs): grupos.setdefault(raiz(i),[[],[]])[0].append(h)
    for j,v in enumerate(vs): grupos.setdefault(raiz(len(hs)+j),[[],[]])[1].append(v)
    lector=_TextoGeometricoAnexo(pagina)
    matrices=[]
    for h,v in grupos.values():
        xs=sorted({x for x,_,_ in v}); ys=sorted({y for y,_,_ in h})
        nr,nc=len(ys)-1,len(xs)-1
        if nr<1 or nc<1 or nr*nc>2000: continue
        def horizontal(y,a,b):
            return any(abs(k-y)<=tol and l<=a+tol and r>=b-tol for k,l,r in h)
        def vertical(x,a,b):
            return any(abs(k-x)<=tol and l<=a+tol and r>=b-tol for k,l,r in v)
        if not (horizontal(ys[0],xs[0],xs[-1]) and horizontal(ys[-1],xs[0],xs[-1]) and
                vertical(xs[0],ys[0],ys[-1]) and vertical(xs[-1],ys[0],ys[-1])):
            continue
        padres=list(range(nr*nc))
        for r in range(nr):
            for c in range(nc):
                i=r*nc+c
                if c+1<nc and not vertical(xs[c+1],ys[r],ys[r+1]): unir(i,i+1)
                if r+1<nr and not horizontal(ys[r+1],xs[c],xs[c+1]): unir(i,i+nc)
        celdas={}
        for r in range(nr):
            for c in range(nc): celdas.setdefault(raiz(r*nc+c),[]).append((r,c))
        filas=[[None]*nc for _ in range(nr)]
        valida=True
        for coordenadas in celdas.values():
            r0=min(r for r,c in coordenadas); r1=max(r for r,c in coordenadas)+1
            c0=min(c for r,c in coordenadas); c1=max(c for r,c in coordenadas)+1
            if len(coordenadas)!=(r1-r0)*(c1-c0): valida=False;break
            filas[r0][c0]=lector.texto(xs[c0],ys[r0],xs[c1],ys[r1])
            if expandir_vertical and c1-c0 == 1:
                for r in range(r0+1,r1): filas[r][c0] = filas[r0][c0]
        if valida and any(any(c for c in f) for f in filas):
            matrices.append(((xs[0],ys[0],xs[-1],ys[-1]),filas))
    return sorted(matrices,key=lambda m:(m[0][1],m[0][0]))


def _matrices_ficha_verificadas(matrices, grupos_esperados):
    huellas = [normalizar(' '.join(str(v or '') for f in filas for v in f))
               for _, filas in matrices]
    return all(any(all(normalizar(x) in huella for x in grupo) for huella in huellas)
               for grupo in grupos_esperados)


def _matrices_ficha_tabular(pagina, perfil=None, grupos_esperados=()):
    """Usar trazos para el formato verificado, con la API nativa como respaldo."""
    def por_trazos():
        for usar_svg in (False,True):
            try:
                matrices=_matrices_ficha_por_trazos(pagina,usar_svg)
                if matrices and _matrices_ficha_verificadas(matrices,grupos_esperados):
                    return matrices
            except (AttributeError,TypeError,ValueError,RuntimeError):
                continue
        return []
    rapido=bool((perfil or {}).get('lectura_tablas_por_trazos') and grupos_esperados)
    if rapido:
        matrices=por_trazos()
        if matrices: return matrices
    for opciones in ({'strategy':'lines_strict'}, {'vertical_strategy':'lines_strict','horizontal_strategy':'lines_strict'}):
        try:
            matrices=[(tuple(t.bbox),t.extract()) for t in pagina.find_tables(**opciones).tables]
            if matrices and _matrices_ficha_verificadas(matrices,grupos_esperados): return matrices
        except (AttributeError,TypeError,ValueError,RuntimeError):
            continue
    return [] if rapido else por_trazos()


def _matrices_anexo_por_trazos(pagina, columnas, texto_geometrico=None, usar_svg=False):
    """Respaldo geométrico para tablas PDF digitales con bordes vectoriales.

    Exige los encabezados completos y los límites de cada celda. No reparte
    texto por estimaciones ni usa posiciones fijas de páginas/documentos.
    Las celdas combinadas se leen según el tramo delimitado por sus bordes.
    """
    lector = texto_geometrico or _TextoGeometricoAnexo(pagina)
    hs, vs = (_trazos_svg_anexo(pagina) if usar_svg else _trazos_anexo(pagina))
    ys = _agrupar_coordenadas_anexo(y for y, _, _ in hs)
    matrices = []
    texto = lector.texto
    def cruza(x,y):
        return any(abs(a-x)<=1.2 and b-.9<=y<=c+.9 for a,b,c in vs)
    i = 0
    while i < len(ys)-1:
        y0, y1 = ys[i:i+2]
        medio = (y0+y1)/2
        xs = _agrupar_coordenadas_anexo(x for x,a,b in vs if a-.7<=medio<=b+.7)
        if len(xs) != len(columnas)+1:
            i += 1
            continue
        encabezado = [texto(a,y0,b,y1) for a,b in zip(xs,xs[1:])]
        if _encabezado_anexo([encabezado], columnas)[0] is None:
            i += 1
            continue
        fin = i+1
        while fin < len(ys)-1:
            m = (ys[fin]+ys[fin+1])/2
            if not all(cruza(x,m) for x in xs):
                break
            fin += 1
        if fin <= i+1:
            i += 1
            continue
        filas = [encabezado]
        # Cada columna tiene sus propios bordes horizontales. En las celdas
        # fusionadas, el valor documentado corresponde a todas sus subfilas.
        bordes = []
        for a,b in zip(xs,xs[1:]):
            c = (a+b)/2
            limites = [k for k in range(i+1,fin+1)
                       if any(abs(y-ys[k])<=1.2 and x0-.7<=c<=x1+.7 for y,x0,x1 in hs)]
            if not limites or limites[0] != i+1 or limites[-1] != fin:
                break
            bordes.append(limites)
        if len(bordes) != len(columnas):
            i = fin
            continue
        for k in range(i+1,fin):
            fila = []
            for j,(a,b) in enumerate(zip(xs,xs[1:])):
                limites = bordes[j]
                inicio = max(z for z in limites if z<=k)
                termino = min(z for z in limites if z>k)
                fila.append(texto(a,ys[inicio],b,ys[termino]))
            filas.append(fila)
        matrices.append(((xs[0],y0,xs[-1],ys[fin]),filas))
        i = fin
    return matrices


def _matrices_anexo(pagina, columnas, texto_geometrico=None):
    """Priorizar bordes y palabras; usar la API de tablas solo como respaldo."""
    for usar_svg in (False,True):
        try:
            matrices = _matrices_anexo_por_trazos(pagina, columnas, texto_geometrico, usar_svg)
            if matrices:
                return matrices
        except Exception:
            # Versiones que no exponen los trazos: probar SVG y luego tablas.
            continue
    for opciones in ({'strategy':'lines'},
                     {'vertical_strategy':'lines','horizontal_strategy':'lines'}):
        matrices = []
        try:
            for tabla in pagina.find_tables(**opciones).tables:
                filas = tabla.extract()
                idx, indices = _encabezado_anexo(filas, columnas)
                if idx is None:
                    continue
                # Recuperar los valores de celdas fusionadas verticalmente;
                # nunca arrastrar una celda en blanco que tenga sus propios bordes.
                filas = [list(f) for f in filas]
                try:
                    encabezado = tabla.rows[idx].cells
                    anteriores = {}
                    for n in range(idx+1,len(filas)):
                        celdas = tabla.rows[n].cells
                        y = tabla.rows[n].bbox[1] + .2
                        for j in indices.values():
                            celda = celdas[j]
                            h = encabezado[j]
                            if celda is not None:
                                anteriores[j] = (celda, filas[n][j])
                            elif j in anteriores and h is not None:
                                r, valor = anteriores[j]
                                if r[1] <= y < r[3] and abs(r[0]-h[0])<2 and abs(r[2]-h[2])<2:
                                    filas[n][j] = valor
                except (AttributeError, IndexError, TypeError):
                    pass  # Versiones antiguas no exponen geometría de celdas.
                matrices.append((tabla.bbox, filas))
        except Exception:
            continue
        if matrices:
            return sorted(matrices, key=lambda t:(t[0][1],t[0][0]))
    return []


class ErrorLecturaAnexo(ValueError):
    """La tabla propia fue identificada, pero no pudo leerse de forma segura."""


def leer_anexo_examenes(pdf_bytes, paginas_permitidas, perfil, nombre_examen=''):
    """Leer el catálogo completo antes de decidir la coincidencia del examen.

    La sección puede titularse dentro o fuera de la tabla. Una continuación
    con los mismos encabezados conserva su sección mientras no haya un nuevo
    título ni una interrupción de la matriz. No se heredan nombres de examen
    entre tablas: una fila sin identidad al comienzo se omite por seguridad.
    """
    if perfil.get('formatos_columnas'):
        return leer_anexo_multiformato(pdf_bytes, paginas_permitidas, perfil)
    if not pdf_bytes:
        return {}, {}
    try:
        import fitz
        doc = fitz.open(stream=pdf_bytes, filetype='pdf')
    except Exception:
        return {}, {}
    columnas = {normalizar(k): v for k, v in perfil.get('columnas', {}).items()}
    grupos, paginas = {}, {}
    propia = False
    paginas_fallidas = []
    try:
        desde, hasta = paginas_permitidas or (1, len(doc))
        if not 1 <= desde <= hasta <= len(doc) or not perfil.get('seccion') or not columnas:
            return {}, {}
        # También leer los encabezados previos al rango manual para conocer
        # la sección, pero jamás importar filas fuera de las páginas elegidas.
        for numero in range(1, hasta + 1):
            pagina = doc[numero - 1]
            # El título de sección se comprueba antes de analizar los bordes.
            # Nunca se ejecuta el lector de tablas en páginas explícitamente
            # ajenas que no contienen además un título de la sección propia.
            try:
                texto_nativo = pagina.get_text('text')
            except Exception:
                texto_nativo = ''
            try:
                lector = _TextoGeometricoAnexo(pagina)
                texto_visual = lector.texto(0,0,pagina.rect.width,pagina.rect.height)
            except Exception:
                lector = None
                texto_visual = ''
            titulo_pagina = _seccion_anexo(texto_nativo, perfil)
            if titulo_pagina is None:
                titulo_pagina = _seccion_anexo(texto_visual, perfil)
            normal = normalizar(texto_nativo + ' ' + texto_visual)
            titulos = [perfil.get('seccion',''), *perfil.get('alias_seccion',())]
            contiene_propia = any(normalizar(t) and normalizar(t) in normal for t in titulos)
            if titulo_pagina is False and not contiene_propia:
                propia = False
                continue
            try:
                tablas = _matrices_anexo(pagina, columnas, lector)
            except Exception:
                tablas = []
            if not tablas and numero >= desde and (titulo_pagina is True or
                    (propia and all(c in normal for c in columnas))):
                paginas_fallidas.append(numero)
            def texto_region(y0,y1):
                if y1 <= y0:
                    return ''
                if lector is not None:
                    return lector.texto(0,y0,pagina.rect.width,y1)
                try:
                    return pagina.get_text('text',clip=fitz.Rect(0,y0,pagina.rect.width,y1))
                except Exception:
                    return ''
            limite = 0
            matriz_encontrada = False
            for bbox, filas in tablas:
                encabezado_idx, indices = _encabezado_anexo(filas, columnas)
                if encabezado_idx is None:
                    continue
                matriz_encontrada = True
                # Coordenadas: un título fuera de la tabla solo puede afectar
                # las matrices que lo siguen, nunca las anteriores.
                anterior = texto_region(limite,max(limite,bbox[1]))
                marca = _seccion_anexo(anterior, perfil)
                if marca is not None:
                    propia = marca
                prefijo = ' '.join(_celda_anexo(c) for fila in filas[:encabezado_idx]
                                   for c in fila if c)
                marca = _seccion_anexo(prefijo, perfil)
                if marca is not None:
                    propia = marca
                elif (not propia and len(tablas) == 1 and titulo_pagina is True and contiene_propia
                      and _solo_seccion_propia(texto_nativo, perfil)):
                    # Una sola matriz y encabezado propio nativo; no depender
                    # de que la API ubique el título dentro de su bbox.
                    propia = True
                elif prefijo.strip() and _seccion_anexo(anterior, perfil) is not True:
                    # No extender una sección a un nuevo título desconocido.
                    propia = False
                limite = bbox[3]
                examen_actual = ''
                muestra_actual = ''
                for fila in filas[encabezado_idx + 1:]:
                    texto_fila = ' '.join(_celda_anexo(c) for c in fila if c)
                    # Títulos de sección intercalados dentro de la misma matriz.
                    if sum(bool(_celda_anexo(c)) for c in fila) == 1:
                        marca = _seccion_anexo(texto_fila, perfil)
                        if marca is not None:
                            propia = marca
                            examen_actual = muestra_actual = ''
                            continue
                    if not propia or numero < desde:
                        continue
                    valores = {campo: _celda_anexo(fila[indice] if indice < len(fila) else None)
                               for campo, indice in indices.items()}
                    nombre_fila = valores.get('examen', '')
                    if normalizar(nombre_fila) == 'examen':
                        examen_actual = muestra_actual = ''
                        continue
                    if nombre_fila:
                        examen_actual = nombre_fila
                        muestra_actual = ''
                    if not examen_actual:
                        continue
                    muestra = valores.get('muestra', '')
                    if muestra:
                        muestra_actual = muestra
                    elif any(valores.get(k) for k in ('recipiente', 'volumen', 'transporte',
                                                       'conservacion', 'observaciones', 'preparacion')):
                        muestra = muestra_actual
                    else:
                        continue
                    valores['examen'] = examen_actual
                    valores['muestra'] = muestra
                    if not any(valores.get(k) for k in ('muestra', 'recipiente', 'volumen',
                                                        'transporte', 'conservacion',
                                                        'observaciones', 'preparacion')):
                        continue
                    clave = normalizar(examen_actual)
                    if not clave:
                        continue
                    grupo = grupos.setdefault(clave, {'nombre': examen_actual, 'filas': []})
                    # Mantener signos, decimales y unidades: -20 no es 20.
                    firma = tuple(valores.get(k, '') for k in columnas.values())
                    if not any(tuple(r.get(k, '') for k in columnas.values()) == firma
                               for r in grupo['filas']):
                        grupo['filas'].append(valores)
                    paginas.setdefault(clave, set()).add(numero)
            # Un título posterior a la última tabla también puede cerrar la
            # sección. No prolongarla a través de páginas sin matriz válida.
            final = texto_region(limite,pagina.rect.height)
            marca = _seccion_anexo(final, perfil)
            if marca is not None:
                propia = marca
            elif not matriz_encontrada:
                propia = False
    finally:
        doc.close()
    if paginas_fallidas:
        raise ErrorLecturaAnexo('Se reconoció la sección del laboratorio, pero no se pudieron validar todas sus columnas en las páginas: ' + ', '.join(map(str,paginas_fallidas)) + '. No se incorporarán filas parciales.')
    return grupos, {k: tuple(sorted(v)) for k, v in paginas.items()}


def completar_anexo_examenes(filas, perfil=None):
    """Convertir las columnas del anexo en campos de SIGIP sin perder contexto."""
    filas = list(filas or [])
    if (perfil or {}).get('formatos_columnas'):
        return completar_anexo_multiformato(filas)
    resultado = {}

    def unicos(valores):
        salida = []
        vistos = set()
        for valor in valores:
            valor = ' '.join(str(valor or '').split()).strip()
            clave = valor
            if valor and clave not in vistos:
                vistos.add(clave)
                salida.append(valor)
        return salida

    # Una entrada por combinación de muestra, recipiente y volumen. Esto evita
    # que los tipos de muestra alternativos se fusionen en una sola frase.
    bloques_muestra = []
    observaciones_muestra = []
    pares_transporte = []
    pares_conservacion = []
    pares_preparacion = []
    pares_procedimiento = []
    pares_procesamiento = []

    for fila in filas:
        muestra = fila.get('muestra', '')
        recipiente = fila.get('recipiente', '')
        volumen = fila.get('volumen', '')
        partes = []
        if muestra:
            partes.append('Tipo de muestra: ' + muestra)
        if recipiente:
            partes.append('Contenedor primario: ' + recipiente)
        if volumen:
            partes.append('Volumen mínimo: ' + volumen)

        observacion = ' '.join(str(fila.get('observaciones', '') or '').split()).strip()
        if observacion and normalizar(observacion) not in ('no aplica', 'no aplica n a'):
            procesamiento = re.match(
                r'(?i)^procesamiento\s*(?::\s*|d[ií]as\s+)(.+)$', observacion)
            if procesamiento:
                pares_procesamiento.append((muestra, 'Días de procesamiento: ' + procesamiento.group(1).strip()))
            elif re.search(r'muestra\s+de\s+deposici[oó]n\s+debe\s+ser\s+l[ií]quida|'
                           r'exclusivo\s+para\s+cultivo\s+de\s+hongos', observacion, re.I):
                observaciones_muestra.append((muestra, 'Requisito de muestra: ' + observacion))
            else:
                prefijo = 'Documentación requerida: ' if re.search(r'(?i)formulario', observacion) else 'Observación: '
                pares_procedimiento.append((muestra, prefijo + observacion))

        if partes:
            if observaciones_muestra:
                for muestra_obs, texto_obs in observaciones_muestra:
                    if muestra_obs == muestra:
                        partes.append(texto_obs)
            bloque = '\n'.join(partes)
            if bloque not in bloques_muestra:
                bloques_muestra.append(bloque)

        if fila.get('transporte'):
            pares_transporte.append((muestra, fila['transporte']))
        if fila.get('conservacion'):
            pares_conservacion.append((muestra, fila['conservacion']))
        if fila.get('preparacion'):
            pares_preparacion.append((muestra, fila['preparacion']))

    def render_pares(pares, etiqueta):
        pares_unicos = []
        vistos = set()
        for muestra, valor in pares:
            muestra = ' '.join(str(muestra or '').split()).strip()
            valor = ' '.join(str(valor or '').split()).strip()
            if not valor:
                continue
            firma = (muestra, valor)
            if firma not in vistos:
                vistos.add(firma)
                pares_unicos.append((muestra, valor))
        valores = unicos(v for _, v in pares_unicos)
        if not pares_unicos:
            return ''
        if len(valores) == 1:
            return valores[0]
        return '\n'.join((f'Tipo de muestra: {muestra}\n{etiqueta}: {valor}'
                          if muestra else f'{etiqueta}: {valor}')
                         for muestra, valor in pares_unicos)

    for muestra_obs, texto_obs in observaciones_muestra:
        if not any(texto_obs in bloque for bloque in bloques_muestra):
            bloque = (f'Tipo de muestra: {muestra_obs}\n{texto_obs}'
                      if muestra_obs else texto_obs)
            bloques_muestra.append(bloque)
    if bloques_muestra:
        resultado['Muestra requerida y recipiente'] = '\n\n'.join(bloques_muestra)
    for clave, pares, etiqueta in (
        ('Condiciones de envío al Laboratorio', pares_transporte, 'Transporte'),
        ('Estabilidad de la muestra', pares_conservacion, 'Conservación en laboratorio'),
        ('Preparación del paciente', pares_preparacion, 'Preparación del paciente'),
        ('Procesamiento de muestras', pares_procesamiento, 'Procesamiento'),
        ('Procedimiento de toma de muestras', pares_procedimiento, 'Observación'),
    ):
        valor = render_pares(pares, etiqueta)
        if valor:
            resultado[clave] = valor

    return resultado


def perfil_anexo_optico(laboratorio):
    """El laboratorio seleccionado, no el nombre del archivo, activa el motor."""
    return next((p for p in perfiles() if p.get('motor')=='anexo_optico' and _lab_coincide(p,laboratorio)),None)


def _validar_portada_optica(portada, cantidad, perfil):
    cfg=perfil['edicion_optica']
    n=normalizar(portada)
    if (_evidencia(perfil,portada)<perfil.get('senales_minimas',2)
            or not any(normalizar(marca) in n for marca in cfg.get('marcas_institucion',()))
            or not re.search(r'\bversion\s+(?:n\s+)?'+re.escape(cfg['version'])+r'\b',n)
            or not re.search(r'\bfecha de emision\s+\w+\s+'+re.escape(cfg['anio'])+r'\b',n)
            or cantidad!=cfg['paginas_pdf']):
        raise ErrorLecturaAnexo('No se confirmó la edición y estructura del manual escaneado. No se utilizará un catálogo de otro documento.')


def texto_anexo_optico(pdf_bytes, laboratorio, paginas_permitidas=None, progreso=None):
    """Ruta óptica selectiva: OCR de portada y del anexo, no de 60 páginas."""
    perfil=perfil_anexo_optico(laboratorio)
    if perfil is None: return None
    import ocr_documentos_escaneados as oe
    try:
        portada,cantidad=oe.portada_anexo_optico(pdf_bytes)
        _validar_portada_optica(portada,cantidad,perfil)
        if progreso: progreso(1,1,True)
        return portada,'Tesseract OCR (anexo multiprestación por coordenadas)'
    except ErrorLecturaAnexo:
        raise
    except Exception as exc:
        raise ErrorLecturaAnexo(f'No se pudo leer la portada óptica: {exc}') from exc


def ejecutor_anexo_optico(texto,perfil):
    """INCA mencionado como destinatario del resultado no es ejecutor."""
    n=normalizar(texto)
    return any(n==normalizar(a) or n.startswith(normalizar(a)+' ')
               for a in perfil.get('ejecutor_propio',()) if normalizar(a))


def leer_anexo_optico(pdf_bytes,paginas_permitidas,perfil):
    import ocr_documentos_escaneados as oe
    try:
        portada,cantidad=oe.portada_anexo_optico(pdf_bytes)
        _validar_portada_optica(portada,cantidad,perfil)
        cfg=perfil['edicion_optica']; inicio,fin=cfg['paginas_anexo']
        desde,hasta=paginas_permitidas or (1,cantidad)
        if not 1<=desde<=hasta<=cantidad:
            raise ErrorLecturaAnexo('El rango de páginas no es válido.')
        # Validar la cabecera del anexo incluso si la selección empieza en una
        # continuación. Su lectura no aporta campos de fuera del rango.
        cabecera=oe.cabecera_anexo_optico(pdf_bytes,inicio)
        if normalizar(cfg['titulo_anexo']) not in normalizar(cabecera):
            raise ErrorLecturaAnexo('No se confirmó el encabezado de requerimientos del anexo 14.1.')
        paginas=tuple(range(max(inicio,desde),min(fin,hasta)+1))
        if not paginas:
            raise ErrorLecturaAnexo('El rango no incluye el anexo de requerimientos (páginas físicas 28–34 de esta edición).')
        # Leer catálogo completo del anexo antes de determinar la coincidencia,
        # incluso si se solicita un rango menor, para detectar ambigüedades.
        catalogo=oe.catalogo_anexo_optico(pdf_bytes,tuple(range(inicio,fin+1)),cfg['columnas'])
        grupos={}; faltantes=[]
        for n,matrices in catalogo:
            if not matrices: faltantes.append(n); continue
            for filas in matrices:
                # Las páginas de continuación no tienen cabecera de columnas.
                encabezados=[i for i,(c,_) in enumerate(filas) if normalizar(c[0])=='examen'
                             and {'conservacion','traslado','procesamiento','preparacion','plazo'} <= set(normalizar(' '.join(c)).split())]
                if encabezados: filas=filas[encabezados[0]+1:]
                elif n not in (inicio+1,inicio+2): faltantes.append(n); continue
                for c,r in filas:
                    nombre=' '.join(c[0].split()); clave=normalizar(nombre)
                    if not clave or not normalizar(c[-1]) or not any(normalizar(v) for v in c[1:-1]):
                        faltantes.append(n); continue
                    g=grupos.setdefault(clave,{'nombre':nombre,'filas':[]})
                    g['filas'].append({'pagina':n,'celdas':tuple(c),'rectangulos':r,'propio':ejecutor_anexo_optico(c[-1],perfil)})
        if faltantes:
            raise ErrorLecturaAnexo('No se reconoció de forma completa la rejilla en las páginas '+', '.join(map(str,sorted(set(faltantes))))+'. No se seleccionará un examen con un catálogo incompleto.')
        return grupos,paginas
    except ErrorLecturaAnexo: raise
    except Exception as exc:
        raise ErrorLecturaAnexo(f'Error durante el reconocimiento óptico de tablas: {exc}') from exc


def completar_anexo_optico(pdf_bytes,filas,perfil):
    """Conservar etiquetas originales y no asignar valores OCR dudosos."""
    import ocr_documentos_escaneados as oe
    campos={}; omitidos=set(); paginas=[]
    mapa={1:('Muestra requerida y recipiente',),2:('Estabilidad de la muestra','Condiciones de envío al Laboratorio'),3:('Procesamiento de muestras',),4:('Preparación del paciente',),5:('Plazo entrega resultados',)}
    for fila in filas:
        # En filas compartidas, verificar también el texto completo de cada
        # celda contra una segunda lectura, no solamente las cifras.
        cfg=perfil.get('prestaciones_agrupadas',{})
        rotulo=normalizar(fila['celdas'][0])
        confirmar_texto=(any(rotulo.startswith(normalizar(m)+' ') for m in cfg.get('marcadores_documentales',()) if normalizar(m))
                         or rotulo in {normalizar(m) for m in cfg.get('rotulos_individuales_verificados',())})
        valores=oe.releer_fila_optica(pdf_bytes,fila['pagina'],fila['rectangulos'],fila['celdas'],confirmar_texto=confirmar_texto)
        if valores[0][1] or sorted(normalizar(valores[0][0]).split())!=sorted(normalizar(fila['celdas'][0]).split()):
            # Una segunda lectura que cambia el nombre no autoriza la fila.
            raise ErrorLecturaAnexo('Las dos lecturas OCR no confirman el mismo nombre de examen. Revisa la fila en el PDF.')
        if valores[-1][1] or not ejecutor_anexo_optico(valores[-1][0],perfil):
            raise ErrorLecturaAnexo('No se confirmó que INCA sea el ejecutor de la prestación.')
        paginas.append(fila['pagina'])
        for i,claves in mapa.items():
            valor,dudoso=valores[i]
            if dudoso:
                omitidos.update(claves); continue
            if not valor: continue
            if i==2: valor='Conservación y traslado: '+valor
            for campo in claves:
                if valor not in campos.setdefault(campo,[]): campos[campo].append(valor)
    return {k:'\n\n'.join(v) for k,v in campos.items() if k not in omitidos},tuple(sorted(set(paginas))),tuple(sorted(omitidos))


def _limites_catalogo_multiformato(doc, perfil):
    """Delimitar por marcas de contenido, nunca por el índice impreso."""
    inicio = fin = None
    for i, pagina in enumerate(doc, 1):
        t = normalizar(pagina.get_text('text'))
        if inicio is None and normalizar(perfil['inicio_catalogo']) in t:
            inicio = i
        elif inicio is not None and normalizar(perfil['fin_catalogo']) in t:
            fin = i-1
            break
    if inicio is None or fin is None or fin-inicio+1 != perfil['paginas_catalogo']:
        raise ErrorLecturaAnexo('No se reconocieron los límites de la cartera propia de esta versión del manual.')
    return inicio, fin


def _formato_matriz_multiformato(filas, perfil):
    def clave(c): return normalizar(c).replace(' ','')
    for i, fila in enumerate(filas[:4]):
        for f in perfil['formatos_columnas']:
            if [clave(c) for c in fila] == [clave(c) for c in f['titulos']]:
                return i, f['campos']
    return None, None


@lru_cache(maxsize=2)
def _catalogo_multiformato_cache(pdf_bytes, configuracion):
    import fitz
    perfil = json.loads(configuracion)
    grupos = []
    def limpio(x):
        # Conservar signos, unidades y saltos semánticos del texto nativo.
        return '\n'.join(' '.join(l.split()) for l in str(x or '').splitlines() if l.strip())
    def unir(a,b):
        return a + '\n' + b if a and b and a != b else a or b
    with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
        inicio, fin = _limites_catalogo_multiformato(doc, perfil)
        for n in range(inicio,fin+1):
            pagina = doc[n-1]
            cabecera=normalizar(pagina.get_text('text')[:250])
            if _evidencia(perfil,cabecera)<perfil['senales_minimas'] or not re.search(r'\bversion '+re.escape(perfil['version_catalogo'])+r'\b',cabecera):
                raise ErrorLecturaAnexo(f'Membrete o versión no reconocidos en la página {n}.')
            matrices = []
            for svg in (False,True):
                try:
                    matrices = [(b,f) for b,f in _matrices_ficha_por_trazos(pagina,svg,expandir_vertical=True) if len(f[0])>=5]
                except (AttributeError,ValueError,TypeError,RuntimeError):
                    matrices=[]
                if matrices: break
            if not matrices:
                raise ErrorLecturaAnexo(f'No se pudieron validar los bordes de la página {n}.')
            regla = perfil.get('continuaciones',{}).get(str(n-inicio+1))
            aplicada=False
            for bbox, filas in matrices:
                indice, campos = _formato_matriz_multiformato(filas,perfil)
                if indice is None:
                    # Sólo una continuación explícita y verificada puede carecer de encabezado.
                    if regla and not aplicada and grupos and len(filas[0])==len(grupos[-1]['columnas']):
                        indice=-1;campos=grupos[-1]['columnas']
                    else:
                        raise ErrorLecturaAnexo(f'Encabezados no reconocidos en la página {n}.')
                for fila in filas[indice+1:]:
                    if len(fila)!=len(campos):
                        raise ErrorLecturaAnexo(f'Columnas no válidas en la página {n}.')
                    # Una banda de área fusionada horizontalmente no es una prestación.
                    if fila[0] and all(v is None for v in fila[1:]):
                        # Los exámenes con campos compartidos ya están expandidos geométricamente.
                        continue
                    row={k:limpio(v) for k,v in zip(campos,fila)}
                    nombre=row.pop('examen','')
                    if not any(row.values()): continue
                    row['_paginas']=(n,)
                    if regla and not aplicada:
                        if not grupos or normalizar(grupos[-1]['nombre'])!=normalizar(regla['nombre']):
                            raise ErrorLecturaAnexo(f'No se pudo comprobar la continuidad del examen en la página {n}.')
                        g=grupos[-1]; modo=regla['modo']
                        if modo=='titulo':
                            if normalizar(nombre)!=normalizar(regla['inicio_titulo']):
                                raise ErrorLecturaAnexo(f'Título dividido no reconocido en la página {n}.')
                            g['nombre']=unir(g['nombre'],nombre)
                            nombre=g['nombre']
                            # El nombre está dividido, pero esta es una nueva muestra.
                            # Conservar los textos de cada página, no heredar valores ausentes.
                            # El plazo MGIT se completa sólo donde el fragmento está explícito.
                            anterior=g['filas'][-1].get('resultado_o_plazo','')
                            if anterior.rstrip().endswith('MGIT:') and re.match(r'^\d+\s+d[ií]as',row.get('resultado_o_plazo','')):
                                fragmento=row['resultado_o_plazo'].split('\n')[0]
                                for f in g['filas']:
                                    if f.get('resultado_o_plazo','').rstrip().endswith('MGIT:'):
                                        f['resultado_o_plazo']=unir(f['resultado_o_plazo'],fragmento)
                                        f['_paginas']=tuple(sorted(set(f['_paginas']+(n,))))
                            if re.match(r'^\d+\s+d[ií]as',row.get('resultado_o_plazo','')):
                                row['resultado_o_plazo']='MGIT: '+row['resultado_o_plazo']
                            g['filas'].append(row)
                        elif nombre and normalizar(nombre)!=normalizar(g['nombre']):
                            raise ErrorLecturaAnexo(f'Continuación incompatible en página {n}.')
                        elif modo=='unir':
                            for k,v in row.items():
                                if k=='_paginas': g['filas'][-1][k]=tuple(sorted(set(g['filas'][-1][k]+v)))
                                else: g['filas'][-1][k]=unir(g['filas'][-1].get(k,''),v)
                        else: g['filas'].append(row)
                        g['paginas'].add(n);aplicada=True
                        continue
                    if regla and aplicada and regla['modo']=='titulo' and normalizar(nombre)==normalizar(regla['inicio_titulo']):
                        nombre=grupos[-1]['nombre']
                    if not nombre:
                        # Una celda vacía con sus propios bordes no autoriza inferir un nombre.
                        # Filas siguientes de una unión vertical expandida conservan el nombre;
                        # en una continuación multipágina el primer rótulo puede ser vacío.
                        if regla and aplicada and grupos and all(c=='' or c is None for c in [fila[0]]) and fila[0] is None:
                            nombre=grupos[-1]['nombre']
                        else:
                            # En matrices de continuación con rótulo fusionado vacío, sólo se admite
                            # el grupo explícito hasta que aparezca un nuevo nombre.
                            if regla and aplicada and grupos and normalizar(grupos[-1]['nombre'])==normalizar(regla['nombre']) and fila[0]=='':
                                nombre=grupos[-1]['nombre']
                            else: continue
                    if grupos and normalizar(grupos[-1]['nombre'])==normalizar(nombre):
                        g=grupos[-1]
                    else:
                        g={'nombre':nombre,'filas':[],'paginas':set(),'columnas':campos};grupos.append(g)
                    if regla and aplicada and regla['modo']=='titulo' and normalizar(nombre)==normalizar(g['nombre']) and re.match(r'^\d+\s+d[ií]as',row.get('resultado_o_plazo','')):
                        row['resultado_o_plazo']='MGIT: '+row['resultado_o_plazo']
                    g['filas'].append(row);g['paginas'].add(n)
            if regla and not aplicada:
                raise ErrorLecturaAnexo(f'No se encontró la continuación esperada en página {n}.')
    return grupos


def leer_anexo_multiformato(pdf_bytes, paginas_permitidas, perfil):
    if not pdf_bytes: return {},{}
    grupos={};paginas={}
    desde,hasta=paginas_permitidas or (1,10**6)
    for g in _catalogo_multiformato_cache(bytes(pdf_bytes),json.dumps(perfil,sort_keys=True,ensure_ascii=False)):
        # No devolver una ficha incompleta o falsa si se seleccionó sólo una
        # parte de sus páginas. El índice completo conserva las identidades.
        if not all(desde<=n<=hasta for n in g['paginas']): continue
        k=normalizar(g['nombre'])
        if k in grupos:
            raise ErrorLecturaAnexo('Hay rótulos duplicados que necesitan revisión documental.')
        grupos[k]={'nombre':_celda_anexo(g['nombre']),'filas':g['filas']}
        paginas[k]=tuple(sorted(g['paginas']))
    return grupos,paginas


def completar_anexo_multiformato(filas):
    resultado={};acumulados={}
    def agregar(campo,muestra,valor):
        if valor and normalizar(valor) not in ('','no aplica n a') and valor.strip()!='-':
            acumulados.setdefault(campo,[]).append((muestra,valor))
    for fila in filas:
        muestra=fila.get('muestra',''); recipiente=fila.get('recipiente','')
        partes=[pref+v for pref,v in [('Muestra: ',muestra),('Contenedor: ',recipiente)] if v]
        if partes: agregar('Muestra requerida y recipiente','','\n'.join(partes))
        agregar('Preparación del paciente',muestra,fila.get('preparacion',''))
        combinado=fila.get('traslado_conservacion','')
        if combinado:
            # El documento no separa las dos condiciones. Mantener el rótulo
            # original; no presentar el tiempo de transporte como estabilidad aislada.
            lineas=combinado.splitlines()
            limites=[i for i,l in enumerate(lineas) if re.match(r'^\s*\d+(?:[.,]\d+)?\s*(?:horas?|d[ií]as?|minutos?|hrs?|mes(?:es)?)\b',l,re.I)]
            if limites and limites[0]>0 and re.search(r'contenedor|traslado|transporte|env[ií]o', '\n'.join(lineas[:limites[0]]),re.I):
                agregar('Condiciones de envío al Laboratorio',muestra,'\n'.join(lineas[:limites[0]]))
                agregar('Estabilidad de la muestra',muestra,'\n'.join(lineas[limites[0]:]))
            else:
                for c in ('Condiciones de envío al Laboratorio','Estabilidad de la muestra'):
                    agregar(c,muestra,'Traslado y conservación (según manual):\n'+combinado)
        plazo=fila.get('plazo','') or fila.get('resultado_o_plazo','')
        if plazo:
            # La celda fusionada de tuberculosis especifica una condición
            # de recepción exclusivamente de orina, no un plazo para todas.
            hora_orina=re.search(r'(?im)^Orinas:\s*se reciben hasta las\s*\n?\s*(\d{1,2}:\d{2})',plazo)
            if hora_orina:
                if normalizar(muestra)=='orina':
                    agregar('Recepción de muestras',muestra,'Orinas: se reciben hasta las '+hora_orina.group(1))
                plazo=(plazo[:hora_orina.start()]+plazo[hora_orina.end():]).strip()
            # En ciertas tablas el encabezado dice «Resultado normal» pero las
            # celdas contienen plazos. Clasificar sólo tiempos explícitos.
            if re.search(r'\b(?:procesamiento|se procesa)\b',plazo,re.I) and not re.search(r'\d+\s*(?:horas?|d[ií]as?|minutos?|hrs?)\b',plazo,re.I):
                agregar('Procesamiento de muestras',muestra,plazo)
            elif fila.get('plazo') or re.search(r'\b\d+\s*(?:horas?|d[ií]as?|minutos?|hrs?|mes(?:es)?)\b',plazo,re.I):
                agregar('Plazo entrega resultados',muestra,re.sub(r'(?<=horas)\d+\b','',plazo))
        obs=fila.get('observaciones','')
        if obs and obs.strip()!='-': agregar('Procedimiento de toma de muestras',muestra,'Observaciones del manual: '+obs)
    for campo,pares in acumulados.items():
        pares=list(dict.fromkeys(pares)); valores=list(dict.fromkeys(v for _,v in pares))
        if len(valores)==1: resultado[campo]=valores[0]
        else: resultado[campo]='\n\n'.join(('Muestra: '+m+'\n' if m else '')+v for m,v in pares)
    return resultado
