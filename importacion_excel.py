"""Inspección, validación y mapeo opcional de libros Excel institucionales.

El reconocimiento automático es el camino habitual. Los encabezados, hojas y
columnas se pueden seleccionar sin modificar el archivo original de la fuente.
No crea ni actualiza SQLite: la confirmación/guardar siguen en la aplicación.
"""
from __future__ import annotations

import io
import re
import unicodedata
from typing import Any

from openpyxl import load_workbook

LIMITE_EXCEL = 30 * 1024 * 1024


def norm(valor: Any) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or "").casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", texto))


CAMPOS = {
    "cartera": {
        "nombre": "Nombre del examen", "codigo": "Código LIS / examen",
        "indicaciones": "Indicaciones / preparación del paciente",
        "tecnologia": "Equipamiento / tecnología",
        "normal": "Plazo de entrega normal", "urgente": "Plazo de entrega urgente",
        "laboratorio": "Laboratorio",
    },
    "acreditacion": {
        "prestacion": "Prestación", "area": "Área", "identificador": "Identificador (opcional)",
        "codigo": "Código", "preparacion": "Preparación del paciente · texto",
        "muestra": "Muestra y recipiente · texto",
        "procedimiento": "Procedimiento de toma · texto",
        "rotulacion": "Rotulación · texto", "traslado": "Traslado · texto",
        "rechazo": "Criterios de rechazo · texto",
        "preparacion_estado": "Preparación del paciente · estado",
        "muestra_estado": "Muestra y recipiente · estado",
        "procedimiento_estado": "Procedimiento de toma · estado",
        "rotulacion_estado": "Rotulación · estado",
        "traslado_estado": "Traslado · estado",
        "rechazo_estado": "Criterios de rechazo · estado",
    },
    "homologacion": {
        "resultados": "¿Qué examen o resultados incluye?",
        "examen": "Nombre del examen / prestación",
        "codigo": "Código LIS", "area": "Área / grupo (opcional)",
    },
}

ALIAS = {
    "cartera": {
        "nombre": ("descripcion", "descripción", "nombre examen", "nombre del examen", "prestacion", "prestación", "examen", "nombre lis"),
        "codigo": ("codigo examen", "código examen", "codigo lis", "codigo host", "código host", "codigo"),
        "indicaciones": ("indicaciones", "preparacion paciente", "preparación paciente", "preparación del paciente"),
        "tecnologia": ("tecnologia", "tecnología", "equipamiento", "equipo", "instrumento", "equipamiento / tecnología"),
        "normal": ("entrega normal", "plazo normal", "tiempo respuesta normal", "tat normal"),
        "urgente": ("entrega urgente", "plazo urgente", "tat urgente"),
        "laboratorio": ("laboratorio", "laboratorio procesamiento"),
    },
    "acreditacion": {
        "prestacion": ("prestacion", "prestación", "nombre prestacion", "nombre de prestacion"),
        "area": ("area", "área", "seccion", "sección", "area de laboratorio"),
        "identificador": ("id", "identificador"), "codigo": ("codigo", "código", "codigo lis"),
        "preparacion": ("preparacion del paciente texto",),
        "muestra": ("muestra y recipiente texto",),
        "procedimiento": ("procedimiento de toma texto",),
        "rotulacion": ("rotulacion texto",),
        "traslado": ("traslado texto",),
        "rechazo": ("criterios de rechazo texto",),
        "preparacion_estado": ("preparacion del paciente estado",),
        "muestra_estado": ("muestra y recipiente estado",),
        "procedimiento_estado": ("procedimiento de toma estado",),
        "rotulacion_estado": ("rotulacion estado",),
        "traslado_estado": ("traslado estado",),
        "rechazo_estado": ("criterios de rechazo estado",),
    },
    "homologacion": {
        "resultados": ("que examen o resultados incluye", "resultados incluidos", "test incluidos", "examenes incluidos"),
        "examen": ("examen", "nombre examen", "nombre del examen", "nombre lis", "prestacion nombre", "prestacion", "test", "prueba", "determinacion"),
        "codigo": ("codigo lis", "codigo del examen lis", "codigo examen lis"),
        "area": ("area", "seccion", "grupo", "area laboratorio"),
    },
}


def _es_equivalente(texto: str, alias: str) -> bool:
    # No asociar genéricos cortos como «normal» o «código» a un texto extenso.
    return texto == alias or (len(alias) >= 11 and texto.startswith(alias + " "))


def detectar_columnas(encabezados, fuente):
    if fuente not in ALIAS:
        raise ValueError("Fuente Excel desconocida.")
    encontradas = {}
    for campo, alternativos in ALIAS[fuente].items():
        candidatas = [i for i, valor in enumerate(encabezados)
                      if norm(valor) and any(_es_equivalente(norm(valor), norm(a)) for a in alternativos)]
        if len(candidatas) == 1:
            encontradas[campo] = candidatas[0]
    return encontradas


def validar_columnas(fuente: str, columnas: dict) -> None:
    """Evita almacenar un Excel en una categoría incorrecta o poco identificable."""
    if fuente == "cartera":
        if columnas.get("nombre") is None:
            raise ValueError("Identifica la columna del nombre del examen.")
        if not any(columnas.get(c) is not None for c in
                   ("codigo", "indicaciones", "tecnologia", "normal", "urgente")):
            raise ValueError("La Cartera debe contener al menos un campo adicional de código, "
                             "indicaciones, equipo o plazos. Comprueba que sea el documento correcto.")
    elif fuente == "acreditacion":
        if columnas.get("prestacion") is None or columnas.get("area") is None:
            raise ValueError("La Cartera de Acreditación requiere Prestación y Área.")
        if not any(columnas.get(c) is not None for c in
                   ("preparacion", "muestra", "procedimiento", "rotulacion", "traslado", "rechazo")):
            raise ValueError("No se identificaron campos documentales de la Cartera de Acreditación.")
    elif fuente == "homologacion":
        if columnas.get("resultados") is None:
            raise ValueError("Selecciona la columna que contiene los resultados incluidos.")
        if columnas.get("examen") is None and columnas.get("codigo") is None:
            raise ValueError("Selecciona el nombre del examen o un Código LIS comparable.")
        codigo = columnas.get("codigo")
        if codigo is not None:
            nombre_col = norm(columnas.get("_encabezado_codigo", ""))
            if any(palabra in nombre_col for palabra in ("fonasa", "relacionad", "relaciona", "externo")):
                raise ValueError("No se puede usar un código FONASA o relacionado como Código LIS.")
    else:
        raise ValueError("Fuente Excel desconocida.")
    indices = [v for k, v in columnas.items() if not k.startswith("_") and v is not None]
    if len(indices) != len(set(indices)):
        raise ValueError("No asignes la misma columna a dos campos distintos.")


def _abrir(archivo):
    if not isinstance(archivo, (bytes, bytearray)) or not archivo:
        raise ValueError("Selecciona un Excel .xlsx válido.")
    if len(archivo) > LIMITE_EXCEL:
        raise ValueError("El archivo supera el límite de 30 MB.")
    try:
        return load_workbook(io.BytesIO(archivo), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("El archivo no puede abrirse como Excel .xlsx.") from exc


def listar_hojas(archivo):
    libro = _abrir(archivo)
    try:
        return list(libro.sheetnames)
    finally:
        libro.close()


def inspeccionar(archivo: bytes, fuente: str, max_filas: int = 30):
    """Revisa solo el encabezado; no ejecuta modificaciones persistentes."""
    if fuente not in CAMPOS:
        raise ValueError("Fuente Excel desconocida.")
    libro = _abrir(archivo)
    resultados = []
    try:
        for hoja in libro.sheetnames:
            ws = libro[hoja]
            for nro, fila in enumerate(ws.iter_rows(min_row=1, max_row=min(max_filas,ws.max_row),
                                                    max_col=min(ws.max_column, 85), values_only=True), 1):
                cols = detectar_columnas(fila, fuente)
                relevantes = {"cartera":("nombre","codigo","indicaciones","tecnologia","normal","urgente"),
                              "acreditacion":("prestacion","area","preparacion","muestra","procedimiento","rotulacion","traslado","rechazo"),
                              "homologacion":("resultados","examen","codigo")}[fuente]
                confianza = sum(c in cols for c in relevantes)
                if confianza:
                    resultados.append({"hoja": hoja, "fila_encabezado": nro,
                                       "encabezados": tuple("" if v is None else str(v) for v in fila),
                                       "columnas":cols, "puntuacion": confianza,
                                       "valido": _son_columnas_validas(fuente, cols, fila)})
    finally:
        libro.close()
    return sorted(resultados, key=lambda x: (-int(x["valido"]), -x["puntuacion"], x["hoja"], x["fila_encabezado"]))


def _son_columnas_validas(fuente, cols, headers):
    try:
        valores = dict(cols)
        if fuente == "homologacion" and cols.get("codigo") is not None:
            valores["_encabezado_codigo"] = headers[cols["codigo"]]
        validar_columnas(fuente, valores)
        return True
    except ValueError:
        return False


def detectar(archivo, fuente):
    candidatos = [x for x in inspeccionar(archivo, fuente) if x["valido"]]
    if not candidatos:
        raise ValueError("No se encontró una hoja con encabezados suficientes. "
                         "Utiliza la selección manual para indicar la hoja y las columnas.")
    mayor = candidatos[0]["puntuacion"]
    mejores = [c for c in candidatos if c["puntuacion"] == mayor]
    if len(mejores) != 1:
        raise ValueError("Se detectaron varias tablas posibles. Selecciona explícitamente la hoja y fila de encabezados.")
    elegido = mejores[0]
    return {"hoja": elegido["hoja"], "fila_encabezado": elegido["fila_encabezado"],
            "columnas": dict(elegido["columnas"])}


def encabezados_fila(archivo, hoja, fila_encabezado):
    libro = _abrir(archivo)
    try:
        if hoja not in libro.sheetnames:
            raise ValueError("La hoja elegida no existe.")
        if not (1 <= int(fila_encabezado) <= min(libro[hoja].max_row, 100)):
            raise ValueError("Fila de encabezados no válida.")
        return tuple("" if v is None else str(v) for v in
                     next(libro[hoja].iter_rows(min_row=int(fila_encabezado),
                                                   max_row=int(fila_encabezado),values_only=True)))
    finally:
        libro.close()


def resolver(archivo, fuente, configuracion=None):
    if configuracion is None:
        config = detectar(archivo, fuente)
    else:
        config = {"hoja":configuracion["hoja"],
                  "fila_encabezado":int(configuracion["fila_encabezado"]),
                  "columnas":dict(configuracion["columnas"]),
                  "fila_fin":configuracion.get("fila_fin")}
    if config.get("fila_fin") is not None:
        config["fila_fin"] = int(config["fila_fin"])
        if config["fila_fin"] <= config["fila_encabezado"] or config["fila_fin"] > 100020:
            raise ValueError("La última fila debe ser posterior a los encabezados y no superar 100020.")
    headers = encabezados_fila(archivo, config["hoja"], config["fila_encabezado"])
    cols = config["columnas"]
    if any(not isinstance(v,int) or v < 0 or v >= len(headers)
           for k,v in cols.items() if not k.startswith("_") and v is not None):
        raise ValueError("Alguna columna seleccionada no existe en la hoja.")
    if fuente == "homologacion" and cols.get("codigo") is not None:
        cols = dict(cols, _encabezado_codigo=headers[cols["codigo"]])
    validar_columnas(fuente, cols)
    config["columnas"] = {k:v for k,v in cols.items() if not k.startswith("_")}
    return config


def filas_fuente(archivo, fuente, configuracion=None):
    """Devuelve la configuración y un iterador materializado de valores de filas."""
    config = resolver(archivo, fuente, configuracion)
    libro = _abrir(archivo)
    try:
        ws = libro[config["hoja"]]
        filas = list(ws.iter_rows(min_row=config["fila_encabezado"]+1,
                                  max_row=min(ws.max_row, config.get("fila_fin") or 100020),
                                  values_only=True))
    finally:
        libro.close()
    return config, filas


def vista_previa(archivo, fuente, configuracion=None, max_filas=5):
    """Inspecciona una muestra pequeña, sin cargar el Excel completo en cada rerun."""
    config = resolver(archivo, fuente, configuracion)
    libro = _abrir(archivo)
    datos = []
    try:
        ws = libro[config["hoja"]]
        for fila in ws.iter_rows(min_row=config["fila_encabezado"]+1,
                                 max_row=min(ws.max_row, config["fila_encabezado"]+70,
                                             config.get("fila_fin") or 100020),
                                 values_only=True):
            ejemplo = {}
            for campo, idx in config["columnas"].items():
                if idx is not None:
                    celda = fila[idx] if idx < len(fila) else None
                    ejemplo[CAMPOS[fuente][campo]] = "" if celda is None else str(celda)[:160]
            if any(str(v).strip() for v in ejemplo.values()):
                datos.append(ejemplo)
                if len(datos) >= max_filas:
                    break
    finally:
        libro.close()
    return config, datos


def dataframe_cartera(archivo, configuracion=None):
    """Columnas canónicas para no depender de posiciones ni alias al guardar."""
    import pandas as pd
    config, filas = filas_fuente(archivo,"cartera",configuracion)
    columnas = config["columnas"]
    nombres = {
        "nombre":"DESCRIPCION", "codigo":"Código Examen",
        "indicaciones":"Indicaciones / Preparación del paciente",
        "tecnologia":"Equipamiento / Tecnología", "normal":"Entrega Normal",
        "urgente":"Entrega Urgente", "laboratorio":"Laboratorio",
    }
    salida = []
    for fila in filas:
        def leer(clave):
            idx = columnas.get(clave)
            return fila[idx] if idx is not None and idx < len(fila) else ""
        nombre = str(leer("nombre") or "").strip()
        if not nombre or norm(nombre) in ("descripcion", "nombre del examen", "nan", "none"):
            continue
        salida.append({titulo:leer(campo) for campo,titulo in nombres.items()})
    if not salida:
        raise ValueError("No se encontraron exámenes válidos en la hoja seleccionada.")
    return pd.DataFrame(salida)

# Las plantillas por área tienen su propio formato de fichas por hoja. Solo
# se interpreta el área si está declarada explícitamente en el libro.
_AREAS = {
    "microbiologia": "Microbiología",
    "hematologia": "Hematología y coagulación",
    "coagulacion": "Hematología y coagulación",
    "bioquimica": "Bioquímica",
    "hormonas e inmunidad": "Hormonas e inmunidad",
    "hormonas e inmunologia": "Hormonas e inmunidad",
    "derivados": "Derivados",
}


def validar_area_plantilla(archivo, area_esperada):
    """Comprueba etiquetas explícitas «Área: X», sin inferirla por términos sueltos."""
    libro = _abrir(archivo)
    encontradas = set()
    try:
        for ws in libro.worksheets[:8]:
            filas = list(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 12),
                                      max_col=min(ws.max_column, 8),values_only=True))
            for fila in filas:
                for i, celda in enumerate(fila):
                    n = norm(celda)
                    candidato = ""
                    if n in ("area", "area del laboratorio", "seccion de laboratorio"):
                        candidato = norm(fila[i+1]) if i+1 < len(fila) else ""
                    else:
                        hallado = re.match(r"^(?:area|area del laboratorio|seccion de laboratorio)\s+(.+)$",n)
                        if hallado:
                            candidato = hallado.group(1)
                    etiqueta = _AREAS.get(candidato)
                    if etiqueta:
                        encontradas.add(etiqueta)
    finally:
        libro.close()
    area_normalizada = _AREAS.get(norm(area_esperada), area_esperada)
    if encontradas and (len(encontradas) > 1 or area_normalizada not in encontradas):
        raise ValueError("El Excel declara un área distinta a la pestaña seleccionada: "
                         + ", ".join(sorted(encontradas)))
    return bool(encontradas)
