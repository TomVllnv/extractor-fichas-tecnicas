"""Perfiles documentales declarativos de Derivados (JSON, sin un Python por laboratorio).

El perfil se obtiene del laboratorio escogido por el encargado y se valida
contra marcas del documento. No determina prioridades, no guarda en SQLite y
no convierte códigos del laboratorio emisor en Código LIS.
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
        salida.append(perfil)
    return tuple(salida)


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
    candidatos = perfiles()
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
        institucionales = [p for p in asociados if p.get('tipo') == 'instructivo_institucional']
        if len(institucionales) == 1:
            return institucionales[0], (
                'No se encontraron suficientes marcas institucionales en este archivo. '
                'Se utilizará el perfil del laboratorio seleccionado; comprueba '
                'que el documento pertenezca a ese laboratorio.'), False
        return None, ('El documento no presenta suficientes marcas para confirmar el perfil '
                      f'de «{laboratorio}»; se aplicarán las reglas universales.'), False
    return None, '', False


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
