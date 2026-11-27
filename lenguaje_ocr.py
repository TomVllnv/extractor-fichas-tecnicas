"""Correcciones lingüísticas limitadas a errores inequívocos de lectura óptica.

No es una normalización de datos clínicos: códigos, magnitudes, modelos,
fechas y palabras desconocidas se mantienen intactos. Sin servicios externos.
"""
from __future__ import annotations

import re
import unicodedata
import gzip
from functools import lru_cache
from pathlib import Path

# Léxico de términos habituales que se espera encontrar en texto de laboratorio.
# Solo se corrigen variantes cuyo reemplazo es inequívoco dentro de este léxico.
_TERMINOS = """
Bioquímica Hematología Inmunología Microbiología Laboratorio Laboratorios
Recepción Procesamiento Centrifugación Preparación Rotulación Identificación
Muestra Muestras Paciente Pacientes Análisis Analítica Analítico Analíticos
Clínica Clínico Clínicos Clínicas Procedimiento Procedimientos
Examen Exámenes Resultado Resultados Valor Valores Referencia Referencias
Equipo Equipos Equipamiento Método Métodos Sistema Sistemas
Extracción Conservación Estabilidad Transporte Envío Rechazo
Detección Límite Límites Crítico Críticos Indicaciones
Temperatura Temperaturas Suero Plasma Sangre Orina Hemólisis
Hemoglobina Hemograma Coagulación Inmunoensayo Quimioluminiscencia
Turbidimetría Fotometría Espectrofotometría Enzimático Enzimática
Calibración Concentración Sensibilidad Especificidad
Médico Médica Diagnóstico Diagnóstica Diagnósticos
Información Registro Registros Revisión Versión Emisión
Publicación Elaboración Aprobación Vigencia Septiembre
Enero Febrero Marzo Abril Mayo Junio Julio Agosto Octubre Noviembre Diciembre
""".split()


def _base(palabra):
    descompuesta = unicodedata.normalize("NFKD", palabra.casefold())
    return "".join(c for c in descompuesta if not unicodedata.combining(c))


_LEXICO = {_base(termino): termino.casefold() for termino in _TERMINOS}
# Ejemplos con dos interpretaciones no se autocorrigen: la lista queda
# restringida a términos inequívocos y el usuario conserva el original.
_PALABRA = re.compile(r"(?<![\w])([A-Za-zÁÉÍÓÚÜÑáéíóúüñ0-9]+)(?![\w])")


def _forma_habitual(original: str, canonica: str) -> str:
    if original.isupper():
        return canonica.upper()
    if original[:1].isupper():
        return canonica.capitalize()
    return canonica


def _normalizar_vinetas_opticas(texto: str) -> str:
    """Reconstruye marcadores OCR «e», «e-» y «+» con evidencia de lista.

    Una «e» es una palabra válida en español: solo se sustituye cuando la
    disposición del documento muestra una lista. No se modifican unidades,
    fórmulas, títulos aislados ni conjunciones en párrafos normales.
    """
    lineas = str(texto or "").splitlines(keepends=True)
    # Las variantes con raya tienen mayor evidencia que una «e» sola.
    # Los signos de comillas angulares pueden confundirse con viñetas en OCR.
    # Un par «... » completo es una cita legítima, nunca una viñeta.
    erroneas = re.compile(r"^([ \t]*)([eE](?:[ \t]*[-–])?|[+«»‹›])([ \t]+)(\S.*?)(\r?\n)?$")
    solas = re.compile(r"^([ \t]*)([eE]|[+«»‹›])([ \t]*)(\r?\n)?$")
    reales = re.compile(r"^[ \t]*(?:[•●▪◦∙]|[-*](?=[ \t]))[ \t]+\S")
    # Se cuenta la sangría para no clasificar el comienzo de una línea que
    # continúa una oración como un marcador independiente.
    candidatos = {}
    for i, linea in enumerate(lineas):
        m = erroneas.match(linea)
        if m:
            prefijo, simbolo, _, cuerpo, salto = m.groups()
            candidatos[i] = (prefijo, simbolo, cuerpo, salto or "", False)
            continue
        m = solas.match(linea)
        if m:
            prefijo, simbolo, _, salto = m.groups()
            candidatos[i] = (prefijo, simbolo, "", salto or "", True)

    def cuerpo_valido(cuerpo):
        t = cuerpo.strip()
        if not t or len(t) < 12 or len(t.split()) < 3:
            return False
        if re.match(r"^[+−-]?[\d.,<>=≤≥]", t):
            return False
        if re.match(r"(?i)^(?:mail|coli|commerce|learning|book)\b", t):
            return False
        return True

    def encabezado_previo(indice):
        j = indice - 1
        while j >= 0 and not lineas[j].strip():
            j -= 1
        if j < 0 or (indice - j > 4):
            return False
        s = lineas[j].strip().strip(':')
        letras = [x for x in s if x.isalpha()]
        return bool(3 <= len(letras) <= 65 and len(s.split()) <= 9 and
                    sum(x.isupper() for x in letras) / len(letras) > 0.85)

    # Evitar comparaciones cuadráticas en manuales con cientos de páginas.
    indices_reales = {i: len(l) - len(l.lstrip(' \t'))
                      for i, l in enumerate(lineas) if reales.match(l)}
    proximos_texto = [None] * len(lineas)
    proximo = (None, '')
    for i in range(len(lineas) - 1, -1, -1):
        proximos_texto[i] = proximo
        if lineas[i].strip():
            proximo = (i, lineas[i].strip())

    def siguiente_con_texto(indice):
        return proximos_texto[indice]

    salida = []
    saltar = set()
    for indice, linea in enumerate(lineas):
        if indice in saltar:
            continue
        dato = candidatos.get(indice)
        if dato is None:
            salida.append(linea)
            continue
        prefijo, simbolo, cuerpo, salto, solitaria = dato
        j, siguiente = siguiente_con_texto(indice)
        texto_item = cuerpo if cuerpo else siguiente
        if not cuerpo_valido(texto_item):
            salida.append(linea)
            continue
        # Una cita real con apertura y cierre («texto») no es un marcador.
        if simbolo in ('«', '‹') and re.search(r'[»›]', texto_item):
            salida.append(linea)
            continue
        # Una viñeta no puede introducir una oración con una cifra o símbolo
        # matemático suelto: podría ser un resultado o rango clínico.
        ventana = range(max(0, indice - 11), min(len(lineas), indice + 12))
        variantes_proximas = sum(
            1 for k in ventana if k != indice and k in candidatos
            and abs(len(candidatos[k][0]) - len(prefijo)) <= 2
            and cuerpo_valido(candidatos[k][2] or siguiente_con_texto(k)[1])
        )
        vecinas_reales = any(
            k in indices_reales and abs(indices_reales[k] - len(prefijo)) <= 2
            for k in ventana
        )
        es_conjuncion = simbolo.lower() == 'e'
        # Una «e» seguida de minúscula puede ser una conjunción española
        # al comenzar una línea, aun si hay viñetas próximas.
        if es_conjuncion and not texto_item[:1].isupper():
            salida.append(linea)
            continue
        evidencia_lista = bool(variantes_proximas or vecinas_reales or encabezado_previo(indice))
        # Una comilla angular OCR al inicio de un renglón, sin comilla de cierre
        # y seguida de una instrucción larga, es un marcador probable incluso
        # si quedó aislada. La letra e (conjunción) sigue necesitando contexto.
        if es_conjuncion and not evidencia_lista:
            salida.append(linea)
            continue
        if solitaria:
            if j is None or j != indice + 1:
                # No consumir párrafos separados por un blanco.
                salida.append(linea)
                continue
            salida.append(prefijo + '• ' + texto_item + (lineas[j][-1] if lineas[j].endswith('\n') else ''))
            saltar.add(j)
        else:
            salida.append(prefijo + '• ' + cuerpo + salto)
    return ''.join(salida)


# Recurso independiente de cada examen y laboratorio: se utiliza únicamente
# sobre OCR; el contenido digital y los valores numéricos quedan intactos.
_PALABRAS_CONTEXTO = frozenset(_base(x) for x in ("""
    muestra muestras paciente pacientes examen exámenes resultado resultados
    procedimiento procedimientos laboratorio laboratorios recepción procesamiento
    preparación extracción transporte traslado conservación almacenamiento
    centrifugación sangre suero plasma orina tubo tubos recipiente recipientes
    cultivo medio medios cantidad volumen tiempo temperatura temperaturas
    toma tomas documento documentos informe informes datos información
    criterios rechazo condiciones instrucciones indicaciones valor valores
    crítico críticos referencia referencias análisis método métodos técnica
    técnicas pasos fecha fechas entrega envío equipo equipos calidad solicitud
    orden preinforme requisito requisitos preparar procesamiento
""".split()))

# Marcadores gramaticales frecuentes: ayudan a distinguir dos palabras de un
# nombre técnico o un código con letras. No son sustituciones literales.
_FALSOS_FRAGMENTOS = frozenset({
    'sidad', 'ciones', 'miento', 'mientos', 'mente', 'mentes',
    'ados', 'adas', 'ación', 'aciones',
})
_NEXOS_ES = frozenset("""
    es el la las los un una unos unas de del al en con sin para por y o
    se su sus lo les le que como cuando donde desde hasta entre sobre
    hay no ni ya sí así debe deben deberá deberán fue será serán son está están ha han
    deben puede pueden antes después cada todo toda todos todas muy
""".split())


@lru_cache(maxsize=1)
def _vocabulario_es():
    """Carga un diccionario lingüístico empaquetado; sin redes ni dependencias.

    Usar vocabulario en vez de una lista cerrada de exámenes permite corregir
    nuevas combinaciones de palabras que se encuentren en documentos futuros.
    Si falta el recurso, permanecer conservador (no fallar ni inventar texto).
    """
    ruta = Path(__file__).resolve().parent / 'recursos_iniciales' / 'lexico_ocr_es.txt.gz'
    try:
        with gzip.open(ruta, 'rt', encoding='utf-8') as fd:
            return frozenset(_base(x.strip()) for x in fd if x.strip()) | set(_LEXICO) | _PALABRAS_CONTEXTO | _NEXOS_ES
    except (OSError, EOFError, UnicodeError):
        return frozenset(_LEXICO) | _PALABRAS_CONTEXTO | _NEXOS_ES


def _segmentar_palabra_ocr(original: str) -> str:
    """Propone espacios solo cuando varios vocablos válidos los respaldan.

    No existe una solución fiable para *cualquier* unión OCR sin conocer el
    documento original. Ante varias segmentaciones plausibles se deja intacto
    el término: no se altera un nombre clínico, código o abreviatura.
    """
    if len(original) < 6 or len(original) > 42 or not original.isalpha():
        return original
    # Respetar denominaciones con mayúsculas interiores, potenciales códigos.
    if not (original.islower() or original.istitle() or original.isupper()):
        return original
    clave = _base(original)
    vocabulario = _vocabulario_es()
    if clave in vocabulario:
        return original
    # Plurales regulares que no estén listados expresamente siguen siendo
    # vocablos legítimos: «descongelaciones» nunca debe dividirse como
    # «descongelacion es» solo porque «es» sea un nexo frecuente.
    if ((clave.endswith('es') and clave[:-2] in vocabulario) or
            (clave.endswith('s') and clave[:-1] in vocabulario)):
        return original
    # Formas verbales correctamente conjugadas pueden faltar del léxico OCR.
    # Ej.: «procesará» es «procesar» + «á», no «proc es ará».
    for terminacion in ('íamos', 'íais', 'ían', 'ías', 'ía', 'emos', 'éis',
                        'án', 'ás', 'é', 'á'):
        if clave.endswith(terminacion) and clave[:-len(terminacion)].endswith(('ar','er','ir')):
            if clave[:-len(terminacion)] in vocabulario:
                return original
    n = len(clave)
    # Preparar segmentos: no separar palabras de una letra ni trozos pequeños
    # que no sean nexos reales. El mínimo de longitud evita ruido OCR.
    rutas = [[] for _ in range(n + 1)]
    rutas[n] = [()]
    for i in range(n - 2, -1, -1):
        alternativas = []
        for j in range(i+2, min(n, i+30)+1):
            trozo = clave[i:j]
            # Trozos cortos como «proc», «ara», «ción» producen falsas
            # divisiones en verbos y términos médicos; permitir solo los
            # conectores gramaticales o palabras de al menos cuatro letras.
            if (trozo not in vocabulario or trozo in _FALSOS_FRAGMENTOS or
                    (len(trozo) < 4 and trozo not in _NEXOS_ES)):
                continue
            for sufijo in rutas[j]:
                partes = (trozo,) + sufijo
                if len(partes) <= 5:
                    alternativas.append(partes)
        # Limitar hipótesis para no aumentar el coste en palabras largas.
        rutas[i] = alternativas[:70]
    alternativas = []
    for partes in rutas[0]:
        if not 2 <= len(partes) <= 5:
            continue
        if not (any(p in _NEXOS_ES for p in partes) or
                (len(partes) == 2 and min(map(len, partes)) >= 5)):
            continue
        if original.isupper() and not any(p in _NEXOS_ES for p in partes):
            continue
        puntuacion = (sum(4 if p in _NEXOS_ES else 0 for p in partes)
                      + sum(min(len(p), 8) / 5 for p in partes)
                      - 2.8 * (len(partes) - 2))
        alternativas.append((puntuacion, partes))
    if not alternativas:
        return original
    # Verbos con pronombre enclítico son *una sola palabra* en español:
    # refrigerarse, centrifugarse, retirarla, procesarlo, obtenerla…
    # No separar el sufijo solo porque ambas partes figuren en el léxico.
    pronombres = {'se', 'lo', 'la', 'los', 'las', 'le', 'les', 'me', 'te', 'nos'}
    alternativas = [
        (puntos, partes) for puntos, partes in alternativas
        if not (partes[-1] in pronombres and len(partes) >= 2
                and partes[-2].endswith(('ar', 'er', 'ir', 'ando', 'iendo', 'ado', 'ido')))
    ]
    if not alternativas:
        return original
    alternativas.sort(reverse=True)
    mejor_puntos, mejor = alternativas[0]
    # Ante ambigüedad entre distintas segmentaciones, no forzar la separación.
    if len(alternativas) > 1 and mejor_puntos - alternativas[1][0] < 1.5:
        return original
    # Se conserva exactamente la capitalización de la palabra reconocida.
    resultado = []
    i = 0
    for parte in mejor:
        resultado.append(original[i:i+len(parte)])
        i += len(parte)
    return ' '.join(resultado)


def _separar_espacios_ocr(texto: str) -> str:
    return _PALABRA.sub(lambda m: _segmentar_palabra_ocr(m.group(1)), str(texto or ''))


def separar_uniones_evidentes(texto: str) -> str:
    """Recupera espacios respaldados por vocabulario, sin tocar números ni códigos.

    Utilizable también para encabezados tabulares de PDFs digitales, que
    pueden saltarse la normalización propia de la modalidad Óptica.
    No infiere términos clínicos nuevos cuando la segmentación es ambigua.
    """
    return _separar_espacios_ocr(texto)


def corregir_texto_lectura_optica(texto: str) -> str:
    """Corrige confusiones 0/o y acentos de términos reconocidos.

    No utiliza similitud difusa: evitar cambiar una palabra correcta por
    otra clínica de significado distinto es más importante que completar
    todas las correcciones posibles.
    """
    def corregir(match):
        palabra = match.group(1)
        # Cualquier cifra no nula indica probable identificador, resultado,
        # unidad o modelo. Tampoco tocar secuencias totalmente numéricas.
        if re.search(r"[1-9]", palabra) or not re.search(r"[a-záéíóúüñ]", palabra, re.I):
            return palabra
        # 0 por O: solo se permite si el resultado está en el léxico.
        candidato = palabra.replace("0", "o")
        canonica = _LEXICO.get(_base(candidato))
        if not canonica:
            return palabra
        # Evitar alterar palabras correctas únicamente por capitalización.
        if palabra.casefold() == canonica:
            return palabra
        return _forma_habitual(palabra, canonica)

    return _normalizar_vinetas_opticas(_separar_espacios_ocr(_PALABRA.sub(corregir, str(texto or ""))))
