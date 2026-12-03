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



    def test_redlab_referencias_continuan_en_segunda_pagina(self):
        import fitz
        import derivados_adaptativo as adapt
        import derivados_estructurado as estr
        mujer_1 = ['7 – 9 años: < 0.90 ng/ml', '10 – 11 años: <3.30 ng/ml',
                   '12 – 13 años: 0.40 – 3.40 ng/ml']
        mujer_2 = ['14 – 15 años: 0.70 – 4.30 ng/ml',
                   '16 – 19 años: 0.90 – 4.10 ng/ml',
                   '20 – 39 años: 0.50 – 4.30 ng/ml', '>40 años: 0.30 – 2.70 ng/ml']
        hombre = ['7 – 9 años: < 0.80 ng/ml', '10 – 11 años: <1.30 ng/ml',
                  '12 – 13 años: <1.60 ng/ml', '14 – 15 años: 0.40 – 2.90 ng/ml',
                  '16 – 19 años: 1.10 – 3.10 ng/ml', '20 – 39 años: 0.90 – 2.90 ng/ml',
                  '>40 años: 0.80 – 2.20ng/ml']
        esperado = '\n'.join(['Mujer', *mujer_1, *mujer_2, '', 'Hombre', *hombre])
        p1 = ['ANDROSTENEDIONA', 'CODIGO EXAMEN: 0303003',
              'TIEMPO DE RESPUESTA: 48 horas', 'TIPO DE MUESTRA: Suero',
              'VALOR DE REFERENCIA:', 'Mujer', *mujer_1]
        p2 = ['REDLAB', 'LABORATORIO CLÍNICO', *mujer_2, 'Hombre', *hombre,
              'VALOR CRÍTICO: NO APLICA']
        texto = '\n'.join(p1 + p2)
        with fitz.open() as doc:
            for lineas in (p1, p2):
                pag = doc.new_page()
                pag.insert_font(fontname='RefTest', fontbuffer=fitz.Font('helv').buffer)
                for i, linea in enumerate(lineas):
                    pag.insert_text((60, 70+i*18), linea, fontname='RefTest', fontsize=11)
            pdf = doc.tobytes()
        # Reproduce la salida textual del OCR y el lector digital real.
        for bruto, archivo in ((texto, None), (texto, pdf)):
            with self.subTest(digital=bool(archivo)):
                datos, sel = adapt.extraer(bruto, archivo, 'ANDROSTENEDIONA', laboratorio='Redlab')
                self.assertEqual(sel.estado, 'coincidencia')
                if archivo:
                    self.assertEqual(sel.paginas, (1, 2))
                valor = fmt.campos_verticales(datos)['Valores de referencia']
                self.assertEqual(valor, esperado)
                self.assertEqual(datos['Valor crítico'], 'NO APLICA')
                self.assertTrue(fmt.es_referencia_estructurada(valor))
                self.assertNotIn('REDLAB', valor)
                wb = Workbook()
                wb.active['A1'] = 'Valores de referencia'
                apply = _funcion_app('apply_to_sheet', {'norm': lambda s: str(s).casefold().strip(), 'Alignment': Alignment})
                apply(wb.active, {'Valores de referencia': valor})
                buf = io.BytesIO(); wb.save(buf)
                self.assertEqual(load_workbook(io.BytesIO(buf.getvalue())).active['B1'].value, esperado)
        # No recuperar páginas que el encargado haya excluido.
        datos, sel = adapt.extraer('\n'.join(p1), pdf, 'ANDROSTENEDIONA', paginas_permitidas=(1,1), laboratorio='Redlab')
        self.assertEqual(sel.paginas, (1,))
        self.assertEqual(datos['Valores de referencia'], '\n'.join(['Mujer', *mujer_1]))

    def test_referencias_multilinea_no_incorpora_campo_siguiente(self):
        import derivados_estructurado as estr
        texto = ('Valores de referencia:\nAdultos\n18 – 40 años: 1 – 2 U/L\n'
                 'Mayores: 2 – 4 U/L\nTIEMPO DE TRANSPORTE: 48 horas\n'
                 'Valor crítico: 12 U/L')
        datos = estr.extraer_ficha_derivados(texto)
        self.assertEqual(datos['Valores de referencia'], 'Adultos\n18 – 40 años: 1 – 2 U/L\nMayores: 2 – 4 U/L')
        self.assertEqual(datos['Valor crítico'], '12 U/L')

    def test_pendiente_visual_solo_derivados_y_estados_originales(self):
        codigo = (ROOT/'app.py').read_text(encoding='utf-8')
        self.assertIn("'mostrarPendienteDerivados': area_res == \"Derivados\"", codigo)
        self.assertIn("if (anterior && !texto) return derivados ? pendiente : 'Sin valor anterior';", codigo)
        self.assertIn("const pendiente = confirmacionInterna ? 'Por confirmar' : 'Pendiente de confirmación con centro derivador';", codigo)
        campos_internos = re.search(r'const confirmacionInterna = \[([^\]]+)\]\.includes\(campo\);', codigo)
        self.assertIsNotNone(campos_internos)
        self.assertEqual(set(re.findall(r"'([^']+)'", campos_internos.group(1))), {
            'Código', 'Nombre LIS', 'Laboratorio de procesamiento', 'Referencias',
            'Actualizado por', 'Fecha actualización', 'Autorizado por',
        })
        self.assertIn("if (derivados && !anterior && (!texto || /^(nan|none|null)$/i.test(texto)))", codigo)
        self.assertIn("? 'Valor anterior' : 'Sin valor anterior';", codigo)
        self.assertNotIn("node.data['Estado'] = 'Pendiente'", codigo)
        self.assertNotIn("params.data['Estado'] = 'Pendiente'", codigo)
        self.assertNotIn('state = "Pendiente"', codigo)
        self.assertIn("grid_options['rowHeight'] = 42", codigo)
        self.assertIn("texto.readOnly = esAnterior", codigo)


class ConfirmacionDerivadosExcel(unittest.TestCase):
    def setUp(self):
        import copy
        import pandas as pd
        from derivados_extraccion import FIELD_ALIASES_DERIVADOS
        self.campos = list(FIELD_ALIASES_DERIVADOS)
        self.internos = {'Código', 'Nombre LIS', 'Laboratorio de procesamiento',
                         'Referencias', 'Actualizado por', 'Fecha actualización', 'Autorizado por'}
        self.mensaje = 'Pendiente de confirmación con centro derivador'
        ambiente = dict(io=io, re=re, copy=copy, pd=pd, load_workbook=load_workbook,
                        Alignment=Alignment, get_field_aliases=lambda area: FIELD_ALIASES_DERIVADOS)
        for nombre in ('norm', 'buscar_hoja_por_examen', 'campo_marcado_para_actualizar',
                       'ajustar_ancho_columnas', 'ajustar_alto_fila_con_listas'):
            _funcion_app(nombre, ambiente)
        self.consolidar = _funcion_app('respetar_campos_no_seleccionados', ambiente)

    def libro(self, valores):
        wb = Workbook()
        wb.active.title = 'PRUEBA'
        for fila, campo in enumerate(self.campos, 1):
            wb.active.cell(fila, 1, campo)
            if campo in valores:
                wb.active.cell(fila, 2, valores[campo])
        otra = wb.create_sheet('OTRO')
        otra['A1'] = 'Información clínica'
        otra['B1'] = 'Valor de otro examen'
        mem = io.BytesIO(); wb.save(mem)
        return mem.getvalue()

    def valores(self, contenido):
        wb = load_workbook(io.BytesIO(contenido))
        self.assertEqual(wb['OTRO']['B1'].value, 'Valor de otro examen')
        return dict(wb['PRUEBA'].values)

    def test_solo_campos_documentales_vacios_de_derivados(self):
        origen = self.libro({'Muestra requerida y recipiente': 'Suero', 'Valor crítico': 'NO APLICA'})
        final = self.consolidar(origen, None, 'PRUEBA', {}, area='Derivados')
        datos = self.valores(final)
        for campo in self.campos:
            esperado = {'Muestra requerida y recipiente': 'Suero', 'Valor crítico': 'NO APLICA'}.get(campo)
            if esperado is None and campo not in self.internos:
                esperado = self.mensaje
            self.assertEqual(datos[campo], esperado, campo)
        self.assertIsNone(self.valores(origen)['Información clínica'])
        self.assertEqual(self.consolidar(final, None, 'PRUEBA', {}, area='Derivados'), final)

    def test_aplicar_desmarcado_conserva_valor_anterior_o_vacio(self):
        anterior = self.libro({'Información clínica': 'Valor anterior', 'Código': '123'})
        nuevo = self.libro({'Código': '456'})
        final = self.consolidar(nuevo, anterior, 'PRUEBA', {
            'Información clínica': False, 'Valor crítico': 'false', 'Código': False,
        }, area='Derivados')
        datos = self.valores(final)
        self.assertEqual(datos['Información clínica'], 'Valor anterior')
        self.assertIsNone(datos['Valor crítico'])
        self.assertEqual(datos['Código'], '123')
        self.assertEqual(datos['Procesamiento de muestras'], self.mensaje)

    def test_otras_areas_no_reciben_marcadores(self):
        origen = self.libro({})
        for area in ('Bioquímica', 'Hematología y coagulación', 'Microbiología', 'Hormonas e inmunología', None):
            self.assertEqual(self.consolidar(origen, None, 'PRUEBA', {}, area=area), origen)

    def test_descarga_guardado_y_cola_comparten_consolidacion(self):
        codigo = (ROOT/'app.py').read_text(encoding='utf-8')
        self.assertIn('seleccion_actual,\n                area=area_res,', codigo)
        self.assertIn('excel_para_descarga = _calculo_excel_sesion(\n                        "validacion", validar_excel_para_descarga, excel_con_confirmaciones)', codigo)
        self.assertIn('args=(area_activa, excel_para_descarga, examen_activo)', codigo)
        self.assertIn('"contenido": contenido,', codigo)
        self.assertIn('cf.aplicar_plan_guardado(vista["libro"], solicitud["contenido"], comp,', codigo)
        self.assertIn('st.session_state["result_bytes"] = excel_con_confirmaciones', codigo)

class ResumenConfirmacionActualizacion(unittest.TestCase):
    def setUp(self):
        import cola_fichas as cf
        self.cf = cf
        ambiente = {'re': re}
        self.normalizar = _funcion_app('norm', ambiente)
        self.buscar = _funcion_app('buscar_hoja_por_examen', ambiente)
        self.campos = ('Código', 'Nombre LIS', 'Información clínica', 'Valor crítico',
                       'Método de procesamiento', 'Referencias')
        self.mensaje = 'Pendiente de confirmación con centro derivador'

    def libro(self, fichas):
        wb = Workbook()
        wb.remove(wb.active)
        for titulo, (nombre, datos) in fichas.items():
            ws = wb.create_sheet(titulo)
            for fila, campo in enumerate(self.campos, 1):
                ws.cell(fila, 1, campo + ':')
                ws.cell(fila, 2, nombre if campo == 'Nombre LIS' else datos.get(campo))
            ws.cell(8, 1, 'Nota ajena a la ficha')
            ws.cell(8, 2, datos.get('extra'))
        mem = io.BytesIO()
        wb.save(mem)
        wb.close()
        return mem.getvalue()

    def resumen(self, antes, despues, examenes, campos=None):
        return self.cf.resumen_actualizacion(antes, despues, examenes,
            self.campos if campos is None else campos,
            buscar_hoja=self.buscar, normalizar=self.normalizar)

    def test_examen_individual_no_cuenta_otros_examenes_ni_notas(self):
        antes = self.libro({'A': ('A', {'Código': '1', 'Información clínica': 'Antes'}),
                            'B': ('B', {'Código': '2'})})
        despues = self.libro({'A': ('A', {'Código': '1', 'Información clínica': 'Después',
            'Valor crítico': 'NO APLICA', 'Método de procesamiento': self.mensaje, 'extra': 'Cambio'}),
                              'B': ('B', {'Código': '3', 'Referencias': 'Nueva'})})
        self.assertEqual(self.resumen(antes, despues, ['A']),
            {'examenes': ['A'], 'campos_actualizados': 2, 'campos_pendientes': 2})

    def test_cola_incluye_cambios_de_todos_los_procesados_sin_omitidos(self):
        estado = {'cola_pdf_procesados': ['a.pdf', 'omitido.pdf', 'b.pdf', 'a2.pdf'],
                  'cola_pdf_omitidos': ['omitido.pdf'],
                  'cola_pdf_examenes_actualizados': {'a.pdf':'A', 'omitido.pdf':'C',
                                                     'b.pdf':'B', 'a2.pdf':'A'}}
        antes = self.libro({e: (e, {}) for e in ('A','B','C')})
        despues = self.libro({'A': ('A', {'Código': '01', 'Valor crítico': self.mensaje}),
            'B': ('B', {'Código': '02', 'Método de procesamiento': 'IFI'}),
            'C': ('C', {'Código': '03', 'Información clínica':'No contar'})})
        examenes = self.cf.examenes_para_actualizacion(estado, 'B')
        self.assertEqual(examenes, ['A','B'])
        self.assertEqual(self.resumen(antes, despues, examenes),
                         {'examenes': ['A','B'], 'campos_actualizados': 3, 'campos_pendientes': 7})
        self.assertEqual(self.cf.examenes_para_actualizacion(estado, None, cierre_omision=True), examenes)

    def test_pendientes_no_son_datos_y_cero_es_valido(self):
        antes = self.libro({'A': ('A', {'Código': '1', 'Información clínica': 'Dato anterior',
                                         'Valor crítico': self.mensaje})})
        despues = self.libro({'A': ('A', {'Código': '1', 'Información clínica': None,
            'Valor crítico': 0, 'Método de procesamiento': '  PENDIENTE de confirmación  con centro derivador ',
            'Referencias': 'Por confirmar'})})
        self.assertEqual(self.resumen(antes, despues, ['A']),
                         {'examenes':['A'], 'campos_actualizados':1, 'campos_pendientes':3})
        self.assertEqual(self.resumen(despues, despues, ['A'])['campos_actualizados'], 0)

    def test_hoja_abreviada_y_ficha_nueva(self):
        nombre = 'EXAMEN CON NOMBRE LIS LARGO DE MÁS DE 31 CARACTERES'
        despues = self.libro({'EXAMEN ABREVIADO': (nombre, {'Código': '1'})})
        self.assertEqual(self.resumen(None, despues, [nombre, nombre]),
                         {'examenes': [nombre], 'campos_actualizados': 2, 'campos_pendientes': 4})
        with self.assertRaises(ValueError):
            self.resumen(None, despues, ['NO EXISTE'])

    def test_catalogo_real_de_las_cinco_areas(self):
        from derivados_extraccion import FIELD_ALIASES_DERIVADOS
        from hematologia_extraccion import FIELD_ALIASES_HEMATOLOGIA
        from bioquimica_extraccion import FIELD_ALIASES_BIOQUIMICA
        from microbiologia_extraccion import FIELD_ALIASES_MICROBIOLOGIA
        from hormonas_extraccion import FIELD_ALIASES_HORMONAS
        for campos in (FIELD_ALIASES_DERIVADOS, FIELD_ALIASES_HEMATOLOGIA,
                       FIELD_ALIASES_BIOQUIMICA, FIELD_ALIASES_MICROBIOLOGIA,
                       FIELD_ALIASES_HORMONAS):
            with self.subTest(campos=list(campos)):
                despues = self.libro({'A': ('A', {'Código':'1'})})
                self.assertEqual(self.resumen(None, despues, ['A'], campos),
                    {'examenes':['A'], 'campos_actualizados':2, 'campos_pendientes':len(campos)-2})

    def test_confirmacion_usa_el_excel_definitivo_y_base_vigente(self):
        import ast
        codigo = (ROOT/'app.py').read_text(encoding='utf-8')
        arbol = ast.parse(codigo)
        modal = next(n for n in arbol.body if isinstance(n, ast.FunctionDef)
                     and n.name == '_contenido_confirmar_actualizacion_planilla')
        metricas = [n for n in ast.walk(modal) if isinstance(n, ast.Call)
                    and isinstance(n.func, ast.Attribute) and n.func.attr == 'metric']
        self.assertEqual([next(k.value.value for k in n.keywords if k.arg == 'label')
                          for n in metricas], ['Exámenes a actualizar', 'Campos actualizados', 'Campos pendientes'])
        self.assertTrue(all(not any(k.arg == 'delta' for k in n.keywords) for n in metricas))
        self.assertIn('cf.plan_guardado_fichas(solicitud["base"], solicitud["contenido"], libro,', codigo)
        self.assertIn('libro, vigente = obtener_plantilla_con_revision(area)', codigo)
        self.assertEqual(codigo.count('on_click=solicitar_actualizacion_planilla'), 2)
        self.assertEqual(self.cf.examenes_para_actualizacion({}, 'A'), ['A'])
        self.assertEqual(self.cf.examenes_para_actualizacion({}, 'A', cierre_omision=True), [])

if __name__ == '__main__':
    unittest.main()
