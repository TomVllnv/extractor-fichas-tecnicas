"""Regresiones de recuperación de datos reales, sin inventar títulos."""
import io
import sys
import unittest
from pathlib import Path
import fitz
from openpyxl import Workbook
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import referencias_apa as apa


def libro(wb):
    b = io.BytesIO(); wb.save(b); wb.close(); return b.getvalue()


def pdf(lines=()):
    with fitz.open() as d:
        p=d.new_page()
        for text,y,size,font in lines:
            p.insert_text((40,y),text,fontsize=size,fontname=font)
        d.set_metadata({'title':'Título interno no confirmado','author':'laboratorioa05'})
        return d.tobytes()


class RecuperacionDocumental(unittest.TestCase):
    def test_cartera_encabezado_combinado(self):
        w=Workbook(); s=w.active
        s.merge_cells('A1:K1'); s['A1']='Cartera de prestaciones · Acreditación'
        from openpyxl.styles import Font
        s['A1'].font=Font(bold=True,size=18)
        s.append(['Datos publicados por el repositorio']); s.append(['Código','Prestación','Área'])
        f=apa.fuente_institucional('cartera_acreditacion',{'nombre_archivo':'interno.xlsx','archivo':libro(w)})
        self.assertEqual(f.titulo,'Cartera de prestaciones · Acreditación')
        self.assertFalse(f.titulo_provisional)
        self.assertIn('<em>Cartera de prestaciones · Acreditación</em>',apa.referencia_apa_html(f))
        self.assertNotIn('interno.xlsx',apa.referencia_apa(f))

    def test_cartera_sin_portada_identifica_archivo_no_como_titulo(self):
        w=Workbook(); w.active.append(['Código','Prestación','Área']); w.active.append(['123','ANA','Derivados'])
        f=apa.fuente_institucional('cartera_examenes',{'nombre_archivo':'Cartera 2026.xlsx','archivo':libro(w)})
        self.assertFalse(f.titulo); self.assertFalse(f.anio)
        for render in (apa.referencia_apa,apa.referencia_apa_markdown,apa.referencia_apa_html):
            self.assertNotIn('Archivo:',render(f))
            self.assertIn('Cartera 2026.xlsx',apa.advertencias_fuentes([f])[0])
            self.assertIn('Cartera de exámenes',render(f))
            self.assertNotIn('ANA',render(f))

    def test_titulo_breve_en_negrita_no_requiere_fuente_de_15_pt(self):
        f=apa.fuente_pdf('otro.pdf',pdf([('ANA',55,12,'hebo'),('Muestra',100,10,'helv')]))
        self.assertEqual(f.titulo,'ANA')
        self.assertFalse(f.autor)

    def test_titulo_breve_ocr_autor_y_seccion(self):
        f=apa.fuente_pdf('otro.pdf',pdf(),texto_reconocido='Redlab\nLaboratorio clínico\nANA\nMUESTRA\nSuero')
        self.assertEqual(f.titulo,'ANA'); self.assertEqual(f.autor,'Redlab Laboratorio Clínico')

    def test_membretes_ocr_unidos(self):
        txt='Laboratorio Citogenética HOSPITAL CLINICO UNIVERSIDAD DE CHILE\nCARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRIÓN VIVO\nInstructivo para pacientes\nINSTRUCCIONES'
        f=apa.fuente_pdf('otro.pdf',pdf(),texto_reconocido=txt)
        self.assertEqual(f.autor,'Hospital Clínico Universidad de Chile, Laboratorio de Citogenética')
        self.assertIn('Instructivo para pacientes',f.titulo)

    def test_archivo_provisional_html_escapado(self):
        f=apa.fuente_pdf('<archivo>.pdf',pdf())
        self.assertEqual('',apa.referencia_apa_html(f))
        self.assertIn('<archivo>.pdf',apa.advertencias_fuentes([f])[0])
        self.assertNotIn('<archivo>',apa.referencia_apa_html(f))
        self.assertEqual(apa.referencias_excel_con_cursiva([f]),apa.referencia_apa(f))
