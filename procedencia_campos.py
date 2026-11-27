"""Procedencia documental por campo, sin atribuir datos previos a fuentes no verificadas.

Las fuentes propuestas se muestran de mayor a menor prioridad; solo se marca
una como utilizada si hay evidencia para el valor actual de la celda.
"""
from __future__ import annotations

import fuentes_documentales as fd
import re
import unicodedata

PDF_TECNICO = "PDF importado (ficha técnica)"
PDF_ESCANEADO = "Escáner"
CRS = "Cartera de Exámenes del CRS"
EXAMEN = "Administrador de exámenes"
SISTEMA = "Sistema"
PARAMETROS = "Parámetros operacionales"
REFERENCIAS = "Referencias bibliográficas"
MANUAL = "Completados manualmente por encargado"
HOMOLOGACION = "Homologació de test"


def _texto_comparable(valor):
    """Compara el texto de la celda sin perder su identidad documental.

    El programa puede reacomodar espacios, saltos de línea y caracteres
    Unicode sin cambiar el contenido. No se eliminan números, unidades
    ni términos clínicos: dos valores diferentes deben seguir siéndolo.
    """
    if valor is None:
        return ""
    texto = unicodedata.normalize("NFC", str(valor))
    texto = texto.replace("\u200b", "").replace("\ufeff", "")
    return re.sub(r"\s+", " ", texto).strip().casefold()


def _mismo_valor(actual, registrado):
    a, b = _texto_comparable(actual), _texto_comparable(registrado)
    return bool(a) and a == b


def _fuente_resuelta(nombre, fuente_pdf):
    """Traduce la opción explícitamente elegida a una fuente del cuaderno."""
    if nombre in ("pdf", "PDF extraído", PDF_TECNICO, PDF_ESCANEADO):
        return fuente_pdf
    if nombre == HOMOLOGACION:
        return HOMOLOGACION
    # El modal usa el nombre de la institución, mientras que el cuaderno
    # utiliza una etiqueta corta. Conservar ambas formas admitidas sin
    # admitir una institución distinta de las cargadas.
    institucional = fd.identificar_fuente_procedencia(nombre)
    if institucional:
        return institucional
    etiqueta = unicodedata.normalize("NFKD", str(nombre or "").casefold())
    etiqueta = "".join(c for c in etiqueta if not unicodedata.combining(c))
    if etiqueta.startswith("cartera de acreditacion"):
        return "Cartera de acreditación"
    if etiqueta.startswith("cartera de examenes del crs"):
        return CRS
    if etiqueta == "normas generales de toma de muestras":
        return "Normas Generales de Toma de Muestras"
    return ""


def procedencia_campo(campo, valor, origen_documental="", campos_pdf=None,
                      campos_cartera=None, campos_editados=None, es_escaneado=False,
                      valores_documentales=None, referencias_aplicadas=None, fuentes_elegidas_usuario=None,
                      manual_digital=False, es_derivados=False, fuentes_resueltas=None):
    """Retorna (fuentes posibles en orden de prioridad, fuente comprobada o None).

    No se muestran «Edición manual» ni un Excel preexistente como fuentes
    documentales. Si el valor viene de uno de ellos y no se ha registrado su
    procedencia, queda SIN FUENTE APLICADA, sin atribuciones inventadas.
    """
    campos_pdf = campos_pdf or {}
    campos_cartera = campos_cartera or {}
    campos_editados = campos_editados or set()
    valores_documentales = valores_documentales or {}
    fuente_pdf = PDF_ESCANEADO if es_escaneado else PDF_TECNICO
    fuentes_elegidas_usuario = fuentes_elegidas_usuario or set()
    fuentes_resueltas = fuentes_resueltas or {}
    tiene_valor = valor is not None and str(valor).strip().lower() not in ('', 'nan', 'none', 'null')

    if campo in fd.CAMPOS_MANUAL:
        # En Derivados, Procesamiento, Valor crítico y Recepción (si el
        # instructivo aporta ese campo) se muestran como los demás campos con
        # extracción PDF. Las demás áreas mantienen exclusivamente la edición
        # manual. Ninguna Cartera alimenta estos campos.
        permitido = fd.permite_propuesta_pdf(
            campo, es_derivados=es_derivados,
            instructivo_validado=(campo == 'Recepción de muestras'
                                   and bool(str(campos_pdf.get(campo, '') or '').strip())))
        fuentes = [fuente_pdf, MANUAL] if permitido else [MANUAL]
        if campo in campos_editados:
            return fuentes, (MANUAL if tiene_valor else None)
        if not permitido or not tiene_valor:
            return fuentes, None
        # La elección explícita en una discrepancia PDF vs PDF puede
        # corresponder a otro archivo distinto del que originó la primera
        # propuesta. La fuente elegida prevalece, si el valor final coincide.
        resolucion = fuentes_resueltas.get(campo) or {}
        if isinstance(resolucion, dict) and (
                _fuente_resuelta(resolucion.get('fuente'), fuente_pdf) == fuente_pdf
                and _mismo_valor(valor, resolucion.get('valor'))):
            return fuentes, fuente_pdf
        if _mismo_valor(valor, campos_pdf.get(campo)):
            return fuentes, fuente_pdf
        return fuentes, None

    if campo == "Nombre LIS":
        fuentes = [EXAMEN]
    elif campo in ("Laboratorio de procesamiento", "Actualizado por", "Autorizado por"):
        fuentes = [PARAMETROS]
    elif campo == "Fecha actualización":
        fuentes = [SISTEMA]
    elif campo == "Referencias":
        # El listado de referencias se construye desde su propio panel APA;
        # PDF importado no debe figurar como otra fuente de este campo.
        fuentes = [REFERENCIAS]
    elif campo == "Test incluidos":
        fuentes = ([fuente_pdf, HOMOLOGACION] if es_escaneado else
                   [HOMOLOGACION, fuente_pdf])
    elif campo in fd.PRIORIDAD_FUENTES_POR_CAMPO:
        fuentes = list(fd.PRIORIDAD_FUENTES_POR_CAMPO[campo])
        # El documento escaneado puede proponer datos de cualquiera de los
        # campos clínicos, pero solo se marca como fuente utilizada si su
        # contenido coincide exactamente con la propuesta vigente.
        if es_escaneado:
            fuentes.insert(0, fuente_pdf)
        elif (es_derivados or manual_digital or
              (campo in campos_pdf and str(campos_pdf.get(campo) or "").strip())):
            # Mostrar el PDF como una procedencia posible cuando realmente
            # aportó una propuesta para el campo. También cubre Procedimiento
            # de toma de muestras sin atribuir valores institucionales al PDF.
            # La prioridad institucional establecida permanece intacta.
            fuentes.append(fuente_pdf)
    else:
        fuentes = []
        if campo in ("Código", "Equipamiento utilizado", "Plazo entrega resultados"):
            fuentes.append(CRS)
        if es_escaneado and campo != "Código":
            fuentes.insert(0, fuente_pdf)
        else:
            fuentes.append(fuente_pdf)

    aplicada = None
    if tiene_valor and campo not in campos_editados:
        # Una discrepancia resuelta por el encargado prevalece sobre la
        # prioridad automática. Solo se acredita si el valor vigente sigue
        # siendo exactamente el elegido (salvo espacios/normalización Unicode).
        resolucion = fuentes_resueltas.get(campo) or {}
        if isinstance(resolucion, dict):
            fuente_confirmada = _fuente_resuelta(resolucion.get("fuente"), fuente_pdf)
            if (fuente_confirmada in fuentes
                    and _mismo_valor(valor, resolucion.get("valor"))):
                aplicada = fuente_confirmada
        if aplicada is not None:
            return list(dict.fromkeys(fuentes)), aplicada
        if campo == "Nombre LIS":
            aplicada = EXAMEN
        elif campo in ("Laboratorio de procesamiento", "Actualizado por", "Autorizado por"):
            aplicada = PARAMETROS
        elif campo == "Fecha actualización":
            aplicada = SISTEMA
        elif campo == "Referencias" and _mismo_valor(referencias_aplicadas, valor):
            aplicada = REFERENCIAS
        elif (es_escaneado and campo != "Código"
              and campo not in fuentes_elegidas_usuario
              and fuente_pdf in fuentes and campo in campos_pdf
              and _mismo_valor(campos_pdf[campo], valor)):
            aplicada = fuente_pdf
        elif (campo == "Test incluidos" and HOMOLOGACION in fuentes
              and origen_documental == HOMOLOGACION
              and campo in valores_documentales
              and _mismo_valor(valores_documentales[campo], valor)):
            aplicada = HOMOLOGACION
        elif (fd.identificar_fuente_procedencia(origen_documental) in fuentes
              and campo in valores_documentales
              and _mismo_valor(valores_documentales[campo], valor)):
            aplicada = fd.identificar_fuente_procedencia(origen_documental)
        elif (CRS in fuentes and campo in campos_cartera
              and _mismo_valor(campos_cartera[campo], valor)):
            aplicada = CRS
        elif (campo in campos_pdf and fuente_pdf in fuentes
              and _mismo_valor(campos_pdf[campo], valor)):
            aplicada = fuente_pdf

    # Jamás añadir orígenes no previstos por el campo, ni cambiar la prioridad.
    return list(dict.fromkeys(fuentes)), aplicada
