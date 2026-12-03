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

    def test_aviso_respeta_orden_de_tabla_y_excluye_campos_no_documentales(self):
        from test_derivados_procesamiento_criticos import _funcion_app
        from derivados_extraccion import FIELD_ALIASES_DERIVADOS
        ordenar = _funcion_app('campos_reconocidos_en_orden', {})
        datos = {'Información clínica': 'texto', 'Valor crítico': ' ',
                 'Valores de referencia': 'rango', 'Nombre LIS': 'nombre',
                 'Muestra requerida y recipiente': 'Suero', 'Código': '123',
                 'Referencias': 'ref', 'Rotulación': 'nan', 'otro': 'texto'}
        self.assertEqual(ordenar(datos, FIELD_ALIASES_DERIVADOS),
                         ['Código', 'Muestra requerida y recipiente',
                          'Valores de referencia', 'Información clínica'])
        self.assertEqual(ordenar({}, FIELD_ALIASES_DERIVADOS), [])

    def test_aviso_persistente_se_renderiza_fuera_del_boton_analisis(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        from test_derivados_procesamiento_criticos import _funcion_app
        mensajes = []
        st = SimpleNamespace(container=lambda **kw: nullcontext(), info=mensajes.append)
        mostrar = _funcion_app('mostrar_aviso_campos_reconocidos', {'st': st})
        campos = ('Muestra requerida y recipiente', 'Información clínica')
        mostrar(campos)
        mostrar(campos)  # Rerun sin analizar nuevamente.
        mostrar(())
        self.assertEqual(len(mensajes), 2)
        self.assertEqual(mensajes[0], mensajes[1])
        self.assertIn('**Muestra requerida y recipiente**, **Información clínica**', mensajes[0])
        # La llamada de presentación no debe estar dentro de iniciar_analisis.
        botones = [n for n in ast.walk(ARBOL) if isinstance(n, ast.If)
                   and isinstance(n.test, ast.Name) and n.test.id == 'iniciar_analisis']
        self.assertTrue(botones)
        for bloque in botones:
            self.assertFalse(any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                                 and n.func.id == 'mostrar_aviso_campos_reconocidos'
                                 for n in ast.walk(bloque)))
        self.assertIn('st.session_state["campos_reconocidos_ultimo_analisis"] = tuple(campos_reconocidos)', CODIGO)
        self.assertIn('st.session_state.get("campos_reconocidos_ultimo_analisis", ())', CODIGO)
        self.assertIn('"candidatos_cartera_pendientes", "data_extracted", "campos_reconocidos_ultimo_analisis"', CODIGO)

    def test_tooltip_linea_nueva(self):
        self.assertIn('Análisis Digital: Extracción directa de texto.  \\nAnálisis Óptico: Extracción para documentos escaneados e imágenes.', CODIGO)

if __name__ == '__main__':
    unittest.main()
