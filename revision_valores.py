"""Separación de resultados actuales, valores antiguos y decisión «Aplicar»."""
from __future__ import annotations
import io
from openpyxl import load_workbook
from estructura_fichas import clave_campo, valor_campo


def valores_anteriores(excel_bytes, nombre_examen, normalizar):
    """Consulta una plantilla sin modificarla ni atribuirle fuentes documentales."""
    if not excel_bytes:
        return {}
    try:
        wb = load_workbook(io.BytesIO(excel_bytes), read_only=True, data_only=True)
        try:
            hoja = next((ws for ws in wb.worksheets
                         if normalizar(valor_campo(ws, 'Nombre LIS')) == normalizar(nombre_examen)), None)
            if hoja is None:
                hoja = next((ws for ws in wb.worksheets
                             if normalizar(ws.title) == normalizar(nombre_examen)), None)
            if hoja is None:
                return {}
            return {clave_campo(campo, normalizar): str(valor) if valor is not None else ""
                    for campo, valor in hoja.iter_rows(min_col=1, max_col=2,
                                                        values_only=True) if campo}
        finally:
            wb.close()
    except (ValueError, OSError, TypeError):
        return {}


def decidir_propuesta(pdf, institucional):
    """El origen seleccionado prevalece como propuesta, sin ocultar una discrepancia."""
    pdf = str(pdf or '').strip()
    institucional = str(institucional or '').strip()
    conflicto = bool(pdf and institucional and ' '.join(pdf.casefold().split()) !=
                      ' '.join(institucional.casefold().split()))
    return institucional or pdf, conflicto


# Las fuentes se comparan por el dato EXPLÍCITO de cada una; un PDF no
# sustituye la Cartera por el solo hecho de haberse leído correctamente.
def discrepancias_institucionales(pdf_campos, institucion_campos, origenes,
                                  comparador=None, excluidos=()):
    """Detecta diferencias entre PDF e instituciones efectivamente vinculadas.

    No genera una discrepancia sin dos valores válidos ni asigna una fuente
    institucional cuando no existe una vinculación documentada. Esta función
    es común a las cinco áreas y no altera los campos que recibe.
    """
    excluidos = set(excluidos)
    conflictos = {}
    for campo, valor_pdf in (pdf_campos or {}).items():
        if campo in excluidos:
            continue
        pdf = str(valor_pdf or '').strip()
        institucion = str((institucion_campos or {}).get(campo, '') or '').strip()
        origen = str((origenes or {}).get(campo, '') or '').strip()
        if not pdf or not institucion or not origen:
            continue
        distinto = (comparador(campo, pdf, institucion) if comparador
                    else ' '.join(pdf.casefold().split()) !=
                         ' '.join(institucion.casefold().split()))
        # Algunos extractores tradicionales descartan textos formados solo
        # por cifras y símbolos. En campos cuantitativos esos valores sí son
        # información válida: «5» frente a «10» también es discrepancia.
        if (not distinto and campo != 'Equipamiento utilizado'
                and (not any(ch.isalpha() for ch in pdf)
                     or not any(ch.isalpha() for ch in institucion))):
            distinto = (' '.join(pdf.casefold().split()) !=
                        ' '.join(institucion.casefold().split()))
        if distinto:
            conflictos[campo] = {
                'pdf': pdf,
                'cartera': institucion,
                'fuente': origen.split(' · ', 1)[0],
            }
    return conflictos
