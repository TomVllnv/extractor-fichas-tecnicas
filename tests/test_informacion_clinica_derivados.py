"""Reconocimiento literal, sin depender del laboratorio o nombre LIS."""
from pathlib import Path
import sys
import unittest
import fitz
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import derivados_adaptativo as adapt
import derivados_estructurado as estr
from derivados_extraccion import FIELD_ALIASES_DERIVADOS

CLINICA = 'Descripción clínica documentada para esta prestación.'

def pdf_ficha():
    with fitz.open() as doc:
        p=doc.new_page()
        p.insert_text((40,40),'Hospital del Salvador')
        p.insert_text((40,60),'Ficha técnica')
        p.insert_text((40,80),'Nombre del examen: PRUEBA DOCUMENTAL')
        filas=[('Información clínica', CLINICA),('Tipo de muestra','Suero'),
               ('Método de procesamiento','Técnica documentada'),('Plazo de entrega','Tres días hábiles')]
        for i,(k,v) in enumerate(filas):
            y=110+i*32
            p.draw_rect(fitz.Rect(35,y,160,y+32))
            p.draw_rect(fitz.Rect(160,y,550,y+32))
            p.insert_text((40,y+19),k,fontsize=9)
            p.insert_text((165,y+19),v,fontsize=9)
        return doc.tobytes()

class InformacionClinica(unittest.TestCase):
    def test_alias_literal(self):
        self.assertIn('información clínica', FIELD_ALIASES_DERIVADOS['Información clínica'])

    def test_tabla_digital_columna_estrecha(self):
        b=pdf_ficha()
        with fitz.open(stream=b,filetype='pdf') as d:
            texto=d[0].get_text()
        self.assertEqual(estr.extraer_ficha_derivados(texto,b)['Información clínica'],CLINICA)
        datos,s=adapt.extraer(texto,b,'OTRO NOMBRE LIS',laboratorio='Hospital del Salvador')
        self.assertEqual(s.estado,'coincidencia')
        self.assertEqual(datos['Información clínica'],CLINICA)

    def test_ocr_etiqueta_en_linea_continua(self):
        for sep in (' ', ': ', '\n', ' | '):
            texto='Nombre del examen: PRUEBA\nInformación clínica'+sep+CLINICA+'\nTipo de muestra: Suero\nMétodo de procesamiento: Técnica documentada\nPlazo de entrega: Tres días hábiles'
            datos,s=adapt.extraer(texto,None,'OTRO LIS',laboratorio='Hospital del Salvador')
            self.assertEqual(s.estado,'coincidencia')
            self.assertEqual(datos['Información clínica'], CLINICA)

    def test_tabla_multi_solo_fila_seleccionada(self):
        datos=adapt._campos_tabla(['nombre del examen','informacion clinica','tipo de muestra'],[['PRUEBA',CLINICA,'Suero']])
        self.assertEqual(datos['Información clínica'],CLINICA)

    def test_no_inventar_si_falta(self):
        self.assertNotIn('Información clínica',estr.extraer_ficha_derivados('Tipo de muestra: Suero\nMétodo: Técnica documentada'))
