"""Política bibliográfica común: evidencias documentales y faltantes visibles."""
import io
import unittest
from pathlib import Path
import sys
import fitz
from openpyxl import Workbook
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import referencias_apa as apa


def pdf_demo(lines=(), title='ANA', author='Laboratorio'):
    with fitz.open() as doc:
        p = doc.new_page()
        for text, y, size in lines:
            p.insert_text((45,y),text,fontsize=size)
        doc.set_metadata({'title': title, 'author': author, 'creationDate':'D:20241122120000'})
        return doc.tobytes()


class ReferenciasSinTitulosInferidos(unittest.TestCase):
    def test_no_titulo_ni_autor_desde_metadatos_archivo_examen(self):
        f=apa.fuente_pdf('ANA.pdf',pdf_demo(),examen='ANA')
        self.assertEqual(f.titulo,'')
        self.assertEqual(f.autor,'')
        self.assertEqual(f.anio,'')
        self.assertTrue(f.titulo_provisional)
        for render in (apa.referencia_apa,apa.referencia_apa_markdown,apa.referencia_apa_html):
            self.assertEqual('',render(f))
            self.assertNotIn('*ANA*',render(f))
            self.assertNotIn('<em>ANA</em>',render(f))
            self.assertNotIn('Laboratorio',render(f))
        self.assertIn('ANA.pdf',apa.advertencias_fuentes([f])[0])

    def test_autor_generico_visible_no_identifica_institucion(self):
        for encabezado in ('Laboratorio','Laboratorio clínico','Laboratorio Central'):
            f=apa.fuente_pdf('x.pdf',pdf_demo(),texto_reconocido=encabezado+'\nINSTRUCCIONES\n• Revisar muestra.')
            self.assertFalse(f.autor)
            self.assertFalse(f.titulo)

    def test_no_titulo_desde_encabezado_clinico_o_dato_cuerpo(self):
        f=apa.fuente_pdf('ANA.pdf',pdf_demo([('VALORES DE REFERENCIA:',70,18),('ANA',100,20)]))
        self.assertFalse(f.titulo)

    def test_titulo_visible_real_no_se_sustituye_por_metadato(self):
        f=apa.fuente_pdf('ANA.pdf',pdf_demo([('Hospital Regional del Norte',38,10),('Anticuerpos antinucleares',88,20),('Muestra',150,12)]))
        self.assertEqual(f.titulo,'Anticuerpos antinucleares')
        self.assertEqual(f.autor,'Hospital Regional del Norte')
        self.assertIn('<em>Anticuerpos antinucleares</em>',apa.referencia_apa_html(f))

    def test_sigla_visible_legitima(self):
        f=apa.fuente_pdf('archivo.pdf',pdf_demo([('ANA',78,20),('Muestra',120,11)],title='Otro titulo'))
        self.assertEqual(f.titulo,'ANA')

    def test_logo_marca_no_es_titulo(self):
        f=apa.fuente_pdf('ANA.pdf',pdf_demo([('Redlab',50,30),('Laboratorio clinico',70,10),('Anticuerpos antinucleares',120,18),('Muestra',160,11)]))
        self.assertEqual(f.autor,'Redlab Laboratorio Clínico')
        self.assertEqual(f.titulo,'Anticuerpos antinucleares')

    def test_titulo_explicito_ocr_otro_laboratorio(self):
        f=apa.fuente_pdf('otro.pdf',pdf_demo(),texto_reconocido='Instituto Regional de Salud\nTítulo: Guía de anticuerpos antinucleares\nFecha de publicación: 2024\nINSTRUCCIONES\n• Muestra.')
        self.assertEqual(f.autor,'Instituto Regional de Salud')
        self.assertEqual(f.titulo,'Guía de anticuerpos antinucleares')
        self.assertEqual(f.anio,'2024')

    def test_pdf_institucional_misma_regla(self):
        f=apa.fuente_institucional('normas_generales',{'nombre_archivo':'Normas 2026.pdf','archivo':pdf_demo()})
        self.assertFalse(f.titulo)
        self.assertFalse(f.anio)
        self.assertEqual('Documento institucional. (s. f.).',apa.referencia_apa(f))
        self.assertIn('Normas 2026.pdf',apa.advertencias_fuentes([f])[0])

    def test_cartera_sin_original_no_inventa_titulo_fecha(self):
        f=apa.fuente_institucional('cartera_examenes',{'nombre_archivo':'Cartera al 13 Octubre 2026.xlsx','fecha_actualizacion':'2026-10-13'})
        self.assertFalse(f.titulo)
        self.assertFalse(f.anio)
        self.assertIn('Cartera al 13 Octubre 2026.xlsx',apa.advertencias_fuentes([f])[0])

    def test_excel_datos_explicitamente_declarados(self):
        wb=Workbook(); ws=wb.active
        ws.append(['Título del documento','Cartera de prestaciones diagnósticas'])
        ws.append(['Autor institucional','Hospital Regional del Norte'])
        ws.append(['Fecha de publicación: 2024'])
        b=io.BytesIO(); wb.save(b); wb.close()
        f=apa.fuente_institucional('cartera_examenes',{'nombre_archivo':'otro.xlsx','archivo':b.getvalue()})
        self.assertEqual(f.titulo,'Cartera de prestaciones diagnósticas')
        self.assertEqual(f.autor,'Hospital Regional del Norte')
        self.assertEqual(f.anio,'2024')

    def test_referencia_provisional_html_no_cursiva_y_excel_coherente(self):
        f=apa.fuente_pdf('ANA.pdf',pdf_demo(),texto_reconocido='Hospital Regional del Norte\nINSTRUCCIONES')
        self.assertEqual('Hospital Regional del Norte. (s. f.).',apa.referencia_apa(f))
        self.assertNotIn('<em>',apa.referencia_apa_html(f))
        self.assertEqual(apa.referencias_excel_con_cursiva([f]),apa.referencia_apa(f))


if __name__=='__main__': unittest.main()
