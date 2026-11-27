"""La selección manual gobierna el examen; nunca un comparador de títulos."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import derivados_adaptativo as adapt
from instructivos_institucionales import verificar_alcance_documental

LAB = 'Hospital Clínico de la Universidad de Chile'
DOCUMENTO = '''Laboratorio Citogenética | HOSPITAL CLÍNICO UNIVERSIDAD DE CHILE
CARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRIÓN VIVO
Instructivo para Toma de Muestras - Código: 304003
INSTRUCTIVO
• Se debe obtener la muestra mediante técnica estéril en tubo con medio de cultivo.
• Debe contener una muestra de vellosidad corial y no decidua materna; el laboratorio podrá rechazarla.
TRASLADO DE MUESTRA
• El transporte debe efectuarse de inmediato a temperatura ambiente (sin hielo).
RECEPCIÓN DE MUESTRA
• Se reciben muestras de lunes a miércoles de 8:00 a 12:00 horas.
ENTREGA DE EXAMENES
• El preinforme se entrega en 7 días hábiles y el informe final en 14 días hábiles.
'''

class AliasClinicoLIS(unittest.TestCase):
    def test_nombre_real_crs_carigrama_bvc_extrae(self):
        valores, seleccion = adapt.extraer(
            DOCUMENTO, None, 'CARIOGRAMA DE BVC', laboratorio=LAB)
        self.assertEqual(seleccion.estado, 'coincidencia')
        for campo in ('Muestra requerida y recipiente', 'Procedimiento de toma de muestras',
                      'Criterios de rechazo', 'Condiciones de envío al Laboratorio',
                      'Recepción de muestras', 'Plazo entrega resultados'):
            self.assertTrue(valores.get(campo), campo)
        self.assertIn('14 días hábiles', valores['Plazo entrega resultados'])
        self.assertTrue(valores['Plazo entrega resultados'].startswith('•'))

    def test_sinonimo_plural_de_tipo_de_muestra(self):
        _, s = adapt.extraer(DOCUMENTO, None, 'CARIOTIPO DE VELLOSIDADES CORIALES', laboratorio=LAB)
        self.assertEqual(s.estado, 'coincidencia')

    def test_nombre_lis_con_anotacion_administrativa(self):
        _, s = adapt.extraer(DOCUMENTO, None, 'CARIOGRAMA DE BVC (DERIVADO EN CONVENIO)', laboratorio=LAB)
        self.assertEqual(s.estado, 'coincidencia')

    def test_nombre_examen_ajeno_no_impide_extraccion(self):
        for nombre in ('CARIOGRAMA EN LIQ. AMNIOTICO', 'CARIOGRAMA EN SANGRE',
                       'PCR DE BVC', 'HEMOGRAMA', 'CARIOGRAMA BVC FISH'):
            with self.subTest(nombre=nombre):
                valores, s = adapt.extraer(DOCUMENTO, None, nombre, laboratorio=LAB)
                self.assertEqual(s.estado, 'coincidencia')
                self.assertTrue(valores.get('Muestra requerida y recipiente'))

    def test_no_aplica_alias_a_laboratorio_ajeno(self):
        valores, s = adapt.extraer(DOCUMENTO, None, 'CARIOGRAMA DE BVC', laboratorio='Barnafi Krause')
        self.assertEqual(valores, {})
        self.assertEqual(s.estado, 'laboratorio_incompatible')

    def test_otro_titulo_explicito_no_anula_seleccion(self):
        otro = DOCUMENTO.replace('CARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRIÓN VIVO',
                                 'CARIOGRAMA EN SANGRE FETAL')
        valores, s = adapt.extraer(otro, None, 'CARIOGRAMA DE BVC', laboratorio=LAB)
        self.assertEqual(s.estado, 'coincidencia')
        self.assertTrue(valores.get('Muestra requerida y recipiente'))

    def test_archivo_multiexamen_explicitamente_identificado_se_detiene(self):
        texto = (DOCUMENTO + '\n' + DOCUMENTO.replace('304003', '304004'))
        seguro, mensaje = verificar_alcance_documental(texto)
        self.assertFalse(seguro)
        self.assertIn('varias prestaciones', mensaje)
        valores, s = adapt.extraer(texto, None, 'CARIOGRAMA DE BVC', laboratorio=LAB)
        self.assertEqual(valores, {})
        self.assertEqual(s.estado, 'varias_prestaciones')

    def test_archivo_individual_sin_titulo_es_admitido(self):
        texto = """HOSPITAL CLINICO UNIVERSIDAD DE CHILE
INSTRUCTIVO
• Solicitar tubo estéril con 5 mL para la muestra.
TRASLADO DE MUESTRA
• Transportar a temperatura ambiente.
"""
        valores, s = adapt.extraer(texto, None, 'NOMBRE LIS ESCRITO POR ENCARGADO', laboratorio=LAB)
        self.assertEqual(s.estado, 'coincidencia')
        self.assertIn('Muestra requerida y recipiente', valores)

    def test_conserva_validacion_de_documentos_de_examenes_nuevos(self):
        doc = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
EXAMEN: PROLACTINA
MUESTRA REQUERIDA: Suero en tubo seco.
'''
        valores, s = adapt.extraer(doc, None, 'PROLACTINA', laboratorio=LAB)
        self.assertEqual(s.estado, 'coincidencia')
        self.assertIn('Suero', valores['Muestra requerida y recipiente'])

if __name__ == '__main__':
    unittest.main()
