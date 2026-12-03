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
Espermático Espermática Espermáticos Espermáticas Espermatozoide Espermatozoides
Eyaculado Eyaculación Leucocito Leucocitos Motilidad Morfología Vitalidad
Citomegalovirus Anticitomegalovirus Inmunofluorescencia Fitohemaglutinina
Cromosomopatía Mieloperoxidasa Anticardiolipina Inmunorreumatología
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
# Raíces productivas de terminología biomédica: el hecho de que un
# prefijo figure en el léxico no demuestra que sea una palabra aislada.
_RAICES_MEDICAS = frozenset("""
    anti auto bio cardio cito electro entero hemato hemo hiper hipo histo
    inmuno leuco macro micro mio neuro onco osteo para proto pseudo radio
    sero trombo uro viro
""".split())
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
    # Preferir vocablos completos si todas las demás lecturas son meras
    # subdivisiones de estos mismos vocablos. Evita «limit es inferior es»
    # y la ambigüedad artificial creada por abreviaturas del diccionario.
    def posible_compuesto(p):
        return (p[0] in _RAICES_MEDICAS - _NEXOS_ES and p[1] not in _NEXOS_ES)

    candidatas = [p for p in rutas[0] if 2 <= len(p) <= 5
                  and not posible_compuesto(p)]
    if candidatas:
        minimo = min(map(len, candidatas))
        breves = [p for p in candidatas if len(p) == minimo]
        if len(breves) == 1:
            partes = breves[0]
            def cortes(p):
                return {sum(map(len, p[:i])) for i in range(1, len(p))}
            if (all(cortes(partes) <= cortes(p) for p in candidatas)
                    and (any(p in _NEXOS_ES for p in partes) or
                         (len(partes) == 2 and min(map(len, partes)) >= 5
                          and (not original.isupper() or
                               any(p in _LEXICO or p in _PALABRAS_CONTEXTO for p in partes))))):
                # No eludir la protección de infinitivos con enclíticos.
                if not (partes[-1] in {'se','lo','la','los','las','le','les','me','te','nos'}
                        and partes[-2].endswith(('ar','er','ir','ando','iendo','ado','ido'))):
                    return ' '.join(original[sum(map(len, partes[:i])):
                                             sum(map(len, partes[:i+1]))]
                                    for i in range(len(partes)))
    alternativas = []
    for partes in candidatas:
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


# Las conjunciones de una letra necesitan contexto en AMBOS lados. El
# segmentador de palabras aisladas excluye deliberadamente esos fragmentos.
_CONJUNCIONES = frozenset('oyeu')


def separar_conjunciones_unidas(texto: str) -> str:
    """Recupera una conjunción pegada a uno o ambos vocablos de una frase.

    Solo se inserta espacio si los dos términos existen en el vocabulario,
    al menos uno es de contexto de laboratorio y el fragmento unido no es
    por sí mismo una palabra reconocida. No se añaden letras ni se decide
    entre alternativas ambiguas. No se atraviesan saltos de línea ni códigos.
    """
    texto = str(texto or '')
    vocabulario = _vocabulario_es()
    tokens = list(_PALABRA.finditer(texto))

    def conocido(palabra):
        return (len(palabra) >= 4 and palabra.isalpha()
                and (palabra.islower() or palabra.istitle() or palabra.isupper())
                and _base(palabra) in vocabulario)

    def par_valido(izquierda, conjuncion, derecha):
        if not (conocido(izquierda) and conocido(derecha)):
            return False
        if not ({_base(izquierda), _base(derecha)} & _PALABRAS_CONTEXTO):
            return False
        c = conjuncion.casefold()
        if c not in _CONJUNCIONES:
            return False
        # «e» y «u» solo son variantes gramaticales ante el sonido /i/ u /o/.
        d = _base(derecha)
        return (c not in ('e', 'u') or
                (c == 'e' and d.startswith(('i', 'hi'))) or
                (c == 'u' and d.startswith(('o', 'ho'))))

    def es_codigo(m):
        a, b = m.span()
        return ((a >= 2 and texto[a-1] in '-_/' and texto[a-2].isalnum()) or
                (b + 1 < len(texto) and texto[b] in '-_/' and texto[b+1].isalnum()))

    cambios = []
    for i, m in enumerate(tokens):
        palabra = m.group(1)
        if (len(palabra) < 5 or len(palabra) > 42 or not palabra.isalpha()
                or _base(palabra) in vocabulario or es_codigo(m)):
            continue
        opciones = set()
        # Ambos espacios perdidos: «SuerooPlasma», «sangreyorina».
        for j in range(4, len(palabra) - 4):
            if par_valido(palabra[:j], palabra[j], palabra[j+1:]):
                opciones.add(palabra[:j] + ' ' + palabra[j] + ' ' + palabra[j+1:])
        # Solo un espacio perdido: «Sueroo Plasma» o «Suero oPlasma».
        if i + 1 < len(tokens):
            sig = tokens[i+1]
            if (not es_codigo(sig) and re.fullmatch(r'[ \t]+', texto[m.end():sig.start()])
                    and par_valido(palabra[:-1], palabra[-1], sig.group(1))):
                opciones.add(palabra[:-1] + ' ' + palabra[-1])
        if i:
            ant = tokens[i-1]
            if (not es_codigo(ant) and re.fullmatch(r'[ \t]+', texto[ant.end():m.start()])
                    and par_valido(ant.group(1), palabra[0], palabra[1:])):
                opciones.add(palabra[0] + ' ' + palabra[1:])
        if len(opciones) == 1:
            cambios.append((m.start(), m.end(), opciones.pop()))
    for inicio, fin, reemplazo in reversed(cambios):
        texto = texto[:inicio] + reemplazo + texto[fin:]
    return texto


def unir_fragmentos_evidentes(texto: str) -> str:
    """Elimina espacios espurios dentro de palabras respaldadas por el léxico.

    No cruza renglones, tabulaciones ni separadores de celdas. Conserva las
    letras originales y no une dos palabras válidas, códigos ni unidades.
    """
    texto = str(texto or '')
    vocabulario = _vocabulario_es()
    def conocido(fragmento):
        return fragmento in vocabulario or fragmento in {'a', 'e', 'i', 'o', 'u', 'y'}

    tokens = list(_PALABRA.finditer(texto))

    def frontera_segura(m, lado):
        pos = m.start() - 1 if lado == -1 else m.end()
        if not 0 <= pos < len(texto):
            return True
        signo = texto[pos]
        if signo in '-_–−':
            return False
        if signo == '/':
            # Permitir muestras separadas por /, pero no códigos o unidades.
            vecino = (re.search(r'[\w]+$', texto[:pos]) if lado == -1
                      else re.match(r'[\w]+', texto[pos+1:]))
            return bool(vecino and _base(vecino.group()) in _PALABRAS_CONTEXTO)
        return True

    # Tres o cuatro fragmentos también pueden proceder de un único glifo
    # mal espaciado. Si todos son vocablos del diccionario, exigir un término
    # clínico explícito y un fragmento interior sin función gramatical.
    multiples = []
    for i in range(len(tokens)):
        for n in (3, 4):
            grupo = tokens[i:i+n]
            if len(grupo) != n or any(texto[a.end():b.start()] != ' '
                                      for a,b in zip(grupo, grupo[1:])):
                continue
            partes = [m.group(1) for m in grupo]
            palabra = ''.join(partes)
            claves = [_base(p) for p in partes]
            clave = _base(palabra)
            if (not all(p.isalpha() and len(p) >= 2 for p in partes)
                    or not 6 <= len(palabra) <= 42
                    or not (palabra.islower() or palabra.istitle() or palabra.isupper())
                    or clave not in vocabulario
                    or any(k in _PALABRAS_CONTEXTO for k in claves)
                    or not (frontera_segura(grupo[0], -1) and frontera_segura(grupo[-1], 1))):
                continue
            if any(k in _NEXOS_ES for k in claves[1:-1]):
                continue
            if all(conocido(k) for k in claves) and not (
                    clave in _LEXICO and any(len(k) <= 4 for k in claves[1:-1])):
                continue
            if palabra.isupper() and clave not in _LEXICO:
                continue
            multiples.append((i, i+n, grupo[0].start(), grupo[-1].end(), palabra))
    if multiples:
        cambios = [m for m in multiples if not any(m != otro and
                   m[0] < otro[1] and otro[0] < m[1] for otro in multiples)]
        if cambios:
            for _, _, inicio, fin, palabra in reversed(cambios):
                texto = texto[:inicio] + palabra + texto[fin:]
            return unir_fragmentos_evidentes(texto)

    propuestas = []
    for i, (a, b) in enumerate(zip(tokens, tokens[1:])):
        if texto[a.end():b.start()] != ' ':
            continue
        izq, der = a.group(1), b.group(1)
        palabra = izq + der
        if not (5 <= len(palabra) <= 42 and palabra.isalpha()):
            continue
        if not (palabra.islower() or palabra.istitle() or palabra.isupper()):
            continue
        x, y, clave = _base(izq), _base(der), _base(palabra)
        if clave not in vocabulario or (conocido(x) and conocido(y)):
            continue
        # Una letra junto a un vocablo ya válido puede ser un grupo, unidad
        # o identificador (p. ej. «Factor V»), no un espacio OCR espurio.
        if min(len(izq), len(der)) == 1 and (
                (len(izq) == 1 and conocido(y)) or
                (len(der) == 1 and conocido(x))):
            continue
        if palabra.isupper() and clave not in (_PALABRAS_CONTEXTO | _LEXICO.keys()):
            continue
        if not (frontera_segura(a, -1) and frontera_segura(b, 1)):
            continue
        propuestas.append((i, a.end(), b.start()))
    # Si un fragmento admite uniones a ambos lados, no elegir por orden.
    indices = {i for i, _, _ in propuestas}
    for i, inicio, fin in reversed(propuestas):
        if i-1 not in indices and i+1 not in indices:
            texto = texto[:inicio] + texto[fin:]
    return texto


def _separar_espacios_ocr(texto: str) -> str:
    texto = unir_fragmentos_evidentes(texto)
    texto = separar_conjunciones_unidas(texto)
    return _PALABRA.sub(lambda m: _segmentar_palabra_ocr(m.group(1)), texto)


def separar_uniones_evidentes(texto: str) -> str:
    """Recupera espacios respaldados por vocabulario, sin tocar números ni códigos.

    Utilizable también para encabezados tabulares de PDFs digitales, que
    pueden saltarse la normalización propia de la modalidad Óptica.
    No infiere términos clínicos nuevos cuando la segmentación es ambigua.
    """
    return _separar_espacios_ocr(texto)


def espaciado_etiquetas_tabulares(texto: str) -> str:
    """Separa rótulos de sus unidades sin alterar códigos ni magnitudes."""
    vocabulario = _vocabulario_es()
    def separar(m):
        palabra = m.group(1)
        return palabra + (' ' if _base(palabra) in vocabulario else '')
    texto = re.sub(r'(?<![\w/-])([A-Za-zÁÉÍÓÚÜÑáéíóúüñ]{4,})(?=\()',
                   separar, str(texto or ''))
    texto = re.sub(r'(?i)(?<!\w)(N[°º])(?=[a-záéíóúüñ]{3,}\b)', r'\1 ', texto)
    texto = re.sub(r'(?<=[A-Za-zÁÉÍÓÚÜÑáéíóúüñ)])(?=%)', ' ', texto)
    return texto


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

    separado = _separar_espacios_ocr(_PALABRA.sub(corregir, str(texto or "")))
    # Los términos que solo aparecen al recuperar los espacios necesitan
    # la misma normalización de acentos que los vocablos aislados.
    return _normalizar_vinetas_opticas(_PALABRA.sub(corregir, separado))
