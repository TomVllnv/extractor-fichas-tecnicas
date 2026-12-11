"""Extracción conservadora de cuatro campos en metódicas de Bioquímica.

No altera otras áreas ni los campos manuales. Solo devuelve datos respaldados
por encabezados y valores explícitos del documento; no infiere resultados.
"""

from __future__ import annotations

import re
import unicodedata


def _norm(valor: str) -> str:
    normalizado = unicodedata.normalize("NFD", str(valor or "").lower())
    return re.sub(r"\s+", " ", "".join(c for c in normalizado if unicodedata.category(c) != "Mn")).strip()


def _lineas(texto: str) -> list[str]:
    return [re.sub(r"[\t\u00a0\u202f]+", " ", x).strip()
            for x in str(texto or "").replace("\r", "").split("\n")]


_DURACION = re.compile(
    r"(?<!\w)(?:(?:[><≤≥]\s*)?\d+(?:[.,]\d+)?\s*"
    r"(?:minutos?|min\b|horas?|h\b|d[ií]as?|semanas?|meses?|a[nñ]os?)|"
    r"indefinidamente)\b", re.I)
_TEMPERATURA = re.compile(
    r"[-+−]?\s*\d+(?:[.,]\d+)?\s*\)?\s*[°º]\s*C\b|"
    r"\b(?:temperatura\s+ambiente|refrigerad[oa]s?|congelad[oa]s?)\b", re.I)

_MUESTRA = re.compile(
    r"^(?:suero|plasma|lcr|orina|sangre\s+total|sangre|l[ií]quido\s+cefalorraqu[ií]deo)"
    r"(?:\s*[,;/y]\s*(?:suero|plasma|lcr|orina|sangre\s+total|sangre))?\s*:?$", re.I)
_CITA = r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+"


def _titulo_estabilidad(linea: str) -> tuple[bool, str]:
    # «Conservación y estabilidad» suele nombrar la vida útil del reactivo:
    # nunca se asume que describe la muestra del paciente.
    m = re.match(
        r"^\s*(?:estabilidad(?:\s+de\s+(?:la\s+)?(?:muestra|muestras|suero|plasma))?)"
        r"\s*(?:[:：]\s*|\s+)?(.*)$", linea, re.I)
    if not m:
        return False, ""
    resto = m.group(1).strip()
    if re.fullmatch(rf"(?:{_CITA}|\d{{1,2}})", resto):
        # «Estabilidad:19» es una cita; «Estabilidad: 3 días» NO lo es.
        resto = ""
    else:
        resto = re.sub(rf"^{_CITA}\s*", "", resto)
        # PDF con cita aplanada seguida de la verdadera duración: «19 7 días».
        resto = re.sub(r"^\d{1,2}\s+(?=\d+(?:[.,]\d+)?\s*(?:d[ií]as?|meses?|semanas?|horas?|a[nñ]os?))", "", resto, flags=re.I)
    return (not resto or bool(_DURACION.search(resto)) or bool(_TEMPERATURA.search(resto))), resto


def _condicion_estabilidad(linea: str) -> str:
    linea = re.sub(rf"{_CITA}$", "", linea.strip())
    # Una referencia plana inmediatamente después de °C suele ser cita,
    # no parte del valor. No se modifica ±5 °C dentro de paréntesis.
    linea = re.sub(r"([°º]\s*C)\s*(?<!\s)\d{1,2}$", r"\1", linea, flags=re.I)
    if not (_DURACION.search(linea) and _TEMPERATURA.search(linea)):
        return ""
    # Solo líneas de condiciones, no párrafos sobre manipulación o reactivos.
    if len(linea) > 155 or re.search(r"\b(?:reactivos?|calibradores?|controles?\s+de\s+calidad)\b", linea, re.I):
        return ""
    return re.sub(r"\s+", " ", linea).strip(" .;:")


def extraer_estabilidad(texto: str) -> str:
    lineas = _lineas(texto)
    grupos: list[tuple[str, list[str]]] = []
    for i, linea in enumerate(lineas):
        es_titulo, resto = _titulo_estabilidad(linea)
        if not es_titulo:
            continue
        # Encabezados de reactivos aislados se rechazan explícitamente.
        contexto = " ".join(lineas[max(0, i - 5):i]).lower()
        if re.search(r"(?:estabilidad|conservaci[oó]n)\s+de\s+(?:reactiv|calibrador|control)", linea, re.I):
            continue
        if "reactivos" in contexto and not re.search(r"\b(?:muestras?|suero|plasma|lcr|orina)\b", contexto):
            continue
        grupo = lineas[i - 1].rstrip(":") if i > 0 and _MUESTRA.fullmatch(lineas[i - 1]) else ""
        encontrados = []
        candidatos = [resto] if resto else []
        candidatos.extend(lineas[i + 1:i + 21])
        for j, candidato in enumerate(candidatos):
            if not candidato:
                continue
            if j and _titulo_estabilidad(candidato)[0]:
                break
            if _MUESTRA.fullmatch(candidato):
                break
            valor = _condicion_estabilidad(candidato)
            if not valor and j + 1 < len(candidatos) and len(candidato) < 55:
                valor = _condicion_estabilidad(candidato + " " + candidatos[j + 1])
            if valor:
                if valor not in encontrados:
                    encontrados.append(valor)
                continue
            if encontrados or j > 1:
                break
            # No continuar por secciones desconocidas o párrafos de otro campo.
            if len(candidato) > 80 or re.match(r"^(?:\w+\s+){0,3}\w+\s*:$", candidato):
                break
        if encontrados:
            grupos.append((grupo, encontrados))

    if not grupos:
        return ""
    # Mantener grupos de distintas matrices separados; dentro de un mismo
    # grupo se descartan solo repeticiones exactas.
    salida = []
    vistos = set()
    tiene_grupos = len(grupos) > 1 and any(nombre for nombre, _ in grupos)
    for grupo, valores in grupos:
        claves = (grupo.lower(), tuple(valores))
        if claves in vistos:
            continue
        vistos.add(claves)
        if grupo and tiene_grupos:
            salida.append(grupo + ":\n" + "\n".join(valores))
        else:
            salida.append("\n".join(valores))
    return "\n".join(salida)


_UNIDAD = (r"(?:[µμu]?[gmol]{1,4}|[npµμu]?g|mIU|IU|UI|mU|U|"
           r"mmol|pmol|nmol|µmol|μmol|mEq|copias|ng|pg|mg|g|%|"
           r"segundos?|seg\.?|s)(?:\s*/\s*(?:mL|dL|L|µL|ul|g|ml|l))?")
_NUMERO = r"[<>≤≥≈]?\s*\d+(?:[.,]\d+)?"
_RANGO = rf"{_NUMERO}(?:\s*(?:[-‐‑‒–—−]|\ba\b|\bhasta\b)\s*{_NUMERO})?"
_MEDIDA = re.compile(rf"^\s*({_RANGO}\s*{_UNIDAD})(?:\s*\(\s*({_RANGO}\s*{_UNIDAD})\s*\))?", re.I)


def _extraer_medida(cadena: str) -> str:
    m = _MEDIDA.match(cadena)
    if not m:
        return ""
    return re.sub(r"\s+", " ", m.group(0)).strip()


def extraer_limite_deteccion(texto: str) -> str:
    lineas = _lineas(texto)
    patron = re.compile(r"^(?:l[ií]mite\s+de\s+detecci[oó]n|LOD)\s*(?:(?:=|[:：])\s*(.*))?$", re.I)
    for i, linea in enumerate(lineas):
        m = patron.fullmatch(linea)
        if not m:
            continue
        valores = [m.group(1) or ""]
        valores.extend(lineas[i + 1:i + 3])
        for item in valores:
            medida = _extraer_medida(item.lstrip("= :："))
            if medida:
                return medida
    return ""


_METODO_TITULO = re.compile(
    r"^(?:principio\s+(?:de\s+la\s+prueba|del\s+(?:ensayo|test|m[eé]todo))|"
    r"m[eé]todo\s+(?:de\s+procesamiento|anal[ií]tico|utilizado)|"
    r"metodolog[ií]a|fundamento(?:\s+del\s+(?:ensayo|m[eé]todo))?|"
    r"t[eé]cnica\s+anal[ií]tica)\s*(?:[:：]\s*(.*))?$", re.I)
_PATRON_TECNICA = re.compile(
    r"\b(?:ensayo|m[eé]todo|t[eé]cnica|inmunoturbidim[eé]tric|turbidim[eé]tric|"
    r"espectrofotom[eé]tric|espectrofotometr[ií]a|fotom[eé]tric|enzim[aá]tic|electroquimiolumin|"
    r"quimiolumin|colorim[eé]tric|colorimetr[ií]a|potenciom[eé]tric|nefelom[eé]tric|nefelometr[ií]a|"
    r"cromatograf|electrodo\s+selectivo|aglutinaci[oó]n|fluorim[eé]tric|"
    r"inmunoensayo|ECLIA|ELISA|ISE)\b", re.I)


def extraer_metodo(texto: str) -> str:
    lineas = _lineas(texto)
    for i, linea in enumerate(lineas):
        m = _METODO_TITULO.fullmatch(linea)
        if not m:
            continue
        candidatos = [m.group(1) or ""] + lineas[i + 1:i + 5]
        for candidato in candidatos:
            if not candidato or re.fullmatch(r"(?:referencia|ref\.?|bibliograf[ií]a)\s*\d+", candidato, re.I):
                continue
            if _PATRON_TECNICA.search(candidato) and len(candidato) <= 160:
                return re.sub(r"\s+", " ", candidato).strip(" .;:")
            # No cruzar a una sección distinta si no se encuentra el método.
            if re.match(r"^(?:reactivos|calibraci[oó]n|control\s+de\s+calidad)\s*$", candidato, re.I):
                break
    return ""


_VALORES_TITULO = re.compile(
    r"^(?:valores?\s+te[oó]ricos?|valores?\s+de\s+referencia|"
    r"intervalos?\s+de\s+referencia|rangos?\s+de\s+referencia|"
    r"valores?\s+normales)\s*(?:[:：]\s*(.*))?$", re.I)
_FIN_VALORES = re.compile(
    r"^(?:datos\s+espec[ií]ficos\s+del\s+funcionamiento|precisi[oó]n|"
    r"comparaci[oó]n\s+de\s+m[eé]todos|l[ií]mites\s+e\s+intervalos|"
    r"control\s+de\s+calidad|calibraci[oó]n|referencias?\s+bibliogr[aá]ficas?|"
    r"limitaciones\s+e\s+interferencias|informaci[oó]n\s+adicional)\b", re.I)
_ETIQUETA_POBLACION = re.compile(
    r"^(?:hombres?|mujeres?|varones?|ni[nñ]os?|ni[nñ]as?|adultos?|"
    r"reci[eé]n\s+nacidos|neonatos?|embarazadas?|lactantes?|pedi[aá]tricos?)\b", re.I)


def extraer_valores_referencia(texto: str) -> str:
    lineas = _lineas(texto)
    grupos = []
    for i, linea in enumerate(lineas):
        m = _VALORES_TITULO.fullmatch(linea)
        if not m:
            continue
        seccion = ([m.group(1)] if m.group(1) else [])
        for item in lineas[i + 1:i + 100]:
            if _FIN_VALORES.match(item) or _VALORES_TITULO.fullmatch(item):
                break
            seccion.append(item)
        resultado = []
        etiqueta = ""
        unidad_contextual = ""
        for item in seccion:
            if not item:
                continue
            if re.fullmatch(r"(?:referencia|ref\.?)\s*\d+", item, re.I):
                continue
            if re.fullmatch(rf"{_UNIDAD}", item, re.I):
                unidad_contextual = item
                continue
            # «Hombres (20-60 años)» puede estar en una celda diferente del rango.
            if _ETIQUETA_POBLACION.match(item):
                medida_integrada = None
                for inicio_numero in re.finditer(r"(?<!\w)\d+(?:[.,]\d+)?", item):
                    medida_integrada = _extraer_medida(item[inicio_numero.start():])
                    if medida_integrada:
                        etiqueta = item[:inicio_numero.start()].strip(" :")
                        break
                if medida_integrada:
                    fila = (etiqueta + ": " if etiqueta else "") + medida_integrada
                    if fila not in resultado:
                        resultado.append(fila)
                    etiqueta = ""
                    continue
                etiqueta = item.strip(" :")
                continue
            medida = _extraer_medida(item)
            # Aceptar «Hombres (20–60 años) 30–400 µg/l» en una sola fila.
            if not medida and _ETIQUETA_POBLACION.match(item):
                for empieza in re.finditer(r"(?<!\w)\d+(?:[.,]\d+)?", item):
                    medida = _extraer_medida(item[empieza.start():])
                    if medida:
                        etiqueta = item[:empieza.start()].strip(" :")
                        break
            if not medida and unidad_contextual and re.fullmatch(_RANGO, item):
                medida = item + " " + unidad_contextual
            if medida:
                fila = (etiqueta + ": " if etiqueta else "") + medida
                if fila not in resultado:
                    resultado.append(fila)
                etiqueta = ""
        if resultado:
            grupos.extend(x for x in resultado if x not in grupos)
            break
    return "\n".join(grupos)


def extraer_campos_bioquimica(texto: str) -> dict[str, str]:
    """Devuelve los cuatro campos técnicos y «Características» como clínica."""
    clinica = extraer_informacion_clinica(texto)
    texto = limpiar_membretes_bioquimica(texto)
    extractores = {
        "Estabilidad de la muestra": extraer_estabilidad,
        "Límite de detección": extraer_limite_deteccion,
        "Método de procesamiento": extraer_metodo,
        "Valores de referencia": extraer_valores_referencia,
    }
    resultados = {"Información clínica": clinica} if clinica else {}
    for campo, funcion in extractores.items():
        valor = funcion(texto)
        if valor:
            resultados[campo] = valor
    return resultados


# BIO-05: delimitación de «Características» y eliminación de membretes.
# Los mismos patrones se aplican al texto digital y al reconocido por lectura óptica.
_CABECERA_VERSION = re.compile(
    r"^\s*\d{9,}(?:[Vv]\s*\d+(?:[.,]\d+)*)?\s*"
    r"(?:espa[nñ]ol|english|portugu[eê]s|fran[cç]ais)\s*$", re.I)
_PIE_PAGINA = re.compile(
    r"^\s*(?:p[aá]gina\s*)?\d{1,3}\s*(?:/|de)\s*\d{1,3}\s*$", re.I)
_PIE_VERSION = re.compile(
    r"^\s*(?:20\d{2}[-/]\d{1,2}|\d{1,2}[-/]20\d{2})\s*,?\s*"
    r"[Vv](?:ersi[oó]n)?\s*\d+(?:[.,]\d+)*\s*$", re.I)
_TITULOS_FIN_CARACTERISTICAS = re.compile(
    r"^(?:uso\s+previsto|principio\s+(?:de\s+la\s+prueba|del\s+(?:test|ensayo|m[eé]todo))|"
    r"m[eé]todo\s+(?:de\s+procesamiento|anal[ií]tico)|metodolog[ií]a|"
    r"reactivos?|material\s+(?:suministrado|requerido)|"
    r"medidas\s+de\s+precauci[oó]n|advertencias?|"
    r"recogida\s+y\s+preparaci[oó]n\s+de\s+(?:las\s+)?muestras|"
    r"obtenci[oó]n\s+y\s+preparaci[oó]n\s+de\s+(?:las\s+)?muestras|"
    r"conservaci[oó]n\s+y\s+estabilidad|calibraci[oó]n|"
    r"control\s+de\s+calidad|ejecuci[oó]n\s+de\s+la\s+prueba|"
    r"l[ií]mites\s+e\s+intervalos|valores\s+te[oó]ricos|"
    r"valores\s+de\s+referencia|limitaciones\s+e\s+interferencias|"
    r"datos\s+espec[ií]ficos\s+del\s+funcionamiento|"
    r"informaci[oó]n\s+adicional|referencias?\s+bibliogr[aá]ficas?|"
    r"registro\s+de\s+cambios)\s*:?\s*$", re.I)


def limpiar_membretes_bioquimica(texto: str) -> str:
    """Quita cabeceras/pies identificables sin borrar resultados clínicos.

    No elimina arbitrariamente títulos o líneas repetidas: solo descarta la
    secuencia encabezado de versión + código de ensayo + nombre comercial,
    los pies de paginación y las marcas tipográficas aisladas. El texto del
    ensayo que aparezca en el cuerpo queda intacto.
    """
    lineas = str(texto or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    salida: list[str] = []
    # Si la lectura óptica no reconoció el código de versión, una cabecera
    # repetida con código abreviado + nombre comercial sigue siendo detectable.
    pares_cabecera: dict[tuple[str, str], int] = {}
    for n in range(len(lineas) - 1):
        codigo = lineas[n].strip()
        titulo = lineas[n + 1].strip()
        if (re.fullmatch(r"[A-Z]{2,8}\d{1,5}", codigo)
                and re.match(r"^(?:Tina[\-‑ ]quant|cobas\s+\S+|Elecsys\b)", titulo, re.I)):
            clave = (codigo, titulo)
            pares_cabecera[clave] = pares_cabecera.get(clave, 0) + 1
    i = 0
    while i < len(lineas):
        linea = lineas[i].strip()
        if (i + 1 < len(lineas) and
                pares_cabecera.get((linea, lineas[i + 1].strip()), 0) >= 2):
            i += 2
            continue
        if _CABECERA_VERSION.fullmatch(linea):
            i += 1
            # Los siguientes renglones del mismo membrete son el código corto
            # del ensayo y su nombre comercial. Solo se eliminan juntos.
            if i < len(lineas) and re.fullmatch(r"[A-Z]{2,8}\d{1,5}", lineas[i].strip()):
                i += 1
                if i < len(lineas) and re.match(
                    r"^(?:Tina[\-‑ ]quant|cobas\s+\S+|Elecsys\b)", lineas[i].strip(), re.I
                ):
                    i += 1
            continue
        if (_PIE_PAGINA.fullmatch(linea) or _PIE_VERSION.fullmatch(linea)
                or linea.casefold() in {"cobas®", "roche diagnostics"}):
            i += 1
            continue
        salida.append(lineas[i])
        i += 1
    return "\n".join(salida)


# BIO-05: lectura independiente de la seccion clinica.
_SUP_DIGITOS = '⁰¹²³⁴⁵⁶⁷⁸⁹'
_SUP_TRAD = str.maketrans('0123456789', _SUP_DIGITOS)
_CITA_TITULO = rf'(?:[{_SUP_DIGITOS}]+|\d{{1,3}}|\[\s*\d{{1,3}}(?:\s*[,;–-]\s*\d{{1,3}})*\s*\])'
_CITAS_TITULO = rf'(?:\s*{_CITA_TITULO}(?:\s*[,;–-]\s*{_CITA_TITULO})*)?'
_INICIO_CLINICO = re.compile(rf'^caracter[ií]sticas{_CITAS_TITULO}\s*(?:[:：]\s*(.*))?$', re.I)
_FIN_CLINICO = re.compile(
    r'^(?:uso previsto|indicaciones de uso|fundamento(?: de la prueba)?|'
    r'principio(?: de la prueba| de la reacci[oó]n| del (?:test|ensayo|m[eé]todo)| de ensayo)?|'
    r'm[eé]todo(?: de procesamiento| anal[ií]tico)?|metodolog[ií]a|t[eé]cnica anal[ií]tica|'
    r'reactivos?(?:\s*[-–:]\s*soluciones de trabajo)?|soluciones de trabajo|'
    r'preparaci[oó]n de (?:los )?reactivos|material(?:es)? (?:suministrados?|requeridos?)(?:\s*\(no suministrados?\))?|'
    r'medidas de precauci[oó]n(?: y advertencias)?|precauciones(?: y advertencias)?|advertencias?|'
    r'(?:recogida|recolecci[oó]n|obtenci[oó]n|toma) y preparaci[oó]n de (?:las? )?muestras?|'
    r'tipo de muestra|muestras?|muestra requerida y recipiente|preparaci[oó]n (?:de la muestra|del paciente)|'
    r'conservaci[oó]n y estabilidad(?: de (?:los reactivos|la muestra))?|estabilidad(?: de la muestra)?|'
    r'calibraci[oó]n|control de calidad|(?:ejecuci[oó]n|realizaci[oó]n) (?:de la prueba|del (?:test|ensayo))|'
    r'c[aá]lculo(?: de (?:los )?resultados)?|interpretaci[oó]n de resultados|'
    r'l[ií]mites e intervalos|l[ií]mites? de detecci[oó]n|intervalo de medici[oó]n|'
    r'valores (?:te[oó]ricos|de referencia|normales)|intervalos? de referencia|'
    r'limitaciones(?: (?:e|y) interferencias| del an[aá]lisis(?:\s*[-–:]\s*interferencias)?)?|'
    r'datos espec[ií]ficos (?:del|de) funcionamiento|caracter[ií]sticas (?:de funcionamiento|anal[ií]ticas)|'
    r'precisi[oó]n|informaci[oó]n adicional|referencias?(?: bibliogr[aá]ficas?)?|bibliograf[ií]a|'
    r's[ií]mbolos|registro de cambios|historial de cambios)'
    + _CITAS_TITULO + r'\s*(?::.*)?$', re.I)
_VINETA_CLINICA = re.compile(r'^(?:[•●▪◦∙‣–—-]\s*|(?:\d{1,3}|[a-zA-Z])[.)]\s+)')
_CODIGO_EDITORIAL_CLINICA = re.compile(
    r'(?i)^(?:ms[_-]?\d{7,}[a-z0-9._-]*|\d{9,}(?:\s*[Vv]\s*\d+(?:[.,]\d+)*)?(?:\s+(?:espa[nñ]ol|english))?)$')
_MARCA_EDITORIAL_CLINICA = re.compile(
    r'(?i)^(?:espa[nñ]ol|english|roche diagnostics(?:\s+[\w.-]+)?|cobas[®™]?|'
    r'(?:p[aá]gina|page)\s*\d+(?:\s*(?:de|/|of)\s*\d+)?|'
    r'\d{1,3}\s*(?:de|/)\s*\d{1,3}|(?:20\d{2}[-/]\d{1,2}|\d{1,2}[-/]20\d{2})\s*,?\s*[Vv](?:ersi[oó]n)?\s*\d+(?:[.,]\d+)*(?:\s+espa[nñ]ol)?)$')


def limpiar_citas_clinicas(texto: str) -> str:
    """Retira citas tipograficas, no exponentes, cargas, formulas ni cifras sueltas."""
    s = str(texto or '')
    def quitar(m):
        antes = m.string[:m.start()]
        despues = m.string[m.end():]
        # Una carga ionica termina en signo elevado (Ca²⁺); una potencia
        # empieza en base numerica o unidad inequívoca (10⁶, cm³).
        if despues.startswith(('⁺', '⁻')) or antes.endswith(('^', '⁺', '⁻')):
            return m.group(0)
        if re.search(r'(?<![\w])(?:cm|mm|dm|km|m|µm|μm|nm|x|y|z|s|L|l)$', antes):
            return m.group(0)
        if re.search(r'(?<![A-Za-zÁÉÍÓÚáéíóú0-9])\d+(?:[.,]\d+)?$', antes):
            return m.group(0)
        return ''
    s = re.sub(rf'[{_SUP_DIGITOS}]+(?:[ \t]*[,;–-][ \t]*[{_SUP_DIGITOS}]+)*', quitar, s)
    # Referencias aplanadas inequívocas por posicion junto a la puntuacion.
    s = re.sub(r'\[\s*\d{1,3}(?:\s*[,;–-]\s*\d{1,3})*\s*\]', '', s)
    s = re.sub(r'(?<=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ)\]])\.\d{1,3}(?:[,–-]\d{1,3})*(?=\s|$)', '.', s)
    s = re.sub(r'(?<=[.)]) +\d{1,2}(?:\s*[,;]\s*\d{1,2})*[ \t]*$', '', s, flags=re.M)
    # No inferir que un numero al final de un nombre de analito es una cita.
    s = re.sub(r'[ \t]+([.,;:])', r'\1', s)
    s = re.sub(r'(?m)^[ \t]*[,;][ \t]*(?=[A-Za-zÁÉÍÓÚÑáéíóúñ])', '', s)
    return s.strip()


def _inicio_clinico(linea):
    return _INICIO_CLINICO.fullmatch(linea.strip())


def _fin_clinico(linea):
    return bool(_FIN_CLINICO.fullmatch(linea.strip()) or
                _TITULOS_FIN_CARACTERISTICAS.fullmatch(linea.strip()))


def _limpiar_clinica_lineas(texto):
    # Mantener el limpiador existente y añadir solamente reglas de metadatos
    # editoriales a este campo; no cambiar BIO-01 a BIO-04.
    lineas = limpiar_membretes_bioquimica(texto).splitlines()
    salida = []
    for linea in lineas:
        s = linea.strip()
        if (_CODIGO_EDITORIAL_CLINICA.fullmatch(s) or _MARCA_EDITORIAL_CLINICA.fullmatch(s)
                or re.fullmatch(r'(?:referencia|ref\.)\s*\d{1,3}', s, re.I)
                or re.fullmatch(r'https?://\S+|www\.\S+', s, re.I)):
            continue
        salida.append(linea)
    return salida


def extraer_informacion_clinica(texto: str) -> str:
    """Solo el contenido de Caracteristicas, sin sustituir por otros apartados."""
    lineas = _limpiar_clinica_lineas(texto)
    for idx, linea in enumerate(lineas):
        inicio = _inicio_clinico(linea)
        if not inicio:
            continue
        contenido = [inicio.group(1)] if inicio.group(1) else []
        for siguiente in lineas[idx+1:]:
            s = siguiente.strip()
            if _fin_clinico(s) or _inicio_clinico(s):
                break
            if s and re.fullmatch(rf'[{_SUP_DIGITOS}]+(?:\s*[,;–-]\s*[{_SUP_DIGITOS}]+)*', s):
                continue
            contenido.append(s)
        # Unir solamente renglones de continuacion; conservar listas, blancos
        # y parrafos separados por el lector geometrico.
        parrafos = []
        for fragmento in contenido:
            fragmento = limpiar_citas_clinicas(fragmento)
            if not fragmento:
                if parrafos and parrafos[-1]:
                    parrafos.append('')
                continue
            if (not parrafos or not parrafos[-1] or _VINETA_CLINICA.match(fragmento)
                    or (re.search(r'[.!?]$', parrafos[-1]) and re.match(r'^[A-ZÁÉÍÓÚÜÑ]', fragmento))):
                parrafos.append(fragmento)
            elif re.fullmatch(r'[•●▪◦∙‣–—-]', parrafos[-1]):
                parrafos[-1] += ' ' + fragmento
            else:
                parrafos[-1] += ' ' + fragmento
        resultado = '\n'.join(parrafos).strip()
        if resultado and re.search(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]', resultado):
            return resultado
    return ''


def _lineas_clinicas_pdf(pagina):
    import fitz
    registros = []
    for b in pagina.get_text('dict').get('blocks', []):
        for l in b.get('lines', []):
            spans = [s for s in l.get('spans', []) if s.get('text', '').strip()]
            if not spans:
                continue
            piezas = []
            for s in spans:
                t = s['text']
                if s.get('flags', 0) & fitz.TEXT_FONT_SUPERSCRIPT:
                    t = re.sub(r'\d+', lambda m: m.group().translate(_SUP_TRAD), t)
                piezas.append(t)
            texto = ''.join(piezas).strip()
            # Un titulo destacado y su texto en una misma linea, sin dos puntos.
            # No se divide un parrafo normal que empiece con una palabra similar.
            if len(piezas) > 1 and spans[0].get('flags', 0) & fitz.TEXT_FONT_BOLD:
                rotulo = piezas[0].strip()
                if (_inicio_clinico(rotulo) or _fin_clinico(rotulo)) and not (
                        _inicio_clinico(texto) or _fin_clinico(texto)):
                    # Conservar citas que pertenecen al titulo y no al cuerpo.
                    resto = ''.join(piezas[1:]).strip()
                    if re.search(r'[A-Za-zÁÉÍÓÚáéíóú]', resto):
                        texto = rotulo + ': ' + resto
            x0,y0,x1,y1 = l['bbox']
            registros.append((x0,y0,x1,y1,texto,b.get('number',0),max(s.get('size',0) for s in spans)))
    return registros


def _orden_clinico(registros, ancho):
    """Dos columnas de prosa: izquierda completa, luego derecha.

    Exige evidencia en ambas mitades, un canal sin texto y solapamiento
    vertical. Los formularios etiqueta/valor no se consideran dos columnas.
    """
    def clave(r): return (round(r[1]/3),r[0],r[1])
    for fraccion in (.50,.48,.52,.46,.54):
        corte = ancho*fraccion
        izq = [r for r in registros if r[2] <= corte]
        der = [r for r in registros if r[0] >= corte]
        puente = [r for r in registros if r[0] < corte < r[2]]
        def prosa(rs):
            return [r for r in rs if len(r[4]) >= 28 and r[2]-r[0]>=ancho*.18]
        a,b = prosa(izq),prosa(der)
        if len(a)<2 or len(b)<2:
            continue
        if min(max(r[3] for r in a),max(r[3] for r in b)) - max(min(r[1] for r in a),min(r[1] for r in b)) < 12:
            continue
        # Las lineas que atraviesan el canal son titulos o bandas completas,
        # no filas de prosa entremezcladas en medio de ambas columnas.
        if len(prosa(puente)) > max(2, (len(a)+len(b))//5):
            continue
        salida=[]; pendientes=izq+der
        for p in sorted(puente,key=clave):
            antes=[r for r in pendientes if r[1]<p[1]-2]
            salida.extend(sorted((r for r in antes if r[2]<=corte),key=clave))
            salida.extend(sorted((r for r in antes if r[0]>=corte),key=clave))
            pendientes=[r for r in pendientes if r not in antes]
            salida.append(p)
        salida.extend(sorted((r for r in pendientes if r[2]<=corte),key=clave))
        salida.extend(sorted((r for r in pendientes if r[0]>=corte),key=clave))
        return salida
    return sorted(registros,key=clave)


def extraer_informacion_clinica_pdf(pdf_bytes, rango_paginas=None):
    """Lee solo BIO-05 desde geometria nativa. None: usar texto OCR existente.

    No se modifica el texto utilizado por otros campos o por bibliografia.
    """
    if not pdf_bytes:
        return None
    import fitz
    try:
        with fitz.open(stream=pdf_bytes,filetype='pdf') as doc:
            desde,hasta = rango_paginas or (1,len(doc))
            if not 1<=desde<=hasta<=len(doc):
                return None
            paginas=[]
            for n in range(desde-1,hasta):
                p=doc[n]; rs=_lineas_clinicas_pdf(p)
                if sum(len(r[4]) for r in rs)<45:
                    # No reemplazar una lectura optica por texto nativo parcial.
                    return None
                paginas.append((p.rect.width,p.rect.height,rs))
            # Identificar cabeceras/pies repetidos SOLO en margenes de pagina.
            # Los titulos de seccion nunca se eliminan por repeticion.
            marginales={}
            for i,(_,alto,rs) in enumerate(paginas):
                for r in rs:
                    t=r[4]; zona='sup' if r[1]<alto*.14 else 'inf' if r[3]>alto*.94 else ''
                    if zona and len(t)<=100 and not (_inicio_clinico(t) or _fin_clinico(t)):
                        if not re.search(r'[.!?]$',t) or _CODIGO_EDITORIAL_CLINICA.fullmatch(t):
                            marginales.setdefault((zona,_norm(t)),set()).add(i)
            salida=[]
            for ancho,alto,rs in paginas:
                buenos=[]
                codigos=[r for r in rs if r[1]<alto*.16 and _CODIGO_EDITORIAL_CLINICA.fullmatch(r[4])]
                for r in rs:
                    t=r[4]; zona='sup' if r[1]<alto*.14 else 'inf' if r[3]>alto*.94 else ''
                    if not (_inicio_clinico(t) or _fin_clinico(t)):
                        if zona and (len(marginales.get((zona,_norm(t)),()))>=2 or
                                     _CODIGO_EDITORIAL_CLINICA.fullmatch(t) or _MARCA_EDITORIAL_CLINICA.fullmatch(t)):
                            continue
                        if r[1]<alto*.19 and any(0<=r[1]-c[1]<=55 for c in codigos) and r[6]>=15 and len(t)<=85 and not re.search(r'[.!?]$',t):
                            continue
                    buenos.append(r)
                anterior=None
                for r in _orden_clinico(buenos,ancho):
                    if anterior and r[5]!=anterior[5] and r[1]-anterior[3]>max(3,r[6]*.35):
                        salida.append('')
                    salida.append(r[4]); anterior=r
                # Un cambio de pagina no implica cambio de parrafo.
            return extraer_informacion_clinica('\n'.join(salida))
    except (RuntimeError,ValueError,TypeError,AttributeError):
        return None


# Configuración y validación independientes de Bioquímica.
FIELD_ALIASES_BIOQUIMICA = {
    'Código': [],
    'Nombre LIS': [],
    'Laboratorio de procesamiento': [],
    'Recepción de muestras': [],
    'Procesamiento de muestras': [],
    'Plazo entrega resultados': ['tiempo de respuesta', 'plazo entrega resultados', 'plazo de entrega', 'tat'],
    'Preparación del paciente': ['preparacion paciente', 'preparación paciente', 'ayuno de 8 a 12 horas', 'restricción dietética'],
    'Procedimiento de toma de muestras': ['Procedimiento', 'Procedimiento de toma de muestras', 'puncion venosa', 'tubo suero gel'],
    'Muestra requerida y recipiente': ['tipo de muestra', 'muestra requerida', 'suero', 'plasma', 'orina de 24 horas', 'tubo tapa roja', 'tubo tapa amarilla'],
    'Rotulación': ['Rotulación', 'Rotulacion'],
    'Estabilidad de la muestra': ['estabilidad muestra', 'estabilidad de la muestra', 'estabilidad del suero', 'estabilidad', 'conservacion de muestras', 'conservación de muestras'],
    'Condiciones de envío al Laboratorio': ['Condiciones de envío al Laboratorio', 'temperatura de transporte', 'suero separado', 'transporte refrigerado'],
    'Criterios de rechazo': ['Rechazo', 'Criterios de rechazo', 'suero hemolisado', 'suero icterico', 'suero lipemico'],
    'Método de procesamiento': ['metodo utilizado', 'método utilizado', 'metodo de procesamiento', 'metodologia', 'metodología', 'principio de la prueba', 'principio del ensayo', 'principio del método', 'técnica analítica'],
    'Test incluidos': ['test incluidos', 'pruebas incluidas', 'perfil hepatico', 'perfil lipidico', 'perfil renal'],
    'Valores de referencia': ['valor de referencia', 'valores de referencia', 'rangos de referencia', 'valores normales', 'valores teóricos', 'intervalos de referencia'],
    'Valor crítico': [],
    'Límite de detección': ['limite de deteccion', 'límite de detección', 'lod'],
    'Equipamiento utilizado': ['equipamiento utilizado', 'equipo utilizado', 'analizador bioquimico', 'cobas', 'architect'],
    'Información clínica': ['caracteristicas', 'características', 'utilidad clinica', 'evaluación metabólica', 'función renal'],
    'Referencias': ['referencias', 'bibliografia', 'fuentes'],
    'Actualizado por': [],
    'Fecha actualización': [],
    'Autorizado por': [],
}

def es_alias_bioquimica(field_aliases):
    """Identifica Bioquímica sin afectar extractores de las otras áreas."""
    return field_aliases is FIELD_ALIASES_BIOQUIMICA or (
        isinstance(field_aliases, dict)
        and field_aliases.get("Estabilidad de la muestra") ==
            FIELD_ALIASES_BIOQUIMICA["Estabilidad de la muestra"]
        and field_aliases.get("Valores de referencia") ==
            FIELD_ALIASES_BIOQUIMICA["Valores de referencia"]
    )

def completar_campos(texto, datos, field_aliases, pdf_bytes=None, rango_paginas=None):
    """Prioriza medidas explícitas de la metódica, sin cambiar fuentes institucionales.

    Solo actúa en BIO-01 a BIO-05. Las elecciones del
    usuario y los datos institucionales se aplican después, según su prioridad.
    """
    if not es_alias_bioquimica(field_aliases):
        return datos
    resultado = dict(datos or {})
    campos_bio = extraer_campos_bioquimica(texto)
    # En Bioquímica «Información clínica» procede solo de Características.
    # No conservar un valor obtenido de otro encabezado por un extractor general.
    resultado.pop("Información clínica", None)
    resultado.update(campos_bio)
    if pdf_bytes:
        clinica = extraer_informacion_clinica_pdf(pdf_bytes, rango_paginas)
        if clinica is not None:
            resultado.pop("Información clínica", None)
            if clinica:
                resultado["Información clínica"] = clinica
    return resultado
