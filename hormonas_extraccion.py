"""Parámetros EXCLUSIVOS de Hormonas e inmunología para SIGIP.

Modificar TITULOS, CIERRES o los extractores definidos aquí no altera
las configuraciones de las demás áreas. La lectura estructural común vive
en extraccion_compartida.py. Sin conexión propia a SQLite.
"""
from __future__ import annotations
import extraccion_compartida as comun

# Copias INDEPENDIENTES: no compartir las listas de alias entre áreas.
TITULOS = {campo: list(alias) for campo, alias in comun.TITULOS.items()}
CIERRES = set(comun.CIERRES)

FIELD_ALIASES_HORMONAS = {
    'Código': [],
    'Nombre LIS': [],
    'Laboratorio de procesamiento': [],
    'Recepción de muestras': [],
    'Procesamiento de muestras': [],
    'Plazo entrega resultados': ['tiempo de respuesta', 'plazo entrega resultados', 'plazo de entrega', 'tat'],
    'Preparación del paciente': ['preparacion paciente', 'preparación paciente', 'hora de toma de muestra', 'ritmo circadiano', 'ciclo menstrual'],
    'Procedimiento de toma de muestras': ['Procedimiento', 'Procedimiento de toma de muestras', 'puncion venosa'],
    'Muestra requerida y recipiente': ['tipo de muestra', 'muestra requerida', 'suero', 'plasma edta', 'tubo suero con separador'],
    'Rotulación': ['Rotulación', 'Rotulacion'],
    'Estabilidad de la muestra': ['estabilidad muestra', 'estabilidad de la muestra', 'estabilidad hormonas', 'congelación suero'],
    'Condiciones de envío al Laboratorio': ['Condiciones de envío al Laboratorio', 'temperatura de transporte', 'envio congelado', 'cadena de frio'],
    'Criterios de rechazo': ['Rechazo', 'Criterios de rechazo', 'hemolisis', 'descongelamiento previo'],
    'Método de procesamiento': ['metodo utilizado', 'método utilizado', 'metodo de procesamiento', 'metodologia', 'quimioluminiscencia', 'eclia', 'elisa', 'ria', 'electroquimioluminiscencia'],
    'Test incluidos': ['test incluidos', 'pruebas incluidas', 'perfil tiroideo', 'panel hormonal'],
    'Valores de referencia': ['valor de referencia', 'valores de referencia', 'valores por trimestre', 'valores por fase menstrual'],
    'Valor crítico': [],
    'Límite de detección': ['limite de deteccion', 'límite de detección', 'sensibilidad funcional'],
    'Equipamiento utilizado': ['equipamiento utilizado', 'equipo utilizado', 'analizador de inmunoensayo', 'cobas e', 'centaur', 'immulite'],
    'Información clínica': ['caracteristicas', 'características', 'utilidad clinica', 'evaluación endocrina'],
    'Referencias': ['referencias', 'bibliografia', 'fuentes'],
    'Actualizado por': [],
    'Fecha actualización': [],
    'Autorizado por': [],
}

# Solo se aceptan encabezados documentales verificables, no palabras aisladas.
for _campo, _titulos in TITULOS.items():
    FIELD_ALIASES_HORMONAS[_campo] = list(_titulos)

CAMPOS_MANUALES = comun.CAMPOS_MANUALES


def referencias_de_area(secciones):
    """Reglas de referencia ajustables solo en este módulo."""
    return comun._referencias(secciones, 'Hormonas')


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
