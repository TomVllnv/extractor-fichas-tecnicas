"""Regresión realista: los valores de referencia no deben quedar horizontales.

El PDF que el usuario está probando no se encuentra adjunto; estos ejemplos
cubren las rutas responsables del fallo en distintas áreas.
"""
from __future__ import annotations

import io
import re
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
import hematologia_extraccion as hem
import fuentes_documentales as fd
from test_derivados_procesamiento_criticos import _funcion_app


class ReferenciasTabularesVerticales(unittest.TestCase):
    def test_caso_redlab_aplanado_imagen_usuario(self):
        # Transcripción de la captura: tres tablas discontinuas, sin barras
        # verticales ni separadores, concatenadas por la lectura del PDF.
        entrada = (
            'Edad Niña (ng/ml) 1 mes a 1 año 0.79 – 16.71 '
            '1 año a 13 años 0.13 – 2.28 '
            'Mujer (ng/ml) Fase folicular 0.13 – 1.05 '
            'Fase lútea 0.27 – 2.41 Fase ovulatoria 0.13 – 1.46 '
            'Post menopausa 0.13 – 0.91 Hombre (ng/ml) 0.29 – 2.06'
        )
        esperado = (
            'Edad: 1 mes a 1 año\nNiña (ng/ml): 0.79 – 16.71\n\n'
            'Edad: 1 año a 13 años\nNiña (ng/ml): 0.13 – 2.28\n\n'
            'Mujer (ng/ml)\nFase folicular: 0.13 – 1.05\n'
            'Fase lútea: 0.27 – 2.41\n'
            'Fase ovulatoria: 0.13 – 1.46\n'
            'Post menopausa: 0.13 – 0.91\n\n'
            'Hombre (ng/ml): 0.29 – 2.06'
        )
        salida = fmt.campos_verticales({'Valores de referencia': entrada})['Valores de referencia']
        self.assertEqual(salida, esperado)
        self.assertTrue(fmt.es_referencia_estructurada(salida))
        self.assertEqual(fmt.referencias_verticales(salida), salida)

    def test_caso_redlab_salto_texto_dentro_intervalo(self):
        entrada = (
            'Edad Niña (ng/ml) 1 mes a 1 año 0.79 – 16.71 '
            '1 año a 13 años 0.13 – 2.28 '
            'Mujer (ng/ml) Fase folicular 0.13 – 1.05 '
            'Fase lútea 0.27 –\n2.41 Fase ovulatoria 0.13 – 1.46 '
            'Post menopausa 0.13 – 0.91 Hombre (ng/ml) 0.29 – 2.06'
        )
        salida = fmt.referencias_verticales(entrada)
        self.assertEqual(salida.count(':'), 9)
        self.assertIn('Fase lútea: 0.27 – 2.41', salida)
        self.assertNotIn('Redlab', salida)

    def test_intervalos_aplanados_grupos_generales_sin_edades(self):
        entrada = 'Mujeres 10 – 20 Hombres 15 – 25'
        self.assertEqual(fmt.referencias_verticales(entrada),
                         'Mujeres: 10 – 20\n\nHombres: 15 – 25')

    def test_no_reescribir_prosa_con_numeros(self):
        for entrada in (
            'Se incluyeron niñas 1 – 4 y mujeres 4 – 6 de distintas edades.',
            'Mujer (ng/ml) Fase folicular 0.13 – 1.05 Es importante consultar al médico.',
            'Mujer (ng/ml) 0.13 – 1.05 PCR 0.27 – 2.41',
        ):
            self.assertEqual(fmt.referencias_verticales(entrada), entrada)
        # Una sola pareja bien identificada sigue la regla anterior.
        self.assertEqual(fmt.referencias_verticales('Niña (ng/ml) 0.13 – 1.05'),
                         'Niña (ng/ml): 0.13 – 1.05')

    def test_caso_redlab_exportacion_excel_y_altura_compacta(self):
        entrada = ('Edad Niña (ng/ml) 1 mes a 1 año 0.79 – 16.71 '
                   '1 año a 13 años 0.13 – 2.28 '
                   'Mujer (ng/ml) Fase folicular 0.13 – 1.05 '
                   'Fase lútea 0.27 – 2.41 Fase ovulatoria 0.13 – 1.46 '
                   'Post menopausa 0.13 – 0.91 Hombre (ng/ml) 0.29 – 2.06')
        salida = fmt.campos_verticales({'Valores de referencia': entrada})['Valores de referencia']
        wb = Workbook()
        ws = wb.active
        ws['A1'] = salida
        ws['A1'].alignment = Alignment(wrap_text=True)
        mem = io.BytesIO()
        wb.save(mem)
        almacenado = load_workbook(io.BytesIO(mem.getvalue())).active['A1'].value
        self.assertEqual(almacenado, salida)
        codigo = (ROOT/'app.py').read_text(encoding='utf-8')
        self.assertIn("grid_options['rowHeight'] = 42", codigo)
        self.assertIn('wrapText=False', codigo)

    def test_caso_redlab_procesamiento_y_exportacion_reales(self):
        # Camino completo usado por la aplicación: propuesta -> normalizador
        # transversal -> escritura de la ficha XLSX.
        entrada = (
            'Edad Niña (ng/ml) 1 mes a 1 año 0.79 – 16.71 '
            '1 año a 13 años 0.13 – 2.28 '
            'Mujer (ng/ml) Fase folicular 0.13 – 1.05 '
            'Fase lútea 0.27 – 2.41 Fase ovulatoria 0.13 – 1.46 '
            'Post menopausa 0.13 – 0.91 Hombre (ng/ml) 0.29 – 2.06'
        )
        aliases = {'Valores de referencia': ['Valores de referencia']}
        wb = Workbook()
        wb.active.title = 'PRUEBA'
        wb.active['A1'] = 'Valores de referencia'
        origen = io.BytesIO(); wb.save(origen)
        ambiente = {
            'FIELD_ALIASES_BASE': aliases,
            'FIELD_ALIASES_DERIVADOS': aliases,
            'fd': fd, 'nombre_examen_valido': lambda x: (True, ''),
            'quitar_citas_superindices': lambda s: s,
            'es_alias_hematologia': lambda _: False,
            'es_alias_bioquimica': lambda _: False,
            'norm': lambda s: str(s or '').lower().strip(),
            'ZoneInfo': ZoneInfo, 'datetime': datetime, 'load_workbook': load_workbook,
            'io': io, 'Alignment': Alignment,
            'buscar_hoja_por_examen': lambda w, nombre: w.active,
            'normalizar_etiquetas_ficha': lambda _: None,
            'apply_to_sheet': lambda w, d: [setattr(w.cell(i, 2), 'value', d[c])
                                            for i, c in enumerate(aliases, 1) if c in d],
            'limpiar_valor_excel': lambda s, examen=None: s,
            'ajustar_ancho_columnas': lambda _: None,
            'ajustar_alto_fila_con_listas': lambda w, r: None,
            'extraer_solo_valor_referencia': lambda s: s.splitlines()[0],
        }
        process = _funcion_app('process', ambiente)
        xlsx, datos, *_ = process(
            b'', '', origen.getvalue(), nombre_examen='PRUEBA',
            field_aliases=aliases,
            datos_sobrescribir={'Valores de referencia': entrada},
            datos_pdf_preextraidos=({}, '', 'Sin PDF'))
        salida = datos['Valores de referencia']
        self.assertIn('Edad: 1 mes a 1 año\nNiña (ng/ml): 0.79 – 16.71', salida)
        self.assertIn('Fase lútea: 0.27 – 2.41', salida)
        self.assertIn('Hombre (ng/ml): 0.29 – 2.06', salida)
        self.assertNotIn('Redlab', salida)
        self.assertEqual(load_workbook(io.BytesIO(xlsx)).active['B1'].value, salida)

    def test_intervalos_sin_etiquetas_desde_matriz(self):
        original = '30–400 µg/L | 15–200 µg/L'
        self.assertEqual(fmt.campos_verticales({'Valores de referencia': original})['Valores de referencia'],
                         '30–400 µg/L\n15–200 µg/L')

    def test_poblaciones_presentes_en_el_documento(self):
        original = 'Hombres 30–400 µg/L | Mujeres 15–200 µg/L'
        esperado = 'Hombres: 30–400 µg/L\nMujeres: 15–200 µg/L'
        self.assertEqual(fmt.campos_verticales({'Valores de referencia': original})['Valores de referencia'], esperado)
        self.assertTrue(fmt.es_referencia_estructurada(esperado))
        self.assertEqual(fmt.referencias_verticales(esperado), esperado)

    def test_edades_dentro_de_etiquetas_no_se_confunden_con_resultados(self):
        original = 'Adultos (20–60 años) 30–400 ng/mL | Pediátricos 25–300 ng/mL'
        self.assertEqual(fmt.referencias_verticales(original),
                         'Adultos (20–60 años): 30–400 ng/mL\nPediátricos: 25–300 ng/mL')

    def test_formato_previo_dos_puntos_y_tabla_original(self):
        original = 'Grupo | Inferior | Superior\nAdultos | 4,0 | 11,0\nNiños | 5,0 | 15,0'
        esperado = 'Grupo: Adultos\nInferior: 4,0\nSuperior: 11,0\n\nGrupo: Niños\nInferior: 5,0\nSuperior: 15,0'
        self.assertEqual(fmt.campos_verticales({'Valores de referencia': original})['Valores de referencia'], esperado)

    def test_encabezados_y_medidas_en_lineas_separadas(self):
        original = 'Hombres\n30–400 µg/L\nMujeres\n15–200 µg/L'
        self.assertEqual(fmt.referencias_verticales(original),
                         'Hombres: 30–400 µg/L\nMujeres: 15–200 µg/L')

    def test_columnas_alineadas_con_espacios_sin_barras(self):
        texto = ('Grupo    Inferior    Superior\n'
                 'Adultos    4,0    11,0\n'
                 'Niños    5,0    15,0')
        esperado = ('Grupo: Adultos\nInferior: 4,0\nSuperior: 11,0\n\n'
                    'Grupo: Niños\nInferior: 5,0\nSuperior: 15,0')
        self.assertEqual(fmt.campos_verticales({'Valores de referencia': texto})
                         ['Valores de referencia'], esperado)

    def test_no_transformar_prosa_o_tecnicas_en_tabla(self):
        for valor in ('PCR | ELISA', 'Se recomienda PCR | ELISA',
                      'Hb < 8 g/dL | Hto < 24 %',
                      'En condiciones de emergencia, informar al médico.'):
            # Los valores sin etiquetas del tipo Hb/Hto deben conservarse tal
            # como se leyeron, salvo que sepamos que eran tabla de referencias.
            if valor.startswith('Hb <'):
                self.assertEqual(fmt.valor_vertical(valor), valor)
                continue
            self.assertEqual(fmt.referencias_verticales(valor), valor)
        self.assertEqual(fmt.campos_verticales({'Método de procesamiento': 'PCR | ELISA'})
                         ['Método de procesamiento'], 'PCR | ELISA')

    def test_normalizador_extrae_columnas_en_campo_de_otras_areas(self):
        aliases = {'Valores de referencia':['Valores de referencia'],
                   'Método de procesamiento':['Método de procesamiento']}
        ambiente = {
            'fmt': fmt, 're': re,
            'FIELD_ALIASES_BASE': aliases,
            'norm': lambda s: str(s or '').lower().strip(' :'),
            'SECCIONES_DOCUMENTO_MAESTRAS': [],
            'es_linea_basura_o_encabezado': lambda s, exam=None: False,
            'clean_value': lambda s: s.strip(' :'),
            'limpiar_valor_excel': lambda s, examen=None: s,
            'es_alias_hematologia': lambda _: False,
            'es_alias_bioquimica': lambda _: False,
            'extraer_solo_valor_referencia': lambda s: s.splitlines()[0],
        }
        parse = _funcion_app('parse_labeled_text', ambiente)
        datos = parse('Valores de referencia\nHombres 30–400 µg/L | Mujeres 15–200 µg/L\n', aliases, 'Prueba LIS')
        self.assertEqual(datos['Valores de referencia'], 'Hombres: 30–400 µg/L\nMujeres: 15–200 µg/L')

    def test_incorporacion_institucional_y_excel_conservan_saltos(self):
        aliases = {'Valores de referencia': ['Valores de referencia'],
                   'Información clínica': ['Información clínica']}
        wb = Workbook(); ws = wb.active; ws.title = 'PRUEBA'
        for r, campo in enumerate(aliases, 1): ws.cell(r, 1).value = campo
        contenido = io.BytesIO(); wb.save(contenido)
        contexto = {
            'FIELD_ALIASES_BASE': aliases, 'FIELD_ALIASES_DERIVADOS': {'Otro campo': ['Otro']},
            'fd': fd, 'nombre_examen_valido': lambda x: (True, ''),
            'quitar_citas_superindices': lambda s: s,
            'es_alias_hematologia': lambda _: False,
            'es_alias_bioquimica': lambda _: False,
            'norm': lambda s: str(s or '').lower().strip(),
            'ZoneInfo': ZoneInfo, 'datetime': datetime, 'load_workbook': load_workbook,
            'io': io, 'Alignment': Alignment,
            'buscar_hoja_por_examen': lambda w, nombre: w.active,
            'normalizar_etiquetas_ficha': lambda _: None,
            'apply_to_sheet': lambda w, d: [setattr(w.cell(i, 2), 'value', d[c])
                                            for i, c in enumerate(aliases, 1) if c in d],
            'limpiar_valor_excel': lambda s, exam=None: s,
            'ajustar_ancho_columnas': lambda _: None,
            'ajustar_alto_fila_con_listas': lambda w, r: None,
            'extraer_solo_valor_referencia': lambda s: s.splitlines()[0],
        }
        process = _funcion_app('process', contexto)
        result, datos, *_ = process(b'', '', contenido.getvalue(), nombre_examen='PRUEBA',
                                    field_aliases=aliases,
                                    datos_sobrescribir={'Valores de referencia':'30–400 µg/L | 15–200 µg/L'},
                                    datos_pdf_preextraidos=({}, '', 'Sin PDF'))
        self.assertEqual(datos['Valores de referencia'], '30–400 µg/L\n15–200 µg/L')
        guardado = load_workbook(io.BytesIO(result)).active
        self.assertEqual(guardado['B1'].value, datos['Valores de referencia'])

    def test_filas_agrupadas_de_hematologia_son_multilineales(self):
        codigo = (ROOT/'hematologia_extraccion.py').read_text(encoding='utf-8')
        self.assertIn('return "\\n".join(valores)', codigo)

    def test_filas_compactas_y_editor_sin_cambios(self):
        codigo = (ROOT/'app.py').read_text(encoding='utf-8')
        self.assertIn("grid_options['rowHeight'] = 42", codigo)
        self.assertIn('wrapText=False', codigo)
        self.assertIn('autoHeight=False', codigo)
        self.assertIn('texto.readOnly = esAnterior', codigo)


if __name__ == '__main__':
    unittest.main()
