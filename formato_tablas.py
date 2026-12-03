"""Presentación transversal de información tabular para las fichas de SIGIP.

No modifica la identidad del examen ni asigna campos; convierte únicamente
estructuras tabulares reconocibles a texto de varias líneas. Este módulo es
compartido por las áreas y los perfiles de laboratorio.
"""
from __future__ import annotations

import re
import lenguaje_ocr
from collections.abc import Mapping
from collections import Counter


_NO_TABULARES = frozenset({
    'Nombre LIS', 'Código', 'Fecha actualización',
    'Actualizado por', 'Autorizado por', 'Laboratorio de procesamiento',
    'Referencias',
})


def _celda(valor):
    """El salto interno del encabezado es un ajuste visual, no otra fila."""
    original = re.sub(r'(?<=[A-Za-z0-9])\s*\n\s*(?=\+$)', '', str(valor or ''))
    contenido = ' '.join(original.replace('\xa0', ' ').split())
    # Las celdas recuperadas de un PDF digital no necesariamente pasan por
    # la ruta OCR: también pueden contener palabras unidas por el extractor.
    contenido = lenguaje_ocr.espaciado_etiquetas_tabulares(
        lenguaje_ocr.separar_uniones_evidentes(contenido))
    # Separaciones tipográficas frecuentes de celdas compactadas al leer
    # PDFs. Se conserva el valor clínico y se interviene solo en palabras o
    # unidades identificables (nunca deducir temperatura ni unidades).
    contenido = re.sub(r'(?i)\bSin\s*informaci[oó]n\b', 'Sin información', contenido)
    contenido = re.sub(r'(?i)(?<=\d)\s*(?=hrs?\b|horas?\b|meses?\b|d[ií]as?\b)',
                       ' ', contenido)
    return contenido


def _valor_numerico_tabular(texto):
    """Señal estructural de una celda de dato; no interpreta su significado."""
    return bool(re.search(r"\d", texto) and len(texto) <= 90 and
                not re.search(r"https?://|[.!?]\s+[A-ZÁÉÍÓÚ]", texto, re.I))


def _filas_sin_encabezado(filas, *, desde_pdf=False):
    """Tablas de parámetros o grupos sin cabecera, con celdas ya delimitadas.

    Solo usa las posiciones de la matriz original. No infiere nombres de
    columnas; las etiquetas de la primera y segunda columna son textuales.
    Una única fila es aceptable solo desde un detector real de tablas PDF.
    """
    if not filas or len(filas) < (1 if desde_pdf else 2):
        return ''
    ancho = len(filas[0])
    if ancho not in (2, 3) or any(len(f) != ancho for f in filas):
        return ''
    celdas = [[_celda(c) for c in f] for f in filas]
    # Dos columnas: pares parámetro / valor (incluidos grupos de referencia).
    if ancho == 2:
        if not all(f[0] and f[1] for f in celdas):
            return ''
        if not any(_valor_numerico_tabular(f[1]) for f in celdas):
            return ''
        if any(len(f[0]) > 85 or len(f[1]) > 150 for f in celdas):
            return ''
        return '\n'.join(f'{fila[0]}: {fila[1]}' for fila in celdas)
    # Tres columnas: categoría principal (puede continuar en blanco),
    # subcategoría y valor. No inventar «Grupo» ni «Valor» como etiquetas.
    if not celdas[0][0] or not all(f[1] and f[2] for f in celdas):
        return ''
    if not all(re.match(r'^[<>≤≥≈~]?\s*[+-]?\d', f[2]) or
               re.fullmatch(r'(?i:sin informaci[oó]n|no detectable|indetectable|'
                            r'positivo|negativo|reactivo|no reactivo)', f[2])
               for f in celdas):
        return ''
    if any(len(f[1]) > 85 or len(f[2]) > 150 for f in celdas):
        return ''
    bloques = []
    grupo = ''
    lineas = []
    for fila in celdas:
        if fila[0] and fila[0] != grupo:
            if lineas:
                bloques.append('\n'.join(lineas))
            grupo = fila[0]
            lineas = [grupo]
        lineas.append(f'{fila[1]}: {fila[2]}')
    if lineas:
        bloques.append('\n'.join(lineas))
    return '\n\n'.join(bloques)


def _encabezados_multinivel(filas):
    """Reconoce dos filas de encabezados cuando hay agrupación de columnas.

    Ejemplo: «Estabilidad | Temperatura | [fusionada]» +
    «Muestra | Ambiente | Refrigerada». Un encabezado vacío hereda SOLO
    la etiqueta de nivel superior situada a su izquierda, nunca un valor.
    """
    if len(filas) < 3:
        return None
    top = [_celda(x) for x in filas[0]]
    sub = [_celda(x) for x in filas[1]]
    if len(top) != len(sub) or len(sub) < 3:
        return None
    if not any(x == '' for x in top[1:]):
        return None
    # Las celdas «Edad» y «Ratio» pueden abarcar ambas filas de encabezado.
    # Solo admitir un subtítulo vacío cuando tiene su propio título superior.
    if any(not a and not b for a,b in zip(top,sub)):
        return None
    if any(_valor_numerico_tabular(x) for x in sub if x):
        # Las unidades explícitas de un encabezado son etiquetas, no datos.
        if not all(not x or re.fullmatch(r'(?:%|[x×]\s*10[0-9⁰¹²³⁴⁵⁶⁷⁸⁹^]+\s*/\s*[A-Za-zµμ]+)', x) for x in sub):
            return None
    if not all(len(row) <= len(sub) for row in filas[2:]):
        return None
    etiquetas = []
    anterior = ''
    for i, (superior, inferior) in enumerate(zip(top, sub)):
        if superior:
            anterior = superior
        # La primera columna identifica filas; conservar el título inferior.
        if not inferior:
            etiquetas.append(superior)
        elif i == 0 or not anterior or anterior.casefold() == inferior.casefold():
            etiquetas.append(inferior)
        else:
            etiquetas.append(f'{anterior} - {inferior}')
    return [etiquetas, *filas[2:]]


def matriz_vertical(filas, *, desde_pdf=False):
    """Presenta tablas estructuradas como pares encabezado/valor por renglón.

    La fuente puede ser cualquier laboratorio, campo o área: no contiene
    palabras clave clínicas. Se respetan posiciones originales, celdas vacías
    y agrupaciones; no se rellenan valores ausentes ni se adivinan columnas.
    """
    if not isinstance(filas, (list, tuple)) or len(filas) < 1:
        return ''
    if not all(isinstance(f, (list, tuple)) for f in filas):
        return ''
    if len(filas) < 2:
        return _filas_sin_encabezado(filas, desde_pdf=desde_pdf)
    cabecera = [_celda(x) for x in filas[0]]
    if len(cabecera) < 2 or not any(cabecera[1:]):
        sin_cab = _filas_sin_encabezado(filas, desde_pdf=desde_pdf)
        return sin_cab
    if any(len(fila) > len(cabecera) for fila in filas[1:]):
        return ''
    # Evitar considerar una fila de datos numéricos como cabecera.
    if any(_valor_numerico_tabular(t) for t in cabecera[1:]):
        sin_cab = _filas_sin_encabezado(filas, desde_pdf=desde_pdf)
        if sin_cab:
            return sin_cab
    # Para matrices de 3 columnas con grupo y subcategoría sin títulos.
    if len(cabecera) == 3 and len(filas) >= 2 and not _valor_numerico_tabular(cabecera[1]):
        sin_cab = _filas_sin_encabezado(filas, desde_pdf=desde_pdf)
        if sin_cab and any(not str(f[0] or '').strip() for f in filas[1:]):
            return sin_cab
    multi = _encabezados_multinivel(filas)
    if multi is not None:
        return matriz_vertical(multi, desde_pdf=desde_pdf)
    # Tablas «Parámetro | Valor» se convierten en pares sin repetir títulos.
    pares_genericos = len(cabecera) == 2 and cabecera[0].casefold() in {
        'parámetro', 'parametro', 'condición', 'condicion', 'variable',
        'característica', 'caracteristica', 'concepto', 'campo', 'tipo',
    } and cabecera[1].casefold() in {'valor', 'resultado', 'dato', 'información', 'informacion'}
    # Tablas directas de dos columnas sin título genérico: conservar todos
    # los pares, sin perder la primera fila por asumir que es cabecera.
    if len(cabecera) == 2 and not pares_genericos:
        primera_parece_titulo = (not _valor_numerico_tabular(cabecera[1]) and
            any(len(f) > 1 and _valor_numerico_tabular(_celda(f[1]))
                for f in filas[1:]))
        if not primera_parece_titulo:
            sin_cab = _filas_sin_encabezado(filas, desde_pdf=desde_pdf)
            if sin_cab:
                return sin_cab
    grupos = []
    for fila in filas[1:]:
        if not fila:
            continue
        valores = [_celda(fila[i]) if i < len(fila) else '' for i in range(len(cabecera))]
        if not any(valores):
            continue
        titulo_fila = valores[0]
        if pares_genericos:
            if titulo_fila and valores[1]:
                grupos.append(f'{titulo_fila}: {valores[1]}')
            continue
        pares = [f'{cabecera[i]}: {valores[i]}' for i in range(1, len(cabecera))
                 if cabecera[i] and valores[i]]
        if not pares:
            continue
        if titulo_fila:
            grupos.append(cabecera[0] + ': ' + titulo_fila + '\n' + '\n'.join(pares))
        else:
            grupos.append('\n'.join(pares))
    return ('\n' if pares_genericos else '\n\n').join(grupos)


_ETIQUETA = re.compile(r'^\s*[^|\n:：]{2,100}\s*[:：]\s*\S')
# Las distintas rutas de PDF/OCR y las carteras no comparten siempre el
# separador exacto « | ». Solo se transforman estructuras reconocibles.
_SEPARADOR_COLUMNA = re.compile(r'\s*\|\s*|\t+| {2,}')
_SEPARADOR_PARES = re.compile(r'\s*\|\s*|\t+|;[ \t]+')


def _columnas_tabulares(linea):
    """Columnas reconocidas, nunca un salto por mero espacio entre palabras."""
    if '|' not in linea and '\t' not in linea and not re.search(r' {2,}', linea):
        return None
    partes = [_celda(p) for p in _SEPARADOR_COLUMNA.split(linea)]
    if 2 <= len(partes) <= 24 and any(partes):
        return partes
    return None


def _filas_tabulares(lineas):
    """Reconoce un bloque matriz de encabezados y valores con columnas fijas.

    Requiere dos filas completas de igual longitud: una sola línea con barras
    puede ser texto normal (PCR | ELISA), no evidencia de una tabla.
    """
    if len(lineas) < 2:
        return ''
    filas = [_columnas_tabulares(linea) for linea in lineas]
    if any(fila is None for fila in filas) or len({len(fila) for fila in filas}) != 1:
        return ''
    if len(filas[0]) < 2 or not all(filas[0]):
        return ''
    # Una fila ya etiquetada ("A: 1 | B: 2") contiene valores, no títulos
    # de columnas: procesar cada línea por separado, no crear otra matriz.
    if all(_ETIQUETA.match(c) for c in filas[0]):
        return ''
    # No dividir números de tiempo ni códigos bajo la apariencia de encabezados.
    if any(re.fullmatch(r'[+\-]?\d+(?:[.,:]\d+)*', c) for c in filas[0]):
        return ''
    return matriz_vertical(filas)


def valor_vertical(valor):
    """Conserva tablas documentales como «Encabezado: valor» por línea.

    Acepta pares separados por barras con o sin espacios, tabulaciones o
    punto y coma, así como matrices con varias filas y encabezados reales.
    Mantiene intactos los párrafos y listas que no permiten demostrar una
    relación encabezado/valor. El valor completo sigue en la ficha y Excel;
    AG Grid solo muestra una vista abreviada con filas de altura fija.
    """
    if not isinstance(valor, str) or (not any(c in valor for c in '|\t;')
                                       and not re.search(r' {2,}', valor)):
        return valor
    lineas = valor.split('\n')
    salida = []
    indice = 0
    while indice < len(lineas):
        # Matriz de varias líneas con el mismo número de columnas. Respetar
        # la posición original, sin emparejar celdas por proximidad textual.
        bloque = []
        j = indice
        while j < len(lineas) and _columnas_tabulares(lineas[j]) is not None:
            bloque.append(lineas[j])
            j += 1
        if len(bloque) >= 2:
            matriz = _filas_tabulares(bloque)
            if matriz:
                salida.append(matriz)
                indice = j
                continue
        linea = lineas[indice]
        # Una sola línea solo es tabular si TODOS sus fragmentos expresan
        # etiquetas explícitas; una fórmula o enumeración permanece intacta.
        if '|' in linea or '\t' in linea or '; ' in linea:
            partes = [p.strip() for p in _SEPARADOR_PARES.split(linea)]
            if len(partes) >= 2 and all(_ETIQUETA.match(p) for p in partes):
                salida.extend(partes)
            else:
                salida.append(linea)
        else:
            salida.append(linea)
        indice += 1
    return '\n'.join(salida)



# «Valores de referencia» puede contener varias cifras procedentes de una
# matriz que el PDF transformó en «rango | rango», sin escribir «Etiqueta:».
# Los demás campos no deben convertir listas como «PCR | ELISA» en tablas.
_POBLACION_REFERENCIA = re.compile(
    r'^(?P<grupo>(?:hombres?|mujeres?|varones?|adultos?|pedi[aá]tricos?|'
    r'ni[nñ]os?|ni[nñ]as?|neonatos?|reci[eé]n nacidos|embarazadas?|'
    r'lactantes?)(?:\s*\([^()]{1,55}\))?)\s+'
    r'(?P<valor>(?:[<>≤≥≈]\s*)?-?\d.*)$', re.I)


def _parece_medida_referencia(fragmento):
    """Un rango o medición breve, no un párrafo ni una técnica analítica."""
    t = str(fragmento or '').strip()
    if not (1 <= len(t) <= 125) or not re.search(r'\d', t):
        return False
    if re.search(r'https?://|\b(?:página|figura|tabla\s+\d+)\b', t, re.I):
        return False
    # Un simple año o una cifra de referencia bibliográfica no es una medida.
    if re.fullmatch(r'\d{1,4}', t):
        return False
    return bool(re.search(
        r'[<>≤≥±%µμ°/]|\d\s*[-–—]\s*\d|\d\s+(?:a|hasta)\s+\d|'
        r'\b(?:mg|g|mmol|mol|ng|pg|m[uú]l|ml|l|ui|iu|u|s|seg|h|horas?|'
        r'd[ií]as?|a[nñ]os?|mmhg|copias?)\b', t, re.I))


# Algunos convertidores PDF/OCR entregan una tabla completa como UNA sola
# oración, sin separadores de columna: «Edad Niña (ng/ml) 1 mes a 1 año
# 0.79 – 16.71 ... Mujer (ng/ml) Fase folicular 0.13 – 1.05 ...».
# En ese caso el formato matricial ya no existe. Solo reconstruimos filas si
# hay varios intervalos inequívocos y etiquetas de grupo reconocibles; no
# interpretamos números aislados ni completamos datos por conjeturas.
_GRUPO_REFERENCIA_APLANADA = re.compile(
    r'(?<!\w)(?:niñ[ao]s?|mujer(?:es)?|hombres?|var[oó]n(?:es)?|'
    r'adultos?|pedi[aá]tricos?|lactantes?|neonatos?|'
    r'reci[eé]n\s+nacidos?|embarazadas?)'
    r'(?:\s*\([^()\n]{1,55}\))?', re.I)
_RANGO_REFERENCIA_APLANADA = re.compile(
    r'(?<![\w.,])(?:[<>≤≥≈]\s*)?-?\d{1,6}(?:[.,]\d+)?'
    r'\s*[-–—]\s*-?\d{1,6}(?:[.,]\d+)?(?!\w)', re.I)
_EDAD_REFERENCIA_APLANADA = re.compile(
    r'\d{1,3}\s*(?:mes(?:es)?|a[nñ]os?|semanas?|d[ií]as?)\s*'
    r'(?:a|hasta|[-–])\s*\d{1,3}\s*'
    r'(?:mes(?:es)?|a[nñ]os?|semanas?|d[ií]as?)', re.I)
_ETIQUETA_REFERENCIA_APLANADA = re.compile(
    r'(?:fase\s+[a-záéíóúüñ][a-záéíóúüñ\s/-]{1,55}|'
    r'(?:pre|post)\s+[a-záéíóúüñ][a-záéíóúüñ\s/-]{1,55})', re.I)


def _referencias_aplanadas_con_grupos(valor):
    """Recupera encabezados y rangos de una tabla de referencias aplanada.

    Requiere grupos explícitos («Niña», «Mujer», etc.), rangos medidos y
    edades o categorías claramente asociables. Si falta cualquiera de esas
    evidencias, deja el valor intacto: separar una frase a ojo podría alterar
    el significado clínico. No inventa unidades ni etiquetas de edades.
    """
    if not isinstance(valor, str) or len(valor) > 6500:
        return None
    lineas = [t.strip() for t in valor.splitlines() if t.strip()]
    if len(lineas) > 3 or any(_ETIQUETA.match(linea) for linea in lineas):
        return None  # Ya existe una estructura vertical real.
    texto = ' '.join(valor.split())
    intervalos = list(_RANGO_REFERENCIA_APLANADA.finditer(texto))
    if len(intervalos) < 2 or len(intervalos) > 35:
        return None
    prefijos = []
    anterior = 0
    for intervalo in intervalos:
        prefijos.append(texto[anterior:intervalo.start()].strip(' \t;|'))
        anterior = intervalo.end()
    if texto[anterior:].strip(' \t;|.,'):
        return None  # Hay texto extra no explicado por ninguna celda.
    if not _GRUPO_REFERENCIA_APLANADA.search(texto):
        return None

    entradas = []
    grupo_actual = ''
    for prefijo, intervalo in zip(prefijos, intervalos):
        encontrados = list(_GRUPO_REFERENCIA_APLANADA.finditer(prefijo))
        if len(encontrados) > 1:
            return None
        if encontrados:
            m = encontrados[0]
            previo = prefijo[:m.start()].strip()
            # «Edad» puede figurar como encabezado de la primera columna.
            if previo and previo.casefold().rstrip(':') not in ('edad', 'grupo', 'población', 'poblacion'):
                return None
            grupo_actual = m.group().strip()
            etiqueta = prefijo[m.end():].strip(' :;,')
        else:
            if not grupo_actual:
                return None
            etiqueta = prefijo.strip(' :;,')
        if not grupo_actual:
            return None
        if etiqueta:
            edad = _EDAD_REFERENCIA_APLANADA.fullmatch(etiqueta)
            if edad:
                tipo = 'edad'
            elif _ETIQUETA_REFERENCIA_APLANADA.fullmatch(etiqueta):
                tipo = 'categoria'
            else:
                return None
        else:
            tipo = 'sin_categoria'
            if not encontrados:
                return None  # Intervalo sin etiqueta propia, asociación incierta.
        entradas.append((grupo_actual, tipo, etiqueta, intervalo.group().strip()))

    # Requiere evidencia de varios valores con etiquetas (no prosa numérica).
    if len(entradas) < 2 or not (
        any(t != 'sin_categoria' for _, t, _, _ in entradas) or
        len({g for g, _, _, _ in entradas}) >= 2
    ):
        return None
    # Separa grupos y registros de edad, pero no cada fase de una misma
    # población: todas las fases quedan legibles en líneas independientes.
    salida = []
    grupo_previo = None
    for grupo, tipo, etiqueta, rango in entradas:
        if salida and (grupo != grupo_previo or tipo == 'edad'):
            salida.append('')
        if tipo == 'edad':
            salida.extend((f'Edad: {etiqueta}', f'{grupo}: {rango}'))
        elif tipo == 'categoria':
            if grupo != grupo_previo:
                salida.append(grupo)
            salida.append(f'{etiqueta}: {rango}')
        else:
            salida.append(f'{grupo}: {rango}')
        grupo_previo = grupo
    return '\n'.join(salida)


def referencias_verticales(valor):
    """Conserva cada intervalo de una tabla de referencias en su propia línea.

    La etiqueta de grupo solo se añade si está explícita en el texto. Los
    separadores no son suficientes para inferir encabezados o valores clínicos.
    """
    if not isinstance(valor, str):
        return valor
    desde_tabla_aplanada = _referencias_aplanadas_con_grupos(valor)
    if desde_tabla_aplanada is not None:
        return desde_tabla_aplanada
    original = valor_vertical(valor)
    salida = []
    for linea in original.split('\n'):
        fragmentos = [linea]
        if '|' in linea or '\t' in linea or '; ' in linea:
            posibles = [s.strip() for s in _SEPARADOR_PARES.split(linea)]
            if len(posibles) >= 2 and all(_parece_medida_referencia(s) for s in posibles):
                fragmentos = posibles
        for fragmento in fragmentos:
            m = _POBLACION_REFERENCIA.match(fragmento.strip())
            if m and _parece_medida_referencia(m.group('valor')):
                salida.append(m.group('grupo').strip() + ': ' + m.group('valor').strip())
            else:
                salida.append(fragmento)
    # Una celda de encabezado seguida de su valor puede aparecer como dos
    # bloques separados en el PDF. Solo unirla si el encabezado explicita
    # un grupo clínico y la siguiente línea empieza por una medida.
    agrupadas = []
    indice = 0
    while indice < len(salida):
        etiqueta = salida[indice].strip()
        medida = salida[indice + 1].strip() if indice + 1 < len(salida) else ''
        if (re.fullmatch(
                r'(?:hombres?|mujeres?|varones?|adultos?|pedi[aá]tricos?|'
                r'ni[nñ]os?|ni[nñ]as?|neonatos?|reci[eé]n nacidos|embarazadas?|'
                r'lactantes?)(?:\s*\([^()]{1,55}\))?', etiqueta, re.I)
                and ':' not in medida and '：' not in medida
                and re.match(r'^(?:[<>≤≥≈]\s*)?-?\d', medida)
                and _parece_medida_referencia(medida)):
            agrupadas.append(etiqueta + ': ' + medida)
            indice += 2
        else:
            agrupadas.append(salida[indice])
            indice += 1
    return '\n'.join(agrupadas)


def es_referencia_estructurada(valor):
    """Distingue una tabla clínica multilínea de una explicación en prosa.

    Los números sin etiqueta pueden venir de una tabla real: conservarlos
    separados y no reducirlos a la primera línea por falta de dos puntos.
    """
    if es_tabla_vertical(valor):
        return True
    if not isinstance(valor, str):
        return False
    lineas = [s.strip() for s in valor.splitlines() if s.strip()]
    # La reconstrucción de un PDF aplanado incluye etiquetas aisladas de
    # población («Mujer (ng/ml)») seguidas de sus fases: también es tabla.
    if (len(lineas) >= 3 and
        sum(bool(_ETIQUETA.match(linea)) for linea in lineas) >= 2 and
        all(_ETIQUETA.match(linea) or
            _GRUPO_REFERENCIA_APLANADA.fullmatch(linea)
            for linea in lineas)):
        return True
    return (len(lineas) >= 2 and
            all(_parece_medida_referencia(s) for s in lineas))

def es_tabla_vertical(valor):
    """Una tabla ya distribuida no debe truncarse a su primera línea.

    Se exige más de una pareja encabezado-valor. Los párrafos, las listas y
    los intervalos aislados no cambian sus reglas previas de tratamiento.
    """
    if not isinstance(valor, str):
        return False
    lineas = [linea.strip() for linea in valor.splitlines() if linea.strip()]
    return len(lineas) >= 2 and all(_ETIQUETA.match(linea) for linea in lineas)


def campos_verticales(datos: Mapping):
    """Una misma presentación para todas las áreas, sin cambiar procedencias."""
    salida = {}
    for campo, valor in datos.items():
        if campo in _NO_TABULARES or not isinstance(valor, str):
            salida[campo] = valor
            continue
        # La ruta digital también puede producir palabras pegadas o partidas.
        # Normalizar antes de reconocer las etiquetas y registrar la fuente.
        valor = lenguaje_ocr.separar_uniones_evidentes(valor)
        if campo == 'Información clínica':
            # Citas voladas del rótulo, aplanadas como «1,2: Para ...».
            # Solo el prefijo de un párrafo clínico; no tocar tablas, listas,
            # decimales, exponentes, proporciones o valores de referencia.
            valor = re.sub(r'^\s*(?:[¹²³⁴⁵⁶⁷⁸⁹⁰]+(?:\s*[,;]\s*[¹²³⁴⁵⁶⁷⁸⁹⁰]+)*|'
                           r'[1-9]\d?(?:\s*[,;]\s*[1-9]\d?)+)\s*[:：]\s*'
                           r'(?=[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:[ \t]+[A-Za-zÁÉÍÓÚÑáéíóúñ]+){3})', '', valor)
        valor = (referencias_verticales(valor) if campo == 'Valores de referencia'
                 else valor_vertical(valor))
        # El espaciado tipográfico adicional es exclusivo de rótulos de
        # tabla; no se modifica la puntuación de magnitudes numéricas.
        salida[campo] = (lenguaje_ocr.espaciado_etiquetas_tabulares(valor)
                         if es_tabla_vertical(valor) else valor)
    return salida


def _huella(texto):
    import unicodedata
    texto = lenguaje_ocr.separar_uniones_evidentes(str(texto or ''))
    t = unicodedata.normalize('NFKD', str(texto or '').casefold())
    t = ''.join(ch for ch in t if not unicodedata.combining(ch))
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', t).split())


def _celdas_probatorias(filas):
    """Celdas reconocibles para comprobar que una tabla ya pertenece al campo."""
    valores = []
    for fila in filas:
        for celda in fila:
            normal = _huella(celda)
            if len(normal) >= 4 and normal not in valores:
                valores.append(normal)
    return valores


# Los números no se corrigen mediante un diccionario ni con valores
# esperados de un examen. Únicamente puede recuperarse su orden visual
# cuando todos los caracteres originales siguen presentes en la celda.
_NUMERO = r'[+−-]?\s*\d+(?:[.,]\d+)?'
_INTERVALO = rf'{_NUMERO}\s*[-–—−]\s*{_NUMERO}'
_NUMERICO_VALIDO = re.compile(
    rf'\s*(?:[<>≤≥≈]\s*)?{_NUMERO}(?:\s*[-–—−]\s*{_NUMERO}|'
    rf'\s*\(\s*(?:{_INTERVALO}|{_NUMERO})\s*\))?\s*%?\s*')


def _numerico_desordenado(valor):
    t = str(valor or '').strip()
    if not re.fullmatch(r'[0-9.,()<>≤≥≈+−–—%\- \t]+', t):
        return False
    if _NUMERICO_VALIDO.fullmatch(t) or not re.search(r'\d', t):
        return False
    return bool(re.search(r'\d[ \t]+\d|\d[ \t]+[.,]|[.,][ \t]+\d|'
                          r'[,.;–—−-]\s*[,.;–—−-]|'
                          r'[,.;–—−-]\s*$', t))


def campos_con_numeros_dudosos(datos):
    """Aviso conservador de secuencias numéricas sin separación verificable."""
    campos = []
    for campo in ('Valores de referencia', 'Valor crítico'):
        valor = datos.get(campo, '')
        if not isinstance(valor, str):
            continue
        if any(_numerico_desordenado(linea.rsplit(':', 1)[-1])
               for linea in valor.splitlines()):
            campos.append(campo)
    return campos


def _glifos_horizontales(pagina):
    import fitz
    flags = (fitz.TEXTFLAGS_RAWDICT & ~fitz.TEXT_PRESERVE_IMAGES) | fitz.TEXT_INHIBIT_SPACES
    glifos = []
    for bloque in pagina.get_text('rawdict', flags=flags).get('blocks', []):
        for linea in bloque.get('lines', []):
            dx, dy = linea.get('dir', (1, 0))
            if dx < 0.99 or abs(dy) > 0.02:
                continue
            for span in linea.get('spans', []):
                for c in span.get('chars', []):
                    if not c['c'].isspace() and not c.get('synthetic', False):
                        glifos.append((c['c'], c['bbox'], c['origin'], span['size']))
    return glifos


def _recuperar_numero_por_posicion(valor, celda, glifos):
    """Reordena signos solo con evidencia geométrica y sin cambiar caracteres."""
    if celda is None or not _numerico_desordenado(valor):
        return valor
    x0, y0, x1, y1 = celda
    chars = [g for g in glifos if x0 <= (g[1][0]+g[1][2])/2 < x1
             and y0 <= (g[1][1]+g[1][3])/2 < y1]
    if not chars:
        return valor
    caracteres = Counter(c for c in str(valor) if not c.isspace())
    if Counter(g[0] for g in chars) != caracteres:
        return valor  # Un OCR que haya perdido signos no permite deducirlos.
    tam = min(g[3] for g in chars)
    if (tam <= 0 or max(g[3] for g in chars) > 1.15 * tam or
            max(g[2][1] for g in chars)-min(g[2][1] for g in chars) > .22*tam):
        return valor  # No mezclar superíndices ni renglones diferentes.
    chars.sort(key=lambda g: g[2][0])
    salida = [chars[0][0]]
    for anterior, actual in zip(chars, chars[1:]):
        gap = actual[1][0] - anterior[1][2]
        if actual[2][0] - anterior[2][0] <= .02*tam or gap < -.12*tam:
            return valor  # Solapamiento: no existe un orden verificable.
        if gap > .15*tam:
            salida.append(' ')
        salida.append(actual[0])
    candidato = ''.join(salida)
    return candidato if _NUMERICO_VALIDO.fullmatch(candidato) else valor


def _filas_con_numeros_verificados(pagina, tabla, filas, glifos=None):
    """Mantiene todas las celdas salvo aquellas con un orden visual probado."""
    if not any(_numerico_desordenado(c) for f in filas for c in f):
        return filas
    try:
        glifos = _glifos_horizontales(pagina) if glifos is None else glifos
        if len(tabla.rows) != len(filas):
            return filas
        return [[_recuperar_numero_por_posicion(c, rect, glifos)
                 for c, rect in zip(fila, row.cells)]
                if len(fila) == len(row.cells) else fila
                for fila, row in zip(filas, tabla.rows)]
    except (AttributeError, KeyError, RuntimeError, TypeError, ValueError, IndexError):
        return filas


def _matrices_estructuradas_pdf(documento):
    """Tablas según su posición real, con o sin bordes dibujados.

    La estrategia de texto se usa cuando no hay tablas geométricas y siempre
    necesita una verificación posterior contra los valores del campo.
    """
    for pagina in documento:
        try:
            tablas = pagina.find_tables().tables
            if not tablas:
                tablas = pagina.find_tables(strategy='text').tables
        except Exception:
            continue
        for tabla in tablas:
            try:
                filas = tabla.extract()
                filas_corregidas = _filas_con_numeros_verificados(pagina, tabla, filas)
                # Los detectores basados en texto insertan filas vacías por
                # los espacios entre renglones. No desplazar ninguna columna.
                filas = [fila for fila in filas if fila and
                         any(str(c or '').strip() for c in fila)]
                filas_corregidas = [fila for fila in filas_corregidas if fila and
                                   any(str(c or '').strip() for c in fila)]
                vertical_bruto = matriz_vertical(filas, desde_pdf=True)
                vertical = matriz_vertical(filas_corregidas, desde_pdf=True)
                evidencia = _celdas_probatorias(filas)
            except (ValueError, TypeError, IndexError):
                continue
            if not vertical or len(vertical) > 6000 or len(evidencia) < 2:
                continue
            yield vertical, evidencia, vertical_bruto


def recuperar_matrices_en_campos(datos: Mapping, pdf_bytes, *, max_paginas=12):
    """Recupera tablas digitales sin depender del área, laboratorio o campo.

    Primero obtiene la estructura del PDF, después comprueba que sus celdas
    estén presentes en un valor YA asignado por el extractor. No atribuye
    tablas a campos nuevos y no reconstruye por suposiciones si hay duda.
    Admite varios cuadros en el mismo campo, como los tres de Redlab.
    """
    if not pdf_bytes or not datos:
        return dict(datos)
    try:
        import fitz
        doc = fitz.open(stream=pdf_bytes, filetype='pdf')
    except Exception:
        return dict(datos)
    nuevo = dict(datos)
    try:
        if len(doc) > max_paginas:
            return nuevo
        propuestas = list(_matrices_estructuradas_pdf(doc))
        if not propuestas:
            return nuevo
        textos = {campo: _huella(valor) for campo, valor in nuevo.items()
                  if campo not in _NO_TABULARES and isinstance(valor, str)
                  and valor.strip()}
        asociadas = {campo: [] for campo in textos}
        for indice, (_, evidencia, _) in enumerate(propuestas):
            candidatos = []
            for campo, texto in textos.items():
                presentes = [v for v in evidencia if v in texto]
                # Dos celdas DISTINTAS y una cobertura clara de la tabla.
                if len(presentes) >= 2 and len(presentes) / len(evidencia) >= 0.7:
                    candidatos.append((campo, len(presentes) / len(evidencia)))
            # Si la tabla está igualmente presente en más de un campo no hay
            # base para atribuirla a uno: conservar ambos valores extraídos.
            if len(candidatos) == 1:
                asociadas[candidatos[0][0]].append(indice)
        for campo, indices in asociadas.items():
            if not indices:
                continue
            # El PDF puede repetir la misma tabla en varias páginas.
            únicos = []
            for i in indices:
                if propuestas[i][0] not in únicos:
                    únicos.append(propuestas[i][0])
            texto_nuevo = '\n\n'.join(únicos)
            original = textos[campo]
            palabras_original = set(original.split())
            palabras_tabla = set(_huella(texto_nuevo).split())
            # La tabla (o las tablas juntas) debe explicar casi todo el valor
            # extraído; de lo contrario podría perderse prosa clínica relevante.
            palabras_brutas = set(_huella(' '.join(propuestas[i][2] for i in indices)).split())
            cobertura = max(len(palabras_original & palabras_tabla),
                            len(palabras_original & palabras_brutas)) / max(1, len(palabras_original))
            if cobertura >= 0.72:
                nuevo[campo] = texto_nuevo
        return nuevo
    finally:
        doc.close()
