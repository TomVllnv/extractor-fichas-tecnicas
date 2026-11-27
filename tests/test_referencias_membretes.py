"""Referencias bibliográficas: autores visibles, no cuentas técnicas del PDF."""
import sys
from pathlib import Path
import unittest
import fitz

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import referencias_apa as apa


def _pdf_demo(autor='laboratorioa05', titulo='CariogramaVellosidadCorial(CARTA- TRAZADO)2025', texto=''):
    doc = fitz.open()
    pagina = doc.new_page()
    if texto:
        pagina.insert_text((50, 70), texto, fontsize=11)
    doc.set_metadata({'author': autor, 'title': titulo, 'creationDate': "D:20250527142901-04'00'"})
    data = doc.tobytes()
    doc.close()
    return data


CABECERA = '''NE
Laboratorio Citogenética | HOSPITAL CLINICO UNIVERSIDAD DE CHILE
CARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRION VIVO
Instructivo para Toma de Muestras - Código: 304003
INSTRUCTIVO
• La muestra debe corresponder a vellosidad corial.
TRASLADO DE MUESTRA
• Trasladar de inmediato.
'''


class ReferenciasMembretes(unittest.TestCase):
    def test_membrete_autor_titulo_codigo_y_no_fecha_inventada(self):
        fuente = apa.fuente_pdf('IC 14 CariogramaVellosidadCorial.pdf',
                               _pdf_demo(), texto_reconocido=CABECERA)
        self.assertEqual(fuente.autor,
                         'Hospital Clínico Universidad de Chile, Laboratorio de Citogenética')
        self.assertEqual(fuente.titulo, 'Cariograma en vellosidad corial de embrión vivo: '
                         'Instructivo para toma de muestras (código 304003)')
        self.assertEqual(fuente.anio, '')
        self.assertNotIn('laboratorioa05', apa.referencia_apa(fuente))
        self.assertIn('(s. f.)', apa.referencia_apa(fuente))
        self.assertFalse(fuente.titulo_provisional)

    def test_documento_nuevo_sin_regla_por_nombre_de_examen(self):
        ocr = '''Laboratorio Central | HOSPITAL REGIONAL DEL NORTE
CUANTIFICACIÓN DE FERRITINA
Instructivo para pacientes - Código: FERR-27
INSTRUCTIVO
• Indicaciones.
'''
        fuente = apa.fuente_pdf('archivo_no_clasificado.pdf', _pdf_demo(),
                               examen='EXAMEN SELECCIONADO DIFERENTE', texto_reconocido=ocr)
        self.assertEqual(fuente.autor, 'Hospital Regional del Norte, Laboratorio Central')
        self.assertIn('Cuantificación de ferritina: Instructivo para pacientes', fuente.titulo)
        self.assertIn('código FERR-27', fuente.titulo)

    def test_un_hospital_en_el_cuerpo_no_define_autoria(self):
        ocr = '''EXAMEN: HEMOGRAMA
INSTRUCTIVO
• Dirigirse al Hospital Central para recibir el resultado.
'''
        fuente = apa.fuente_pdf('archivo.pdf', _pdf_demo(), texto_reconocido=ocr)
        self.assertFalse(fuente.autor)
        self.assertNotIn('Hospital Central', apa.referencia_apa(fuente))

    def test_usuario_interno_no_es_autor_aun_sin_ocr(self):
        fuente = apa.fuente_pdf('archivo.pdf', _pdf_demo(), texto_reconocido='')
        self.assertFalse(fuente.autor)
        self.assertTrue(fuente.titulo_provisional)
        self.assertNotIn('CARTA- TRAZADO', fuente.titulo)

    def test_indicacion_pacientes_y_subunidad(self):
        texto = '''Laboratorio Citogenética | HOSPITAL CLÍNICO UNIVERSIDAD DE CHILE
CARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRIÓN VIVO
Instructivo para pacientes
INSTRUCCIONES
• Ir a la unidad de medicina materno fetal.
'''
        fuente = apa.fuente_pdf('63 IP.pdf', _pdf_demo(), texto_reconocido=texto)
        self.assertIn('Instructivo para pacientes', fuente.titulo)
        self.assertNotIn('304003', fuente.titulo)
        self.assertIn('Hospital Clínico Universidad de Chile', fuente.autor)

    def test_fecha_solo_si_el_documento_la_declara(self):
        texto = '''Laboratorio Central | HOSPITAL REGIONAL DEL NORTE
HEMOGRAMA
Instructivo para pacientes - Código: 432
Fecha de publicación: noviembre de 2024
INSTRUCTIVO
• Examen.
'''
        fuente = apa.fuente_pdf('demo.pdf', _pdf_demo(), texto_reconocido=texto)
        self.assertEqual(fuente.anio, '2024')

    def test_no_incluir_pies_y_telefonos_en_autor(self):
        texto = CABECERA + '\nTeléfono: 22 978 8513\nwww.redclinica.cl\n'
        fuente = apa.fuente_pdf('demo.pdf', _pdf_demo(), texto_reconocido=texto)
        cita = apa.referencia_apa(fuente)
        self.assertNotIn('Teléfono', cita)
        self.assertNotIn('redclinica.cl', cita)

    def test_no_modificar_autor_roche_explicitamente_documentado(self):
        pdf = _pdf_demo(autor='User', titulo='Reactivo X',
                        texto='Roche Diagnostics GmbH. Copyright 2023 Roche Diagnostics.')
        fuente = apa.fuente_pdf('reactivo.pdf', pdf)
        self.assertEqual(fuente.autor, 'Roche Diagnostics')


if __name__ == '__main__':
    unittest.main()
