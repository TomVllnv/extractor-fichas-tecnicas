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
    texto = limpiar_membretes_bioquimica(texto)
    extractores = {
        "Información clínica": extraer_informacion_clinica,
        "Estabilidad de la muestra": extraer_estabilidad,
        "Límite de detección": extraer_limite_deteccion,
        "Método de procesamiento": extraer_metodo,
        "Valores de referencia": extraer_valores_referencia,
    }
    resultados = {}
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


def _eliminar_referencias_al_final(linea: str) -> str:
    # Solo citas al final de una oración o coma final: no modificar
    # concentraciones, valores de laboratorio, modelos ni superíndices de unidad.
    linea = re.sub(r"(?<=\.)[\s\u202f]*[⁰¹²³⁴⁵⁶⁷⁸⁹]+\s*$", "", linea)
    linea = re.sub(r"(?<=\.)[\s\u202f]+\d{1,2}(?:[\s,]+\d{1,2})*\s*$", "", linea)
    return linea.strip()


def extraer_informacion_clinica(texto: str) -> str:
    """Devuelve el contenido del apartado «Características» sin resumirlo.

    El comienzo y el final se delimitan por títulos del documento; no utiliza
    «Uso previsto», «Fundamento», «Introducción» o «Utilidad clínica» como
    sustitutos en Bioquímica. Si falta «Características», deja el campo vacío.
    """
    lineas = limpiar_membretes_bioquimica(texto).split("\n")
    for idx, linea in enumerate(lineas):
        inicio = re.fullmatch(r"\s*caracter[ií]sticas\s*(?:[:：]\s*(.*))?\s*", linea, re.I)
        if not inicio:
            continue
        contenido = []
        if inicio.group(1) and inicio.group(1).strip():
            contenido.append(inicio.group(1).strip())
        for siguiente in lineas[idx + 1:]:
            s = siguiente.strip()
            if _TITULOS_FIN_CARACTERISTICAS.fullmatch(s) or re.fullmatch(
                r"caracter[ií]sticas\s*:?", s, re.I
            ):
                break
            if not s:
                if contenido and contenido[-1] != "":
                    contenido.append("")
                continue
            if re.fullmatch(r"(?:referencia|ref\.)\s*\d{1,3}", s, re.I):
                continue
            contenido.append(_eliminar_referencias_al_final(s))
            if sum(len(x) for x in contenido) > 15000:
                # Documentos mal delimitados no deben llenar toda la ficha.
                return ""
        # Los bloques de PyMuPDF pueden partir una oración por el ancho de la
        # página. Unir esas líneas sin condensar ni resumir el contenido; las
        # oraciones completas y los párrafos se mantienen separados.
        parrafos = []
        for fragmento in contenido:
            if not fragmento:
                if parrafos and parrafos[-1] != "":
                    parrafos.append("")
                continue
            if not parrafos or parrafos[-1] == "":
                parrafos.append(fragmento)
            elif re.search(r"[.!?]$", parrafos[-1]) and re.match(
                    r"^[A-ZÁÉÍÓÚÜÑ]", fragmento):
                parrafos.append(fragmento)
            else:
                parrafos[-1] += " " + fragmento
        resultado = "\n".join(parrafos).strip()
        if resultado and len(resultado) >= 30:
            return resultado
    return ""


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

def completar_campos(texto, datos, field_aliases):
    """Prioriza medidas explícitas de la metódica, sin cambiar fuentes institucionales.

    Solo actúa en los cuatro campos BIO-01 a BIO-04. Las elecciones del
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
    return resultado
