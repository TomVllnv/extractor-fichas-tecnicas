"""Operaciones independientes de la interfaz para una cola de fichas PDF.

Omitir un archivo no crea hojas, no transforma el libro consolidado y no
escribe en SQLite. La confirmación de guardado continúa a cargo de app.py.
"""

import io
from openpyxl import load_workbook
from estructura_fichas import asegurar_campos_ficha, clave_campo, valor_campo


def omitir_documento(estado, indice, total, nombre):
    """Avanza al siguiente sin analizar; el último termina la cola.

    Solo admite colas de al menos dos documentos individuales.
    No modifica result_bytes, bytes_plantilla_inicial ni la base de datos.
    """
    if total <= 1 or not (0 <= indice < total):
        raise ValueError("Solo se pueden omitir documentos de una cola múltiple válida.")
    omitidos = estado.setdefault("cola_pdf_omitidos", [])
    if nombre not in omitidos:
        omitidos.append(nombre)
    estado["cola_pdf_indice"] = indice + 1
    estado["cola_pdf_finalizada_omision"] = indice == total - 1
    return estado["cola_pdf_finalizada_omision"]


def resumen_cola(estado, total):
    procesados = list(estado.get("cola_pdf_procesados") or [])
    omitidos = list(estado.get("cola_pdf_omitidos") or [])
    puede_guardar = bool(procesados and estado.get("result_bytes"))
    return {"total": total, "procesados": procesados,
            "omitidos": omitidos, "puede_guardar": puede_guardar}


def examenes_actualizados_cola(estado):
    """Enumera los exámenes procesados de una cola en su orden real.

    No incorpora documentos omitidos, no deduce exámenes del nombre del
    archivo y no modifica el estado ni la base de datos.
    """
    procesados = list(estado.get("cola_pdf_procesados") or [])
    omitidos = set(estado.get("cola_pdf_omitidos") or [])
    asociaciones = estado.get("cola_pdf_examenes_actualizados") or {}
    salida = []
    for documento in procesados:
        if documento in omitidos:
            continue
        examen = str(asociaciones.get(documento) or "").strip()
        if examen and examen not in salida:
            salida.append(examen)
    return salida


def examenes_para_actualizacion(estado, examen_activo, *, cierre_omision=False):
    """Lista única para la confirmación y sus indicadores."""
    examenes = examenes_actualizados_cola(estado)
    if not examenes and not cierre_omision and examen_activo:
        examenes = [examen_activo]
    return examenes


def resumen_actualizacion(bytes_anterior, bytes_nuevo, examenes, campos,
                          *, buscar_hoja, normalizar):
    """Resume solo las fichas incluidas, a partir del Excel que se guardará.

    Actualizados: cambios que dejan información efectiva (no marcadores).
    Pendientes: campos vacíos o con marcadores de confirmación en el resultado.
    Los borrados y los marcadores nuevos siguen visibles en las diferencias.
    """
    pendientes = {"", "por confirmar", "pendiente",
                  "pendiente de confirmación con centro derivador",
                  "nan", "none", "null"}
    def texto(valor):
        valor = str(valor).strip() if valor is not None else ""
        return "" if valor.casefold() in ("nan", "none", "null") else valor

    def leer_hoja(hoja):
        if hoja is None:
            return {}
        return {clave_campo(campo, normalizar): texto(valor)
                for campo, valor in hoja.iter_rows(min_col=1, max_col=2, values_only=True)
                if campo is not None and normalizar(campo)}

    claves = tuple(dict.fromkeys(clave_campo(campo, normalizar) for campo in campos))
    resumen = {"examenes": [], "campos_actualizados": 0, "campos_pendientes": 0}
    if not examenes:
        return resumen
    anterior = None
    nuevo = load_workbook(io.BytesIO(bytes_nuevo), data_only=True, rich_text=True)
    try:
        if bytes_anterior:
            anterior = load_workbook(io.BytesIO(bytes_anterior), data_only=True, rich_text=True)
        vistas = set()
        for examen in examenes:
            hoja_nueva = buscar_hoja(nuevo, examen)
            if hoja_nueva is None:
                raise ValueError(f"No se encontró la ficha de {examen} en el Excel a actualizar.")
            if hoja_nueva.title in vistas:
                continue
            vistas.add(hoja_nueva.title)
            resumen["examenes"].append(examen)
            hoja_anterior = buscar_hoja(anterior, examen) if anterior is not None else None
            antes = leer_hoja(hoja_anterior)
            despues = leer_hoja(hoja_nueva)
            for campo in claves:
                valor = despues.get(campo, "")
                if " ".join(valor.casefold().split()) in pendientes:
                    resumen["campos_pendientes"] += 1
                elif antes.get(campo, "") != valor:
                    resumen["campos_actualizados"] += 1
        return resumen
    finally:
        nuevo.close()
        if anterior is not None:
            anterior.close()


def comparar_libros_completos(bytes_anterior, bytes_nuevo):
    """Compara todos los exámenes para la confirmación tras omitir el último.

    La comparación normal solo inspecciona la hoja del examen activo; al
    finalizar una cola sin examen activo es fundamental revisar el libro entero.
    """
    def leer(contenido):
        if not contenido:
            return {}, []
        wb = load_workbook(io.BytesIO(contenido), data_only=True)
        try:
            hojas = list(wb.sheetnames)
            valores = {}
            for ws in wb.worksheets:
                for fila in range(1, ws.max_row + 1):
                    campo = str(ws.cell(fila, 1).value or "").strip()
                    if campo:
                        valor_celda = ws.cell(fila, 2).value
                        valor = str(valor_celda).strip() if valor_celda is not None else ""
                        if valor.casefold() in ("nan", "none", "null"):
                            valor = ""
                        valores[(ws.title, campo)] = valor
            return valores, hojas
        finally:
            wb.close()

    anterior, hojas_ant = leer(bytes_anterior)
    nuevo, hojas_nue = leer(bytes_nuevo)
    diferencias = []
    for hoja, campo in dict.fromkeys((*anterior, *nuevo)):
        antes = anterior.get((hoja, campo), "")
        despues = nuevo.get((hoja, campo), "")
        if antes == despues:
            continue
        tipo = ("Campo nuevo incorporado" if not antes else
                "Campo eliminado / borrado" if not despues else
                "Información modificada")
        diferencias.append({
            "Campo": f"{hoja} · {campo}", "Tipo de cambio": tipo,
            "Valor anterior": antes or "(Vacío)",
            "Valor nuevo": despues or "(Vacío)",
        })
    return {
        "hojas_antes": len(hojas_ant),
        "hojas_despues": len(hojas_nue),
        "campos_completados_antes": sum(bool(v) for v in anterior.values()),
        "campos_completados_despues": sum(bool(v) for v in nuevo.values()),
        "es_nueva_hoja": any(hoja not in hojas_ant for hoja in hojas_nue),
        "diferencias": diferencias,
    }


def _abrir_libro_guardado(contenido):
    return load_workbook(io.BytesIO(contenido), rich_text=True) if contenido else None


def _ficha_guardado(libro, examen, normalizar, *, identidad=None):
    """Busca por LIS completo antes del título abreviado; rechaza duplicados."""
    if libro is None:
        return None
    objetivo = normalizar(identidad or examen)
    por_lis = [h for h in libro.worksheets
               if normalizar(valor_campo(h, 'Nombre LIS', normalizar)) == objetivo]
    if len(por_lis) > 1:
        raise ValueError(f'Identidad LIS duplicada: {examen}.')
    if por_lis:
        return por_lis[0]
    por_titulo = [h for h in libro.worksheets if normalizar(h.title) == normalizar(examen)]
    if len(por_titulo) > 1:
        raise ValueError(f'Título de hoja ambiguo: {examen}.')
    if por_titulo:
        hoja = por_titulo[0]
        lis = valor_campo(hoja, 'Nombre LIS', normalizar)
        if identidad and lis and normalizar(lis) != objetivo:
            # No confundir hojas con títulos truncados iguales.
            return None
        return hoja
    return None


def _campos_guardado(hoja, normalizar):
    campos = {}
    if hoja is not None:
        for fila in range(1, hoja.max_row + 1):
            etiqueta = hoja.cell(fila, 1).value
            clave = clave_campo(etiqueta, normalizar)
            if not clave:
                continue
            if clave in campos:
                raise ValueError(f'Campo duplicado en {hoja.title}: {etiqueta}.')
            campos[clave] = (str(etiqueta).strip(), hoja.cell(fila, 2))
    return campos


def _texto_guardado(celda):
    if celda is None or celda.value is None:
        return ''
    valor = str(celda.value).strip()
    return '' if valor.casefold() in ('nan', 'none', 'null') else valor


def _valor_guardado(celda):
    if celda is None or celda.value is None or celda.value == '':
        return None
    # Mantiene texto enriquecido y distingue una fórmula del texto literal.
    return (celda.data_type, celda.value)


def plan_guardado_fichas(base, propuesta, vigente, examenes, campos, *, normalizar):
    """Calcula cambios locales contra la base de origen, y diferencias contra la vigente.

    No genera ni escribe un Excel. Solo los campos cambiados por el encargado
    en las fichas confirmadas se pueden aplicar; las ediciones concurrentes de
    otros campos, hojas o fichas excluidas se conservan.
    """
    if not propuesta or not examenes:
        raise ValueError('No hay fichas válidas para actualizar.')
    libros = {}
    def abrir(bytes_libro):
        if bytes_libro not in libros:
            libros[bytes_libro] = _abrir_libro_guardado(bytes_libro)
        return libros[bytes_libro]
    try:
        anterior, nuevo, actual = abrir(base), abrir(propuesta), abrir(vigente)
        resumen = {'examenes': [], 'campos_actualizados': 0, 'campos_pendientes': 0}
        diferencias, planes, vistas = [], [], set()
        claves = set(clave_campo(c, normalizar) for c in campos)
        pendientes = {'', 'por confirmar', 'pendiente', 'pendiente de confirmación con centro derivador'}
        for examen in examenes:
            hoja = _ficha_guardado(nuevo, examen, normalizar)
            if hoja is None:
                raise ValueError(f'No se encontró la ficha de {examen} en el Excel a actualizar.')
            if hoja.title in vistas:
                continue
            vistas.add(hoja.title)
            identidad = valor_campo(hoja, 'Nombre LIS', normalizar) or examen
            hoja_base = _ficha_guardado(anterior, examen, normalizar, identidad=identidad)
            hoja_vigente = _ficha_guardado(actual, examen, normalizar, identidad=identidad)
            b = _campos_guardado(hoja_base, normalizar)
            n = _campos_guardado(hoja, normalizar)
            v = _campos_guardado(hoja_vigente, normalizar)
            modificados = []
            resumen['examenes'].append(examen)
            for clave, (etiqueta, celda) in n.items():
                vieja = b.get(clave, (None, None))[1]
                previa = v.get(clave, (None, None))[1]
                # Una fila nueva vacía es una ampliación de estructura, no un
                # borrado. Si otra sesión ya completó ese campo, conservarlo.
                solo_estructura = clave not in b and _valor_guardado(celda) is None
                local = (hoja_vigente is None or
                         (clave not in v if solo_estructura else
                          _valor_guardado(vieja) != _valor_guardado(celda)))
                if local:
                    modificados.append(clave)
                resultado = celda if local else previa
                antes, despues = _texto_guardado(previa), _texto_guardado(resultado)
                if clave in claves:
                    if ' '.join(despues.casefold().split()) in pendientes:
                        resumen['campos_pendientes'] += 1
                    elif antes != despues:
                        resumen['campos_actualizados'] += 1
                if local and (clave not in v or _valor_guardado(previa) != _valor_guardado(resultado)):
                    diferencias.append({'Campo': (f'{examen} · {etiqueta}' if len(examenes) > 1 else etiqueta),
                        'Tipo de cambio': ('Campo nuevo incorporado' if not antes else 'Campo eliminado / borrado' if not despues else 'Información modificada'),
                        'Valor anterior': antes or '(Vacío)', 'Valor nuevo': despues or '(Vacío)'})
            planes.append({'examen': examen, 'propuesta': hoja.title,
                           'vigente': hoja_vigente.title if hoja_vigente is not None else None,
                           'campos': modificados})
        return {'resumen_actualizacion': resumen, 'diferencias': diferencias, 'planes': planes}
    finally:
        for libro in libros.values():
            if libro is not None:
                libro.close()


def _copiar_celda_guardado(origen, destino):
    from copy import copy
    destino.value = copy(origen.value)
    destino.data_type = origen.data_type
    for atributo in ('font', 'fill', 'border', 'alignment', 'protection', 'number_format'):
        setattr(destino, atributo, copy(getattr(origen, atributo)))
    destino.comment = copy(origen.comment) if origen.comment is not None else None
    destino.hyperlink = copy(origen.hyperlink) if origen.hyperlink is not None else None


def aplicar_plan_guardado(vigente, propuesta, plan, *, normalizar):
    """Aplica el plan al libro vigente, sin trasladar hojas ajenas del borrador."""
    from copy import copy
    from openpyxl import Workbook
    from openpyxl.cell.cell import MergedCell
    actual = _abrir_libro_guardado(vigente)
    nuevo = _abrir_libro_guardado(propuesta)
    if actual is None:
        actual = Workbook()
        actual.remove(actual.active)
    try:
        for item in plan['planes']:
            origen = nuevo[item['propuesta']]
            if item['vigente'] is None:
                # Excel no admite más de 31 caracteres, ni al desambiguar.
                base_titulo = origen.title[:31]
                titulo = base_titulo
                usados = {nombre.casefold() for nombre in actual.sheetnames}
                indice = 2
                while titulo.casefold() in usados:
                    sufijo = f" ({indice})"
                    titulo = base_titulo[:31-len(sufijo)] + sufijo
                    indice += 1
                hoja = actual.create_sheet(titulo)
                for fila in origen.iter_rows():
                    for celda in fila:
                        if not isinstance(celda, MergedCell):
                            _copiar_celda_guardado(celda, hoja[celda.coordinate])
                for rango in origen.merged_cells.ranges:
                    hoja.merge_cells(str(rango))
                for i, dim in origen.row_dimensions.items():
                    for attr in ('height', 'hidden', 'outlineLevel', 'collapsed'):
                        setattr(hoja.row_dimensions[i], attr, getattr(dim, attr))
                for i, dim in origen.column_dimensions.items():
                    for attr in ('width', 'hidden', 'outlineLevel', 'collapsed', 'bestFit', 'min', 'max'):
                        setattr(hoja.column_dimensions[i], attr, getattr(dim, attr))
                hoja.freeze_panes = origen.freeze_panes
                hoja.sheet_format = copy(origen.sheet_format)
                continue
            destino = actual[item['vigente']]
            origen_campos = _campos_guardado(origen, normalizar)
            destino_campos = _campos_guardado(destino, normalizar)
            campos_nuevos = {clave for clave in item['campos'] if clave not in destino_campos}
            asegurar_campos_ficha(destino,
                [etiqueta for etiqueta, _ in origen_campos.values()],
                requeridos=[origen_campos[clave][0] for clave in campos_nuevos])
            destino_campos = _campos_guardado(destino, normalizar)
            for clave in item['campos']:
                etiqueta, celda = origen_campos[clave]
                d = destino_campos[clave][1]
                if clave in campos_nuevos:
                    _copiar_celda_guardado(origen.cell(celda.row, 1), destino.cell(d.row, 1))
                _copiar_celda_guardado(celda, d)
                destino.row_dimensions[d.row].height = origen.row_dimensions[celda.row].height
                # No reducir el ancho de otras filas de la ficha vigente.
                ancho = origen.column_dimensions['B'].width
                if ancho and ancho > destino.column_dimensions['B'].width:
                    destino.column_dimensions['B'].width = ancho
        if not actual.worksheets:
            raise ValueError('No hay hojas para guardar.')
        salida = io.BytesIO()
        actual.save(salida)
        return salida.getvalue()
    finally:
        actual.close()
        nuevo.close()
