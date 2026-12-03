"""Construcción conservadora de referencias APA para la ficha técnica.

Nunca confundir fecha de subida con fecha de publicación ni inventar autores.
La referencia provisional se identifica para que el operador pueda completarla.
"""
from __future__ import annotations

import html as _html
import re
import unicodedata
from dataclasses import dataclass

import fitz


@dataclass(frozen=True)
class FuenteBibliografica:
    identificador: str
    titulo: str
    autor: str = ""
    anio: str = ""
    version: str = ""
    tipo: str = ""
    titulo_provisional: bool = False
    datos_editoriales: str = ""
    url: str = ""
    nombre_archivo: str = ""
    edicion: str = ""
    codigo_documental: str = ""


# Detectar fechas DOCUMENTALES, no años mencionados en material clínico,
# bibliografía ni en nombres de archivo.
_MESES = (r"enero|febrero|marzo|abril|mayo|junio|julio|agosto|"
          r"septiembre|setiembre|octubre|noviembre|diciembre")
_FECHA_TEXTO = (rf"(?:[0-3]?\d\s+de\s+)?(?:{_MESES})\s+(?:de\s+)?"
                rf"((?:19|20)\d{{2}})\b")
_FECHA_NUMERICA = (r"(?:[0-3]?\d)[/-](?:[01]?\d)[/-]((?:19|20)\d{2})\b|"
                  r"\b((?:19|20)\d{2})-[01]?\d-[0-3]?\d\b")
_SOLO_ANIO = r"((?:19|20)\d{2})\b"


def _anio_explicito(texto: str) -> str:
    """Año asociado a emisión/publicación o versión, nunca un año aislado.

    Exige contexto en el mismo renglón (o inmediatamente junto a la etiqueta).
    No acepta fechas de próximas revisiones, vencimientos ni otras fechas
    clínicas presentes en el cuerpo de un documento.
    """
    lineas = str(texto or "").replace("\r", "").splitlines()
    if not lineas:
        return ""
    candidatos = []
    patron_fecha = re.compile(rf"(?:{_FECHA_TEXTO})|(?:{_FECHA_NUMERICA})|(?:{_SOLO_ANIO})", re.I)
    for i, linea in enumerate(lineas[:140]):
        linea = re.sub(r"\s+", " ", linea).strip()
        if not linea:
            continue
        # Ignorar fechas explícitamente ajenas a la edición/publicación.
        if re.search(r"(?i)(pr[oó]xima|siguiente|futura|programada|vencimiento|"
                     r"caducidad|expiraci[oó]n|fecha del paciente|fecha de nacimiento)", linea):
            continue
        if re.search(r"(?i)\b(?:fecha\s+de\s+)?(?:publicaci[oó]n|emisi[oó]n|"
                     r"aprobaci[oó]n|elaboraci[oó]n|edici[oó]n|revisi[oó]n|"
                     r"actualizaci[oó]n|actualizad[oa]|publicad[oa]|emitid[oa]|vigencia)\b", linea):
            prioridad = 3 if re.search(r"(?i)publicaci[oó]n|emisi[oó]n", linea) else 2
        elif re.search(r"(?i)\bfecha\s*[:\-=]", linea):
            prioridad = 2
        elif re.search(r"(?i)\b(?:versi[oó]n|edici[oó]n|rev(?:isi[oó]n)?\.?|v\s*0\d{1,2})\b", linea):
            prioridad = 1
        else:
            continue
        # Permitir que la fecha siga inmediatamente a un rótulo sin valor.
        siguiente = lineas[i + 1].strip() if i + 1 < len(lineas) else ""
        material = linea
        if (not re.search(r"(?:19|20)\d{2}", material) and siguiente
                and len(siguiente) < 65 and not re.search(r"(?i)pr[oó]xima|vencimiento", siguiente)):
            material += " " + siguiente
        # Un O entre cifras en un año puede ser un cero mal leído. Solo
        # reparar aquí, después de validar una etiqueta/versión documental.
        material = re.sub(r"(?<=\d)[oO](?=\d)", "0", material)
        for m in patron_fecha.finditer(material):
            # El año aislado solo sirve con rótulo inequívoco.
            anio = next((grupo for grupo in m.groups() if grupo), "")
            if not anio:
                continue
            if m.group(1) is None and m.group(2) is None and m.group(3) is None:
                if prioridad < 2:
                    continue
            candidatos.append((prioridad, -i, anio))
            break
    return max(candidatos, default=(0, 0, ""))[2]


def _anio_tabla_actualizaciones(texto: str) -> str:
    """Fecha explícita de una tabla de control de actualizaciones del documento."""
    from datetime import date
    lineas = [l.strip() for l in str(texto or '').splitlines() if l.strip()]
    fechas = []
    for i, linea in enumerate(lineas):
        if _quitar_acentos(linea).casefold().strip(':') not in ('actualizaciones', 'control de actualizaciones', 'registro de actualizaciones'):
            continue
        cabecera = ' '.join(lineas[i+1:i+5])
        if not re.search(r'(?i)\bfecha\b', cabecera) or not re.search(r'(?i)\b(?:responsable|aprobado|validado)\b', cabecera):
            continue
        for l in lineas[i+1:i+40]:
            m = re.match(r'^(\d{1,2})[/-](\d{1,2})[/-]((?:19|20)\d{2})\b', l)
            if m:
                try:
                    dia, mes, anio = map(int, m.groups())
                    fechas.append(date(anio, mes, dia))
                except ValueError:
                    continue
    return str(max(fechas).year) if fechas else ''


def _version_explicita(texto: str) -> str:
    m = re.search(r"(?i)\bversi[oó]n\s*:?\s*(v?\d+(?:\.\d+){0,4})\b", texto)
    return m.group(1) if m else ""


def _normalizar_espacios(texto):
    return re.sub(r"\s+", " ", str(texto or "")).strip().rstrip(".")


def _codigo_documental_explicito(texto: str) -> str:
    """Leer un código editorial rotulado, sin confundirlo con el código LIS."""
    lineas = str(texto or '').replace('\r', '').splitlines()[:160]
    patron = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._/-]*(?:\s+[A-Za-z0-9][A-Za-z0-9._/-]*)?$')
    for i, linea in enumerate(lineas):
        m = re.match(r'(?i)^\s*c[oó]digo\s*:\s*(.*?)\s*$', linea)
        if not m:
            continue
        valor = m.group(1).strip()
        if not valor and i + 1 < len(lineas):
            valor = lineas[i + 1].strip()
        valor = _normalizar_espacios(valor)
        if patron.fullmatch(valor) and len(valor) >= 3 and any(c.isalpha() for c in valor):
            return valor
    return ''


_ROTULOS_NO_TITULO = {
    "laboratorio", "laboratorio clinico", "laboratorio central", "documento", "sin titulo",
    "untitled", "document", "microsoft word", "ficha tecnica", "instructivo", "manual",
    "protocolo", "instrucciones", "informacion general", "informacion clinica", "introduccion",
    "principio", "fundamento", "metodo", "metodologia", "procedimiento", "resultados",
    "valores de referencia", "valor de referencia", "intervalos de referencia", "valor critico",
    "muestra", "muestras", "estabilidad", "estabilidad de la muestra", "estabilidad muestra",
    "preparacion del paciente", "criterios de rechazo", "recepcion de muestra", "recepcion de muestras",
    "traslado de muestra", "transporte", "entrega de examenes", "referencias", "bibliografia",
    "nombre lis", "nombre del examen", "nombre del tramite", "codigo", "autor", "fecha", "version", "pagina",
    "nombre", "examen", "prestacion", "laboratorio de procesamiento", "laboratorio de derivacion",
    "indicaciones", "indicaciones al paciente", "condiciones de envio al laboratorio", "procesamiento de muestras",
    "procedimiento de toma de muestras", "muestra requerida y recipiente", "materiales", "reactivos",
    "dias de procesamiento", "dia de procesamiento", "dias de proceso", "dia de proceso",
    "dias y horarios de procesamiento", "horario de procesamiento", "horarios de procesamiento",
    "laboratorios de procesamiento", "laboratorio derivado", "plazo de entrega de resultados",
    "plazo entrega resultados", "plazo de entrega", "tiempo de respuesta", "tiempo de entrega",
    "nombres del examen", "codigo del examen", "codigo examen", "tipo de muestra",
    "muestra requerida", "volumen requerido", "volumen minimo", "metodo utilizado",
    "parametros de desempeno", "factores interferentes", "condiciones de transporte",
    "criterio de rechazo", "criterio de aceptacion", "intervalo de referencia", "limites inferiores de referencia",
    "sistema de informacion de examenes sinfex", "sistema de informacion de examenes, sinfex",
    "actualizado por", "autorizado por", "fecha de actualizacion", "revisado y aprobado por",
    "anexos",
}
_AUTOR_GENERICO = {"laboratorio", "laboratorio clinico", "laboratorio central", "laboratorio general",
                   "hospital", "universidad", "clinica", "instituto", "centro", "autor", "usuario", "laboratorio de", "red de salud"}


def _clave_visible(texto: str) -> str:
    return _quitar_acentos(_normalizar_espacios(texto)).strip(" :.-–—")


# Rótulos de identidad documental, también cuando una tabla los divide en celdas.
_ROTULO_TITULO = (r"t[ií]tulo(?: del documento)?|nombre\s+(?:del?\s+|de la\s+)"
                  r"(?:examen|prestaci[oó]n|an[aá]lisis|t[eé]cnica|prueba|documento|tr[aá]mite)|"
                  r"examen|prestaci[oó]n|nombre lis")
_ROTULO_AUTOR = r"(?:autor(?: institucional)?|laboratorio(?:\s+de)?|instituci[oó]n)"
_ADMIN_CABECERA = {"autor", "fecha", "version", "codigo", "pagina", "nombre", "nombre lis", "nombre del examen", "nombre del tramite", "examen", "prestacion", "laboratorio", "laboratorio clinico", "laboratorio central", "ficha tecnica", "documento", "instructivo", "manual", "protocolo", "titulo", "titulo del documento", "sistema de informacion de examenes sinfex", "sistema de informacion de examenes, sinfex", "codigo del examen", "codigo examen", "nombres del examen"}


def _inicio_contenido(linea):
    etiqueta = _clave_visible(linea.split(":", 1)[0])
    return etiqueta in _ROTULOS_NO_TITULO - _ADMIN_CABECERA


def _titulo_rotulado(lineas, solo_documental=False):
    patron = r"t[ií]tulo(?: del documento)?|nombre del documento|nombre del tr[aá]mite" if solo_documental else _ROTULO_TITULO
    for i, linea in enumerate(lineas[:24]):
        m = re.fullmatch(r"(?i)(?:" + patron + r")\s*:\s*(.+)", linea)
        if m:
            dato = m.group(1)
        elif re.fullmatch(r"(?i)(?:" + patron + r")\s*:?", linea) and i + 1 < len(lineas):
            dato = lineas[i + 1]
        else:
            continue
        if (_titulo_documental_valido(dato) and not _inicio_contenido(dato)
                and not re.match(r"(?i)^(?:fecha|c[oó]digo|versi[oó]n|laboratorio|autor)\b", dato)
                and not _autor_visible_membrete([dato])):
            return dato
    return ""


def _titulo_tabla_pdf(pagina):
    """Leer rótulo y valor en la misma fila de tablas de cabecera digitales."""
    try:
        tablas = pagina.find_tables().tables
        for tabla in tablas:
            if tabla.bbox[1] > pagina.rect.height * .45:
                continue
            for fila in tabla.extract()[:10]:
                celdas = [_normalizar_espacios(c) for c in fila if c]
                if not celdas:
                    continue
                if _inicio_contenido(celdas[0]):
                    break
                titulo = _titulo_rotulado(celdas)
                if titulo:
                    return titulo
    except (AttributeError, TypeError, ValueError, RuntimeError):
        pass
    return ""


def _titulo_documental_valido(texto: str) -> bool:
    t = _normalizar_espacios(texto)
    k = _clave_visible(t)
    k_sin_cita = re.sub(r"\s*[0-9¹²³⁴⁵⁶⁷⁸⁹⁰]+(?:\s*[,;]\s*[0-9¹²³⁴⁵⁶⁷⁸⁹⁰]+)*$", "", k).strip()
    if not k or k in _ROTULOS_NO_TITULO or k_sin_cita in _ROTULOS_NO_TITULO or not 3 <= len(t) <= 200:
        return False
    if re.search(r"(?i)\.(?:pdf|docx?|xlsx?)$|https?://|www\.|@|\b(?:artboard|trazado|sin titulo)\b", t):
        return False
    if re.match(r"(?i)^(?:fecha|c[oó]digo|versi[oó]n|p[aá]gina|tel[eé]fono|autor|elaborado|revisado|aprobado|"
                r"valores? de referencia|muestra requerida|laboratorio de procesamiento)\s*[:#\d]", t):
        return False
    if (_clave_visible(t.split(":", 1)[0]) in _ROTULOS_NO_TITULO
            or re.match(r"(?i)^(?:" + _ROTULO_AUTOR + r")\s*:", t)
            or re.fullmatch(r"(?i)(?:" + _ROTULO_TITULO + r")\s*:?", t)):
        return False
    if re.match(r"(?i)^(?:fecha|versi[oó]n|c[oó]digo|p[aá]gina|elaborado|aprobado|revisado|actualizad[oa])\b", t):
        return False
    if re.match(r"^[•*»«]", t) or not re.search(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]", t):
        return False
    return True


def _titulo_cabecera_pdf(pagina, autor: str = "") -> str:
    """Obtiene el título visible, normalmente la tipografía grande de portada.

    Evita usar como título el logo, códigos de catálogo u otros encabezados.
    Si no se identifica de manera razonable, se deja pendiente.
    """
    candidatos = []
    hay_cuerpo = False
    inicio_cuerpo = pagina.rect.height * .32
    try:
        bloques = pagina.get_text("dict").get("blocks", [])
    except (ValueError, RuntimeError, TypeError):
        return ""
    for bloque in bloques:
        if bloque.get("type") != 0:
            continue
        for linea in bloque.get("lines", []):
            texto = _normalizar_espacios(" ".join(s.get("text", "") for s in linea.get("spans", [])))
            if _inicio_contenido(texto):
                y = float(linea.get("bbox", (0, 0, 0, 0))[1])
                if y < inicio_cuerpo:
                    hay_cuerpo = True
                    inicio_cuerpo = y
    for bloque in bloques:
        if bloque.get("type") != 0:
            continue
        for linea in bloque.get("lines", []):
            spans = [s for s in linea.get("spans", []) if (s.get("text") or "").strip()]
            if not spans:
                continue
            texto = _normalizar_espacios(" ".join(s["text"] for s in spans))
            tamanio = max(float(s.get("size", 0)) for s in spans)
            x0 = min(float(s.get("bbox", (0, 0, 0, 0))[0]) for s in spans)
            y0 = min(float(s.get("bbox", (0, 0, 0, 0))[1]) for s in spans)
            negrita = any(int(s.get("flags", 0)) & 16 for s in spans)
            if ((tamanio < 15 and not (hay_cuerpo and tamanio >= 10 and negrita)) or y0 >= inicio_cuerpo
                    or x0 > pagina.rect.width * 0.68
                    or not 3 <= len(texto) <= 160):
                continue
            if (not _titulo_documental_valido(texto)
                    or _es_linea_de_autor(texto, autor)
                    or _autor_visible_membrete([texto])
                    or re.fullmatch(r"[0-9.\-_/\s]+", texto)
                    or re.search(r"(?i)^(?:cobas[®™]?|roche|espa[nñ]ol|informaci[oó]n|ref\b|content\b|system\b)", texto)
                    or re.search(r"(?i)^(?:https?://|www\.)", texto)):
                continue
            candidatos.append((tamanio, -y0, texto))
    return max(candidatos, default=(0, 0, ""))[2]


def _titulo_franja_pdf(pagina, autor=""):
    """Una franja de portada con fondo coloreado y texto destacado es un título.

    A diferencia de un rótulo de examen, su texto no son sinónimos de una
    fila de la ficha. Solo se admite la primera franja, antes del contenido.
    """
    try:
        franjas = [d['rect'] for d in pagina.get_drawings()
                   if d.get('fill') and max(d['fill'])-min(d['fill']) > .04
                   and d['rect'].width >= pagina.rect.width*.45
                   and 12 <= d['rect'].height <= pagina.rect.height*.1
                   and d['rect'].y0 <= pagina.rect.height*.22]
        for rect in sorted(franjas, key=lambda r: r.y0):
            lineas = []
            for b in pagina.get_text('dict').get('blocks', []):
                for l in b.get('lines', []):
                    spans = [sp for sp in l.get('spans', []) if sp.get('text','').strip()]
                    if not spans:
                        continue
                    caja = fitz.Rect(l['bbox'])
                    if (rect.contains(caja) and any(sp.get('flags',0)&16 for sp in spans)):
                        lineas.append((caja.y0, _normalizar_espacios(' '.join(sp['text'] for sp in spans))))
            titulo = ' '.join(l for _,l in sorted(lineas))
            if (_titulo_documental_valido(titulo) and not _inicio_contenido(titulo)
                    and not _autor_visible_membrete([titulo])
                    and _clave_visible(titulo) != _clave_visible(autor)):
                return titulo
    except (AttributeError, ValueError, RuntimeError, TypeError):
        pass
    return ""


def _anio_copyright_roche(texto: str) -> str:
    """Un año explícitamente asociado a Roche, sin utilizar la fecha de subida."""
    for patron in (
        r"(?i)(?:©|copyright)\s*[,;:]?\s*((?:19|20)\d{2})\s*[,;:]*\s*Roche\s+Diagnostics",
        r"(?i)\b((?:19|20)\d{2})\s*[,;:]?\s*Roche\s+Diagnostics\b",
        r"(?i)Roche\s+Diagnostics(?:\s+GmbH)?\s*[,;:]*\s*(?:©|copyright)\s*((?:19|20)\d{2})\b",
    ):
        encontrado = re.search(patron, texto)
        if encontrado:
            return encontrado.group(1)
    return ""


def _datos_roche_pdf(texto: str) -> tuple[str, str, str, str]:
    """Autor, año, editorial/dirección y URL indicados en el propio PDF."""
    limpio = re.sub(r"\s+", " ", texto.replace("\u00a0", " ")).strip()
    if not re.search(r"(?i)Roche\s+Diagnostics\b", limpio):
        return "", "", "", ""
    autor = "Roche Diagnostics"
    anio = _anio_copyright_roche(limpio)
    # Conservar únicamente el nombre editorial; la dirección postal no forma
    # parte de la referencia solicitada, aunque se encuentre en el PDF.
    editorial = re.search(r"(?i)\bRoche\s+Diagnostics\s+GmbH\b", limpio)
    datos_editoriales = _normalizar_espacios(editorial.group(0)) if editorial else ""
    # En Referencias se presenta solamente el dominio, sin protocolo ni www.
    url = "roche.com" if re.search(r"(?i)\b(?:https?://)?(?:www\.)?roche\.com\b", limpio) else ""
    return autor, anio, datos_editoriales, url


def _quitar_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto))
                   if unicodedata.category(c) != "Mn").casefold()


def _capitalizacion_visible(texto: str) -> str:
    """Capitaliza encabezados OCR sin modificar datos clínicos ni inventar títulos."""
    texto = _normalizar_espacios(texto)
    letras = [c for c in texto if c.isalpha()]
    if letras and sum(c.isupper() for c in letras) / len(letras) >= 0.75:
        palabras = texto.lower().split()
        minusculas = {"de", "del", "la", "las", "los", "el", "y", "en", "para", "por", "con", "al"}
        texto = " ".join(p if p.strip(".,:;()") in minusculas and i else p.capitalize()
                         for i, p in enumerate(palabras))
    for a, b in ((r"\b[Cc]linico\b", "Clínico"),
                 (r"\b[Ee]mbrion\b", "embrión"),
                 (r"\b[Cc]odigo\b", "código"),
                 (r"\b[Cc]itogenetica\b", "Citogenética"),
                 (r"\b[Tt]ecnica\b", "técnica")):
        texto = re.sub(a, b, texto)
    return texto


def _titulo_en_estilo_oracion(texto: str) -> str:
    """Da formato bibliográfico al título sin alterar siglas de laboratorio."""
    texto = _normalizar_espacios(texto)
    siglas = {"PCR", "VIH", "ADN", "ARN", "TSH", "BVC", "FISH", "HCG", "VPH", "COVID-19", "ANA"}
    palabras = re.split(r"(\s+)", texto)
    resultado = []
    primera = True
    for palabra in palabras:
        if not palabra or palabra.isspace():
            resultado.append(palabra)
            continue
        nucleo = palabra.strip(".,:;()[]")
        if nucleo.upper() in siglas:
            palabra = palabra.replace(nucleo, nucleo.upper(), 1)
        else:
            palabra = palabra.lower()
            if primera:
                palabra = palabra[0].upper() + palabra[1:]
        resultado.append(palabra)
        if nucleo:
            primera = False
    return _capitalizacion_visible("".join(resultado))


def _es_linea_de_autor(texto: str, autor: str) -> bool:
    linea, entidad = _clave_visible(texto), _clave_visible(autor)
    return bool(linea and entidad and (linea == entidad or
                entidad == linea + " laboratorio clinico"))


def _marca_laboratorio_clinico(lineas: list[str]) -> list[str]:
    """Conserva marca y descriptor solo si aparecen juntos en la cabecera."""
    candidatos = []
    for i, linea in enumerate(lineas[:6]):
        opciones = [linea]
        if i + 1 < len(lineas):
            opciones.append(linea + " " + lineas[i + 1])
        for opcion in opciones:
            m = re.fullmatch(r"(?i)(.+?)(?:\s*[|¦]\s*|\s+)laboratorio\s+cl[ií]nico", opcion.strip())
            if not m:
                continue
            marca = _normalizar_espacios(m.group(1)).strip(" |¦")
            if (re.fullmatch(r"[A-Za-zÁÉÍÓÚáéíóúÑñ][A-Za-zÁÉÍÓÚáéíóúÑñ0-9 .&-]{2,40}", marca)
                    and _clave_visible(marca) not in _AUTOR_GENERICO | _ROTULOS_NO_TITULO
                    and not _inicio_contenido(marca)
                    and not re.search(r"(?i)\b(?:hospital|instituto|universidad|c[oó]digo|fecha|muestra|tel[eé]fono)\b", marca)
                    and _autor_metadatos_fiable(marca)):
                candidatos.append(_capitalizacion_visible(marca) + " Laboratorio Clínico")
    return candidatos


def _autor_visible_membrete(lineas: list[str]) -> str:
    """Obtiene el autor corporativo de la cabecera, nunca del cuerpo del PDF.

    Los textos como usuarios de Illustrator o direcciones postales no son
    autores. Las instituciones y sus unidades son una excepción relevante a
    la exclusión de membretes usada para los datos clínicos.
    """
    # Los logotipos pueden separar el descriptor de la marca en renglones.
    # Solo recomponer UC CHRISTUS si ambas palabras se leen en el membrete;
    # nunca inferirlo del nombre del archivo ni del laboratorio seleccionado.
    cabecera_visible = " ".join(lineas[:12])
    cabecera_normalizada = _quitar_acentos(cabecera_visible).casefold()
    if ("servicio de salud metropolitano oriente" in cabecera_normalizada
            and "hospital metropolitano" in cabecera_normalizada
            and "laboratorio clinico" in cabecera_normalizada
            and "manual de toma de muestras" in cabecera_normalizada):
        return ("Servicio de Salud Metropolitano Oriente, Hospital Metropolitano, "
                "Laboratorio Clínico")
    red_uc = (re.search(r"(?i)\bred\s+de\s+salud\b", cabecera_visible)
              and re.search(r"(?i)\bUC\s*[-·•.]?\s*CHRISTUS\b", cabecera_visible))
    if red_uc:
        return "Red de Salud UC CHRISTUS"
    instituciones = []
    unidades = []
    autores_rotulados = []
    patron = re.compile(r"(?i)^(?:hospital\b|universidad\b|cl[ií]nica\b|instituto\b|"
                        r"centro\s+(?:de|m[eé]dico)\b|servicio\s+de\s+salud\b|red\s+de\s+salud\b|"
                        r"ministerio\b|fundaci[oó]n\b|laboratorio\b)")
    for linea in lineas[:8]:
        # Logos separados por una barra vertical pueden aportar la institución
        # y la unidad responsable dentro de una misma línea de OCR.
        partes = re.split(r"\s*[|¦]\s*", linea)
        if len(partes) == 1 and re.match(r"(?i)^laboratorio\b", linea):
            partes = re.split(r"\s+(?=hospital\b|universidad\b)", linea, maxsplit=1, flags=re.I)
        for candidato in partes:
            candidato = _normalizar_espacios(candidato)
            rotulo = re.fullmatch(r"(?i)(?:" + _ROTULO_AUTOR + r")\s*:\s*(.*)", candidato)
            if rotulo:
                valor = _normalizar_espacios(rotulo.group(1))
                if _autor_metadatos_fiable(valor) and not _inicio_contenido(valor):
                    autores_rotulados.append(valor)
                continue
            if _clave_visible(candidato) in {"laboratorio central", "laboratorio general"}:
                unidades.append(_capitalizacion_visible(candidato))
                continue
            if (not 9 <= len(candidato) <= 95 or not patron.search(candidato)
                    or _clave_visible(candidato) in _AUTOR_GENERICO | _ROTULOS_NO_TITULO):
                continue
            if re.search(r"(?i)\b(?:tel[eé]fono|direcci[oó]n|www\.|@|fax|c[oó]digo|procesamiento|derivaci[oó]n|responsable|resultado|muestra)\b", candidato) or not _autor_metadatos_fiable(candidato):
                continue
            if re.search(r"(?i)^laboratorio\s+(?!de\b|central\b|regional\b|"
                         r"general\b|municipal\b|cl[ií]nico\b|nacional\b)", candidato):
                candidato = re.sub(r"(?i)^laboratorio\s+", "Laboratorio de ", candidato)
            candidato = _capitalizacion_visible(candidato)
            if _quitar_acentos(candidato).startswith("laboratorio"):
                unidades.append(candidato)
            else:
                instituciones.append(candidato)
    instituciones.extend(_marca_laboratorio_clinico(lineas))
    # La entidad hospitalaria suele aparecer junto a su unidad específica.
    # No concatenar varias instituciones independientes detectadas por error.
    if instituciones:
        autor = max(instituciones, key=lambda x: (len(x.split()), len(x)))
        if unidades and _quitar_acentos(unidades[0]) not in _quitar_acentos(autor):
            autor += ", " + unidades[0]
        return autor
    return next(iter(autores_rotulados), "") or next((u for u in unidades if _clave_visible(u) not in _AUTOR_GENERICO), "")


def _datos_portada_visible(texto: str) -> tuple[str, str]:
    """Título y autor desde la portada visible (OCR o texto digital).

    Usa la cabecera, no la totalidad del contenido. Se prefieren títulos de
    prestaciones situados inmediatamente sobre un subtítulo documental, sin
    depender del nombre del examen seleccionado en SIGIP.
    """
    # No borrar los separadores de celdas antes de interpretar los rótulos.
    lineas = []
    for l in str(texto or "")[:6000].splitlines():
        l = re.sub(r"(?i)^\s*(" + _ROTULO_TITULO + "|" + _ROTULO_AUTOR + r")\s*(?:\t+| {2,})\s*(?=[^:\s])", r"\1: ", l)
        lineas.append(_normalizar_espacios(l))
    lineas = [l for l in lineas if l][:30]
    if not lineas:
        return "", ""
    # Cortar antes de las instrucciones clínicas, porque allí también suelen
    # nombrarse hospitales y laboratorios que NO son el autor del documento.
    inicio_cuerpo = next((i for i, linea in enumerate(lineas) if _inicio_contenido(linea)), len(lineas))
    cabecera = lineas[:inicio_cuerpo][:24]
    autor = _autor_visible_membrete(cabecera)
    cabecera_normalizada = _quitar_acentos(" ".join(cabecera)).casefold()
    if ("servicio de salud metropolitano oriente" in cabecera_normalizada
            and "hospital metropolitano" in cabecera_normalizada
            and "manual de toma de muestras" in cabecera_normalizada
            and "laboratorio clinico" in cabecera_normalizada):
        return "Manual de toma de muestras: Laboratorio Clínico", autor
    explicito = _titulo_rotulado(cabecera, solo_documental=True)
    if explicito:
        return explicito, autor
    titulo = ""
    patron_subtitulo = re.compile(r"(?i)^(?:instructivo\s+para\b|ficha\s+t[eé]cnica\b|"
                                  r"gu[ií]a\s+(?:para|de)\b|protocolo\s+(?:para|de)\b|"
                                  r"manual\s+de\b)")
    for i, linea in enumerate(cabecera):
        explicito = re.match(r"(?i)^t[ií]tulo(?: del documento)?\s*:\s*(.+)$", linea)
        if explicito and _titulo_documental_valido(explicito.group(1)):
            return explicito.group(1), autor
        if not patron_subtitulo.search(linea):
            continue
        titulo_previo = cabecera[i - 1] if i else ""
        letras = [c for c in titulo_previo if c.isalpha()]
        dominante_mayuscula = bool(letras and sum(c.isupper() for c in letras) / len(letras) >= 0.70)
        nombre_prestacion = (titulo_previo if dominante_mayuscula and
                             _titulo_documental_valido(titulo_previo) and
                             not _autor_visible_membrete([titulo_previo]) and
                             _clave_visible(titulo_previo) != _clave_visible(autor) and
                             not re.search(r"(?i)\b(?:hospital|universidad|laboratorio|"
                                           r"ministerio|instituto|servicio de salud)\b", titulo_previo)
                             else "")
        m = re.search(r"(?i)\s*[-–—]\s*c[oó]digo\s*[:#]\s*([A-Za-z0-9._/-]+)\s*$", linea)
        subtitulo = re.sub(r"(?i)\s*[-–—]\s*c[oó]digo\s*[:#]\s*[A-Za-z0-9._/-]+\s*$", "", linea)
        subtitulo = _titulo_en_estilo_oracion(subtitulo)
        if nombre_prestacion:
            titulo = _titulo_en_estilo_oracion(nombre_prestacion) + ": " + subtitulo
        elif _titulo_documental_valido(subtitulo):
            titulo = subtitulo
        if titulo and m:
            titulo += " (código " + m.group(1) + ")"
        if titulo:
            return titulo, autor
    titulo_rotulado = _titulo_rotulado(cabecera)
    if titulo_rotulado:
        return titulo_rotulado, autor
    # En OCR una línea aislada no prueba por sí sola que sea un título.
    # Aceptar un nombre explícito de prestación solo en la cabecera, no en el cuerpo.
    for linea in cabecera:
        m = re.match(r"(?i)^(?:nombre del examen|examen|prestaci[oó]n)\s*:\s*(.+)$", linea)
        if m and _titulo_documental_valido(m.group(1)):
            return m.group(1), autor
    # Portada con autor explícito, título de varias palabras inmediatamente
    # antes de un encabezado de contenido: evidencia estructural en texto OCR.
    if autor and inicio_cuerpo < len(lineas) and cabecera:
        candidatos = [c for c in cabecera if not re.match(r"(?i)^(?:fecha|versi[oó]n|c[oó]digo|p[aá]gina|tel[eé]fono|vigencia|revisi[oó]n|elaborado|aprobado)\b", c)]
        candidato = candidatos[-1] if candidatos else ""
        if ((candidato.isupper() or (2 <= len(candidato.split()) <= 15 and not re.search(r"[.!?;]$", candidato))) and _titulo_documental_valido(candidato)
                and not _autor_visible_membrete([candidato])
                and _clave_visible(candidato) != _clave_visible(autor)
                and not re.search(r"(?i)^(?:fecha|versi[oó]n|c[oó]digo|p[aá]gina|tel[eé]fono)\b", candidato)):
            titulo = candidato
    return titulo, autor


def _autor_metadatos_fiable(autor: str) -> bool:
    """Evita dar autoría bibliográfica a usuarios internos y cuentas técnicas."""
    autor = _normalizar_espacios(autor)
    if not autor or _clave_visible(autor) in _AUTOR_GENERICO | _ROTULOS_NO_TITULO | {"user", "admin", "administrator"}:
        return False
    if re.search(r"(?i)(?:microsoft|adobe|libreoffice|canon|epson)", autor):
        return False
    if re.fullmatch(r"[a-zA-Z_\-]+\d{2,}", autor) or re.fullmatch(r"(?i)(?:lab|laboratorio|usuario|user)[_\-]?\w*\d+", autor):
        return False
    return True


def _normalizar_logo_optico(texto: str) -> str:
    """Quita ruido gráfico y recompone nombres institucionales partidos."""
    lineas = []
    for linea in str(texto or "").splitlines():
        linea = re.sub(r"^[^\wÁÉÍÓÚáéíóúÑñ]+", "", linea.strip())
        # Un símbolo del logo puede leerse como una letra aislada.
        linea = re.sub(r"(?i)^[a-z]\s+(?=hospital\b|instituto\b|universidad\b|laboratorio\b)", "", linea)
        if linea:
            lineas.append(linea)
    unidas = []
    for linea in lineas:
        if (unidas and _clave_visible(unidas[-1]) in {"hospital", "instituto", "universidad", "laboratorio", "clinica"}
                and re.match(r"(?i)^(?:de(?:l)?|la|las|los)\s+", linea)):
            unidas[-1] += " " + linea
        else:
            unidas.append(linea)
    return "\n".join(unidas)


def _leer_recorte_bibliografico(pagina, rect) -> str:
    """Lectura óptica acotada a la cabecera, con motores ya instalados."""
    try:
        from PIL import Image
        from ocr_documentos_escaneados import _tesseract_disponible, reconstruir_lineas_rapidocr
        pix = pagina.get_pixmap(matrix=fitz.Matrix(4, 4), clip=rect, alpha=False, colorspace=fitz.csRGB)
        imagen = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        idioma = _tesseract_disponible()
        if idioma:
            try:
                import pytesseract
                texto = pytesseract.image_to_string(imagen, lang=idioma, config="--psm 6", timeout=12)
                if texto.strip():
                    return _normalizar_logo_optico(texto)
            except (ImportError, OSError, RuntimeError, ValueError):
                pass
        from rapidocr_onnxruntime import RapidOCR
        import numpy as np
        resultado, _ = RapidOCR()(np.asarray(imagen))
        return _normalizar_logo_optico(reconstruir_lineas_rapidocr(resultado))
    except (ImportError, OSError, RuntimeError, ValueError, TypeError, AttributeError):
        return ""


def _es_subtitulo_documental(titulo: str) -> bool:
    return bool(re.match(r"(?i)^(?:instructivo para|ficha t[eé]cnica|gu[ií]a para|protocolo para)\b", titulo))


def _membrete_visual_pdf(pagina, titulo_nativo: str = "") -> tuple[str, str]:
    """Busca autoría en logotipos de portada sin leer el cuerpo clínico.

    Incluso en PDF digitales el logo puede estar incrustado como imagen.
    Para una portada escaneada o vectorial se limita la lectura a su franja
    superior; nunca se usa el nombre del laboratorio elegido en la interfaz.
    """
    pagina_rect = pagina.rect
    limite = pagina_rect.y0 + pagina_rect.height * .22
    if titulo_nativo and not _es_subtitulo_documental(titulo_nativo):
        coincidencias = pagina.search_for(titulo_nativo)
        if coincidencias:
            limite = min(limite, min(r.y1 for r in coincidencias) + 5)
    cabecera = fitz.Rect(pagina_rect.x0, pagina_rect.y0, pagina_rect.x1, limite)
    imagenes = pagina.get_image_info()
    regiones = []
    for info in imagenes:
        rect = fitz.Rect(info["bbox"]) & pagina_rect
        if (rect.y0 < limite and rect.y1 <= limite + 4 and rect.width >= 35
                and rect.height >= 12 and rect not in regiones):
            regiones.append(rect)
    autor_logo = ""
    for rect in regiones[:3]:
        recorte = (rect + (-3, -3, 3, 3)) & pagina_rect
        texto = _leer_recorte_bibliografico(pagina, recorte)
        autor_logo = _autor_visible_membrete(texto.splitlines())
        if autor_logo:
            if titulo_nativo and not _es_subtitulo_documental(titulo_nativo):
                return autor_logo, ""
            break
    # Logos vectoriales, fondos de página y portadas completamente escaneadas.
    if (any(fitz.Rect(i["bbox"]).intersects(cabecera) for i in imagenes)
            or any(d["rect"].intersects(cabecera) for d in pagina.get_drawings() if d.get("rect"))):
        texto = _leer_recorte_bibliografico(pagina, cabecera)
        titulo, autor = _datos_portada_visible(texto)
        return autor_logo or autor, titulo
    return autor_logo, ""


def _datos_membrete_protocolo(pagina, texto):
    """Datos editoriales de un membrete tabular con título de protocolo y tomo."""
    try:
        tablas = pagina.find_tables(strategy='lines_strict').tables
    except (AttributeError, ValueError, RuntimeError, TypeError):
        tablas = []
    for tabla in tablas:
        if tabla.bbox[1] > pagina.rect.height * .22:
            continue
        filas=tabla.extract()
        celdas=[str(c or '').strip() for f in filas for c in f if c]
        for celda in celdas:
            m=re.search(r'(?is)^(.+?)\s+Protocolo\s*:\s*(.+?)\s+(TOMO\s+[^:\n]+:\s*[^\n]+)$',celda)
            if not m:
                continue
            unidad, protocolo, tomo=(_normalizar_espacios(v) for v in m.groups())
            if not _titulo_documental_valido(protocolo+'. '+tomo) or not re.search(r'(?i)laboratorio|unidad|servicio',unidad):
                continue
            # La institución se verifica en el apartado de contacto, sin usar
            # el nombre del laboratorio escogido ni metadatos del archivo.
            hospitales=re.findall(r'(?im)^\s*(Hospital\s+[^,\n]{3,100})\s*,?\s*$',texto)
            hospitales=list(dict.fromkeys(h.strip() for h in hospitales))
            autor=(hospitales[0]+', '+unidad if len(hospitales)==1 else unidad)
            fecha=next((c for c in celdas if re.match(r'(?i)^fecha\s*:',c)), '')
            edicion=next((c for c in celdas if re.match(r'(?i)^edici[oó]n\s*:',c)), '')
            codigo=next((c for c in celdas if re.match(r'(?i)^c[oó]digo\s*:',c)), '')
            titulo=_titulo_en_estilo_oracion(protocolo)+'. '+_titulo_en_estilo_oracion(tomo)
            titulo=re.sub(r'(?i)\bTomo ([ivxlcdm]+)(?=:)',lambda m:'Tomo '+m.group(1).upper(),titulo)
            return autor,titulo,_anio_explicito(fecha),edicion.split(':',1)[-1].strip(),codigo.split(':',1)[-1].strip()
    # Respaldo nativo: solo el membrete superior, y una institución visible
    # en el propio documento. No deducirla del nombre del archivo o de la ficha.
    try:
        cabecera = pagina.get_text('text', clip=fitz.Rect(0,0,pagina.rect.width,pagina.rect.height*.20))
        lineas = [l.strip() for l in cabecera.splitlines() if l.strip()]
        unidad_re = r'(?is)^(Laboratorio\s+.+?)\s+Protocolo\s*:\s*(.+?)\s+(TOMO\s+[^:\n]+:\s*[^\n]+)'
        m=re.search(unidad_re,'\n'.join(lineas))
        if not m: return None
        unidad,protocolo,tomo=(_normalizar_espacios(v) for v in m.groups())
        hospitales=list(dict.fromkeys(h.strip() for h in re.findall(r'(?im)^\s*(Hospital\s+[^,\n]{3,100})\s*,?\s*$',texto)))
        if len(hospitales)!=1: return None
        valores=[]
        for etiqueta in (r'Fecha',r'Edici[oó]n',r'C[oó]digo'):
            dato=re.search(r'(?im)^'+etiqueta+r'\s*:\s*([^\n]+)',cabecera)
            if not dato: return None
            valores.append(dato.group(1).strip())
        anio=_anio_explicito('Fecha: '+valores[0])
        titulo=_titulo_en_estilo_oracion(protocolo)+'. '+_titulo_en_estilo_oracion(tomo)
        titulo=re.sub(r'(?i)\bTomo ([ivxlcdm]+)(?=:)',lambda m:'Tomo '+m.group(1).upper(),titulo)
        if anio and _titulo_documental_valido(titulo):
            return hospitales[0]+', '+unidad,titulo,anio,valores[1],valores[2]
    except (AttributeError,ValueError,RuntimeError,TypeError):
        pass
    return None


def fuente_pdf(nombre: str, datos: bytes, examen: str = "", texto_reconocido: str = "") -> FuenteBibliografica:
    """Crea una referencia solo para bibliografía; no modifica otros campos."""
    # Portada escaneada: no usar el nombre del archivo ni la fecha de revisión futura.
    portada = _quitar_acentos(str(texto_reconocido or '')[:3500]).casefold()
    if (re.search(r'\binstituto de neurocirugia asenjo\b', portada)
            and re.search(r'\binstituto de neurocirugia[^\n]{0,12}alfonso asenjo\b', portada)
            and 'unidad de laboratorio' in portada and 'manual toma de muestras' in portada):
        emision = re.search(r'fecha de emision\s*:\s*(?:\w+\s+)?((?:19|20)\d{2})\b', portada)
        ver = re.search(r'version\s*(?:n[^0-9\n]{0,5})?\s*:\s*(\d+(?:\.\d+)?)\b', portada)
        if emision and ver:
            return FuenteBibliografica(identificador='pdf:'+nombre,
                titulo='Manual toma de muestras', autor='Instituto de Neurocirugía Dr. Alfonso Asenjo, Unidad de Laboratorio',
                anio=emision.group(1),version=ver.group(1),nombre_archivo=nombre)
    titulo, autor, anio, version, datos_editoriales, url = "", "", "", "", "", ""
    edicion, codigo = "", ""
    try:
        with fitz.open(stream=datos, filetype="pdf") as doc:
            # Los metadatos del programa de diseño y los nombres de archivo
            # no son evidencia suficiente de autoría ni de título publicado.
            # Los avisos de copyright y domicilio suelen aparecer en la última
            # página de fichas Roche. Leer solo portada y páginas finales.
            indices = sorted(set(range(min(2, doc.page_count))) |
                             set(range(max(0, doc.page_count - 2), doc.page_count)))
            textos = {i: doc[i].get_text()[:18000] for i in indices}
            primeras_paginas = "\n".join(textos[i] for i in indices if i < 2)[:26000]
            portada_nativa = textos.get(0, "")
            texto_bibliografico = "\n".join(textos.values())[:64000]
            # La portada de este manual puede estar escaneada; la segunda
            # página contiene el membrete nativo y la fecha de la versión actual.
            cabecera_int = _quitar_acentos(textos.get(1, '')).casefold()
            if ('instituto nacional del torax' in cabecera_int and
                    'manual de toma de muestras en' in cabecera_int and
                    'pacientes hospitalizados y' in cabecera_int and 'ambulatorios' in cabecera_int):
                ver_int = re.search(r'version\s*:\s*(\d+)',cabecera_int)
                fecha_int = re.search(r'version\s+(\d+)\s*\(fecha:\s*\d{1,2}/((?:19|20)\d{2})\)',cabecera_int)
                if ver_int and fecha_int and int(ver_int.group(1))==int(fecha_int.group(1)):
                    return FuenteBibliografica(identificador='pdf:'+nombre,
                        titulo='Manual de toma de muestras en pacientes hospitalizados y ambulatorios',
                        autor='Instituto Nacional del Tórax', anio=fecha_int.group(2),
                        version=ver_int.group(1), nombre_archivo=nombre)
            # Un membrete nativo completo con protocolo, tomo, autor y edición
            # es evidencia suficiente; evitar OCR de logotipos que no aportará datos.
            if doc.page_count and re.search(r'(?i)\bprotocolo\s*:', portada_nativa) and re.search(r'(?i)\btomo\s+', portada_nativa):
                datos_protocolo = _datos_membrete_protocolo(doc[0], texto_bibliografico)
                if datos_protocolo and all(datos_protocolo):
                    a,t,y,e,c = datos_protocolo
                    if _autor_metadatos_fiable(a) and _titulo_documental_valido(t) and not _es_linea_de_autor(t,a):
                        return FuenteBibliografica(identificador='pdf:'+nombre, titulo=t, autor=a, anio=y, nombre_archivo=nombre, edicion=e, codigo_documental=c)
            codigo = (_codigo_documental_explicito(portada_nativa)
                      or _codigo_documental_explicito(texto_reconocido))
            # El texto óptico ya obtenido de las páginas se reutiliza sin
            # ejecutar otra lectura; el nombre de archivo jamás da el año.
            texto_fecha = primeras_paginas
            if texto_reconocido:
                texto_fecha = (primeras_paginas + "\n" + texto_reconocido[:26000]).strip()
            anio = _anio_explicito(texto_fecha)
            # La tabla explícita de revisión puede estar al final del manual.
            # No tomar fechas de las referencias citadas dentro del documento.
            anio_revision = _anio_tabla_actualizaciones("\n".join(
                textos[i] for i in indices if i >= max(0, doc.page_count - 2)))
            if anio_revision and (not anio or anio_revision >= anio):
                anio = anio_revision
            version = _version_explicita(texto_fecha)
            autor_roche, anio_roche, datos_editoriales, url = _datos_roche_pdf(texto_bibliografico)
            if autor_roche:
                autor = autor_roche
            if not anio:
                anio = anio_roche
            # Un texto OCR de portada puede aportar información bibliográfica
            # invisible para el parser nativo del PDF. Tiene preferencia sobre
            # los metadatos internos (frecuentemente son usuarios de diseño).
            # La extracción clínica sigue excluyendo membretes; esta lectura
            # se emplea únicamente en la referencia bibliográfica.
            titulo_nativo, autor_nativo = _datos_portada_visible(portada_nativa)
            if doc.page_count:
                ordenado = doc[0].get_text(sort=True)
                titulo_ordenado, autor_ordenado = _datos_portada_visible(ordenado)
                titulo_nativo = titulo_nativo or titulo_ordenado
                autor_nativo = autor_nativo or autor_ordenado
            titulo_ocr, autor_ocr = _datos_portada_visible(texto_reconocido)
            autor = autor_roche or autor_nativo or autor_ocr
            titulo_visible = _titulo_cabecera_pdf(doc[0], autor) if doc.page_count else ""
            # Preferir el título compuesto realmente visible; un subtítulo
            # genérico no debe desplazar una cabecera de prestación completa.
            titulo = titulo_ocr or titulo_nativo
            if not titulo and doc.page_count:
                titulo = _titulo_tabla_pdf(doc[0])
            titulo = titulo or titulo_visible
            if titulo_visible and titulo and not _es_subtitulo_documental(titulo):
                # La geometría de portada tiene prioridad frente a rótulos
                # aplanados, alias y columnas interiores del documento.
                explicito = _titulo_rotulado(
                    [_normalizar_espacios(l) for l in portada_nativa.splitlines() if l.strip()],
                    solo_documental=True)
                if (not explicito and not _clave_visible(titulo_visible) in _clave_visible(titulo)
                        and _titulo_documental_valido(titulo_visible)):
                    titulo = titulo_visible
            # Una franja de título visible es evidencia más fuerte que los
            # alias que el orden visual pudo confundir con un título rotulado.
            titulo_franja = _titulo_franja_pdf(doc[0], autor) if doc.page_count else ""
            if titulo_franja and not _titulo_rotulado(
                    [_normalizar_espacios(l) for l in portada_nativa.splitlines() if l.strip()],
                    solo_documental=True):
                titulo = _titulo_en_estilo_oracion(titulo_franja)
            if titulo_visible and _clave_visible(titulo_visible) == _clave_visible(autor):
                titulo_visible = ""
                if titulo == autor:
                    titulo = ""
            # Si existe un título de portada completo y el otro dato es solo
            # el subtítulo, conservar ambos exclusivamente si son visibles.
            if titulo_visible and titulo and _clave_visible(titulo) != _clave_visible(titulo_visible):
                if _es_subtitulo_documental(titulo) and not _es_subtitulo_documental(titulo_visible):
                    if _clave_visible(titulo_visible) not in _clave_visible(titulo):
                        titulo = titulo_visible + ": " + titulo
            # En una ficha de trámite la institución emisora puede estar en
            # un logo y repetirse como entidad responsable en el cuerpo.
            if (re.search(r"(?i)nombre del tr[aá]mite", portada_nativa + "\n" + texto_reconocido)
                    and re.search(r"(?i)instituto de salud p[uú]blica de chile", texto_bibliografico + "\n" + texto_reconocido)):
                autor = "Instituto de Salud Pública de Chile"
                titulo = _titulo_en_estilo_oracion(titulo)
                titulo = re.sub(r"(?i)\bigg\b", "IgG", titulo)
                titulo = re.sub(r"(?i)\bigm\b", "IgM", titulo)
                titulo = re.sub(r"(?i)\biga\b", "IgA", titulo)
            # La modalidad digital no proporciona texto de logotipos rasterizados.
            # Complementar solo la bibliografía, nunca los datos clínicos.
            if doc.page_count and (not autor or re.fullmatch(r"[A-ZÁÉÍÓÚÑ]{2,8}", autor)
                                   or not titulo or _es_subtitulo_documental(titulo)):
                autor_visual, titulo_visual = _membrete_visual_pdf(doc[0], titulo)
                if autor_visual and (not autor or re.fullmatch(r"[A-ZÁÉÍÓÚÑ]{2,8}", autor)):
                    autor = autor_visual
                if titulo_visual and (not titulo or (
                        _es_subtitulo_documental(titulo) and not _es_subtitulo_documental(titulo_visual)
                        and _clave_visible(titulo).split(" (codigo", 1)[0] in _clave_visible(titulo_visual))):
                    titulo = titulo_visual
                if _es_linea_de_autor(titulo, autor):
                    titulo = _titulo_cabecera_pdf(doc[0], autor)
            datos_protocolo = (_datos_membrete_protocolo(doc[0], texto_bibliografico)
                              if doc.page_count and re.search(r"(?i)\bprotocolo\s*:", portada_nativa)
                              and re.search(r"(?i)\btomo\s+", portada_nativa) else None)
            if datos_protocolo:
                autor, titulo, anio_protocolo, edicion, codigo = datos_protocolo
                anio = anio_protocolo or anio
                version = ''
                datos_editoriales = ''
            if not _titulo_documental_valido(titulo) or _es_linea_de_autor(titulo, autor):
                titulo = ""
    except (ValueError, RuntimeError, TypeError):
        pass
    return FuenteBibliografica(
        identificador="pdf:" + nombre,
        titulo=titulo,
        autor=autor,
        anio=anio,
        version=version,
        # No crear una descripción artificial a partir del examen seleccionado.
        # El nombre del examen debe proceder del título visible del propio PDF.
        tipo="",
        titulo_provisional=not bool(titulo),
        datos_editoriales=datos_editoriales,
        url=url,
        nombre_archivo=nombre,
        edicion=edicion,
        codigo_documental=codigo,
    )


def fuente_institucional(fuente_id: str, documento: dict) -> FuenteBibliografica:
    """Aplicar la misma política documental a las fuentes institucionales."""
    from dataclasses import replace
    nombre = str(documento.get("nombre_archivo") or "")
    tipo = {"manual_toma_muestras": "Manual institucional", "normas_generales": "Documento institucional",
            "cartera_acreditacion": "Cartera de acreditación", "cartera_examenes": "Cartera de exámenes",
            "homologacion_tests": "Documento institucional"}.get(fuente_id, "Documento institucional")
    archivo = documento.get("archivo")
    if archivo and bytes(archivo)[:4] == b"%PDF":
        f = fuente_pdf(nombre, bytes(archivo))
        return replace(f, identificador=fuente_id, tipo=tipo)
    # En una cartera Excel, el nombre de archivo, la hoja y la fecha de
    # importación no identifican un título bibliográfico. Solo rótulos visibles.
    titulo, autor, anio, version = "", "", "", ""
    if archivo and bytes(archivo)[:2] == b"PK":
        try:
            from io import BytesIO
            from openpyxl import load_workbook
            wb = load_workbook(BytesIO(bytes(archivo)), read_only=False, data_only=True)
            try:
                hoja = wb.worksheets[0]
                # Título visual de portada: celda combinada de cabecera, no
                # los encabezados de columnas ni nombres de prestaciones.
                for rango in sorted(hoja.merged_cells.ranges, key=lambda r: (r.min_row, r.min_col)):
                    if rango.min_row > 4 or rango.min_col > 2 or rango.max_col - rango.min_col < 2:
                        continue
                    celda = hoja.cell(rango.min_row, rango.min_col)
                    candidato = _normalizar_espacios(celda.value)
                    if (isinstance(celda.value, str) and _titulo_documental_valido(candidato)
                            and len(candidato.split()) >= 2 and celda.font.bold
                            and not _autor_visible_membrete([candidato])):
                        titulo = candidato
                        break
                for fila in hoja.iter_rows(min_row=1, max_row=8, max_col=8, values_only=True):
                    celdas = [_normalizar_espacios(c) for c in fila if c is not None]
                    for i, celda in enumerate(celdas):
                        m = re.fullmatch(r"(?i)(?:t[ií]tulo(?: del documento)?|autor(?: institucional)?)(?:\s*:\s*(.*))?", celda)
                        if not m:
                            continue
                        dato = m.group(1) or (celdas[i+1] if i+1 < len(celdas) else "")
                        if _clave_visible(celda).startswith("titulo") and _titulo_documental_valido(dato):
                            titulo = dato
                        elif _clave_visible(celda).startswith("autor") and _autor_metadatos_fiable(dato):
                            autor = dato
                    anio = anio or _anio_explicito(" ".join(celdas))
                    version = version or _version_explicita(" ".join(celdas))
            finally:
                wb.close()
        except Exception:
            # Documento antiguo o no legible: mantener datos pendientes, no
            # reemplazarlos por un título del archivo.
            pass
    return FuenteBibliografica(identificador=fuente_id, titulo=titulo, autor=autor,
                               anio=anio, version=version, tipo=tipo,
                               titulo_provisional=not bool(titulo), nombre_archivo=nombre)


def _complemento_editorial(fuente: FuenteBibliografica) -> str:
    """Datos editoriales verificables, solo en las referencias bibliográficas."""
    partes = []
    if fuente.datos_editoriales:
        partes.append(_normalizar_espacios(fuente.datos_editoriales).rstrip(".") + ".")
    if fuente.url:
        # Mostrar solo el dominio, sin www. ni protocolo.
        dominio = re.sub(r"(?i)^https?://", "", str(fuente.url).strip())
        dominio = re.sub(r"(?i)^www\.", "", dominio)
        dominio = re.split(r"[/?#]", dominio, maxsplit=1)[0]
        if dominio:
            partes.append(dominio)
    return " " + " ".join(partes) if partes else ""


def _referencia_formateada(fuente: FuenteBibliografica, formato: str = "texto") -> str:
    """Una sola política para la vista previa, Markdown, texto y Excel.

    Los faltantes se informan fuera de la cita. El tipo documental conocido
    puede identificar una fuente sin título (descripción APA, no título).
    """
    titulo = _normalizar_espacios(fuente.titulo) if not fuente.titulo_provisional else ""
    autor = _normalizar_espacios(fuente.autor)
    if not _autor_metadatos_fiable(autor):
        autor = ""
    tipo = _normalizar_espacios(fuente.tipo)
    if not (titulo or autor or tipo):
        return ""
    anio = fuente.anio if re.fullmatch(r"(?:19|20)\d{2}", fuente.anio or "") else "s. f."
    def escapar(t):
        return _html.escape(t) if formato == "html" else t
    titulo_fmt = escapar(titulo)
    if titulo and formato == "html":
        titulo_fmt = "<em>" + titulo_fmt + "</em>"
    elif titulo and formato == "markdown":
        titulo_fmt = "*" + titulo_fmt + "*"
    detalles = (["versión " + fuente.version] if fuente.version else []) + (["edición " + fuente.edicion] if fuente.edicion else []) + (["código " + fuente.codigo_documental] if fuente.codigo_documental else [])
    complemento = " (" + escapar(", ".join(detalles)) + ")" if detalles and titulo else ""
    # El tipo se usa como descripción solo cuando falta el título real.
    bloque = (titulo_fmt + complemento) if titulo else escapar(tipo)
    if autor and _clave_visible(autor) != _clave_visible(titulo):
        cita = escapar(autor) + f". ({anio})."
        if bloque:
            cita += " " + bloque + "."
    elif bloque:
        cita = bloque + f". ({anio})."
    else:
        cita = escapar(autor) + f". ({anio})."
    return cita + escapar(_complemento_editorial(fuente))


def referencia_apa(fuente: FuenteBibliografica) -> str:
    return _referencia_formateada(fuente)


def referencia_apa_markdown(fuente: FuenteBibliografica) -> str:
    return _referencia_formateada(fuente, "markdown")


def referencia_apa_html(fuente: FuenteBibliografica) -> str:
    return _referencia_formateada(fuente, "html")


def _ordenar_renderizadas(fuentes, render, separador):
    unicas = {}
    for fuente in fuentes:
        unicas.setdefault(fuente.identificador, fuente)
    ordenadas = sorted(unicas.values(), key=lambda f: referencia_apa(f).casefold())
    return separador.join(cita for f in ordenadas if (cita := render(f)))


def ordenar_y_unir(fuentes: list[FuenteBibliografica]) -> str:
    return _ordenar_renderizadas(fuentes, referencia_apa, "\n\n")


def ordenar_y_unir_markdown(fuentes: list[FuenteBibliografica]) -> str:
    return _ordenar_renderizadas(fuentes, referencia_apa_markdown, "\n\n")


def ordenar_y_unir_html(fuentes: list[FuenteBibliografica]) -> str:
    """Una vista previa legible de cada referencia con separación de párrafos."""
    return _ordenar_renderizadas(fuentes, referencia_apa_html, "<br><br>")


def advertencias_fuentes(fuentes: list[FuenteBibliografica]) -> list[str]:
    issues = []
    for f in fuentes:
        faltan = []
        if not f.autor: faltan.append("autor")
        if not f.anio: faltan.append("año de publicación")
        if f.titulo_provisional or not f.titulo: faltan.append("título oficial")
        if faltan:
            etiqueta = f.nombre_archivo or f.titulo or f.identificador
            issues.append(f"{etiqueta}: verificar {', '.join(faltan)}.")
    return issues


def referencias_excel_con_cursiva(fuentes: list[FuenteBibliografica]):
    """Devuelve texto plano para Excel, sin cursivas, priorizando compatibilidad."""
    return ordenar_y_unir(fuentes)
