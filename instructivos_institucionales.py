"""Extracción conservadora de instructivos de un laboratorio seleccionado.

No contiene nombres de exámenes, procedimientos ni valores clínicos predefinidos.
Separa encabezados y conserva exclusivamente pasajes literales del documento.
El encargado selecciona el examen; la estructura del documento se comprueba
para no mezclar prestaciones de un mismo archivo. Las discrepancias las resuelve
el usuario, nunca este módulo.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict


def normalizar(texto):
    t = unicodedata.normalize('NFKD', str(texto or '').casefold())
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', ''.join(x for x in t if not unicodedata.combining(x))).split())


# Conceptos comunes a distintos exámenes. El perfil institucional puede agregar
# otras etiquetas sin incluir datos ni identificadores de prestaciones concretas.
ENCABEZADOS_COMUNES = {
    'Muestra requerida y recipiente': (
        'muestra requerida', 'tipo de muestra', 'muestra', 'especimen',
        'tipo de especimen', 'material biologico', 'requisitos de muestra',
        'requerimiento de muestra', 'recipiente', 'contenedor', 'volumen de muestra',
        'volumen minimo', 'tubo de recoleccion', 'tubo requerido',
    ),
    'Recepción de muestras': (
        'recepcion de muestra', 'recepcion de muestras',
        'recepcion de la muestra', 'recepcion de las muestras',
        'horarios de recepcion de muestras',
    ),
    'Procedimiento de toma de muestras': (
        'procedimiento de toma de muestra', 'procedimiento de toma de muestras',
        'indicaciones para la toma de muestra', 'obtencion de la muestra',
        'tecnica de toma de muestra', 'tecnica de recoleccion',
        'toma de muestras', 'toma de muestra', 'recoleccion de muestra',
    ),
    'Condiciones de envío al Laboratorio': (
        'traslado de muestra', 'traslado de muestras', 'envio de muestra',
        'envio de muestras', 'condiciones de transporte', 'transporte de muestra',
        'transporte de muestras', 'condiciones de envio al laboratorio',
        'transporte', 'conservacion para envio',
    ),
    'Estabilidad de la muestra': (
        'estabilidad de la muestra', 'estabilidad', 'tiempo de estabilidad',
        'conservacion de la muestra', 'almacenamiento de muestra',
    ),
    'Criterios de rechazo': (
        'criterios de rechazo', 'criterios de no aceptacion', 'rechazo de muestra',
        'rechazo de muestras', 'causas de rechazo', 'muestras no conformes',
    ),
    'Preparación del paciente': (
        'preparacion del paciente', 'requisitos previos del paciente',
        'indicaciones al paciente', 'preparacion para el examen',
        'preparacion',
    ),
    'Plazo entrega resultados': (
        'entrega de examenes', 'resultado de examen', 'resultados de examen', 'resultados del examen',
        'entrega de resultados', 'plazo de entrega', 'tiempo de respuesta',
        'plazo entrega resultados', 'tiempo de entrega de resultados',
    ),
    'Información clínica': (
        'informacion clinica', 'utilidad clinica', 'objetivo del examen',
        'indicacion clinica', 'proposito del examen', 'uso clinico',
    ),
    'Procesamiento de muestras': (
        'procesamiento de muestras', 'procesamiento de la muestra',
        'preparacion de muestras', 'preparacion de la muestra',
        'pretratamiento de la muestra', 'tratamiento de las muestras',
    ),
    'Valor crítico': (
        'valor critico', 'valores criticos', 'valores de alerta',
        'umbral critico', 'umbrales criticos',
        'resultados criticos', 'resultado critico', 'niveles criticos',
        'valor de panico', 'valores de panico', 'umbral de alerta',
        'umbrales de alerta', 'limites criticos', 'limite critico',
        'valor de alarma', 'valores de alarma',
    ),
    'Método de procesamiento': (
        'metodologia', 'metodo de procesamiento', 'metodo analitico',
        'principio del metodo', 'tecnica analitica', 'metodo',
    ),
    'Valores de referencia': (
        'valores de referencia', 'rango de referencia', 'intervalos de referencia',
        'valores normales',
    ),
    'Límite de detección': ('limite de deteccion',),
    'Equipamiento utilizado': ('equipamiento utilizado', 'equipo utilizado', 'analizador utilizado'),
    'Rotulación': ('rotulacion', 'identificacion de muestras', 'etiquetado'),
    'Test incluidos': ('pruebas incluidas', 'test incluidos', 'panel de examenes'),
}

# Son límites de secciones, pero no campos de la ficha (incluyen administrativos).
ENCABEZADOS_IGNORADOS = frozenset({
    'instructivo', 'instructivos', 'instrucciones', 'instrucciones generales',
    'instrucciones para pacientes', 'indicaciones para pacientes',
    'recomendaciones', 'generalidades', 'observaciones', 'indicaciones generales',
    'requisitos administrativos',
    'reserva de hora', 'reserva de horas', 'horario de atencion', 'horarios',
    'documentos requeridos', 'documentos necesarios', 'informacion general',
    'pago', 'arancel', 'contacto', 'bibliografia', 'referencias',
    'nombre del examen', 'codigo', 'codigo del examen', 'nombre de examen',
    'laboratorio', 'area de laboratorio', 'anexos',
})

CAMPOS_NO_PROPONER = frozenset({
    'Código', 'Nombre LIS', 'Laboratorio de procesamiento',
    'Referencias', 'Actualizado por', 'Fecha actualización', 'Autorizado por',
})

# Detección de contenido por evidencia, no por nombres o cantidades constantes.
PATRONES_CONTEXTO = {
    'Muestra requerida y recipiente': (
        r'\b(?:tubo|frasco|recipiente|contenedor|hisopo|hisopado|biopsia|alicuota|especimen)\b',
        r'\b(?:muestra|material)\s+(?:de|requerid[ao]|necesari[ao]|biologic[ao])\b',
        r'\b(?:suero|plasma|orina|sangre|saliva|liquido\s+amniotico|vellosidad\s+corial)\b',
        r'\b(?:volumen|minimo|cantidad)\b.{0,35}\b(?:ml|mg|gramos|microlitros|cc)\b',
    ),
    'Procedimiento de toma de muestras': (
        r'\b(?:toma|obtencion|extraccion|recoleccion)\s+de\s+(?:la\s+)?muestra\b',
        r'\b(?:obtener|recolectar|extraer|realizar\s+la\s+puncion|introducir\s+la\s+muestra)\b',
        r'\b(?:tecnica\s+esteril|asepsia|venopuncion)\b',
    ),
    'Condiciones de envío al Laboratorio': (
        r'\b(?:traslad[ao]|transport[ea]|envia[rd]|remitir|despach[ao]|cadena\s+de\s+frio)\b',
        r'\b(?:temperatura\s+ambiente|sin\s+hielo|refrigerad[ao]|congelad[ao])\b',
    ),
    'Criterios de rechazo': (
        r'\b(?:rechaz(?:ar|o|a|ada|ado|adas|ados|an)|no\s+se\s+acept\w*|no\s+se\s+recib\w*|no\s+debe\s+(?:contener|ser))\b',
        r'\b(?:muestra\s+(?:insuficiente|inadecuada|hemolizada|contaminada|coagulada))\b',
    ),
    'Preparación del paciente': (
        r'\b(?:ayuno|ecografia\s+(?:diagnostica|previa)|suspender\s+(?:la\s+)?medicacion|preparacion\s+previa)\b',
        r'\b(?:paciente\s+debe|previo\s+al\s+examen|antes\s+del\s+examen)\b',
    ),
    'Plazo entrega resultados': (
        r'\b(?:preinforme|informe\s+final|informe\s+preliminar|resultado(?:s)?\s+(?:estara|seran|se\s+entreg))\b',
        r'\b(?:entrega|plazo|respuesta)\b.{0,55}\b(?:dias|horas|semanas|habiles)\b',
    ),
}

# No permitir que una sola oración con vocabulario de transporte o rechazo
# aporte automáticamente un texto idéntico a «Muestra requerida y recipiente».
PRIORIDAD_CONTEXTUAL = (
    'Criterios de rechazo', 'Plazo entrega resultados',
    'Condiciones de envío al Laboratorio', 'Procedimiento de toma de muestras',
    'Preparación del paciente', 'Muestra requerida y recipiente',
)


def _etiquetas(perfil):
    etiquetas = {}
    for campo, nombres in ENCABEZADOS_COMUNES.items():
        for nombre in nombres:
            etiquetas[normalizar(nombre)] = campo
    for campo, nombres in (perfil.get('encabezados') or {}).items():
        if campo in CAMPOS_NO_PROPONER or campo not in ENCABEZADOS_COMUNES:
            continue
        for nombre in nombres:
            etiquetas[normalizar(nombre)] = campo
    return etiquetas


def _separar_encabezado(linea, etiquetas):
    s = re.sub(r'\s+', ' ', str(linea or '')).strip(' \t•*-')
    if not s:
        return None
    n = normalizar(s.rstrip(':：'))
    if n in etiquetas or n in ENCABEZADOS_IGNORADOS:
        return etiquetas.get(n), ''
    # Dos puntos, raya o columna de tabla; no confundir una oración de prosa.
    for marca in (':', '：', '|', ' — ', ' - '):
        if marca not in s:
            continue
        cabeza, valor = s.split(marca, 1)
        clave = normalizar(cabeza)
        if clave in etiquetas or clave in ENCABEZADOS_IGNORADOS:
            return etiquetas.get(clave), valor.strip()
    return None


def _oraciones(texto):
    """Separar ideas conservando literalmente cantidades, unidades y negaciones."""
    t = ' '.join(re.sub(r'^\s*(?:[-•*+]|\d+[.)])\s*', '', p.strip())
                 for p in texto.splitlines() if p.strip())
    return [x.strip() for x in re.split(r'(?<=[.!?;])\s+(?=[A-ZÁÉÍÓÚÑ0-9])', t)
            if x.strip()]


def _campo_contextual(oracion):
    n = normalizar(oracion)
    puntajes = {campo: sum(bool(re.search(p, n)) for p in patrones)
                for campo, patrones in PATRONES_CONTEXTO.items()}
    if not any(puntajes.values()):
        return None
    return next((campo for campo in PRIORIDAD_CONTEXTUAL if puntajes.get(campo, 0)), None)



# El examen activo lo determina el encargado en Administrar exámenes.
# No comparar aquí el nombre LIS con títulos, códigos ni abreviaturas del PDF.
# Esta verificación solo evita incorporar varias prestaciones de UN MISMO archivo.
_RE_IDENTIDAD_EXPLICITA = re.compile(
    r"(?im)^\s*(?:nombre\s+(?:del|de)\s+examen|nombre\s+de\s+la\s+prestaci[oó]n|"
    r"examen|prestaci[oó]n|estudio\s+solicitado)\s*[:：]\s*(\S[^\r\n]*)$"
)
_RE_CODIGO_PRESTACION = re.compile(
    r"(?im)^\s*(?:(?:instructivo|ficha)\b[^\r\n]{0,100}?)?"
    r"\bc[oó]digo\s*[:：]\s*([a-z0-9][a-z0-9.\-]{2,})\b"
)

def verificar_alcance_documental(texto):
    """Comprobar si el archivo reúne varias prestaciones, sin contrastar nombres.

    Un nombre de examen distinto al seleccionado es válido: la asociación la
    realiza el encargado. Dos identidades o códigos distintos EN EL MISMO PDF
    requieren separar sus secciones antes de interpretar sus datos.
    """
    fuente = str(texto or '')
    titulos = {normalizar(t) for t in _RE_IDENTIDAD_EXPLICITA.findall(fuente)
               if normalizar(t)}
    codigos = {c.upper() for c in _RE_CODIGO_PRESTACION.findall(fuente)}
    if len(titulos) > 1 or len(codigos) > 1:
        return False, (
            'El archivo contiene identificadores de varias prestaciones. '
            'Para evitar mezclarlas, carga un documento por examen o delimita '
            'las páginas correspondientes antes de analizarlo.'
        )
    return True, ''


# Los marcadores «+» y «»» se observan como sustitutos OCR de la viñeta.
# Un signo matemático no puede ser viñeta si va seguido por una cifra.
_VINETA = re.compile(r'^\s*(?:[•●▪◦∙]|[+»]|[-*])\s+(.+)$')


def _limpiar_linea_ocr(linea):
    """Limpiar solo artefactos visuales inequívocos, sin cambiar datos clínicos."""
    linea = ' '.join(str(linea or '').strip().split())
    linea = re.sub(r'(?i)^eltransporte\b', 'El transporte', linea)
    linea = re.sub(r'(?i)^noserecibir[aá]\b', 'No se recibirá', linea)
    return linea


def _items_con_vinetas(lineas):
    """Agrupar líneas de continuidad bajo la viñeta original, sin inventar otras."""
    items, fragmentos, vineta = [], [], False

    def cerrar():
        nonlocal fragmentos, vineta
        if fragmentos:
            texto = fragmentos[0]
            for continuacion in fragmentos[1:]:
                # Palabra cortada tipográficamente al final del renglón.
                if re.search(r'[A-Za-zÁÉÍÓÚáéíóú]-$', texto):
                    texto = texto[:-1] + continuacion
                else:
                    texto += ' ' + continuacion
            items.append((texto.strip(), vineta))
        fragmentos, vineta = [], False

    for bruto in lineas:
        linea = _limpiar_linea_ocr(bruto)
        if not linea:
            cerrar()
            continue
        marca = _VINETA.match(linea)
        if marca and not re.match(r'^[+−-]?\d', marca.group(1)):
            cerrar()
            vineta = True
            fragmentos = [_limpiar_linea_ocr(marca.group(1))]
        else:
            # En los instructivos OCR un párrafo puede continuar en varios
            # renglones, incluso después de un marcador situado a la izquierda.
            fragmentos.append(linea)
    cerrar()
    return items


def _administrativo(texto):
    """No copiar membretes, teléfonos, direcciones ni datos de atención."""
    n = normalizar(texto)
    if not n:
        return True
    if n.startswith((
        'hospital clinico', 'laboratorio citogenetica hospital',
        'telefono', 'telefonos', 'www ', 'http ', 'buscanos como',
        'redclinica en', 'dr carlos', 'dor carlos', 'direccion',
        'contacto', 'retiro de examen', 'comprobante de pago',
        'horario de atencion', 'atencion de', 'laboratorio de citogenetica 5',
    )):
        return True
    if re.search(r'\b(?:www\.|https?://|@[\w.]+|\d{2}\s?\d{3}\s?\d{4})', texto, re.I):
        return True
    return False


def _plazo_explicito(texto):
    """Distinguir tiempo de resultado frente a horario para retirar exámenes."""
    n = normalizar(texto)
    if 'preinforme' in n or 'informe final' in n or 'informe preliminar' in n:
        return True
    if re.search(r'(?<![0-9:])\b\d+\s*(?:dias?|semanas?|horas?)\b', n):
        return bool(re.search(r'\b(?:resultado|entrega|informe|plazo|disponible|respuesta)\b', n))
    return False


def _destinos_generales(texto):
    """Asignar una indicación a sus conceptos, no al nombre del examen.

    Se conserva toda la viñeta cuando explica tanto el recipiente como la toma;
    el usuario podrá editar cada campo sin perder las condiciones originales.
    """
    n = normalizar(texto)
    if _administrativo(texto):
        return ()
    if re.search(r'\b(?:valor(?:es)? critico(?:s)?|resultados? criticos?|valores? de panico|umbrales? de alerta|limites? criticos?|valores? de alarma)\b', n) and not re.search(r'\b(?:no se informan|no documentado|por definir|no disponible|sin dato|no especificado)\b', n):
        return ('Valor crítico',)
    if re.search(r'\b(?:rechaz\w*|no se acept\w*|no se recib\w*|muestra\s+(?:insuficiente|inadecuada)|no a decidua|excepcionalmente se podran aceptar)\b', n):
        return ('Criterios de rechazo',)
    destinos = []
    if re.search(r'\b(?:tubo|frasco|recipiente|contenedor|hisopo|material biologico|volumen|medio de cultivo|cantidad de muestra|\d+\s*(?:ml|mg|cc))\b', n):
        destinos.append('Muestra requerida y recipiente')
    if re.search(r'\b(?:toma de muestra|tomar una muestra|se debe tomar|toma la muestra|recolectar|extraccion de muestra|obtener la muestra|introducirla al tubo|tecnica esteril|venopuncion|puncion)\b', n):
        destinos.append('Procedimiento de toma de muestras')
    if re.search(r'\b(?:centrifugar|centrifugarse|centrifugacion|alicuotar|aliquotar|separar (?:el )?(?:plasma|suero)|homogeneizar|pretratar|pretratamiento)\b', n) and re.search(r'\b(?:muestra|muestras|suero|plasma|sangre|tubo|material)\b', n):
        destinos.append('Procesamiento de muestras')
    if re.search(r'\b(?:ayuno|ecografia diagnostica|preparacion del paciente|suspender medicacion|paciente debe|previo al examen)\b', n):
        destinos.append('Preparación del paciente')
    if not destinos:
        destino = _campo_contextual(texto)
        if destino:
            destinos.append(destino)
    return tuple(dict.fromkeys(destinos))


def extraer_instructivo(texto, perfil=None):
    """Extraer valores literales con viñetas, sin membretes ni datos inventados.

    Los encabezados de cualquier examen del laboratorio delimitan secciones.
    El campo se determina por su significado documental, no por una lista de
    analitos o procedimientos predeterminados.
    """
    perfil = perfil or {}
    # El mismo normalizador conservador se usa en la extracción del perfil,
    # pues algunos PDF llegan ya convertidos a texto OCR desde otras rutas.
    from lenguaje_ocr import _normalizar_vinetas_opticas
    texto = _normalizar_vinetas_opticas(texto)
    etiquetas = _etiquetas(perfil)
    seccion = None
    contenido = []
    propuestas = defaultdict(list)

    def cerrar():
        nonlocal contenido
        if not contenido:
            return
        for item, tiene_vineta in _items_con_vinetas(contenido):
            # Si la fuente enumera pasos, conservar intacta cada viñeta. La
            # prosa sin viñetas puede reunir varias ideas bajo INSTRUCTIVO;
            # separarlas evita que un rechazo absorba la muestra y la toma.
            fragmentos = ([item] if tiene_vineta or seccion != '@general'
                          else _oraciones(item))
            for frase in fragmentos:
                if len(frase) < 9 or len(frase) > 1300 or _administrativo(frase):
                    continue
                if seccion == '@general':
                    destinos = _destinos_generales(frase)
                elif seccion == 'Plazo entrega resultados':
                    destinos = (seccion,) if _plazo_explicito(frase) else ()
                elif seccion in ENCABEZADOS_COMUNES:
                    destinos = (seccion,)
                else:
                    destinos = ()
                valor = ('• ' if tiene_vineta else '') + frase
                for destino in destinos:
                    if destino not in CAMPOS_NO_PROPONER and valor not in propuestas[destino]:
                        propuestas[destino].append(valor)
        contenido = []

    for linea in str(texto or '').splitlines():
        s = linea.strip()
        if not s:
            # Los renglones en blanco delimitan párrafos, no necesariamente
            # secciones. Preservar el separador para _items_con_vinetas.
            if seccion is not None:
                contenido.append('')
            continue
        # Una viñeta que comienza por «Horario de atención:» no es un
        # encabezado que deba borrar la sección ENTREGA DE EXÁMENES.
        rotulo = None if _VINETA.match(s) else _separar_encabezado(s, etiquetas)
        if rotulo is not None:
            cerrar()
            nombre, valor = rotulo
            seccion = '@general' if normalizar(s.rstrip(':')) in (
                'instructivo', 'instructivos', 'instrucciones',
                'instrucciones para pacientes', 'indicaciones para pacientes') else nombre
            if valor:
                contenido.append(valor)
            continue
        # Cabeceras, marca institucional, pie editorial: nunca se consideran
        # indicaciones técnicas, aunque aparezcan dentro de una sección OCR.
        if re.match(r'(?i)^\s*(?:c[oó]digo|instructivo\s+para)\b', s):
            cerrar()
            seccion = None
            continue
        if re.match(r'(?i)^\s*(?:hospital\s+cl[ií]nico|universidad\s+de|laboratorio\s+)', s):
            # Un punto de retiro/dirección dentro de ENTREGA no significa
            # que el encabezado haya terminado. Descartarlo sin perder el plazo.
            continue
        letras = [c for c in s if c.isalpha()]
        if (seccion is not None and len(s.split()) >= 2 and len(s) <= 85
                and not s.endswith(('.', ';', ',')) and letras
                and sum(c.isupper() for c in letras) / len(letras) > .90):
            cerrar()
            seccion = None
            continue
        if seccion is not None:
            contenido.append(s)
    cerrar()
    return {
        campo: '\n'.join(frases)
        for campo, frases in propuestas.items()
        if frases and campo not in CAMPOS_NO_PROPONER
    }
