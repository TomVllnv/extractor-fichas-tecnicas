"""Inserción de campos de fichas sin reutilizar filas con información previa.

Las etiquetas sirven de identidad; la posición física puede cambiar. Los alias
de documentos PDF no se usan aquí: una coincidencia parcial con una nota no
autoriza a escribir sobre ella.
"""
from __future__ import annotations

from copy import copy
import math
import re
import unicodedata

from openpyxl.utils.cell import coordinate_from_string
from openpyxl.worksheet.cell_range import CellRange, MultiCellRange


def _normalizar(valor):
    texto = unicodedata.normalize("NFD", str(valor or "").strip().casefold())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(re.sub(r"\s*[:：]+\s*$", "", texto).split())


def clave_campo(etiqueta, normalizar=None):
    """Unifica solo equivalencias de etiquetas conocidas, nunca subcadenas."""
    normalizar = normalizar or _normalizar
    if _normalizar(etiqueta) == "muestra requerida":
        return normalizar("Muestra requerida y recipiente")
    return normalizar(etiqueta)


def filas_campos(hoja, normalizar=None, unicos=()):
    """Devuelve posiciones actuales sin modificar etiquetas ni valores."""
    filas = {}
    exigidos = {clave_campo(c, normalizar) for c in unicos}
    for fila, (etiqueta,) in enumerate(
            hoja.iter_rows(min_col=1, max_col=1, values_only=True), 1):
        clave = clave_campo(etiqueta, normalizar)
        if clave:
            if clave in filas and clave in exigidos:
                raise ValueError(f"Campo duplicado en {hoja.title}: {etiqueta}.")
            # Las filas desconocidas también se conservan. La búsqueda no
            # amplía una etiqueta corta hacia una nota explicativa.
            filas.setdefault(clave, fila)
    return filas


def valor_campo(hoja, campo, normalizar=None):
    if hoja is None:
        return None
    objetivo = clave_campo(campo, normalizar)
    for etiqueta, valor in hoja.iter_rows(min_col=1, max_col=2, values_only=True):
        if clave_campo(etiqueta, normalizar) == objetivo:
            return valor
    return None


def _rango_desplazado(rango, fila):
    nuevo = CellRange(str(rango))
    if nuevo.min_row >= fila:
        nuevo.shift(row_shift=1)
    elif nuevo.max_row >= fila:
        nuevo.max_row += 1
    return nuevo


def insertar_fila_completa(hoja, fila):
    """Desplaza celdas, estilos, alturas, combinaciones y rangos de la hoja.

    openpyxl.insert_rows mueve las celdas, pero no las dimensiones de fila ni
    las combinaciones. Actualizarlas aquí evita que el formato quede asociado
    a la posición anterior en lugar de seguir a su información.
    """
    combinaciones = [str(r) for r in hoja.merged_cells.ranges]
    dimensiones = {n: copy(d) for n, d in hoja.row_dimensions.items() if n >= fila}
    hoja.insert_rows(fila)
    for n in sorted(dimensiones, reverse=True):
        del hoja.row_dimensions[n]
    for n, dimension in dimensiones.items():
        dimension.index = n + 1
        hoja.row_dimensions[n + 1] = dimension

    hoja.merged_cells = MultiCellRange()
    for rango in combinaciones:
        hoja.merge_cells(str(_rango_desplazado(rango, fila)))
    # El enlace conserva el destino y sigue a su celda desplazada.
    for celdas in hoja.iter_rows(min_row=fila + 1):
        for celda in celdas:
            if celda.hyperlink is not None:
                celda.hyperlink.ref = celda.coordinate

    if hoja.freeze_panes:
        col, row = coordinate_from_string(str(hoja.freeze_panes))
        if row >= fila:
            hoja.freeze_panes = f"{col}{row + 1}"
    if hoja.auto_filter.ref:
        hoja.auto_filter.ref = str(_rango_desplazado(hoja.auto_filter.ref, fila))
    for validacion in hoja.data_validations.dataValidation:
        validacion.sqref = MultiCellRange(
            [str(_rango_desplazado(r, fila)) for r in validacion.sqref.ranges])
    if hoja.print_area:
        # PrintArea admite varios rangos con el nombre de hoja calificado.
        from openpyxl.worksheet.print_settings import PrintArea
        area = PrintArea.from_string(str(hoja.print_area))
        hoja.print_area = [str(_rango_desplazado(r, fila)) for r in area.ranges]


def _formato_fila_nueva(hoja, fila, modelo, etiqueta):
    """Hereda el formato de la ficha, sin copiar valores de la fila vecina."""
    if modelo is not None:
        for columna in range(1, hoja.max_column + 1):
            origen = hoja.cell(modelo, columna)
            destino = hoja.cell(fila, columna)
            destino._style = copy(origen._style)
        # Reproducir solo las combinaciones horizontales del contenido, nunca
        # una combinación vertical que englobe otras filas existentes.
        for rango in list(hoja.merged_cells.ranges):
            if rango.min_row == rango.max_row == modelo and rango.min_col >= 2:
                hoja.merge_cells(start_row=fila, end_row=fila,
                                 start_column=rango.min_col, end_column=rango.max_col)
    for columna in (1, 2):
        celda = hoja.cell(fila, columna)
        alineacion = copy(celda.alignment)
        alineacion.wrap_text = True
        alineacion.vertical = alineacion.vertical or "top"
        celda.alignment = alineacion
    hoja.cell(fila, 1).value = etiqueta
    hoja.cell(fila, 1).data_type = "s"
    hoja.cell(fila, 2).value = None
    # La fila vacía no hereda la altura de un párrafo largo de la vecina.
    ancho = hoja.column_dimensions["A"].width or 28
    lineas = max(1, math.ceil(len(etiqueta) / max(8, ancho - 2)))
    alto_linea = max(15, (hoja.cell(fila, 1).font.sz or 11) * 1.35)
    hoja.row_dimensions[fila].height = round(alto_linea * lineas, 2)


def asegurar_campos_ficha(hoja, campos, requeridos=None):
    """Inserta campos ausentes en el orden configurado; retorna sus etiquetas.

    Conserva todas las filas existentes, incluidas las desconocidas y las que
    solo tienen datos en B/C. Una segunda ejecución no agrega duplicados.
    ``requeridos`` permite agregar solo los campos que necesita una edición.
    """
    orden = list(dict.fromkeys(campos))
    claves = [clave_campo(c) for c in orden]
    necesarios = set(claves if requeridos is None else (clave_campo(c) for c in requeridos))
    if not ((set(claves) & necesarios) - set(filas_campos(hoja))):
        return []
    # Las fichas institucionales habituales contienen valores. Si un libro
    # incluye dependencias que openpyxl no reubica automáticamente, mantener
    # sus coordenadas y añadir al final es preferible a romper una fórmula.
    conservar_coordenadas = bool(hoja.tables or hoja.conditional_formatting
                                or hoja.parent.defined_names)
    if not conservar_coordenadas:
        conservar_coordenadas = any(c.data_type == "f"
                                   for h in hoja.parent.worksheets
                                   for row in h.iter_rows() for c in row)
    agregados = []
    for indice, campo in enumerate(orden):
        clave = claves[indice]
        existentes = filas_campos(hoja)
        if clave not in necesarios or clave in existentes:
            continue
        siguiente = next((existentes[c] for c in claves[indice + 1:] if c in existentes), None)
        anterior = next((existentes[c] for c in reversed(claves[:indice]) if c in existentes), None)
        vacia = not any(c.value is not None for row in hoja.iter_rows() for c in row)
        fila = (siguiente if siguiente is not None else anterior + 1 if anterior is not None
                else 1 if vacia else hoja.max_row + 1)
        if conservar_coordenadas:
            fila = hoja.max_row + 1
        # No partir un valor que engloba varias filas ni escribir dentro de
        # una celda combinada. Se agrega después del bloque completo.
        while True:
            bloques = [r.max_row for r in hoja.merged_cells.ranges
                       if r.min_col <= 2 and r.min_row < fila <= r.max_row]
            if not bloques:
                break
            fila = max(bloques) + 1
        modelo = siguiente if siguiente is not None else anterior
        insertar_fila_completa(hoja, fila)
        if modelo is not None and modelo >= fila:
            modelo += 1
        _formato_fila_nueva(hoja, fila, modelo, campo)
        agregados.append(campo)
    return agregados
