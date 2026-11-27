"""Regresiones de etiquetas y visualización de campos reconocidos."""
import ast
import unittest
from pathlib import Path

CODIGO = (Path(__file__).resolve().parents[1] / 'app.py').read_text(encoding='utf-8')
ARBOL = ast.parse(CODIGO)


class ModalidadesAnalisis(unittest.TestCase):
    def test_nuevas_modalidades_y_ruta_optica(self):
        self.assertIn('modalidades_validas = ("Digital", "Óptico")', CODIGO)
        self.assertIn('es_manual_procedimiento = modo_procesamiento == "Óptico"', CODIGO)
        self.assertIn('"procedencia_modalidad") == "Óptico"', CODIGO)

    def test_compatibilidad_sesion_anterior(self):
        self.assertIn('"Fichas técnicas": "Digital"', CODIGO)
        self.assertIn('"Documentos escaneados": "Óptico"', CODIGO)
        self.assertIn('"modo_pdf_anterior", "procedencia_modalidad"', CODIGO)

    def test_aviso_en_ambas_modalidades(self):
        self.assertIn('El análisis permitió reconocer los siguientes campos:', CODIGO)
        self.assertNotIn('El manual permitió reconocer los siguientes campos:', CODIGO)
        self.assertIn('for campo, valor in parsed_pdf_data.items()', CODIGO)
        self.assertIn('key="aviso_campos_reconocidos"', CODIGO)

    def test_campos_reconocidos_blancos_y_negrita_todas_las_areas(self):
        # El aviso es único para las cinco áreas: su CSS debe utilizar la misma
        # clave del contenedor que contiene st.info, en lugar de la clave obsoleta.
        self.assertIn('.st-key-aviso_campos_reconocidos [data-testid="stAlert"] strong {', CODIGO)
        self.assertNotIn('.st-key-aviso_campos_manual', CODIGO)
        estilos = CODIGO.split(
            '.st-key-aviso_campos_reconocidos [data-testid="stAlert"] strong {', 1
        )[1].split('}', 1)[0]
        self.assertIn('color: #FFFFFF !important;', estilos)
        self.assertIn('font-weight: 700;', estilos)
        self.assertIn('background-color: #245B8A;', estilos)
        self.assertEqual(CODIGO.count('key="aviso_campos_reconocidos"'), 1)

    def test_tooltip_linea_nueva(self):
        self.assertIn('Análisis Digital: Extracción directa de texto.  \\nAnálisis Óptico: Extracción para documentos escaneados e imágenes.', CODIGO)

if __name__ == '__main__':
    unittest.main()
