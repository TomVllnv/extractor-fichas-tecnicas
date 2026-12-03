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
        self.assertFalse(fuente.codigo_documental)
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


    def test_marca_y_descriptor_juntos_o_separados(self):
        for membrete in ("Redlab\nLABORATORIO CLÍNICO", "Redlab Laboratorio Clínico",
                         "Redlab | Laboratorio Clínico", "Bioanálisis\nLaboratorio clínico"):
            with self.subTest(membrete=membrete):
                f = apa.fuente_pdf('distinto.pdf', _pdf_demo(), examen='OTRO',
                                   texto_reconocido=membrete + "\nANDROSTENEDIONA\nMUESTRA\nSuero")
                marca = 'Bioanálisis' if 'Bioanálisis' in membrete else 'Redlab'
                self.assertEqual(f.autor, marca + ' Laboratorio Clínico')
                self.assertEqual(f.titulo, 'ANDROSTENEDIONA')
                self.assertEqual(apa.referencia_apa_html(f),
                                 marca + ' Laboratorio Clínico. (s. f.). <em>ANDROSTENEDIONA</em>.')
                self.assertNotIn('OTRO', apa.referencia_apa(f))

    def test_logo_en_imagen_y_titulo_digital(self):
        from ocr_documentos_escaneados import _tesseract_disponible
        if not _tesseract_disponible():
            self.skipTest('Tesseract no disponible para la prueba de imagen real')
        with fitz.open() as logo_doc:
            p = logo_doc.new_page(width=400, height=110)
            p.insert_text((30, 44), 'Redlab', fontsize=34, fontname='hebo', color=(.2,.5,.7))
            p.insert_text((31, 70), 'LABORATORIO CLÍNICO', fontsize=15)
            logo = p.get_pixmap(matrix=fitz.Matrix(2,2)).tobytes('png')
        with fitz.open() as doc:
            p = doc.new_page()
            p.insert_image(fitz.Rect(40,25,260,85.5), stream=logo)
            p.insert_text((240,112), 'ANDROSTENEDIONA', fontsize=18, fontname='hebo')
            p.insert_text((45,150), 'CODIGO EXAMEN: 0303003', fontsize=11)
            p.insert_text((45,180), 'TIPO DE MUESTRA: Suero', fontsize=11)
            self.assertNotIn('Redlab', p.get_text())
            f = apa.fuente_pdf('archivo.pdf', doc.tobytes())
            self.assertEqual(apa.referencia_apa_html(f),
                             'Redlab Laboratorio Clínico. (s. f.). <em>ANDROSTENEDIONA</em>.')
            # Una imagen en el cuerpo no prueba autoría del documento.
            p.delete_image(p.get_images()[0][0])
            p.insert_image(fitz.Rect(40,350,260,410.5), stream=logo)
            f = apa.fuente_pdf('archivo.pdf', doc.tobytes())
            self.assertFalse(f.autor)
            self.assertEqual(f.titulo, 'ANDROSTENEDIONA')

    def test_descriptor_sin_marca_no_inventa_autor(self):
        f = apa.fuente_pdf('archivo.pdf', _pdf_demo(),
                           texto_reconocido='LABORATORIO CLÍNICO\nMUESTRA\nSuero')
        self.assertFalse(f.autor)

    def test_membrete_optico_hospital_en_dos_lineas(self):
        texto = apa._normalizar_logo_optico('e HOSPITAL\n<> DEL SALVADOR')
        self.assertEqual(apa._autor_visible_membrete(texto.splitlines()), 'Hospital del Salvador')

    def test_referencia_hosmet_usa_membrete_titulo_fecha_version_y_codigo(self):
        texto = '''LABORATORIO CLÍNICO
SERVICIO DE SALUD METROPOLITANO ORIENTE
HOSPITAL METROPOLITANO
MANUAL DE TOMA DE MUESTRAS
LABORATORIO CLÍNICO
Código:
MAN-ACRED-APL 1.2
Versión: 6
Elaboración: abril 2025
Página 1 de 20
Vigencia: agosto 2028
ANEXOS:
'''
        fuente = apa.fuente_pdf('manual.pdf', _pdf_demo(), texto_reconocido=texto)
        self.assertEqual(fuente.autor,
                         'Servicio de Salud Metropolitano Oriente, Hospital Metropolitano, Laboratorio Clínico')
        self.assertEqual(fuente.titulo, 'Manual de toma de muestras: Laboratorio Clínico')
        self.assertEqual(fuente.anio, '2025')
        self.assertEqual(fuente.version, '6')
        self.assertEqual(fuente.codigo_documental, 'MAN-ACRED-APL 1.2')
        self.assertEqual(apa.referencia_apa_markdown(fuente),
                         'Servicio de Salud Metropolitano Oriente, Hospital Metropolitano, Laboratorio Clínico. '
                         '(2025). *Manual de toma de muestras: Laboratorio Clínico* '
                         '(versión 6, código MAN-ACRED-APL 1.2).')


class EncabezadosNoBibliograficos(unittest.TestCase):
    def test_rotulos_de_tabla_no_son_autor_ni_titulo(self):
        for rotulo in ('Días de Procesamiento', 'Laboratorios de Procesamiento', 'Plazo de Entrega de Resultados'):
            with self.subTest(rotulo=rotulo):
                self.assertFalse(apa._titulo_documental_valido(rotulo))
                self.assertFalse(apa._autor_metadatos_fiable(rotulo))
                f = apa.fuente_pdf('distinto.pdf', _pdf_demo(), texto_reconocido='Laboratorio: ' + rotulo + '\n' + rotulo + '\nMuestra requerida: Suero')
                self.assertFalse(f.autor)
                self.assertFalse(f.titulo)

    def test_cabecera_sinfex_y_fecha_actualizado(self):
        with fitz.open() as doc:
            p = doc.new_page()
            p.insert_text((65,45), 'Sistema de Información de Exámenes, SINFEX', fontsize=10)
            p.insert_text((120,95), 'ESPERMIOGRAMA', fontsize=14, fontname='hebo')
            p.insert_text((120,120), 'Actualizado en noviembre de 2026', fontsize=10)
            p.insert_text((55,155), 'Laboratorios de Procesamiento', fontsize=12, fontname='hebo')
            p.insert_text((230,180), 'Días de Procesamiento', fontsize=15, fontname='hebo')
            f = apa.fuente_pdf('otro.pdf', doc.tobytes(), texto_reconocido='Red de Salud\nUC - CHRISTUS\nDías de Procesamiento\nMuestra requerida: Semen')
        self.assertEqual(f.titulo, 'ESPERMIOGRAMA')
        self.assertEqual(f.autor, 'Red de Salud UC CHRISTUS')
        self.assertEqual(f.anio, '2026')


if __name__ == '__main__':
    unittest.main()
