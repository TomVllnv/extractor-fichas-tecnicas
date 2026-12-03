"""Flujo de apertura y reutilizacion segura de libros sin Streamlit real."""
import ast
import copy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
CODIGO = (ROOT / 'app.py').read_text(encoding='utf-8')
ARBOL = ast.parse(CODIGO)


def cargar(nombres, env):
    nodos = [n for n in ARBOL.body if isinstance(n, ast.FunctionDef) and n.name in nombres]
    exec(compile(ast.Module(body=nodos, type_ignores=[]), 'app.py', 'exec'), env)


class AperturaRapida(unittest.TestCase):
    def setUp(self):
        self.estado = {'area_activa': 'Derivados', 'examen_activo': 'A',
                       'data_extracted': {'Muestra': 'Suero'},
                       'conflictos_pendientes': {'Muestra': {'pdf': 'A', 'cartera': 'B'}}}
        self.st = SimpleNamespace(session_state=self.estado, rerun=Mock())
        self.modal = Mock()
        self.discrepancias = Mock()
        self.confirmacion = Mock()
        self.env = dict(st=self.st, AREA_CONFIG={'Derivados': {}},
                        modal_examenes_area=self.modal,
                        modal_discrepancias_unificadas=self.discrepancias,
                        modal_confirmar_cambio_compartido=self.confirmacion)
        cargar({'solicitar_apertura_examenes', 'ejecutar_gestor_dialogos',
                '_cerrar_discrepancias_por_x', '_cerrar_examenes_por_x'}, self.env)
        self.abrir = self.env['solicitar_apertura_examenes']
        self.gestor = self.env['ejecutar_gestor_dialogos']

    def test_apertura_sin_rerun_adicional_ni_modificar_ficha(self):
        self.abrir('Derivados')
        self.st.rerun.assert_not_called()
        self.assertTrue(self.gestor(solo_examenes=True))
        self.modal.assert_called_once_with('Derivados')
        self.assertEqual(self.estado['data_extracted'], {'Muestra': 'Suero'})
        self.assertEqual(self.estado['examen_activo'], 'A')
        self.assertTrue(self.estado['conflictos_pendientes'])
        self.env['_cerrar_examenes_por_x']()
        self.assertFalse(self.gestor(solo_examenes=True))
        self.assertFalse(self.gestor())
        self.modal.assert_called_once()
        self.discrepancias.assert_not_called()

    def test_confirma_antes_de_abrir_lista(self):
        self.abrir('Derivados')
        self.estado['cambio_pendiente'] = {'tipo': 'examenes'}
        self.assertFalse(self.gestor(solo_examenes=True))
        self.modal.assert_not_called()
        self.gestor()
        self.confirmacion.assert_called_once()
        self.modal.assert_not_called()
        self.estado.pop('cambio_pendiente')
        self.assertTrue(self.gestor(solo_examenes=True))
        self.modal.assert_called_once()

    def test_respeta_solicitud_explicita_discrepancias(self):
        self.abrir('Derivados')
        self.estado['_solicitud_abrir_discrepancias'] = True
        self.assertFalse(self.gestor(solo_examenes=True))
        self.assertTrue(self.estado['_solicitud_abrir_discrepancias'])
        self.gestor()
        self.discrepancias.assert_called_once()
        self.modal.assert_not_called()

    def test_no_abrir_area_distinta(self):
        self.abrir('Bioquímica')
        self.assertFalse(self.gestor(solo_examenes=True))
        self.modal.assert_not_called()

    def test_callback_y_orden_en_aplicacion(self):
        botones = [n for n in ast.walk(ARBOL) if isinstance(n, ast.Call)
                   and any(k.arg == 'key' and isinstance(k.value, ast.Constant)
                           and k.value.value == 'btn_abrir_admin_examenes' for k in n.keywords)]
        self.assertEqual(len(botones), 1)
        callback = next(k.value for k in botones[0].keywords if k.arg == 'on_click')
        self.assertEqual(callback.id, 'solicitar_apertura_examenes')
        self.assertLess(CODIGO.index('_dialogo_examenes_anticipado = ejecutar_gestor_dialogos'),
                        CODIGO.index('# --- SIDEBAR ---'))
        self.assertIn('if not _dialogo_examenes_anticipado:\n    ejecutar_gestor_dialogos()', CODIGO)


class CacheExcel(unittest.TestCase):
    def setUp(self):
        self.st = SimpleNamespace(session_state={})
        self.env = dict(st=self.st, copy=copy)
        cargar({'_calculo_excel_sesion'}, self.env)
        self.cache = self.env['_calculo_excel_sesion']
        self.funcion = Mock(side_effect=lambda libro, seleccion: libro + str(seleccion).encode())

    def test_mismos_datos_no_reprocesa_y_ediciones_invalidan(self):
        seleccion = {'Muestra': True}
        a = self.cache('consolidacion', self.funcion, b'libro', seleccion)
        b = self.cache('consolidacion', self.funcion, b'libro', dict(seleccion))
        self.assertEqual(a, b)
        self.funcion.assert_called_once()
        seleccion['Muestra'] = False
        self.assertNotEqual(a, self.cache('consolidacion', self.funcion, b'libro', seleccion))
        self.cache('consolidacion', self.funcion, b'nuevo', seleccion)
        self.assertEqual(self.funcion.call_count, 3)
        self.assertEqual(len(self.st.session_state['_cache_calculos_excel_revision']), 1)

    def test_sesion_independiente_y_no_cachear_errores(self):
        self.cache('consolidacion', self.funcion, b'libro', {})
        self.st.session_state = {}
        self.cache('consolidacion', self.funcion, b'libro', {})
        self.assertEqual(self.funcion.call_count, 2)
        mal = Mock(side_effect=ValueError('libro incorrecto'))
        for _ in range(2):
            with self.assertRaises(ValueError):
                self.cache('validacion', mal, b'invalido')
        self.assertEqual(mal.call_count, 2)
        self.assertNotIn('validacion', self.st.session_state['_cache_calculos_excel_revision'])


if __name__ == '__main__':
    unittest.main()
