"""Regresiones OCR para instructivos institucionales: sin reglas por analito."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import derivados_adaptativo as adapt
from instructivos_institucionales import extraer_instructivo
from procedencia_campos import procedencia_campo, PDF_ESCANEADO, MANUAL

LAB = 'Hospital Clínico de la Universidad de Chile'
TEXTO_OCR = '''Laboratorio Citogenética | HOSPITAL CLINICO UNIVERSIDAD DE CHILE
CARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRION VIVO
Instructivo para Toma de Muestras - Código: 304003
INSTRUCTIVO
» Siempre solicitar al Laboratorio de Citogenética fecha de toma de muestra, antes de tomar cualquier muestra.
+ Solicitar el día del procedimiento un tubo estéril con 5 ml de medio cultivo y 0,1 ml de heparina sódica.
+ La toma de muestra de vellosidad corial la efectúa el médico obstetra. Se debe tomar con técnica estéril al menos 15 - 20
mg de vellosidad corial e introducirla al tubo con el medio de cultivo.
+ La muestra debe corresponder a vellosidad corial y no a decidua materna y de no cum-
plirse las condiciones el laboratorio podrá rechazar la muestra.
TRASLADO DE MUESTRA
+ Eltransporte de la muestra debe efectuarse de inmediato y a temperatura ambiente (sin hielo).
RECEPCIÓN DE MUESTRA
+ Siempre se debe coordinar fecha de toma de muestras.
Los horarios posibles son: lunes a miércoles entre 8:00 a 12:00 horas.
+ Noserecibirá ninguna muestra después de las 12:00 horas del día.
+ Sólo se recibirán muestras provenientes de la Unidad de Medicina Materno Fetal.
ENTREGA DE EXAMENES
Retiro de examen:
Laboratorio de Citogenética (5' piso, sector B)
Teléfono: 22 978 8513
Mediante correo electrónico o ingresando a la página web www.redclinica.cl
+ Horario de atención: lunes a viernes entre 8:00 a 15:00 horas.
+ Un preinforme se entrega en 7 días hábiles y el informe final en 14 días hábiles.
+ Se solicita confirmar la fecha de entrega antes de retirar el examen.
+ La orden médica y el comprobante de pago son indispensables para poder ingresar el examen.
Dr. Carlos Lorca Tobar 999, Independencia 22 978 8000
Búscanos como RedClinica en: instagram
'''

class InstructivoOCR(unittest.TestCase):
    def test_pdf_escaneado_perfil_y_campos(self):
        campos, sel = adapt.extraer(
            TEXTO_OCR, None, 'CARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRIÓN VIVO',
            laboratorio=LAB,
        )
        self.assertEqual(sel.estado, 'coincidencia')
        for nombre in ('Muestra requerida y recipiente', 'Procedimiento de toma de muestras',
                       'Criterios de rechazo', 'Condiciones de envío al Laboratorio',
                       'Recepción de muestras', 'Plazo entrega resultados'):
            self.assertIn(nombre, campos)
            self.assertTrue(campos[nombre].startswith('• '))
        self.assertIn('14 días', campos['Plazo entrega resultados'])
        self.assertIn('7 días', campos['Plazo entrega resultados'])
        self.assertIn('15 - 20 mg', campos['Muestra requerida y recipiente'])
        self.assertIn('No se recibirá', campos['Recepción de muestras'])
        self.assertIn('cumplirse', campos['Criterios de rechazo'])
        self.assertIn('El transporte', campos['Condiciones de envío al Laboratorio'])
        self.assertIn('\n• ', campos['Recepción de muestras'])
        self.assertNotIn('Teléfono', str(campos))
        self.assertNotIn('redclinica.cl', str(campos))
        self.assertNotIn('Carlos Lorca', str(campos))
        self.assertNotIn('comprobante de pago', str(campos))
        self.assertNotIn('Horario de atención', str(campos))
        self.assertNotIn('Código', campos)
        self.assertNotIn('Procesamiento de muestras', campos)
        self.assertNotIn('Valor crítico', campos)

    def test_seleccion_manual_acepta_nombre_distinto(self):
        datos, sel = adapt.extraer(TEXTO_OCR, None, 'HEMOGRAMA', laboratorio=LAB)
        self.assertIn('Muestra requerida y recipiente', datos)
        self.assertEqual(sel.estado, 'coincidencia')

    def test_perfil_para_examen_nuevo_sin_reglas_clinicas_fijas(self):
        texto = '''Hospital Clinico Universidad de Chile
Examen: CUANTIFICACIÓN DE FERRITINA
INSTRUCTIVO
• Recolectar muestra de sangre venosa en tubo seco.
TRASLADO DE MUESTRA
• Trasladar inmediatamente a temperatura ambiente.
RECEPCIÓN DE MUESTRA
• Solo se aceptarán muestras de lunes a viernes entre 9:00 y 12:00 horas.
ENTREGA DE EXAMENES
• El informe final se entrega en 3 días hábiles.
'''
        datos, sel = adapt.extraer(texto, None, 'CUANTIFICACIÓN DE FERRITINA', laboratorio=LAB)
        self.assertEqual(sel.estado, 'coincidencia')
        self.assertIn('tubo seco', datos['Muestra requerida y recipiente'])
        self.assertIn('lunes a viernes', datos['Recepción de muestras'])
        self.assertIn('3 días', datos['Plazo entrega resultados'])

    def test_sin_vineta_en_origen_no_se_inventa_viñeta(self):
        datos = extraer_instructivo('''EXAMEN: PROLACTINA
MUESTRA REQUERIDA: Suero en tubo seco.
ENTREGA DE RESULTADOS
El informe final se entrega en 4 días hábiles.
''')
        self.assertEqual(datos['Muestra requerida y recipiente'], 'Suero en tubo seco.')
        self.assertFalse(datos['Plazo entrega resultados'].startswith('•'))

    def test_procedencia_escaneo_comprobada_y_edicion_manual(self):
        valor = '• Se reciben muestras de lunes a miércoles de 8 a 12 horas.'
        kwargs = dict(campos_pdf={'Recepción de muestras': valor},
                      es_escaneado=True, es_derivados=True)
        fuentes, aplicada = procedencia_campo('Recepción de muestras', valor, **kwargs)
        self.assertEqual(fuentes, [PDF_ESCANEADO, MANUAL])
        self.assertEqual(aplicada, PDF_ESCANEADO)
        _, aplicada = procedencia_campo('Recepción de muestras', valor + ' mañana', **kwargs)
        self.assertIsNone(aplicada)
        _, aplicada = procedencia_campo('Recepción de muestras', valor,
                                        campos_editados={'Recepción de muestras'}, **kwargs)
        self.assertEqual(aplicada, MANUAL)
        _, aplicada = procedencia_campo('Recepción de muestras', valor,
                                        campos_pdf={'Recepción de muestras': valor}, es_escaneado=True,
                                        es_derivados=False)
        self.assertIsNone(aplicada)

    def test_solo_instructivo_identificado_puede_proponer_recepcion(self):
        codigo = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertIn('recepcion_instructivo', codigo)
        self.assertIn("seleccion_derivados.tipo == 'instructivo_perfil'", codigo)
        self.assertIn('recepcion_pdf_validada', codigo)

if __name__ == '__main__':
    unittest.main()
