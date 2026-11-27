"""Funciones estructurales reutilizadas por Microbiología y Hormonas en SIGIP.

No contiene configuraciones propias de un laboratorio y no modifica SQLite.
Los títulos y cierres concretos llegan desde cada módulo especializado.
No infiere valores clínicos ni completa campos reservados al encargado.
"""
from __future__ import annotations

import re
import unicodedata

CAMPOS_MANUALES = frozenset({"Recepción de muestras", "Procesamiento de muestras", "Valor crítico"})

# Títulos, NO palabras genéricas halladas dentro de párrafos. Los títulos
# se utilizan para iniciar y delimitar los apartados.
TITULOS = {
    "Plazo entrega resultados": ["tiempo de respuesta", "plazo de entrega", "plazo entrega resultados", "entrega de resultados", "tiempo de informe"],
    "Preparación del paciente": ["preparación del paciente", "preparación paciente", "requisitos del paciente", "indicaciones al paciente", "condiciones del paciente"],
    "Procedimiento de toma de muestras": ["procedimiento de toma de muestras", "toma de muestra", "toma de muestras", "obtención de la muestra", "recolección de muestras", "recolección de la muestra"],
    "Muestra requerida y recipiente": ["muestra requerida y recipiente", "tipo de muestra", "material biológico", "muestra requerida", "muestras aceptadas", "espécimen", "tipo de espécimen", "muestra y recipiente", "recipiente de recolección"],
    "Rotulación": ["rotulación", "identificación de la muestra", "etiquetado de muestras"],
    "Estabilidad de la muestra": ["estabilidad de la muestra", "estabilidad de las muestras", "estabilidad de muestras", "estabilidad", "estabilidad del espécimen", "conservación de la muestra", "conservación de muestras", "almacenamiento de muestras", "estabilidad y conservación de las muestras"],
    "Condiciones de envío al Laboratorio": ["condiciones de envío al laboratorio", "condiciones de envío", "transporte de muestras", "transporte de la muestra", "condiciones de transporte", "envío al laboratorio"],
    "Criterios de rechazo": ["criterios de rechazo", "criterios de aceptación y rechazo", "rechazo de muestras", "muestras no aceptables", "criterios de no aceptación"],
    "Método de procesamiento": ["principio de la prueba", "principio del ensayo", "principio del método", "principio analítico", "método de procesamiento", "método analítico", "método de análisis", "metodología", "técnica analítica", "técnica utilizada", "método", "técnica"],
    "Test incluidos": ["test incluidos", "pruebas incluidas", "exámenes incluidos", "determinaciones incluidas", "componentes del panel"],
    "Valores de referencia": ["valores de referencia", "valor de referencia", "intervalos de referencia", "intervalo de referencia", "valores teóricos", "valores normales", "valores esperados", "rango de referencia", "rangos de referencia"],
    "Límite de detección": ["límite de detección", "límite analítico de detección", "lod"],
    "Equipamiento utilizado": ["equipamiento utilizado", "equipo utilizado", "instrumentación", "analizador utilizado", "plataforma analítica", "sistema analítico"],
    "Información clínica": ["características", "utilidad clínica", "información clínica", "significado clínico", "uso previsto", "aplicaciones clínicas", "interpretación clínica"],
}

# Encabezados ajenos que deben cerrar un campo; incluye miembros frecuentes
# de metódicas de fabricante y manuales institucionales.
CIERRES = {
    "reactivos", "reactivos y soluciones", "preparación de reactivos",
    "conservación y estabilidad de reactivos", "conservación y estabilidad",
    "estabilidad de reactivos", "estabilidad de calibradores", "material suministrado",
    "material requerido", "material requerido no suministrado", "medidas de precaución",
    "advertencias", "precauciones", "calibración", "control de calidad",
    "control interno de calidad", "ejecución de la prueba", "realización del test",
    "limitaciones e interferencias", "limitaciones", "interferencias",
    "datos específicos del funcionamiento de la prueba", "precisión",
    "comparación de métodos", "límites e intervalos", "intervalo de medición",
    "límite de blanco", "límite de cuantificación", "linealidad",
    "intervalo de calibración", "bibliografía", "referencias bibliográficas",
    "información adicional", "cálculo", "cálculos", "procedimiento analítico",
    "procedimiento de análisis", "análisis estadístico", "resultados del estudio",
    "resultados obtenidos", "gestión de residuos", "símbolos",
    "recomendaciones", "observaciones generales", "referencias", "bibliografía",
    "recogida y preparación de las muestras",
    "recogida y preparación de muestras", "obtención y preparación de las muestras",
    "preparación de las muestras", "recepción de muestras", "procesamiento de muestras",
    "valor crítico", "valores críticos", "resultados críticos",
}


def _norm(texto: str) -> str:
    val = unicodedata.normalize("NFKD", str(texto or "").casefold())
    return " ".join("".join(c for c in val if not unicodedata.combining(c)).split())


_TITULOS_MAPA = { _norm(alias): campo for campo, alias_list in TITULOS.items() for alias in alias_list }
_CIERRES_NORM = {_norm(x) for x in CIERRES}
_MEMBRETE_INSTITUCIONAL = re.compile(
    r"^(?:centro\s+de\s+referencia\s+de\s+salud(?:\s+cordillera\s+oriente)?|"
    r"crs\s+cordillera\s+oriente|hospital\s+.*|"
    r"laboratorio\s+cl[ií]nico(?:\s+del?\s+.*)?|"
    r"ficha\s+t[eé]cnica(?:\s+de\s+examen)?|"
    r"servicio\s+de\s+(?:laboratorio|salud))$", re.I)
_PIE = re.compile(r"^(?:p[aá]g(?:ina)?\s*)?\d{1,3}\s*(?:/|de)\s*\d{1,3}$", re.I)
_VERSION = re.compile(r"^(?:\d{9,}\s*(?:v\s*\d+(?:[.,]\d+)*)?\s*(?:espa[nñ]ol|english)?|20\d{2}[-/]\d{1,2},?\s*v\s*\d+(?:\.\d+)*)$", re.I)
_REF = re.compile(r"^(?:referencia|ref\.?)\s*\d{1,3}$", re.I)
_ETIQUETA_MUESTRA = re.compile(r"^(?:suero(?:\s+y\s+plasma|\s+o\s+plasma|\s*/\s*plasma)?|plasma|orina|lcr|sangre\s+total|sangre|saliva|hisopado|exudado|secreci[oó]n|heces|materia\s+fecal)\s*:?$", re.I)


def _lineas(texto: str) -> list[str]:
    """Descarta membretes inequívocos, sin eliminar unidades o cifras aisladas."""
    salida = []
    for linea in str(texto or "").replace("\r", "").splitlines():
        s = re.sub(r"[\t\u00a0\u202f]+", " ", linea).strip()
        if not s:
            salida.append("")
        elif (_PIE.fullmatch(s) or _VERSION.fullmatch(s) or
              _MEMBRETE_INSTITUCIONAL.fullmatch(s) or
              re.fullmatch(r"(?:roche diagnostics|www\.[^\s]+)", s, re.I)):
            continue
        else:
            salida.append(s)
    return salida


def _es_titulo(linea: str, titulos_mapa=None, cierres_norm=None) -> tuple[str, str, bool]:
    """Retorna campo, contenido en la misma línea y si marca un cierre."""
    titulos_mapa = _TITULOS_MAPA if titulos_mapa is None else titulos_mapa
    cierres_norm = _CIERRES_NORM if cierres_norm is None else cierres_norm
    s = str(linea).strip()
    if not s:
        return "", "", False
    if _norm(s.rstrip(" :：")) in {_norm(x) for x in CAMPOS_MANUALES}:
        return "", "", True
    # Evitar tomar «Estabilidad de reactivos» por «Estabilidad».
    if re.match(r"^(?:estabilidad|conservaci[oó]n)(?:\s+(?:de|del|en|para))?\s+(?:los?\s+|las?\s+)?(?:reactivos?|controles?|calibradores?|kits?)\b", s, re.I):
        return "", "", True
    if re.match(r"^conservaci[oó]n\s+y\s+estabilidad\b", s, re.I):
        return "", "", True
    # Los encabezados explícitos por muestra también abren estabilidad.
    m_es = re.match(r"^(estabilidad\s+(?:(?:en|de|del|para)\s+)(?:suero|plasma|orina|lcr|sangre\s+total|sangre|saliva|hisopados?|exudado|heces|muestras?)\b(?:\s+(?:o|y|,|/)\s*(?:plasma|suero|orina))?)\s*[:：]?\s*(.*)$", s, re.I)
    if m_es:
        return "Estabilidad de la muestra", m_es.group(2), False
    # Primero etiqueta exacta; después etiqueta + separador + contenido.
    normal = _norm(s.rstrip(" :："))
    if normal in titulos_mapa:
        return titulos_mapa[normal], "", False
    if normal in cierres_norm:
        return "", "", True
    # La presencia de : o = evita interpretar una frase cualquiera como título.
    m = re.match(r"^([^:=：]{2,80})\s*(?:[:：]|\s+=\s+)\s*(.+)$", s)
    if m:
        clave = _norm(m.group(1))
        if clave in {_norm(x) for x in CAMPOS_MANUALES}:
            return "", "", True
        if clave in titulos_mapa:
            return titulos_mapa[clave], m.group(2).strip(), False
        if clave in cierres_norm:
            return "", "", True
    # Títulos numerados (p. ej. «4.2 Principio de la prueba»).
    m = re.match(r"^\d+(?:\.\d+)*[.)]?\s+(.+)$", s)
    if m and m.group(1) != s:
        return _es_titulo(m.group(1), titulos_mapa, cierres_norm)
    # Encabezados desconocidos terminados en dos puntos cortan sin asumir origen.
    if len(s) <= 65 and s.endswith(":") and not _ETIQUETA_MUESTRA.fullmatch(s):
        return "", "", True
    return "", "", False


def _secciones(texto: str, titulos=None, cierres=None) -> dict[str, list[list[str]]]:
    titulos = TITULOS if titulos is None else titulos
    cierres = CIERRES if cierres is None else cierres
    titulos_mapa = {_norm(alias): campo for campo, opciones in titulos.items() for alias in opciones}
    cierres_norm = {_norm(x) for x in cierres}
    secciones: dict[str, list[list[str]]] = {}
    actual = ""
    grupo: list[str] = []
    contexto_reactivo = False
    contexto_muestra = False
    for linea in _lineas(texto):
        titulo, contenido, cierre = _es_titulo(linea, titulos_mapa, cierres_norm)
        # «Conservación y estabilidad» puede describir la muestra SOLO dentro
        # de un apartado de obtención/preparación de muestras comprobable.
        if (cierre and _norm(linea.rstrip(" :")) == "conservacion y estabilidad"
                and contexto_muestra and not contexto_reactivo):
            titulo, cierre = "Estabilidad de la muestra", False
        if titulo or cierre:
            if actual and grupo:
                secciones.setdefault(actual, []).append(grupo)
            if cierre:
                n = _norm(linea)
                if any(x in n for x in ("reactivo", "calibrador", "control de calidad", "conservacion y estabilidad")):
                    contexto_reactivo = True
                    contexto_muestra = False
                if any(x in n for x in ("recogida y preparacion de", "obtencion y preparacion de", "preparacion de las muestras")):
                    contexto_reactivo = False
                    contexto_muestra = True
            if titulo == "Muestra requerida y recipiente":
                contexto_reactivo = False
                contexto_muestra = True
            es_muestra_explicita = bool(re.match(
                r"^estabilidad\s+(?:(?:en|de|del|para)\s+)(?:suero|plasma|orina|lcr|sangre|saliva|hisopad|exudad|heces)",
                linea, re.I))
            if titulo == "Estabilidad de la muestra" and contexto_reactivo and not es_muestra_explicita:
                actual = ""
                grupo = []
                continue
            if es_muestra_explicita:
                contexto_reactivo = False
            actual = titulo
            grupo = []
            if titulo == "Estabilidad de la muestra" and es_muestra_explicita:
                etiqueta = re.match(
                    r"^estabilidad\s+(?:en|de|del|para)\s+(.*?)\s*(?:[:：]|$)", linea, re.I)
                if etiqueta and etiqueta.group(1):
                    grupo.append(etiqueta.group(1).strip())
            if contenido:
                grupo.append(contenido)
            continue
        if actual:
            grupo.append(linea)
            if len(grupo) >= 100:
                secciones.setdefault(actual, []).append(grupo)
                actual, grupo = "", []
    if actual and grupo:
        secciones.setdefault(actual, []).append(grupo)
    return secciones


_NUM = r"(?:[<>≤≥≈]\s*)?\d+(?:[.,]\d+)?(?:\s*(?:[x×]\s*10\s*(?:\^\s*)?[+-]?\d+|[eE][+-]?\d+))?"
_RANGO = rf"{_NUM}(?:\s*(?:[-‐‑‒–—−]|a|hasta)\s*{_NUM})?"
_UNIDAD = (r"(?:copias|UFC|CFU|UI|IU|mIU|mUI|µIU|μIU|uIU|mU|U|"
           r"nmol|pmol|fmol|mmol|µmol|μmol|umol|mEq|ng|pg|µg|μg|ug|mg|g|"
           r"kU|kIU|mL|ml|L|µL|μL|ul|dL|%|segundos?|seg\.?|s)"
           r"(?:\s*/\s*(?:mL|ml|dL|L|l|µL|μL|ul|g|mg|kg|min|h))?")
_MEDIDAS = re.compile(rf"(?<![\w])(?P<val>{_RANGO})\s*(?P<uni>{_UNIDAD})(?![\w])", re.I)
_UNIDAD_SOLO = re.compile(rf"^{_UNIDAD}$", re.I)
_DURACION = re.compile(r"(?<!\w)(?:\d+(?:[.,]\d+)?\s*(?:min(?:utos?)?\.?|h(?:oras?)?|d[ií]as?|semanas?|mes(?:es)?|a[nñ]os?)|indefinidamente)\b", re.I)
_TEMPERATURA = re.compile(r"(?:[-+−]?\s*\d+(?:[.,]\d+)?\s*(?:[°º]\s*C|grados?\s*C)|temperatura\s+ambiente|refrigerad[oa]s?|congelad[oa]s?)", re.I)
_FIN_EXPLICACIONES = re.compile(r"\b(?:consulte\s+|ver\s+|los\s+resultados\s+|se\s+recomienda\s+que\s+cada\s+laboratorio|estos\s+valores\s+|para\s+obtener\s+m[aá]s\s+informaci[oó]n)", re.I)


def _condiciones_estabilidad(secciones: list[list[str]]) -> str:
    salidas = []
    for seccion in secciones:
        etiqueta = ""
        valores = []
        candidatos = [s for s in seccion if s]
        i = 0
        while i < len(candidatos):
            s = candidatos[i]
            if _REF.fullmatch(s):
                i += 1
                continue
            if _ETIQUETA_MUESTRA.fullmatch(s):
                if valores:
                    salidas.append((etiqueta, valores))
                    valores = []
                etiqueta = s.rstrip(":")
                i += 1
                continue
            # El encabezado puede incluir «Estabilidad en orina:» y valor en la
            # misma línea, capturado por _es_titulo, pero se preserva el grupo
            # si el título aporta matriz.
            cond = s
            if not (_DURACION.search(cond) and _TEMPERATURA.search(cond)) and i + 1 < len(candidatos):
                contigua = s + " " + candidatos[i + 1]
                if _DURACION.search(contigua) and _TEMPERATURA.search(contigua):
                    cond = contigua
                    i += 1
            tiempo = bool(_DURACION.search(cond))
            temperatura = bool(_TEMPERATURA.search(cond))
            tiempo_solo = (tiempo and not temperatura and
                           (len(cond) <= 50 or re.search(r"\b(?:estable|conservar|procesar|mantener|m[aá]ximo)\b", cond, re.I)))
            temperatura_sola = (temperatura and not tiempo and len(cond) <= 95 and
                                re.search(r"\b(?:conservar|almacenar|mantener|refrigerar|congelar|temperatura)\b", cond, re.I))
            if ((tiempo and temperatura or tiempo_solo or temperatura_sola)
                    and len(cond) <= 155
                    and not re.search(r"\b(?:reactiv[oa]s?|calibrador(?:es)?|control(?:es)?|en\s+uso\s+en\s+el\s+analizador)\b", cond, re.I)):
                cond = re.sub(r"[ \t]+", " ", cond).strip(" .;:")
                cond = re.sub(r"[¹²³⁴⁵⁶⁷⁸⁹⁰]+$", "", cond).strip()
                if cond not in valores:
                    valores.append(cond)
            elif re.match(r"^(?:congelar\s+s[oó]lo\s+una\s+vez|no\s+volver\s+a\s+congelar|procesar\s+inmediatamente)\b", s, re.I):
                # Una restricción explícita de estabilidad también es valiosa.
                if s not in valores:
                    valores.append(s)
            elif valores and len(s) >= 75:
                break
            i += 1
        if valores:
            salidas.append((etiqueta, valores))
    resultado = []
    vistos = set()
    for etiqueta, valores in salidas:
        for valor in valores:
            clave = (_norm(etiqueta), _norm(valor))
            if clave in vistos:
                continue
            vistos.add(clave)
            prefijo = (etiqueta + ":\n") if etiqueta else ""
            if prefijo and not (resultado and resultado[-1] == prefijo):
                resultado.append(prefijo)
            resultado.append(valor)
    return "\n".join(resultado).replace(":\n\n", ":\n")


def _referencias(secciones: list[list[str]], area: str) -> str:
    resultado = []
    vistos = set()
    unidad_contexto = ""
    grupo = ""
    etiqueta = re.compile(r"^(?:hombres?|mujeres?|masculino|femenino|varones?|ni[nñ]os?|ni[nñ]as?|adultos?|neonatos?|reci[eé]n\s+nacidos|embarazadas?|trimestres?|fase\s+(?:folicular|l[uú]tea|ovulatoria)|postmenopausia|prem[eé]nopausia|suero|plasma|orina|saliva)\b", re.I)
    cualitativo = re.compile(r"^(?:(?:normal|resultado\s+esperado|resultado)\s*[:：]\s*)?(?:negativo|no\s+detectado|no\s+reactivo)\b(?:\s*\([^)]{0,70}\))?\s*$", re.I)
    cualitativo_micro = re.compile(r"^(?:(?:normal|resultado\s+esperado|resultado)\s*[:：]\s*)?(?:sin\s+(?:crecimiento|desarrollo)|ausencia\s+de\s+(?:crecimiento|desarrollo)|flora\s+(?:normal|habitual))\b(?:\s*\([^)]{0,70}\))?\s*$", re.I)
    for seccion in secciones:
        for s in seccion:
            if not s or _REF.fullmatch(s):
                continue
            if _FIN_EXPLICACIONES.match(s):
                break
            if _UNIDAD_SOLO.fullmatch(s):
                unidad_contexto = s
                continue
            if len(s) <= 80 and etiqueta.match(s) and not _MEDIDAS.search(s):
                grupo = s.rstrip(" :")
                continue
            matches = list(_MEDIDAS.finditer(s))
            if not matches and unidad_contexto:
                m = re.fullmatch(rf"\s*({_RANGO})\s*", s)
                if m:
                    matches = []
                    salida = m.group(1) + " " + unidad_contexto
                    clave = (_norm(grupo), _norm(salida))
                    if clave not in vistos:
                        resultado.append((grupo + ": " if grupo else "") + salida)
                        vistos.add(clave)
                    grupo = ""
                    continue
            if matches:
                # Valores de edad como «20–60 años» no llevan una unidad de
                # medición del resultado, por lo que no los capturamos.
                prefijo = s[:matches[0].start()].strip(" :;,.")
                if prefijo and len(prefijo) <= 85 and (etiqueta.match(prefijo) or prefijo.endswith(":") or grupo):
                    grupo = prefijo.rstrip(" :")
                for m in matches:
                    medida = m.group(0).strip()
                    if len(medida) > 75:
                        continue
                    clave = (_norm(grupo), _norm(medida))
                    if clave not in vistos:
                        resultado.append((grupo + ": " if grupo else "") + medida)
                        vistos.add(clave)
                grupo = ""
                continue
            if cualitativo.fullmatch(s) or (area == "Microbiología" and cualitativo_micro.fullmatch(s)):
                if _norm(s) not in vistos:
                    resultado.append(s)
                    vistos.add(_norm(s))
    return "\n".join(resultado[:120])


def _lod(secciones: list[list[str]]) -> str:
    for s in secciones:
        for item in s[:4]:
            if not item or _REF.fullmatch(item):
                continue
            m = _MEDIDAS.search(item)
            if m:
                # Excluir valores de otras etiquetas aunque caigan dentro
                # de una misma tabla de límites.
                if re.search(r"\b(?:l[ií]mite\s+de\s+(?:blanco|cuantificaci[oó]n)|LOQ|LOB)\b", item, re.I):
                    continue
                return m.group(0).strip()
    return ""


def _metodo(secciones: list[list[str]]) -> str:
    especifico = re.compile(r"\b(?:PCR|RT[- ]?PCR|amplificaci[oó]n\s+de\s+[aá]cidos\s+nucleicos|cultivo\s+(?:bacteriol[oó]gico|microbiol[oó]gico|f[uú]ngico)|"
                           r"inmunoensayo|ELISA|ECLIA|quimioluminiscencia|electroquimioluminiscencia|"
                           r"inmunoturbidim[eé]trico|turbidim[eé]trico|espectrofotometr[ií]a|fotometr[ií]a|"
                           r"espectrometr[ií]a\s+de\s+masas|inmunofluorescencia|aglutinaci[oó]n|"
                           r"MALDI[- ]?TOF|inmunocromatograf[ií]a|microscop[ií]a|cultivo|"
                           r"potenciometr[ií]a|inmunometr[ií]a)\b", re.I)
    for seccion in secciones:
        for s in seccion[:6]:
            if not s or _REF.fullmatch(s) or _FIN_EXPLICACIONES.match(s):
                continue
            if len(s) <= 160 and especifico.search(s):
                return s.strip(" .;:")
    return ""


def _clinica(secciones: list[list[str]]) -> str:
    for seccion in secciones:
        partes = []
        for s in seccion:
            if not s or _REF.fullmatch(s):
                if partes and not s:
                    partes.append("\n")
                continue
            if len(s) > 3 and not re.search(r"^(?:[A-Z]?\d{9,}V\d|\d+\s*/\s*\d+)$", s):
                partes.append(s)
            if len(" ".join(partes)) > 12000:
                break
        if partes:
            salida = " ".join(partes).replace(" \n ", "\n\n").strip()
            if len(salida) >= 28:
                return salida
    return ""


def _texto_general(secciones: list[list[str]], max_lineas: int = 30) -> str:
    for seccion in secciones:
        lineas = [s for s in seccion if s and not _REF.fullmatch(s)]
        if lineas:
            return "\n".join(lineas[:max_lineas]).strip()
    return ""




# Estructura común; cada área conserva sus propios parámetros de extracción.
FIELD_ALIASES_BASE = {
    'Código': [],
    'Nombre LIS': [],
    'Laboratorio de procesamiento': [],
    'Recepción de muestras': [],
    'Procesamiento de muestras': [],
    'Plazo entrega resultados': ['tiempo de respuesta', 'plazo entrega resultados', 'plazo de entrega', 'tat', 'tiempo procesamiento'],
    'Preparación del paciente': ['preparacion paciente', 'preparación paciente', 'preparacion del paciente', 'preparación del paciente'],
    'Procedimiento de toma de muestras': ['Procedimiento', 'Procedimiento de toma de muestras', 'Procedimiento de examen', 'Procedimiento del examen'],
    'Muestra requerida y recipiente': ['tipo de muestra', 'muestra requerida', 'muestra', 'tipo y volumen de muestra', 'material biologico', 'material biológico', 'volumen requerido', 'obtencion y preparacion de las muestras', 'obtención y preparación de las muestras'],
    'Rotulación': ['Rotulación', 'Rotulacion'],
    'Estabilidad de la muestra': ['estabilidad muestra', 'estabilidad de la muestra', 'Conservación y estabilidad', 'conservacion y estabilidad'],
    'Condiciones de envío al Laboratorio': ['Condiciones de envío al Laboratorio', 'temperatura de transporte', 'condiciones de envio', 'condiciones de envío', 'envio al laboratorio', 'envío al laboratorio', 'transporte'],
    'Criterios de rechazo': ['Rechazo', 'Criterios de rechazo', 'Criterios rechazo', 'Criterios del rechazo'],
    'Método de procesamiento': ['metodo utilizado', 'método utilizado', 'metodo de procesamiento', 'método de procesamiento', 'metodologia', 'metodología', 'metodo', 'principio del test', 'principio', 'principio de la prueba', 'principio del ensayo'],
    'Test incluidos': ['test incluidos', 'pruebas incluidas', 'examenes incluidos', 'exámenes incluidos'],
    'Valores de referencia': ['valor de referencia', 'valores de referencia', 'valores normales', 'rango de referencia'],
    'Valor crítico': [],
    'Límite de detección': ['limite de deteccion', 'límite de detección', 'limite deteccion', 'límite deteccion', 'límite de cuantificación', 'limite de cuantificacion', 'loq'],
    'Equipamiento utilizado': ['equipamiento utilizado', 'equipo utilizado', 'instrumentacion', 'instrumentación', 'equipo', 'system', 'sistema', 'informacion del sistema', 'información del sistema'],
    'Información clínica': ['caracteristicas', 'características', 'utilidad clinica', 'utilidad clínica', 'informacion clinica', 'información clínica'],
    'Referencias': ['referencias', 'bibliografia', 'bibliografía', 'fuentes'],
    'Actualizado por': [],
    'Fecha actualización': [],
    'Autorizado por': [],
}

SECCIONES_DOCUMENTO_MAESTRAS = [
    'uso previsto', 'caracteristicas', 'características',
    'reactivos - soluciones de trabajo', 'reactivos', 'medidas de precaucion y advertencias',
    'medidas de precaucion', 'medidas de prevención', 'preparacion de los reactivos',
    'preparación de los reactivos', 'obtencion y preparacion de las muestras',
    'obtención y preparación de las muestras',
    'material suministrado', 'material requerido adicionalmente', 'material requerido',
    'realizacion del test', 'realización del test', 'calibracion', 'calibración',
    'control de calidad', 'limitaciones del analisis - interferencias', 'limitaciones del analisis',
    'limitaciones del análisis', 'limites e intervalos', 'límites e intervalos', 'valores teoricos',
    'valores teóricos', 'datos especificos de funcionamiento', 'datos específicos de funcionamiento',
    'precision', 'precisión', 'comparacion de metodos', 'comparación de métodos',
    'limite de cuantificacion', 'límite de cuantificación', 'loq',
    'referencias bibliograficas', 'referencias bibliográficas', 'simbolos', 'símbolos'
]


def clave_lectura_bloque(bloque):
    """Orden visual de bloques PyMuPDF en documentos con tablas etiqueta/valor.

    Se agrupa el comienzo vertical en bandas pequeñas para que un valor
    situado a la derecha de su etiqueta quede en la misma fila aun si
    las coordenadas Y difieren ligeramente. No se cambia el texto fuente.
    """
    x0, y0 = float(bloque[0]), float(bloque[1])
    return (round(y0 / 5), x0, y0)
