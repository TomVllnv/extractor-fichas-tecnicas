"""Regresión transversal: tablas legibles sin expandir AG Grid ni modificar datos antiguos."""
from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import formato_tablas as fmt
import fuentes_documentales as fd
from test_derivados_procesamiento_criticos import _funcion_app


class SaltosTablasTransversales(unittest.TestCase):
    def test_pares_sin_espacios_alrededor_de_barras(self):
        for original in ('Muestra: Suero|Ambiente: 72 hrs|Ciclos: 2',
                         'Muestra: Suero |Ambiente: 72 hrs| Ciclos: 2'):
            self.assertEqual(fmt.valor_vertical(original),
                             'Muestra: Suero\nAmbiente: 72 hrs\nCiclos: 2')

    def test_separadores_semicolon_y_tabulacion_con_etiquetas(self):
        self.assertEqual(fmt.valor_vertical('Grupo: Adulto; Inferior: 4,0; Superior: 11,0'),
                         'Grupo: Adulto\nInferior: 4,0\nSuperior: 11,0')
        self.assertEqual(fmt.valor_vertical('Muestra: Suero\tTubo: Seco\tVolumen: 3 mL'),
                         'Muestra: Suero\nTubo: Seco\nVolumen: 3 mL')

    def test_filas_tabulares_de_otro_campo_con_celdas_vacias(self):
        original = ('Grupo | Límite inferior | Límite superior\n'
                    'Adultos | 4,0 | 11,0\n'
                    'Niños | | 15,0')
        esperado = ('Grupo: Adultos\nLímite inferior: 4,0\nLímite superior: 11,0\n\n'
                    'Grupo: Niños\nLímite superior: 15,0')
        self.assertEqual(fmt.valor_vertical(original), esperado)

    def test_pares_etiquetados_en_multiples_lineas_no_se_tratan_como_cabecera(self):
        original = 'Muestra: Suero|Tubo: Seco\nMuestra: Plasma|Tubo: Citrato'
        self.assertEqual(fmt.valor_vertical(original),
                         'Muestra: Suero\nTubo: Seco\nMuestra: Plasma\nTubo: Citrato')

    def test_formato_idempotente_y_no_tabulares_inmutables(self):
        for text in ('PCR | ELISA', 'En caso A: 1; si no, observar al paciente.',
                     'Hb < 8 g/dL | Hto < 24 %',
                     '• Preparar el tubo\n• Trasladar sin hielo',
                     'Grupo: A\nMínimo: 4\nMáximo: 10'):
            self.assertEqual(fmt.valor_vertical(text), text)
        valor = 'Condición: Suero|Temperatura: 2–8 °C'
        self.assertEqual(fmt.valor_vertical(fmt.valor_vertical(valor)), fmt.valor_vertical(valor))

    def test_se_aplica_a_todo_campo_tabular_no_a_identificadores(self):
        origen = 'Muestra: Suero|Refrigerada: 72 hrs'
        datos = {campo: origen for campo in (
            'Procedimiento de toma de muestras', 'Recepción de muestras',
            'Estabilidad de la muestra', 'Valores de referencia',
            'Condiciones de envío al Laboratorio', 'Procesamiento de muestras',
            'Información clínica', 'Valor crítico', 'Otros campos futuros')}
        datos['Referencias'] = 'Instituto: Autor | Editorial: Santiago'
        datos['Nombre LIS'] = 'Panel A | Panel B'
        formato = fmt.campos_verticales(datos)
        for campo in datos:
            if campo in {'Referencias', 'Nombre LIS'}:
                self.assertEqual(formato[campo], datos[campo])
            else:
                self.assertEqual(formato[campo], 'Muestra: Suero\nRefrigerada: 72 hrs')

    def test_combinar_fuentes_institucionales_final_y_exportar_excel(self):
        # Ejecutar process real con datos institucionales simulados, sin servidor
        # ni base de datos; lo importante es que el formato se aplique DESPUÉS
        # de la combinación de fuentes y ANTES de escribir el Excel.
        from openpyxl import Workbook
        campos = {
            'Muestra requerida y recipiente': ['Muestra requerida'],
            'Valores de referencia': ['Valores de referencia'],
            'Información clínica': ['Información clínica'],
        }
        ambiente = {
            'FIELD_ALIASES_BASE': campos, 'FIELD_ALIASES_DERIVADOS': {'Derivados':['D']},
            'fd':fd, 'nombre_examen_valido':lambda x:(True,''),
            'quitar_citas_superindices':lambda x:x,
            'es_alias_hematologia':lambda x:False,
            'es_alias_bioquimica':lambda x:False,
            'norm':lambda x: str(x or '').casefold().strip(),
            'ZoneInfo':ZoneInfo, 'datetime':datetime, 'load_workbook':load_workbook,
            'io':io,'Alignment':Alignment,
            'buscar_hoja_por_examen':lambda wb,x: wb.active,
            'normalizar_etiquetas_ficha':lambda ws:None,
            'apply_to_sheet':lambda ws,d:[setattr(ws.cell(i,2),'value',d[c])
                for i,c in enumerate(campos,1) if c in d],
            'limpiar_valor_excel':lambda x,y:x,
            'ajustar_ancho_columnas':lambda ws:None,
            'ajustar_alto_fila_con_listas':lambda ws,r:None,
        }
        process = _funcion_app('process', ambiente)
        wb = Workbook(); wb.active.title='PRUEBA'
        for i,c in enumerate(campos,1): wb.active.cell(i,1,c)
        buff=io.BytesIO(); wb.save(buff)
        institucional = {
            'Muestra requerida y recipiente':'Muestra: Sueroo Plasma|Recipiente: Tubo seco',
            'Valores de referencia':'Grupo | Inferior | Superior\nAdultos | 4,0 | 11,0',
            'Información clínica':'El médico debe revisar los resultados.'
        }
        result, datos, *_ = process(
            b'', '', buff.getvalue(), nombre_examen='PRUEBA',
            field_aliases=campos, datos_sobrescribir=institucional,
            datos_pdf_preextraidos=({},'', 'Sin PDF'))
        self.assertEqual(datos['Muestra requerida y recipiente'],
                         'Muestra: Suero o Plasma\nRecipiente: Tubo seco')
        self.assertEqual(datos['Valores de referencia'],
                         'Grupo: Adultos\nInferior: 4,0\nSuperior: 11,0')
        self.assertEqual(datos['Información clínica'], institucional['Información clínica'])
        guardado=load_workbook(io.BytesIO(result)).active
        self.assertEqual(guardado['B1'].value,datos['Muestra requerida y recipiente'])
        self.assertEqual(guardado['B2'].value,datos['Valores de referencia'])

    def test_tabla_aggrid_permanece_compacta_y_visor_tiene_texto_completo(self):
        app = (ROOT/'app.py').read_text(encoding='utf-8')
        self.assertIn("grid_options['rowHeight'] = 42", app)
        self.assertIn('wrapText=False', app)
        self.assertIn('autoHeight=False', app)
        self.assertIn("'textOverflow': 'ellipsis'", app)
        self.assertIn('texto.value = contenido', app)
        self.assertIn('texto.readOnly = esAnterior', app)
        self.assertIn("params.data['Actualizar'] === false", app)
        self.assertIn('data = fmt.campos_verticales(data)',app)
        self.assertIn('valores_doc = fmt.campos_verticales(valores_doc)',app)


if __name__=='__main__':
    unittest.main()
