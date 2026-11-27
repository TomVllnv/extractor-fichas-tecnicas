"""Tablas de estabilidad: correspondencia exacta por columna y formato vertical."""
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import derivados_adaptativo as adap


class EstabilidadMatrices(unittest.TestCase):
    def setUp(self):
        self.cab = [
            'Muestra', 'T° Ambiente\n(20 ± 5°C)', 'Refrigerada\n(2 a 8°C)',
            'Congelada\n(-20 ± 2°C)', 'Ciclos de\ndescongelación',
        ]

    def test_ejemplo_real_de_la_imagen(self):
        tabla = [self.cab, ['Suero', 'Sin Información', '72 hrs', '3 meses', '2']]
        self.assertEqual(adap._matriz_estabilidad(tabla),
                         'Muestra: Suero\nT° Ambiente (20 ± 5 °C): Sin información\n'
                         'Refrigerada (2 a 8 °C): 72 hrs\n'
                         'Congelada (-20 ± 2 °C): 3 meses\n'
                         'Ciclos de descongelación: 2')

    def test_celdas_vacias_no_desplazan_datos(self):
        tabla = [self.cab, ['Suero', 'Sin Información', '', '3 meses', '2']]
        valor = adap._matriz_estabilidad(tabla)
        self.assertNotIn('Refrigerada', valor)
        self.assertIn('Congelada (-20 ± 2 °C): 3 meses', valor)
        self.assertIn('Ciclos de descongelación: 2', valor)

    def test_cabecera_con_temperaturas_en_fila_aparte(self):
        tabla = [['Muestra', 'T° Ambiente', 'Refrigerada', 'Congelada',
                  'Ciclos de descongelación'],
                 ['', '(20 ± 5°C)', '(2 a 8°C)', '(-20 ± 2°C)', ''],
                 ['Suero', 'Sin Información', '72hrs', '3meses', '2']]
        valor = adap._matriz_estabilidad(tabla)
        self.assertIn('T° Ambiente (20 ± 5 °C): Sin información', valor)
        self.assertIn('Refrigerada (2 a 8 °C): 72 hrs', valor)
        self.assertIn('Congelada (-20 ± 2 °C): 3 meses', valor)
        self.assertIn('Ciclos de descongelación: 2', valor)

    def test_ocr_subindices_y_palabras_pegadas(self):
        tabla = [['Muestra', 'T°Ambiente (20±5°C)', 'Refrigerada (2a₈°C)',
                  'Congelada (-20±2°C)', 'Ciclos de descongelación'],
                 ['Suero', 'SinInformación', '72hrs', '3meses', '2']]
        valor = adap._matriz_estabilidad(tabla)
        self.assertIn('Sin información', valor)
        self.assertIn('Refrigerada (2 a 8 °C): 72 hrs', valor)
        self.assertIn('Congelada (-20 ± 2 °C): 3 meses', valor)

    def test_no_inventar_signo_de_temperatura(self):
        tabla = [['Muestra','Ambiente (20°C)','Congelada (20 ± 2°C)'],
                 ['Suero','2 horas','3 meses']]
        valor = adap._matriz_estabilidad(tabla)
        self.assertIn('Congelada (20 ± 2 °C): 3 meses',valor)
        self.assertNotIn('(-20',valor)

    def test_varias_muestras_separadas(self):
        tabla = [self.cab,
                 ['Suero', '4 horas', '72 hrs', '3 meses', '2'],
                 ['Plasma', '2 horas', '36 hrs', '1 mes', '1']]
        valor = adap._matriz_estabilidad(tabla)
        self.assertIn('Muestra: Suero\n',valor)
        self.assertIn('\n\nMuestra: Plasma\n',valor)
        self.assertIn('Ciclos de descongelación: 1',valor)

    def test_no_aplicar_a_tablas_que_no_sean_de_estabilidad(self):
        self.assertEqual(adap._matriz_estabilidad([['Muestra','Tubo'],['Suero','Rojo']]), '')
        self.assertEqual(adap._matriz_estabilidad([['Parámetro','Valor'],['Hb','12']]), '')

    def test_integracion_pdf_digital_y_seleccion(self):
        try:
            import fitz
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
            from reportlab.pdfbase import pdfmetrics
            from reportlab.pdfbase.ttfonts import TTFont
        except ImportError:
            self.skipTest('PDF dependencies missing')
        fuente = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
        if not Path(fuente).exists():
            self.skipTest('Font test fixture missing')
        if 'DejaVuEstabilidad' not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont('DejaVuEstabilidad', fuente))
        from reportlab.lib.styles import ParagraphStyle
        st = ParagraphStyle('PDF',fontName='DejaVuEstabilidad',fontSize=9,leading=12)
        out = io.BytesIO()
        doc = SimpleDocTemplate(out, pagesize=A4, topMargin=35)
        rows = [[Paragraph(x,st) for x in self.cab],
                [Paragraph(x,st) for x in ['Suero','Sin Información','72 hrs','3 meses','2']]]
        t = Table(rows,colWidths=[90,125,110,125,105], rowHeights=[60,35])
        t.setStyle(TableStyle([('GRID',(0,0),(-1,-1),.7,colors.black),
                               ('VALIGN',(0,0),(-1,-1),'MIDDLE')]))
        doc.build([Paragraph('FICHA TÉCNICA DEL EXAMEN — LABORATORIO',st),
                   Spacer(1,20),Paragraph('ESTABILIDAD MUESTRA:',st),Spacer(1,10),t])
        b=out.getvalue()
        with fitz.open(stream=b,filetype='pdf') as pdf:
            salida=adap._tablas_valores(pdf[0])
        esperado=adap._matriz_estabilidad([self.cab,['Suero','Sin Información','72 hrs','3 meses','2']])
        self.assertEqual(salida['Estabilidad de la muestra'],esperado)

if __name__ == '__main__':
    unittest.main()
