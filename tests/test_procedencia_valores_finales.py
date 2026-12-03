"""Verifica el rastreo de fuentes tras la limpieza y la revisión del encargado."""
import ast
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import procedencia_campos as pc


def _limpiadores_desde_app():
    """Carga únicamente funciones puras: importar app iniciaría Streamlit/SQLite."""
    arbol = ast.parse((ROOT / 'app.py').read_text(encoding='utf-8'))
    nombres = ('quitar_citas_superindices', '_propuestas_comparables_procedencia')
    funciones = [x for x in arbol.body if isinstance(x, ast.FunctionDef) and x.name in nombres]
    ambiente = {'re': re}
    exec(compile(ast.fix_missing_locations(ast.Module(body=funciones, type_ignores=[])),
                 str(ROOT / 'app.py'), 'exec'), ambiente)
    return ambiente['_propuestas_comparables_procedencia']


class ProcedenciaFinal(unittest.TestCase):
    def setUp(self):
        self.limpiar = _limpiadores_desde_app()

    def test_preparacion_escaneada_tras_retirar_cita(self):
        bruto = 'Se requiere preparación antes de la muestra[12].'
        actual = self.limpiar({'Preparación del paciente': bruto})['Preparación del paciente']
        self.assertNotEqual(actual, bruto)
        fuentes, utilizada = pc.procedencia_campo(
            'Preparación del paciente', actual, es_escaneado=True,
            campos_pdf=self.limpiar({'Preparación del paciente': bruto}))
        self.assertIn(pc.PDF_ESCANEADO, fuentes)
        self.assertEqual(utilizada, pc.PDF_ESCANEADO)

    def test_procedimiento_normas_tras_limpieza_y_espacios(self):
        bruto = 'Tomar muestra con técnica estéril[18].\n  Entregar de inmediato.'
        actual = self.limpiar({'Procedimiento de toma de muestras': bruto})['Procedimiento de toma de muestras']
        _, utilizada = pc.procedencia_campo(
            'Procedimiento de toma de muestras', actual.replace('\n', '  '),
            origen_documental='Normas Generales de Toma de Muestras',
            valores_documentales=self.limpiar({'Procedimiento de toma de muestras': bruto}),
            campos_pdf={'Procedimiento de toma de muestras': 'Otro procedimiento'},
            es_escaneado=True)
        self.assertEqual(utilizada, 'Normas Generales de Toma de Muestras')

    def test_eleccion_acreditacion_diferente_a_prioritaria(self):
        campo = 'Procedimiento de toma de muestras'
        fuentes, utilizada = pc.procedencia_campo(
            campo, 'Se realiza en ayuno.',
            origen_documental='Normas Generales de Toma de Muestras',
            valores_documentales={campo: 'Tomar en un tubo estéril'},
            campos_pdf={campo: 'Tomar y transportar en frío'},
            es_escaneado=True,
            fuentes_resueltas={campo: {
                'fuente': 'Cartera de Acreditación', 'valor': 'Se realiza en ayuno.'}})
        self.assertIn('Cartera de acreditación', fuentes)
        self.assertEqual(utilizada, 'Cartera de acreditación')

    def test_eleccion_pdf_sobre_normas_tiene_fuente_unica(self):
        campo = 'Preparación del paciente'
        fuentes, utilizada = pc.procedencia_campo(
            campo, 'Ayuno de 8 horas',
            origen_documental='Normas Generales de Toma de Muestras',
            valores_documentales={campo: 'No requiere ayuno'},
            campos_pdf={campo: 'Ayuno de 8 horas'}, es_escaneado=True,
            fuentes_resueltas={campo: {'fuente': 'pdf', 'valor': 'Ayuno de 8 horas',
                                      'archivo': 'documento.pdf'}})
        self.assertEqual(utilizada, pc.PDF_ESCANEADO)
        self.assertNotEqual(utilizada, 'Normas Generales de Toma de Muestras')

    def test_no_atribuir_fuente_si_el_encargado_edito(self):
        campo = 'Procedimiento de toma de muestras'
        _, utilizada = pc.procedencia_campo(
            campo, 'Texto corregido', campos_pdf={campo: 'Texto corregido'},
            campos_editados={campo}, es_escaneado=True,
            fuentes_resueltas={campo: {'fuente': 'pdf', 'valor': 'Texto corregido'}})
        self.assertIsNone(utilizada)

    def test_no_atribuir_fuente_con_valor_diferente(self):
        campo = 'Preparación del paciente'
        _, utilizada = pc.procedencia_campo(
            campo, 'Ayuno de 8 horas',
            campos_pdf={campo: 'Ayuno de 4 horas'}, es_escaneado=True,
            fuentes_resueltas={campo: {'fuente': 'pdf', 'valor': 'Ayuno de 6 horas'}})
        self.assertIsNone(utilizada)

    def test_no_confundir_cambios_de_numero_ni_negacion(self):
        campo = 'Procedimiento de toma de muestras'
        for propuesta in ('Tomar 8 ml de sangre', 'No tomar 5 ml de sangre'):
            with self.subTest(propuesta=propuesta):
                _, utilizada = pc.procedencia_campo(
                    campo, 'Tomar 5 ml de sangre',
                    campos_pdf={campo: propuesta}, es_escaneado=True)
                self.assertIsNone(utilizada)

    def test_no_atribuir_valor_heredado_sin_propuesta(self):
        _, utilizada = pc.procedencia_campo(
            'Procedimiento de toma de muestras', 'Texto antiguo',
            es_escaneado=True, campos_pdf={}, valores_documentales={})
        self.assertIsNone(utilizada)

    def test_codigo_documentado_no_pierde_procedencia(self):
        # Conservar el comportamiento previo: Código prefiere la cartera si
        # existe y coincide; en otro caso permite el documento que lo aporta.
        _, utilizada = pc.procedencia_campo(
            'Código', '304003', es_escaneado=True,
            campos_pdf={'Código': '304003'},
            campos_cartera={'Código': '304003'})
        self.assertEqual(utilizada, pc.CRS)

    def test_integracion_resoluciones_y_limpieza(self):
        texto = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertIn('"procedencia_resuelta_campos"', texto)
        self.assertIn('fuentes_resueltas=st.session_state.get(', texto)
        self.assertIn('propuestas_pdf_panel = _propuestas_comparables_procedencia(', texto)
        self.assertIn('propuestas_documentales_panel = _propuestas_comparables_procedencia(', texto)
        self.assertIn('fuentes_resueltas[campo_resuelto]', texto)
        self.assertNotIn('Utilizar ambas fuentes', texto)


if __name__ == '__main__':
    unittest.main()
