import sys
import unittest
from pathlib import Path
import fitz
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import referencias_apa as a


def pdf():
    with fitz.open() as d:
        d.new_page()
        d.set_metadata({'title': 'Título interno', 'author': 'laboratorioa05'})
        return d.tobytes()


class ReferenciasFluidas(unittest.TestCase):
    def test_rotulo_autor_no_es_autor(self):
        f=a.fuente_pdf('ANA.pdf',pdf(),texto_reconocido='Laboratorio de : HDS\nNombre del examen: Anticuerpos antinucleares\nInformación clínica: contenido')
        self.assertEqual(f.autor,'HDS')
        self.assertEqual(f.titulo,'Anticuerpos antinucleares')
        self.assertEqual(a.referencia_apa(f),'HDS. (s. f.). Anticuerpos antinucleares.')
        self.assertEqual(a.referencia_apa_html(f),'HDS. (s. f.). <em>Anticuerpos antinucleares</em>.')
    def test_rotulo_despues_de_codigo_y_tabla(self):
        f=a.fuente_pdf('otro.pdf',pdf(),texto_reconocido='Hospital Regional del Norte\nCódigo: H123\nNombre de la prestación\tAnticuerpos antinucleares\nInformación clínica\nInformación del paciente')
        self.assertEqual(f.titulo,'Anticuerpos antinucleares')
        self.assertEqual(f.autor,'Hospital Regional del Norte')
    def test_tabla_digital_cabecera_sin_tipografia_grande(self):
        with fitz.open() as d:
            p=d.new_page()
            for y in (35,65,95,125,155): p.draw_line((35,y),(480,y))
            for x in (35,220,480): p.draw_line((x,35),(x,155))
            for y,l,v in [(55,'Laboratorio de :','HDS'),(85,'Código:','AB123'),(115,'Nombre de la prestación','Anticuerpos antinucleares'),(145,'Información clínica','Texto clínico')]:
                p.insert_text((40,y),l,fontsize=9);p.insert_text((225,y),v,fontsize=9)
            f=a.fuente_pdf('otro.pdf',d.tobytes())
        self.assertEqual(f.titulo,'Anticuerpos antinucleares')
    def test_faltantes_fuera_de_la_cita(self):
        f=a.fuente_pdf('ANA.pdf',pdf(),texto_reconocido='Laboratorio de : HDS\nInformación clínica: ANA')
        for render in (a.referencia_apa,a.referencia_apa_html,a.referencia_apa_markdown):
            self.assertEqual(render(f),'HDS. (s. f.).')
        self.assertIn('ANA.pdf',a.advertencias_fuentes([f])[0])
    def test_no_autor_conocido_titulo_en_primer_lugar(self):
        f=a.FuenteBibliografica('f','Manual de recolección',anio='2025')
        self.assertEqual(a.referencia_apa(f),'Manual de recolección. (2025).')
        self.assertEqual(a.referencia_apa_html(f),'<em>Manual de recolección</em>. (2025).')
    def test_omitir_referencia_sin_datos_sin_parrafos_vacios(self):
        f=a.FuenteBibliografica('f','',nombre_archivo='interno.pdf',titulo_provisional=True)
        g=a.FuenteBibliografica('g','Guía de muestras',autor='Hospital Regional del Norte')
        self.assertEqual(a.ordenar_y_unir([f,g]),a.referencia_apa(g))
        self.assertEqual(a.ordenar_y_unir_html([f,g]),a.referencia_apa_html(g))
    def test_cartera_sin_titulo_descripcion_no_titulo_inventado(self):
        f=a.fuente_institucional('cartera_examenes',{'nombre_archivo':'Cartera al 13 Octubre 2026.xlsx'})
        self.assertEqual(a.referencia_apa(f),'[Cartera de exámenes]. (s. f.).')
        self.assertIn('Cartera al 13 Octubre 2026.xlsx',a.advertencias_fuentes([f])[0])
