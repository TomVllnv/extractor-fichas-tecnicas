"""Verifica que ninguna discrepancia institucional pueda combinar dos fuentes."""
import ast
import copy
from types import SimpleNamespace
from unittest.mock import Mock
from pathlib import Path
from uuid import uuid4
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

class FluidezDiscrepancias(unittest.TestCase):
    def setUp(self):
        self.campo = "Plazo entrega resultados"
        self.diferencias = {self.campo: {"pdf": "14 días", "cartera": "20 días",
                                         "fuente": "Cartera de Exámenes del CRS"}}
        self.estado = {"data_extracted": {self.campo: "20 días"},
                       "conflictos_pendientes": copy.deepcopy(self.diferencias),
                       "modal_discrepancias_unificado": True, "aggrid_key_counter": 3}
        class Rerun(Exception):
            pass
        self.Rerun = Rerun
        st = SimpleNamespace(session_state=self.estado,
                             rerun=Mock(side_effect=Rerun),
                             markdown=Mock(side_effect=AssertionError("Se redibujó el diálogo antiguo")),
                             error=Mock())
        def guardar(datos, campos):
            self.estado["data_extracted"] = datos
        self.guardar = Mock(side_effect=guardar)
        self.recalcular = Mock(return_value={})
        self.env = {"st": st, "copy": copy, "uuid4": uuid4, "_guardar_resolucion_en_ficha": self.guardar,
                    "_conflictos_cartera_actualizados": self.recalcular}
        self.st = st
        nombres = {"_solicitar_accion_discrepancias", "_abrir_discrepancias_unificadas",
                   "_cerrar_discrepancias_por_x", "_aplicar_resolucion_discrepancias",
                   "modal_discrepancias_unificadas"}
        arbol = ast.parse((ROOT / "app.py").read_text(encoding="utf8"))
        nodos = [n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name in nombres]
        for n in nodos:
            n.decorator_list = []
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodos, type_ignores=[])),
                     "app.py", "exec"), self.env)

    def ejecutar_accion(self, accion, etapa=None, respuestas=None):
        self.env["_solicitar_accion_discrepancias"](accion, etapa, respuestas)
        with self.assertRaises(self.Rerun):
            self.env["modal_discrepancias_unificadas"]()
        self.st.rerun.assert_called_once()
        self.st.markdown.assert_not_called()
        self.assertNotIn("_accion_discrepancias_unificadas", self.estado)

    def test_confirmar_antes_de_redibujar(self):
        self.ejecutar_accion("aplicar", "cartera", {self.campo: 0})
        self.guardar.assert_called_once_with({self.campo: "14 días"}, {self.campo})
        self.assertFalse(self.estado["modal_discrepancias_unificado"])
        self.assertNotIn("conflictos_pendientes", self.estado)
        self.assertEqual(self.estado["aggrid_key_counter"], 4)
        self.assertEqual(self.estado["procedencia_resuelta_campos"][self.campo]["fuente"], "pdf")

    def test_cancelar_no_redibuja_ni_guarda(self):
        self.ejecutar_accion("cerrar")
        self.guardar.assert_not_called()
        self.assertFalse(self.estado["modal_discrepancias_unificado"])
        self.assertEqual(self.estado["conflictos_pendientes"], self.diferencias)
        self.assertEqual(self.estado["aggrid_key_counter"], 3)

    def test_pdf_pdf_sigue_a_cartera_si_corresponde(self):
        self.estado["discrepancias_pdf"] = {self.campo: [("a.pdf", "14 días"), ("b.pdf", "16 días")]}
        self.recalcular.return_value = self.diferencias
        self.env["_solicitar_accion_discrepancias"]("aplicar", "pdf", {self.campo: 1})
        self.env["_mensaje_discrepancias"] = lambda *_: "PDF vs fuente institucional"
        # La siguiente etapa se renderiza en el mismo fragmento, no en un
        # nuevo diálogo. Interrumpir al primer render para inspeccionar el estado.
        with self.assertRaisesRegex(AssertionError, "redibujó"):
            self.env["modal_discrepancias_unificadas"]()
        self.st.rerun.assert_not_called()
        self.st.markdown.assert_called_once_with("PDF vs fuente institucional")
        self.assertTrue(self.estado["modal_discrepancias_unificado"])
        self.assertNotIn("discrepancias_pdf", self.estado)
        self.assertEqual(self.estado["fuentes_pdf"][self.campo], "b.pdf")
        self.assertEqual(self.estado["data_extracted"][self.campo], "16 días")
        self.assertEqual(self.estado["conflictos_pendientes"], self.diferencias)

    def test_pdf_pdf_sin_conflictos_restantes_cierra(self):
        self.estado["discrepancias_pdf"] = {self.campo: [("a.pdf", "14 días"), ("b.pdf", "16 días")]}
        self.ejecutar_accion("aplicar", "pdf", {self.campo: 1})
        self.assertFalse(self.estado["modal_discrepancias_unificado"])
        self.assertNotIn("conflictos_pendientes", self.estado)

    def test_error_de_guardado_no_cierra_ni_refresca_grid(self):
        self.guardar.side_effect = OSError("No se pudo escribir")
        self.env["_solicitar_accion_discrepancias"]("aplicar", "cartera", {self.campo: 1})
        self.env["_mensaje_discrepancias"] = lambda *_: ""
        # Tras informar el error, el diálogo sí debe volver a mostrar las tarjetas.
        with self.assertRaisesRegex(AssertionError, "redibujó"):
            self.env["modal_discrepancias_unificadas"]()
        self.st.error.assert_called_once()
        # El error debe quedar visible: no hay ocultación CSS ni portal fantasma.
        self.st.markdown.assert_called_once()
        self.assertNotIn("data-sigip-vista-discrepancias", self.st.markdown.call_args.args[0])
        self.st.rerun.assert_not_called()
        self.assertTrue(self.estado["modal_discrepancias_unificado"])
        self.assertEqual(self.estado["conflictos_pendientes"], self.diferencias)
        self.assertEqual(self.estado["aggrid_key_counter"], 3)

class AperturaDiscrepancias(unittest.TestCase):
    def setUp(self):
        self.pendientes = {"Estabilidad de la muestra": {"pdf": "A", "cartera": "B"}}
        self.estado = {"conflictos_pendientes": copy.deepcopy(self.pendientes)}
        self.modal = Mock()
        self.env = {"st": SimpleNamespace(session_state=self.estado),
                    "modal_discrepancias_unificadas": self.modal}
        nombres = {"_cerrar_discrepancias_por_x", "_abrir_discrepancias_unificadas",
                   "ejecutar_gestor_dialogos"}
        self.arbol = ast.parse((ROOT / "app.py").read_text(encoding="utf8"))
        nodos = [n for n in self.arbol.body if isinstance(n, ast.FunctionDef) and n.name in nombres]
        exec(compile(ast.fix_missing_locations(ast.Module(body=nodos, type_ignores=[])),
                     "app.py", "exec"), self.env)

    def gestor(self):
        self.env["ejecutar_gestor_dialogos"]()

    def test_apertura_manual_solo_una_vez(self):
        self.env["_abrir_discrepancias_unificadas"]()
        self.gestor()
        self.modal.assert_called_once()
        self.gestor()  # Rerun completo de un widget ajeno al modal.
        self.modal.assert_called_once()
        self.assertEqual(self.estado["conflictos_pendientes"], self.pendientes)
        self.env["_abrir_discrepancias_unificadas"]()
        self.gestor()
        self.assertEqual(self.modal.call_count, 2)

    def test_referencias_cancela_apertura_y_conserva_pendientes(self):
        # Simula el callback real de aplicar referencias antes del rerun.
        botones = [n for n in ast.walk(self.arbol) if isinstance(n, ast.Call)
                   and any(k.arg == "key" and isinstance(k.value, ast.Constant)
                           and k.value.value == "btn_aplicar_referencias_apa" for k in n.keywords)]
        self.assertEqual(len(botones), 1)
        callback = next(k.value for k in botones[0].keywords if k.arg == "on_click")
        self.env["_abrir_discrepancias_unificadas"]()
        self.estado["_accion_discrepancias_unificadas"] = ("aplicar", "cartera", {})
        self.env[callback.id]()
        self.gestor()
        self.modal.assert_not_called()
        self.assertNotIn("_accion_discrepancias_unificadas", self.estado)
        self.assertNotIn("_solicitud_abrir_discrepancias", self.estado)
        self.assertFalse(self.estado["modal_discrepancias_unificado"])
        self.assertEqual(self.estado["conflictos_pendientes"], self.pendientes)

    def test_reinicio_con_estado_heredado_no_abre_modal(self):
        self.estado["modal_discrepancias_unificado"] = True
        self.gestor()
        self.modal.assert_not_called()
        self.assertFalse(self.estado["modal_discrepancias_unificado"])

    def test_sin_discrepancias_no_abre_modal_vacio(self):
        self.estado.pop("conflictos_pendientes")
        self.env["_abrir_discrepancias_unificadas"]()
        self.gestor()
        self.modal.assert_not_called()
        self.assertNotIn("_solicitud_abrir_discrepancias", self.estado)

if __name__ == "__main__":
    unittest.main()
