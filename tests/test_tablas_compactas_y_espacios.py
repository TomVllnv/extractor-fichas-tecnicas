"""Regresiones: filas compactas, rótulos en matrices y palabras unidas."""
from __future__ import annotations
import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import derivados_adaptativo as adap
import formato_tablas as tablas
from lenguaje_ocr import separar_uniones_evidentes


class TablaCompactaYContenidoCompleto(unittest.TestCase):
    def test_aggrid_limita_altura_y_usa_elipsis_sin_truncar_valores_originales(self):
        codigo = (ROOT / 'app.py').read_text(encoding='utf-8')
        ast.parse(codigo)
        start = codigo.index('gb.configure_column(\n                "Información extraída",')
        end = codigo.index('gb.configure_column("Valor anterior"', start)
        grid = codigo[start:end]
        self.assertIn('autoHeight=False', grid)
        self.assertIn('wrapText=False', grid)
        self.assertIn("'textOverflow': 'ellipsis'", grid)
        self.assertIn("'whiteSpace': 'nowrap'", grid)
        self.assertNotIn('agLargeTextCellEditor', grid)
        self.assertNotIn('cellEditorPopup=True', grid)
        self.assertIn('editable=False', grid)
        self.assertIn('return valor == null', grid)
        self.assertNotIn('slice(', grid)
        self.assertIn("grid_options['rowHeight'] = 42", codigo)
        self.assertIn("params.data['Valor anterior']", codigo)
        self.assertIn("dialogo.showModal()", codigo)

    def test_matriz_estabilidad_espacios_y_primera_columna(self):
        filas = [
            ['Muestra', 'T° Ambiente (20 ± 5 °C)', 'Refrigerada (2 a 8 °C)',
             'Congelada (-20 ± 2 °C)', 'Ciclosde descongelación'],
            ['Suero', 'SinInformación', '72hrs', '3meses', '2'],
        ]
        esperado = ('Muestra: Suero\nT° Ambiente (20 ± 5 °C): Sin información\n'
                    'Refrigerada (2 a 8 °C): 72 hrs\n'
                    'Congelada (-20 ± 2 °C): 3 meses\n'
                    'Ciclos de descongelación: 2')
        self.assertEqual(adap._matriz_estabilidad(filas), esperado)
        self.assertEqual(tablas.matriz_vertical(filas), esperado)

    def test_otra_tabla_con_primera_columna_identificada(self):
        filas = [['Grupo', 'Mínimo', 'Máximo'],
                 ['Adulto', '4,0', '11,0'], ['Pediátrico', '5,0', '15,0']]
        self.assertEqual(tablas.matriz_vertical(filas),
                         'Grupo: Adulto\nMínimo: 4,0\nMáximo: 11,0\n\n'
                         'Grupo: Pediátrico\nMínimo: 5,0\nMáximo: 15,0')

    def test_celdas_vacias_no_cambian_columnas(self):
        filas = [['Muestra', 'Ambiente', 'Refrigerada', 'Ciclosde descongelación'],
                 ['Suero', '2 horas', '', '2']]
        salida = tablas.matriz_vertical(filas)
        self.assertEqual(salida,
                         'Muestra: Suero\nAmbiente: 2 horas\nCiclos de descongelación: 2')

    def test_no_dividir_plural_valido(self):
        self.assertEqual(separar_uniones_evidentes('Descongelaciones'),
                         'Descongelaciones')
        self.assertEqual(separar_uniones_evidentes('Ciclosde descongelaciones'),
                         'Ciclos de descongelaciones')

    def test_no_inventar_signo_en_temperatura(self):
        filas = [['Muestra', 'Ambiente (20 °C)', 'Congelada (20 ± 2 °C)'],
                 ['Suero', '2 horas', '3 meses']]
        salida = tablas.matriz_vertical(filas)
        self.assertIn('Congelada (20 ± 2 °C): 3 meses', salida)
        self.assertNotIn('(-20', salida)


if __name__ == '__main__':
    unittest.main()
