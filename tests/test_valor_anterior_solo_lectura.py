"""El valor anterior solo se consulta; la propuesta se edita en el mismo visor."""
from pathlib import Path
import ast
import re
import unittest

APP = (Path(__file__).resolve().parents[1] / 'app.py').read_text(encoding='utf-8')


class VisorUnificado(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ast.parse(APP)
        busqueda = re.search(
            r"grid_options\['onCellDoubleClicked'\] = JsCode\(\"\"\"(.*?)\"\"\"\)",
            APP, re.S)
        assert busqueda, 'No existe el manejador de doble clic'
        cls.bloque = busqueda.group(1)

    def test_un_dialogo_con_dos_modos(self):
        for fragmento in (
            "params.data['Actualizar'] === false", "params.data['Valor anterior']",
            "params.data['Información extraída']", "documentoModal.createElement('dialog')",
            "documentoModal.createElement('textarea')", "texto.value = contenido",
            "texto.readOnly = esAnterior", "dialogo.showModal()",
            "dialogo.addEventListener('close'", "if (!esAnterior)",
            "Guardar cambios", "Cancelar", "Solo lectura",
            "sigip-lectura-valor-anterior", "sigip-edicion-campo",
        ):
            with self.subTest(fragmento=fragmento):
                self.assertIn(fragmento, self.bloque)

    def test_valor_antiguo_no_tiene_ruta_de_escritura(self):
        self.assertIn("if (!esAnterior) {", self.bloque)
        self.assertIn("params.node.data['Actualizar'] === false", self.bloque)
        self.assertIn("params.node.setDataValue('Información extraída', nuevoValor)", self.bloque)
        self.assertNotIn('innerHTML', self.bloque)
        self.assertNotIn("setDataValue('Valor anterior'", self.bloque)

    def test_editor_antiguo_sustituido_y_altura_compacta(self):
        inicio = APP.index('gb.configure_column(\n                "Información extraída",')
        fin = APP.index('gb.configure_column("Valor anterior"', inicio)
        bloque = APP[inicio:fin]
        self.assertIn('editable=False', bloque)
        self.assertNotIn('agLargeTextCellEditor', bloque)
        self.assertNotIn('cellEditorPopup=True', bloque)
        self.assertIn('autoHeight=False', bloque)
        self.assertIn('wrapText=False', bloque)
        self.assertIn("'textOverflow': 'ellipsis'", bloque)
        self.assertIn("grid_options['rowHeight'] = 42", APP)
        self.assertIn("grid_options['onCellValueChanged']", APP)

    def test_deshacer_y_suprimir_siguen_actualizando_propuesta(self):
        match = re.search(r"grid_options\['onCellKeyDown'\] = JsCode\(\"\"\"(.*?)\"\"\"\)", APP, re.S)
        self.assertIsNotNone(match)
        bloque = match.group(1)
        self.assertIn('__fichasUndoTecla', bloque)
        self.assertIn("tecla !== 'Delete' && tecla !== 'Backspace'", bloque)
        self.assertIn("params.data['Actualizar'] === false", bloque)
        self.assertIn("params.node.setDataValue('Información extraída', '')", bloque)


if __name__ == '__main__':
    unittest.main()
