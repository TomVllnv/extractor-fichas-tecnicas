"""Parámetros independientes de Hematología y coagulación para SIGIP.

Conserva la delimitación de «Valores teóricos», la detección de LOD y la
limpieza por posición de los membretes de insertos Roche.
"""
from __future__ import annotations
import re
from extraccion_compartida import SECCIONES_DOCUMENTO_MAESTRAS

FIELD_ALIASES_HEMATOLOGIA = {
    'Código': [],
    'Nombre LIS': [],
    'Laboratorio de procesamiento': [],
    'Recepción de muestras': [],
    'Procesamiento de muestras': [],
    'Plazo entrega resultados': ['tiempo de respuesta', 'plazo entrega resultados', 'plazo de entrega', 'tat', 'tiempo procesamiento'],
    'Preparación del paciente': ['preparacion paciente', 'preparación paciente', 'ayuno hematologia'],
    'Procedimiento de toma de muestras': ['Procedimiento', 'Procedimiento de toma de muestras', 'puncion venosa', 'anticoagulante edta', 'tubo citrato'],
    'Muestra requerida y recipiente': ['tipo de muestra', 'muestra requerida', 'sangre total', 'plasma citratado', 'tubo tapa morada', 'tubo tapa azul'],
    'Rotulación': ['Rotulación', 'Rotulacion'],
    'Estabilidad de la muestra': ['Estabilidad:'],
    'Condiciones de envío al Laboratorio': ['Condiciones de envío al Laboratorio', 'temperatura de transporte', 'envio temperatura ambiente', 'no congelar sangre total'],
    'Criterios de rechazo': ['Rechazo', 'Criterios de rechazo', 'muestra coagulada', 'muestra hemolisada', 'volumen insuficiente', 'relación anticoagulante'],
    'Método de procesamiento': ['Principio del test','metodo utilizado', 'método utilizado', 'metodo de procesamiento', 'metodologia'],
    'Test incluidos': ['test incluidos', 'pruebas incluidas', 'fórmula leucocitaria', 'indices hematimetricos'],
    'Valores de referencia': ['valores teóricos'],
    'Valor crítico': [],
    'Límite de detección': ['limite de detección:', 'límite de detección', 'rango de linealidad'],
    'Equipamiento utilizado': ['equipamiento utilizado', 'equipo utilizado', 'contador hematologico', 'coagulometro', 'sysmex', 'stago'],
    'Información clínica': ['caracteristicas', 'características'],
    'Referencias': ['referencias', 'bibliografia', 'fuentes'],
    'Actualizado por': [],
    'Fecha actualización': [],
    'Autorizado por': [],
}

def norm(s):
    import unicodedata
    s = str(s or '').strip().lower()
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    s = re.sub(r'\s*[:：]+\s*$', '', s)
    s = re.sub(r'\s+', ' ', s)
    return s



def _membrete_clinico_hematologia(pagina, numero_pagina):
    """Identifica por POSICIÓN las líneas repetidas de cabecera de una página.

    Se descartan únicamente en la extracción clínica de Hematología: las
    referencias bibliográficas abren de nuevo los bytes originales del PDF.
    Un encabezado solo se reconoce cuando parece un título de portada en la
    zona superior de una página posterior; los títulos de secciones científicas
    y el contenido inferior de tablas nunca se consideran membretes.
    """
    if numero_pagina <= 1:
        return set()
    alto = float(pagina.rect.height)
    ancho = float(pagina.rect.width)
    limite_superior = min(205.0, alto * 0.30)
    lineas = []
    for bloque in pagina.get_text("dict").get("blocks", []):
        if bloque.get("type") != 0:
            continue
        for linea in bloque.get("lines", []):
            spans = [x for x in linea.get("spans", []) if str(x.get("text", "")).strip()]
            if not spans:
                continue
            texto = "".join(x.get("text", "") for x in spans).strip()
            x0, y0, _, _ = linea.get("bbox", (ancho, alto, ancho, alto))
            if not texto or y0 > limite_superior:
                continue
            lineas.append((float(y0), float(x0), max(float(x.get("size", 0)) for x in spans), texto))
    lineas.sort(key=lambda dato: (dato[0], dato[1]))
    if not lineas:
        return set()

    # Códigos editoriales habituales (p. ej. ms_07153414190V5.0), no
    # identificadores analíticos ni resultados de laboratorio.
    patron_codigo = re.compile(r"(?i)^(?:ms[_-]?\d{7,}[a-z0-9._-]*|\d{9,}v\d+(?:\.\d+)+)$")
    codigos = [(y, x, texto) for y, x, _, texto in lineas if patron_codigo.fullmatch(texto)]
    descartadas = {texto for _, _, texto in codigos}
    # La tipografía grande ayuda a distinguir la cabecera del examen de
    # encabezados técnicos válidos como «Límites e intervalos».
    titulos_seccion = {norm(t) for t in SECCIONES_DOCUMENTO_MAESTRAS}
    titulos = [(y, x, texto) for y, x, size, texto in lineas
               if (size >= 17 and x < ancho * 0.65 and 3 <= len(texto) <= 90
                   and norm(texto) not in titulos_seccion
                   and not patron_codigo.fullmatch(texto)
                   and not re.match(r"(?i)^(?:cobas[®™]?|roche diagnostics)", texto))]
    if not titulos:
        return descartadas
    # Evita suprimir el título válido de una sección si no hay un membrete
    # próximo o un título inequívocamente destacado.
    for y, x, titulo in titulos:
        cerca_codigo = any(0 <= y - yc <= 75 for yc, _, _ in codigos)
        if not cerca_codigo and not (y <= min(125, alto * 0.18) and len(titulo) <= 55):
            continue
        descartadas.add(titulo)
        # Los subtítulos ingleses inmediatos («Prothrombin Time») son parte
        # del membrete, pero no una tabla ni otro encabezado técnico.
        for y2, x2, size2, texto2 in lineas:
            if (y < y2 <= y + 37 and abs(x2 - x) < 75
                    and 3 <= len(texto2) <= 75 and size2 <= 16
                    and norm(texto2) not in titulos_seccion
                    and not re.search(r"[:=|\d]|°|µ|μ|%", texto2)):
                descartadas.add(texto2)
        break
    return descartadas


def _limpiar_membrete_ocr_hematologia(texto, numero_pagina):
    """Respaldo prudente para OCR sin coordenadas: requiere un código ms_."""
    if numero_pagina <= 1:
        return texto
    lineas = str(texto).splitlines()
    codigo = re.compile(r"(?i)^ms[_-]?\d{7,}[a-z0-9._-]*$")
    for i, linea in enumerate(lineas[:9]):
        if not codigo.fullmatch(linea.strip()):
            continue
        lineas[i] = ""
        # La portada abreviada y su subtítulo siguen al código en OCR.
        for j in range(i+1, min(i+3, len(lineas))):
            frase = lineas[j].strip()
            if (frase and len(frase) < 70 and not re.search(r"[:=|\d]|°|µ|μ", frase)
                    and norm(frase) not in {norm(t) for t in SECCIONES_DOCUMENTO_MAESTRAS}):
                lineas[j] = ""
            else:
                break
        break
    return "\n".join(lineas)


def _limpiar_fallback_valores_teoricos(seccion, examen_activo=None,
                                       es_linea_basura_o_encabezado=None,
                                       quitar_citas_superindices=None):
    """Conserva todo el contenido útil y descarta encabezados/pies de páginas.

    Actúa solo en el texto de «Valores teóricos» y nunca sobre otros campos.
    No elimina unidades científicas ni expresiones matemáticas.
    """
    if es_linea_basura_o_encabezado is None:
        es_linea_basura_o_encabezado = lambda *_: False
    if quitar_citas_superindices is None:
        quitar_citas_superindices = lambda texto: texto
    descartes = (
        r"p[aá]gina\s*[:.]?\s*\d{1,3}(?:\s*(?:de|/)\s*\d{1,3})?",
        r"\d{1,3}\s*(?:de|/)\s*\d{1,3}",
        r"(?:c[oó]digo|cod\.?\s*caract\.?|versi[oó]n|vigencia|fecha)\s*[:：].*",
        r"(?:manual\s+de\s+toma\s+de\s+muestras|laboratorio\s+cl[ií]nico\s+del\s+centro\s+de\s+referencia).{0,120}",
        r"cl[ií]nico\s+manual\s+del\s+de\s+centro.*",
        r"pe[nñ]alol[eé]n\s+cordillera\s+oriente.*",
        r"(?:roche diagnostics|cobas[®]?|www\.\S+|https?://\S+)",
        r"(?:[—–_\-=]{3,}|\|[\s\|]+)",
    )
    salida = []
    lineas_originales = str(seccion).replace("\r", "").split("\n")
    for pos, linea in enumerate(lineas_originales):
        limpia = re.sub(r"[ \t\u00a0]+", " ", linea).strip()
        if not limpia:
            if salida and salida[-1] != "":
                salida.append("")
            continue
        if es_linea_basura_o_encabezado(limpia, examen_activo):
            continue
        if any(re.fullmatch(patron, limpia, re.I) for patron in descartes):
            continue
        # Las cifras aisladas pueden ser valores clínicos. Se eliminan como
        # número de página solo al acompañar a un membrete reconocible.
        if re.fullmatch(r"\d{1,3}", limpia):
            vecinos = " ".join(lineas_originales[max(0, pos-2):pos+4]).casefold()
            if re.search(r"\b(?:c[oó]digo|cod\.?\s*caract|p[aá]gina\s*[:：]|vigencia\s*[:：])", vecinos):
                continue
        # Citas entre palabras o tras puntuación, incluso si el PDF aplana
        # los superíndices a dígitos normales (p. ej., «).29» o «texto²⁹»).
        limpia = quitar_citas_superindices(limpia)
        salida.append(limpia)
    while salida and not salida[-1]:
        salida.pop()
    # Unir líneas físicas de un mismo párrafo; mantener separación entre párrafos.
    parrafos = []
    actual = []
    for linea in salida + [""]:
        if not linea:
            if actual:
                parrafos.append(" ".join(actual).strip())
                actual = []
        else:
            actual.append(linea)
    return "\n\n".join(parrafos).strip()


def extraer_valores_teoricos_hematologia(texto,
                                          es_linea_basura_o_encabezado=None,
                                          quitar_citas_superindices=None):
    """Prioriza cifras o intervalos en mg/dL; si faltan, copia la sección completa.

    El contenido debe estar delimitado por «Valores teóricos» y el siguiente
    encabezado comprobable. No se copia el resto del PDF sin límite identificado.
    """
    if not texto:
        return ""
    # Translación 1:1 para conservar exactamente los índices del texto original.
    tabla = str.maketrans("áéíóúÁÉÍÓÚ", "aeiouAEIOU")
    original = str(texto)
    normalizado = original.translate(tabla)
    inicio = re.search(r"\bvalores\s+teoricos\b\s*[:：]?", normalizado, re.I)
    if not inicio:
        return ""
    resto = normalizado[inicio.end():]
    limites = []
    # Encabezado que sigue habitualmente a «Valores teóricos».
    fin_principal = re.search(
        r"\bdatos\s+especificos\s+de\s+funcionamiento\s+del\s+test\b",
        resto, re.I)
    if fin_principal:
        limites.append(fin_principal.start())
    # Si otro encabezado maestro aparece antes, no incluirlo ni incluir su cuerpo.
    for encabezado in SECCIONES_DOCUMENTO_MAESTRAS:
        encabezado_norm = encabezado.translate(tabla)
        if encabezado_norm.casefold() in ("valores teoricos", "valores teorico"):
            continue
        partes = [re.escape(x) for x in encabezado_norm.split()]
        patron = r"(?m)^\s*" + r"\s+".join(partes) + r"\b(?:\s*[:：])?\s*(?=\n|$)"
        for titulo in re.finditer(patron, resto, re.I):
            limites.append(titulo.start())
    if not limites:
        return ""
    seccion = original[inicio.end():inicio.end() + min(limites)]
    numero = r"\d+(?:[.,]\d+)?"
    patron = re.compile(
        rf"(?<![\w.,])(?:[<>≤≥]\s*)?{numero}"
        rf"(?:\s*(?:[-‐‑‒–—―−﹣－]|\ba\b|\bhasta\b)\s*{numero})?"
        r"\s*mg\s*/\s*d[lL]\b", re.I
    )
    valores = []
    vistos = set()
    for coincidencia in patron.finditer(seccion):
        valor = re.sub(r"\s+", " ", coincidencia.group()).strip()
        clave = valor.casefold()
        if clave not in vistos:
            vistos.add(clave)
            valores.append(valor)
    if valores:
        return "\n".join(valores)
    return _limpiar_fallback_valores_teoricos(
        seccion,
        es_linea_basura_o_encabezado=es_linea_basura_o_encabezado,
        quitar_citas_superindices=quitar_citas_superindices)


def extraer_limite_deteccion_hematologia(texto):
    """Extrae el valor explícito solo del apartado «Límites e intervalos».

    Los insertos Roche pueden expresar la unidad como «µg de UEF/mL» o
    «UEF/mL», y separar la etiqueta, el signo igual y el valor en líneas
    distintas. Nunca se obtiene el dato de linealidad, cuantificación u otras
    secciones del PDF.
    """
    if not texto:
        return ""
    texto = str(texto).replace("\r\n", "\n").replace("\r", "\n")
    lineas = texto.split("\n")
    titulo = re.compile(r"^l[ií]mites\s+e\s+intervalos\s*[:：]?\s*$", re.I)
    etiqueta = r"l[ií]mite\s+de\s+detecci[oó]n"
    numero = r"(?:[<>≤≥≈]\s*)?\d+(?:[.,]\d+)?"
    unidades_basicas = r"(?:UEF|UI|IU|mIU|mU|U|ng|pg|µg|μg|ug|mcg|mg|g|copias)"
    unidad_simple = rf"{unidades_basicas}\s*/\s*(?:mL|dL|L)"
    unidad_compuesta = rf"(?:µg|μg|ug|mcg|ng|pg|mg|g)\s+de\s+{unidad_simple}"
    patron = re.compile(
        rf"{etiqueta}\s*[=:：]\s*(?P<valor>{numero}\s*(?:{unidad_compuesta}|{unidad_simple}))\b",
        re.I,
    )
    # Los títulos de las subsecciones «Intervalo de medición» y «Límites
    # inferiores de medición» pertenecen a este apartado; no lo cierran.
    titulos_que_cierran = {
        norm(encabezado) for encabezado in SECCIONES_DOCUMENTO_MAESTRAS
        if norm(encabezado) != norm("Límites e intervalos")
    }
    titulos_que_cierran.update({
        "valores esperados", "referencias", "especificidad", "interferencias",
        "exactitud", "repetibilidad", "imprecision", "rendimiento analitico",
        "rendimiento del test", "correlacion", "interpretacion de resultados",
        "precision", "valores teoricos", "caracteristicas", "uso previsto",
        "control de calidad", "comparacion de metodos", "referencias bibliograficas",
    })
    for i, linea in enumerate(lineas):
        if not titulo.fullmatch(linea.strip()):
            continue
        seccion = []
        # Las medidas pertenecen a la misma sección; un título de otra sección
        # cierra la búsqueda. El límite también evita recorrer todo el PDF.
        for siguiente in lineas[i + 1: i + 65]:
            if norm(siguiente) in titulos_que_cierran:
                break
            seccion.append(siguiente)
            if sum(len(x) for x in seccion) > 4500:
                break
        coincidencia = patron.search("\n".join(seccion))
        if coincidencia:
            return re.sub(r"\s+", " ", coincidencia.group("valor")).strip()
    return ""


def es_alias_hematologia(field_aliases):
    return field_aliases is FIELD_ALIASES_HEMATOLOGIA or (
        isinstance(field_aliases, dict)
        and field_aliases.get("Valores de referencia") == FIELD_ALIASES_HEMATOLOGIA["Valores de referencia"]
    )
