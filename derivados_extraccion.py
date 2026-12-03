"""Configuración independiente y acceso único al extractor de Derivados.

La segmentación de manuales corresponde a derivados_adaptativo y el
reconocimiento etiqueta-valor a derivados_estructurado. No cambiar sus
contratos ni las prioridades de la revisión documental.
"""
from __future__ import annotations
import derivados_adaptativo as adaptativo
import derivados_estructurado as estructurado

FIELD_ALIASES_DERIVADOS = {
    'Código': [],
    'Nombre LIS': [],
    'Laboratorio de procesamiento': [],
    'Recepción de muestras': [],
    'Procesamiento de muestras': ['procesamiento de muestras', 'procesamiento de la muestra',
                                'preparación de la muestra', 'pretratamiento de muestras'],
    'Plazo entrega resultados': ['tiempo de respuesta', 'plazo entrega resultados', 'plazo de entrega', 'tat derivación', 'dias hábiles'],
    'Preparación del paciente': ['preparacion paciente', 'preparación paciente', 'indicaciones laboratorio externo'],
    'Procedimiento de toma de muestras': ['Procedimiento', 'Procedimiento de toma de muestras', 'protocolo de derivación'],
    'Muestra requerida y recipiente': ['tipo de muestra', 'muestra requerida', 'alícuota', 'volumen minimo enviado'],
    'Rotulación': ['Rotulación', 'Rotulacion', 'etiqueta derivación'],
    'Estabilidad de la muestra': ['estabilidad muestra', 'estabilidad de la muestra', 'estabilidad en viaje'],
    'Condiciones de envío al Laboratorio': ['Condiciones de envío al Laboratorio', 'temperatura de transporte', 'transporte refrigerado', 'transporte congelado', 'nieve seca'],
    'Criterios de rechazo': ['Rechazo', 'Criterios de rechazo', 'incumplimiento cadena de frio', 'volumen insuficiente'],
    'Método de procesamiento': ['metodo utilizado', 'método utilizado', 'metodo de procesamiento', 'metodologia', 'espectrometria de masas', 'pcr', 'secuenciacion'],
    'Test incluidos': ['test incluidos', 'pruebas incluidas', 'panel genético', 'screening de derivación'],
    'Valores de referencia': ['valor de referencia', 'valores de referencia', 'rangos laboratorio de referencia'],
    'Valor crítico': ['valor crítico', 'valores críticos', 'valores de alerta', 'umbral crítico'],
    'Límite de detección': ['limite de deteccion', 'límite de detección'],
    'Equipamiento utilizado': ['equipamiento utilizado', 'equipo utilizado', 'tecnología laboratorio de origen'],
    'Información clínica': ['información clínica', 'informacion clinica', 'caracteristicas', 'características', 'utilidad clinica', 'diagnóstico genético / derivado'],
    'Referencias': ['referencias', 'bibliografia', 'fuentes'],
    'Actualizado por': [],
    'Fecha actualización': [],
    'Autorizado por': [],
}


def extraer(texto, pdf_bytes, nombre_examen, paginas_permitidas=None, laboratorio=None, modalidad_optica=None):
    """Propagar el laboratorio elegido al motor de perfiles de Derivados.

    Sin este argumento, las llamadas desde app.py fallan antes de extraer el
    documento y el perfil asociado a BK nunca llega a seleccionarse.
    """
    return adaptativo.extraer(
        texto, pdf_bytes, nombre_examen,
        paginas_permitidas=paginas_permitidas,
        laboratorio=laboratorio,
        modalidad_optica=modalidad_optica,
    )


def son_valores_distintos(campo, uno, otro):
    return estructurado.son_valores_distintos(campo, uno, otro)
