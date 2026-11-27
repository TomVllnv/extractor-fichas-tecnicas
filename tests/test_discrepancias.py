"""Verifica que ninguna discrepancia institucional pueda combinar dos fuentes."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class DiscrepanciasExclusivas(unittest.TestCase):
    def test_solo_dos_opciones_institucionales(self):
        app = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertNotIn("Ambas fuentes", app)
        self.assertNotIn("Utilizar ambas fuentes", app)
        self.assertNotIn("fuentes_combinadas_campos", app)
        self.assertNotIn("rv.combinar_fuentes", app)
        arbol = ast.parse(app)
        modal = next(n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name == "modal_discrepancias_unificadas")
        self.assertFalse(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "combinar_fuentes" for n in ast.walk(modal)))

    def test_modulo_no_tiene_concatenacion_obsoleta(self):
        rev = (ROOT / "revision_valores.py").read_text(encoding="utf-8")
        self.assertNotIn("def combinar_fuentes", rev)

if __name__ == "__main__":
    unittest.main()
