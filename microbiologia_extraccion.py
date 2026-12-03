"""Parámetros EXCLUSIVOS de Microbiología para SIGIP.

Modificar TITULOS, CIERRES o los extractores definidos aquí no altera
las configuraciones de las demás áreas. La lectura estructural común vive
en extraccion_compartida.py. Sin conexión propia a SQLite.
"""
from __future__ import annotations
import extraccion_compartida as comun

# Copias INDEPENDIENTES: no compartir las listas de alias entre áreas.
TITULOS = {campo: list(alias) for campo, alias in comun.TITULOS.items()}
CIERRES = set(comun.CIERRES)

FIELD_ALIASES_MICROBIOLOGIA = {
    'Código': [],
    'Nombre LIS': [],
    'Laboratorio de procesamiento': [],
    'Recepción de muestras': [],
    'Procesamiento de muestras': [],
    'Plazo entrega resultados': ['tiempo de respuesta', 'plazo entrega resultados', 'plazo de entrega', 'tat', 'tiempo incubacion', 'dias cultivo'],
    'Preparación del paciente': ['preparacion paciente', 'preparación paciente', 'preparacion del paciente'],
    'Procedimiento de toma de muestras': ['Procedimiento', 'Procedimiento de toma de muestras', 'obtencion muestra microbiologica', 'tecnica hisopado', 'toma de muestra'],
    'Muestra requerida y recipiente': ['tipo de muestra', 'muestra requerida', 'muestra', 'medio de transporte', 'frasco estéril', 'hisopo', 'recipiente'],
    'Rotulación': ['Rotulación', 'Rotulacion'],
    'Estabilidad de la muestra': ['estabilidad muestra', 'estabilidad de la muestra', 'Conservación y estabilidad'],
    'Condiciones de envío al Laboratorio': ['Condiciones de envío al Laboratorio', 'temperatura de transporte', 'condiciones de envio', 'transporte muestra'],
    'Criterios de rechazo': ['Rechazo', 'Criterios de rechazo', 'muestra contaminada', 'hisopo seco'],
    'Método de procesamiento': ['metodo utilizado', 'método utilizado', 'metodo de procesamiento', 'metodologia', 'tintura gram', 'siembra en agar', 'cultivo', 'antibiograma', 'pcr microbiologico'],
    'Test incluidos': ['test incluidos', 'pruebas incluidas', 'identificacion bacteriana', 'sensibilidad antibiotica'],
    'Valores de referencia': ['valor de referencia', 'valores de referencia', 'flora normal', 'sin desarrollo bacteriano', 'resultado esperado'],
    'Valor crítico': [],
    'Límite de detección': ['limite de deteccion', 'límite de detección', 'ufc/ml min', 'sensibilidad analítica'],
    'Equipamiento utilizado': ['equipamiento utilizado', 'equipo utilizado', 'estufa incubadora', 'autoclave', 'vitek', 'maldi-tof', 'sistema automatizado de hemocultivos'],
    'Información clínica': ['caracteristicas', 'características', 'utilidad clinica', 'informacion clinica', 'asociación infecciosa'],
    'Referencias': ['referencias', 'bibliografia', 'clsi', 'eucast'],
    'Actualizado por': [],
    'Fecha actualización': [],
    'Autorizado por': [],
}

# Solo se aceptan encabezados documentales verificables, no palabras aisladas.
for _campo, _titulos in TITULOS.items():
    FIELD_ALIASES_MICROBIOLOGIA[_campo] = list(_titulos)

CAMPOS_MANUALES = comun.CAMPOS_MANUALES


def referencias_de_area(secciones):
    """Reglas de referencia ajustables solo en este módulo."""
    return comun._referencias(secciones, 'Microbiología')


def estabilidad_de_area(secciones):
    return comun._condiciones_estabilidad(secciones)


def metodo_de_area(secciones):
    return comun._metodo(secciones)


def extraer_campos(texto: str, area: str | None = None) -> dict[str, str]:
    """Extrae de apartados delimitados; nunca completa campos manuales."""
    secciones = comun._secciones(texto, TITULOS, CIERRES)
    datos = {}
    for campo, bloques in secciones.items():
        if campo in CAMPOS_MANUALES:
            continue
        if campo == 'Estabilidad de la muestra':
            valor = estabilidad_de_area(bloques)
        elif campo == 'Valores de referencia':
            valor = referencias_de_area(bloques)
        elif campo == 'Límite de detección':
            valor = comun._lod(bloques)
        elif campo == 'Método de procesamiento':
            valor = metodo_de_area(bloques)
        elif campo == 'Información clínica':
            valor = comun._clinica(bloques)
        else:
            valor = comun._texto_general(bloques)
        if valor:
            datos[campo] = valor
    return datos


def completar_campos(texto: str, datos: dict[str, str]) -> dict[str, str]:
    """Sustituye propuestas generales con valores provenientes de secciones."""
    resultado = dict(datos or {})
    for campo in TITULOS:
        resultado.pop(campo, None)
    resultado.update(extraer_campos(texto))
    for campo in CAMPOS_MANUALES:
        resultado.pop(campo, None)
    return resultado
