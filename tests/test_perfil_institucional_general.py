"""Pruebas con prestaciones inventadas para detectar reglas hechas para un examen."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import derivados_adaptativo as adapt
import derivados_perfiles as perfiles
from instructivos_institucionales import extraer_instructivo, verificar_alcance_documental

LAB = 'Hospital Clínico de la Universidad de Chile'
HEMOGRAMA = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Servicio de Hematología
HEMOGRAMA COMPLETO
Instructivo para Toma de Muestras - Código: 11122
INSTRUCTIVO
Tomar muestra de sangre venosa en tubo EDTA de 3 mL.
Realizar venopunción con técnica aséptica.
TRASLADO DE MUESTRA
Transportar dentro de 2 horas a temperatura ambiente.
CRITERIOS DE RECHAZO
Se rechaza muestra coagulada.
ENTREGA DE RESULTADOS
Informe final en 24 horas.
'''
PROLACTINA = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Laboratorio de Endocrinología
Nombre del examen: PROLACTINA
INSTRUCCIONES
El paciente debe acudir en ayuno de 8 horas.
MUESTRA REQUERIDA: Suero en tubo seco.
METODOLOGÍA: Quimioluminiscencia.
RESULTADOS DE EXAMEN
Plazo entrega resultados: 2 días hábiles.
RECEPCIÓN DE MUESTRA
Atención de lunes a viernes de 8 a 16 horas.
'''
PCR_1 = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Examen: PCR TOXOPLASMA
INSTRUCTIVO
Muestra requerida: Sangre en tubo de 4 mL.
PROCEDIMIENTO DE TOMA DE MUESTRAS
Recolectar mediante venopunción aséptica.
'''


class PerfilInstitucionalGeneral(unittest.TestCase):
    def test_tres_examenes_diferentes_sin_configurar_sus_nombres(self):
        a, sa = adapt.extraer(HEMOGRAMA, None, 'HEMOGRAMA COMPLETO', laboratorio=LAB)
        b, sb = adapt.extraer(PROLACTINA, None, 'PROLACTINA', laboratorio=LAB)
        c, sc = adapt.extraer(PCR_1, None, 'PCR TOXOPLASMA', laboratorio=LAB)
        self.assertTrue(all(s.estado == 'coincidencia' for s in (sa, sb, sc)))
        self.assertIn('tubo EDTA', a['Muestra requerida y recipiente'])
        self.assertIn('venopunción', a['Procedimiento de toma de muestras'])
        self.assertIn('coagulada', a['Criterios de rechazo'])
        self.assertIn('2 horas', a['Condiciones de envío al Laboratorio'])
        self.assertIn('24 horas', a['Plazo entrega resultados'])
        self.assertIn('ayuno', b['Preparación del paciente'])
        self.assertIn('Suero', b['Muestra requerida y recipiente'])
        self.assertEqual(b['Método de procesamiento'], 'Quimioluminiscencia.')
        self.assertNotIn('Atención', repr(b))
        self.assertIn('4 mL', c['Muestra requerida y recipiente'])

    def test_examen_distinto_mismo_metodo_no_bloquea_seleccion_encargado(self):
        datos, seleccion = adapt.extraer(PCR_1, None, 'PCR TUBERCULOSIS', laboratorio=LAB)
        self.assertIn('Muestra requerida y recipiente', datos)
        self.assertEqual(seleccion.estado, 'coincidencia')

    def test_titulo_explicito_distinto_domina_mencion_incidental(self):
        doc = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Examen: HEMOGRAMA COMPLETO
Examen: PROLACTINA
INSTRUCCIONES
Tomar una muestra de sangre en tubo.
'''
        datos, seleccion = adapt.extraer(doc, None, 'PROLACTINA', laboratorio=LAB)
        self.assertEqual(datos, {})
        self.assertNotEqual(seleccion.estado, 'coincidencia')

    def test_laboratorio_no_intercambiable(self):
        datos, sel = adapt.extraer(PROLACTINA, None, 'PROLACTINA', laboratorio='Barnafi Krause')
        self.assertEqual(datos, {})
        self.assertEqual(sel.estado, 'laboratorio_incompatible')

    def test_nueva_plantilla_sin_marca_admite_perfil_pero_advierte(self):
        doc = '''Nombre del examen: CREATININA
INSTRUCCIONES
El paciente debe acudir en ayuno de 8 horas.
MUESTRA: Suero en tubo seco.
'''
        datos, sel = adapt.extraer(doc, None, 'CREATININA', laboratorio=LAB)
        self.assertEqual(sel.estado, 'coincidencia')
        self.assertIn('marcas institucionales', sel.detalle)
        self.assertEqual(datos['Muestra requerida y recipiente'], 'Suero en tubo seco.')

    def test_fuente_que_no_informa_campos_no_inventa_ninguno(self):
        doc = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Examen: INSULINA
INSTRUCCIONES
Llamar al teléfono del laboratorio para reservar la hora.
'''
        campos, sel = adapt.extraer(doc, None, 'INSULINA', laboratorio=LAB)
        self.assertEqual(campos, {})
        self.assertEqual(sel.estado, 'sin_datos')

    def test_no_se_genera_codigo_lis_o_valores_manuales(self):
        campos = extraer_instructivo('''EXAMEN: CREATININA
Código: 123451
INSTRUCTIVO
Solicitar tubo de suero de 5 mL.
''')
        self.assertIn('Muestra requerida y recipiente', campos)
        for campo in ('Código', 'Recepción de muestras', 'Procesamiento de muestras',
                      'Valor crítico', 'Nombre LIS'):
            self.assertNotIn(campo, campos)

    def test_titulo_de_otra_prestacion_no_anula_seleccion_encargado(self):
        doc = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Nombre del examen: FERRITINA
MUESTRA REQUERIDA: Sangre en tubo seco.
'''
        datos, sel = adapt.extraer(doc, None, 'PROLACTINA', laboratorio=LAB)
        self.assertIn('Muestra requerida y recipiente', datos)
        self.assertEqual(sel.estado, 'coincidencia')

    def test_perfil_no_aplica_a_laboratorios_ajenos(self):
        p, aviso, conflicto = perfiles.seleccionar_perfil('Laboratorio Independiente', PROLACTINA)
        self.assertIsNone(p)
        self.assertTrue(conflicto)
        self.assertIn('diferente', aviso)

    def test_examen_con_titulo_corto_explicito(self):
        doc = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Examen: TSH
MUESTRA REQUERIDA: Suero en tubo seco.
'''
        datos, sel = adapt.extraer(doc, None, 'TSH', laboratorio=LAB)
        self.assertEqual(sel.estado, 'coincidencia')
        self.assertEqual(datos.get('Muestra requerida y recipiente'), 'Suero en tubo seco.')

    def test_consecuencia_de_conflicto_entre_pdf_es_conservar_valores_distintos(self):
        # El extractor no decide cuál valor es correcto ni los concatena.
        primero = '''HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Examen: PROLACTINA
RESULTADOS DE EXAMEN
Informe final en 2 días hábiles.
'''
        segundo = primero.replace('2 días', '3 días')
        uno, _ = adapt.extraer(primero, None, 'PROLACTINA', laboratorio=LAB)
        dos, _ = adapt.extraer(segundo, None, 'PROLACTINA', laboratorio=LAB)
        self.assertNotEqual(uno['Plazo entrega resultados'], dos['Plazo entrega resultados'])
        self.assertNotIn('3 días', uno['Plazo entrega resultados'])
        self.assertNotIn('2 días', dos['Plazo entrega resultados'])


if __name__ == '__main__':
    unittest.main()
