"""Regresiones de procedencia y selección de documentos conjuntos."""
import ast
from pathlib import Path
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import procedencia_campos as pc


class ProcedenciaConjunta(unittest.TestCase):
    def test_procedimiento_desde_pdf_digital(self):
        valor = "Toma mediante técnica estéril"
        fuentes, aplicada = pc.procedencia_campo(
            "Procedimiento de toma de muestras", valor,
            campos_pdf={"Procedimiento de toma de muestras": valor},
        )
        self.assertIn(pc.PDF_TECNICO, fuentes)
        self.assertEqual(aplicada, pc.PDF_TECNICO)

    def test_no_atribuir_procedimiento_institucional_a_pdf(self):
        valor = "Toma institucional"
        fuentes, aplicada = pc.procedencia_campo(
            "Procedimiento de toma de muestras", valor,
            origen_documental="Normas Generales de Toma de Muestras",
            valores_documentales={"Procedimiento de toma de muestras": valor},
            campos_pdf={"Procedimiento de toma de muestras": "Texto diferente"},
        )
        self.assertEqual(aplicada, "Normas Generales de Toma de Muestras")
        self.assertIn(pc.PDF_TECNICO, fuentes)

    def test_procedimiento_sin_pdf_no_tiene_pdf_fantasma(self):
        fuentes, aplicada = pc.procedencia_campo("Procedimiento de toma de muestras", "")
        self.assertNotIn(pc.PDF_TECNICO, fuentes)
        self.assertIsNone(aplicada)

    def test_modo_conjunto_optativo_y_resolucion_unica(self):
        app = (ROOT / 'app.py').read_text(encoding='utf8')
        ast.parse(app)
        self.assertIn('"analisis_conjunto_mismo_examen"', app)
        self.assertIn('"modo_conjunto_activo"', app)
        self.assertNotIn('Utilizar ambas fuentes', app)

if __name__ == '__main__':
    unittest.main()
