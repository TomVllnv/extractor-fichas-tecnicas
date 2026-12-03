"""Regresión: dos campos antes manuales se extraen solo en el área Derivados.

Las pruebas usan otros exámenes y otros valores, nunca valores clínicos
predefinidos del código de producción.
"""
from __future__ import annotations

import ast
import io
from datetime import datetime
from pathlib import Path
import sys
import types
import unittest
from zoneinfo import ZoneInfo

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import derivados_adaptativo as adapt
import derivados_estructurado as estr
import derivados_extraccion as de
import derivados_perfiles as perfiles
import fuentes_documentales as fd
import instructivos_institucionales as inst
import procedencia_campos as pc

CAMPOS = ('Procesamiento de muestras', 'Valor crítico')
HOSPITAL = 'Hospital Clínico de la Universidad de Chile'


def _funcion_app(nombre, ambiente):
    arbol = ast.parse((ROOT / 'app.py').read_text(encoding='utf8'))
    candidatos = [n for n in arbol.body if isinstance(n, ast.FunctionDef) and n.name == nombre]
    assert len(candidatos) == 1
    exec(compile(ast.fix_missing_locations(ast.Module(body=candidatos, type_ignores=[])),
                 str(ROOT / 'app.py'), 'exec'), ambiente)
    return ambiente[nombre]


class CamposDerivados(unittest.TestCase):
    def test_perfil_institucional_etiquetas_explicitas_y_vinetas(self):
        texto = '''Hospital Clínico Universidad de Chile
ESTUDIO SIN REGLAS POR EXAMEN
PROCESAMIENTO DE MUESTRAS
• Centrifugar la muestra a 1800 g durante 10 minutos.
• Separar el plasma y guardar en alícuotas.
VALORES CRÍTICOS
• Inferior a 2,5 unidades o superior a 8,5 unidades: informar al médico.
VALORES DE REFERENCIA
Entre 3,5 y 5,5 unidades.
MÉTODO DE PROCESAMIENTO
Inmunoensayo de quimioluminiscencia.
'''
        datos, seleccion = adapt.extraer(texto, None, 'OTRO EXAMEN LIS', laboratorio=HOSPITAL)
        self.assertEqual(seleccion.estado, 'coincidencia')
        self.assertEqual(datos['Procesamiento de muestras'],
                         '• Centrifugar la muestra a 1800 g durante 10 minutos.\n• Separar el plasma y guardar en alícuotas.')
        self.assertIn('Inferior a 2,5', datos['Valor crítico'])
        self.assertIn('Entre 3,5', datos['Valores de referencia'])
        self.assertIn('Inmunoensayo', datos['Método de procesamiento'])
        self.assertNotIn('Inmunoensayo', datos['Procesamiento de muestras'])
        self.assertNotIn('Entre 3,5', datos['Valor crítico'])

    def test_instructivo_con_procesamiento_general_pero_sin_criticos(self):
        texto = '''INSTRUCTIVO
• Tras la recepción, centrifugar la muestra de suero durante 7 minutos.
• Recolectar sangre en tubo seco.
MÉTODO DE PROCESAMIENTO
Inmunoensayo.
VALORES DE REFERENCIA
Rango normal de 3 a 8 mg/dL.
'''
        datos = inst.extraer_instructivo(texto)
        self.assertIn('centrifugar', datos['Procesamiento de muestras'])
        self.assertIn('Muestra requerida y recipiente', datos)
        self.assertEqual(datos['Método de procesamiento'], 'Inmunoensayo.')
        self.assertNotIn('Valor crítico', datos)

    def test_ficha_etiqueta_valor_independiente_del_examen(self):
        texto = ('Nombre del examen: PRUEBA DE CONTROL\n'
                 'Procesamiento de muestras: Separar el suero tras centrifugar.\n'
                 'Valor crítico: Mayor a 88 unidades.\n'
                 'Valores de referencia: Hasta 70 unidades.\n'
                 'Método de procesamiento: Técnica automatizada.\n')
        datos = estr.extraer_ficha_derivados(texto)
        self.assertEqual(datos['Procesamiento de muestras'], 'Separar el suero tras centrifugar.')
        self.assertEqual(datos['Valor crítico'], 'Mayor a 88 unidades.')
        self.assertEqual(datos['Valores de referencia'], 'Hasta 70 unidades.')
        self.assertEqual(datos['Método de procesamiento'], 'Técnica automatizada.')
        self.assertNotIn('Recepción de muestras', datos)

    def test_bk_no_bloquea_dos_etiquetas_cuando_existen(self):
        perfil = next(p for p in perfiles.perfiles() if p['id']=='barnafi_krause_ficha')
        texto = ('Procesamiento de muestras: Separar suero del tubo.\n'
                 'Valor crítico: 90 U/L.\n')
        datos = perfiles.extraer_perfil(perfil, texto)
        self.assertEqual(datos['Procesamiento de muestras'], 'Separar suero del tubo.')
        self.assertEqual(datos['Valor crítico'], '90 U/L.')

    def test_carteras_no_aportan_campos_reservados(self):
        self.assertTrue(fd.permite_propuesta_pdf('Valor crítico', es_derivados=True))
        self.assertTrue(fd.permite_propuesta_pdf('Procesamiento de muestras', es_derivados=True))
        self.assertFalse(fd.permite_propuesta_pdf('Valor crítico', es_derivados=False))
        self.assertFalse(fd.permite_propuesta_pdf('Recepción de muestras', es_derivados=True))
        self.assertTrue(fd.permite_propuesta_pdf('Recepción de muestras',
                                                es_derivados=True, instructivo_validado=True))
        self.assertIn('Valor crítico', fd.CAMPOS_MANUAL)

    def test_procedencia_pdf_es_unica_y_no_se_inventa(self):
        for campo, valor in [('Procesamiento de muestras','• Centrifugar durante 8 min.'),
                             ('Valor crítico','Mayor de 55 mg/L.')]:
            with self.subTest(campo=campo):
                kwargs=dict(es_derivados=True, es_escaneado=True,
                            campos_pdf={campo: valor})
                fuentes, aplicada = pc.procedencia_campo(campo, valor, **kwargs)
                self.assertEqual(fuentes, [pc.PDF_ESCANEADO, pc.MANUAL])
                self.assertEqual(aplicada, pc.PDF_ESCANEADO)
                _, aplicada = pc.procedencia_campo(campo, valor+' modificado', **kwargs)
                self.assertIsNone(aplicada)
                _, aplicada = pc.procedencia_campo(campo, valor,
                    campos_editados={campo}, **kwargs)
                self.assertEqual(aplicada, pc.MANUAL)
                fuentes, aplicada = pc.procedencia_campo(campo, valor,
                    es_derivados=False, es_escaneado=True, campos_pdf={campo:valor})
                self.assertEqual(fuentes,[pc.MANUAL])
                self.assertIsNone(aplicada)

    def test_proceso_real_de_ficha_en_derivados_y_otros(self):
        """Extrae process() completo sin importar Streamlit ni tocar una BD."""
        aliases_derivados = dict(de.FIELD_ALIASES_DERIVADOS)
        aliases_otras = dict(aliases_derivados)
        aliases_otras['Código'] = ['test']  # asegura que no se clasifique Derivados

        def normalizar(x):
            return str(x or '').casefold().strip()
        def hoja(wb, examen):
            return wb.active
        def aplicar(ws, data):
            for r in range(1, ws.max_row+1):
                nombre=ws.cell(r,1).value
                if nombre in data:
                    ws.cell(r,2).value=str(data[nombre])
            return len(data)
        ambiente = {
            'FIELD_ALIASES_DERIVADOS': aliases_derivados,
            'FIELD_ALIASES_BASE': aliases_otras,
            'fd': fd,
            'nombre_examen_valido': lambda x: (True,''),
            'quitar_citas_superindices':lambda x: x,
            'es_alias_hematologia':lambda x: False,
            'es_alias_bioquimica':lambda x: False,
            'norm':normalizar, 'ZoneInfo':ZoneInfo, 'datetime':datetime,
            'load_workbook':load_workbook, 'io':io, 'Alignment':Alignment,
            'buscar_hoja_por_examen':hoja,
            'normalizar_etiquetas_ficha': lambda ws: None,
            'apply_to_sheet':aplicar,
            'limpiar_valor_excel': lambda texto, examen: str(texto),
            'ajustar_ancho_columnas':lambda ws: None,
            'ajustar_alto_fila_con_listas':lambda ws,r: None,
            'mp':types.SimpleNamespace(es_manual_de_procedimiento_textual=lambda x: False),
        }
        procesar=_funcion_app('process', ambiente)
        def plantilla():
            wb=Workbook()
            wb.active.title='PRUEBA'
            for i, campo in enumerate(aliases_derivados,1):
                wb.active.cell(i,1,campo)
            mem=io.BytesIO(); wb.save(mem); return mem.getvalue()
        pdf={
            'Procesamiento de muestras':'• Separar el plasma mediante centrifugación.',
            'Valor crítico':'Superior a 58 U/mL.',
        }
        for aliases, se_espera in ((aliases_derivados,True),(aliases_otras,False)):
            with self.subTest(derivados=se_espera):
                out,datos,*_=procesar(b'', 'uno.pdf',plantilla(),
                    nombre_examen='PRUEBA', field_aliases=aliases,
                    datos_pdf_preextraidos=(pdf,'Lectura OCR','Óptico'),
                    manual_procedimiento=True)
                hoja=load_workbook(io.BytesIO(out)).active
                celdas={hoja.cell(i,1).value: hoja.cell(i,2).value
                        for i in range(1, hoja.max_row+1)}
                for campo in CAMPOS:
                    self.assertEqual(campo in datos,se_espera)
                    self.assertEqual(celdas[campo] if se_espera else None,
                                     pdf[campo] if se_espera else None)

    def test_dos_documentos_distintos_crean_discrepancia_no_mezcla(self):
        import manuales_procedimiento as mp
        import equipamientos as eq
        texto1='''Hospital Clínico Universidad de Chile
EXAMEN: PANEL X
PROCESAMIENTO DE MUESTRAS
• Centrifugar por 5 minutos.
VALOR CRÍTICO
• Mayor a 90 U/L.
'''
        texto2='''Hospital Clínico Universidad de Chile
EXAMEN: PANEL X
PROCESAMIENTO DE MUESTRAS
• Centrifugar por 7 minutos.
VALOR CRÍTICO
• Mayor a 110 U/L.
'''
        textos={'a.pdf':texto1,'b.pdf':texto2}
        ambiente={
            'FIELD_ALIASES_DERIVADOS':de.FIELD_ALIASES_DERIVADOS,
            'extract_pdf_text':lambda contenido,nombre,*a,**kw: (textos[nombre],'OCR'),
            'es_alias_hematologia':lambda x:False,
            'dad':adapt, 'st':types.SimpleNamespace(session_state={'laboratorio_activo':HOSPITAL}),
            'laboratorio_para_extraccion':lambda: HOSPITAL,
            'mp':mp, 'fd':fd, 'eq':eq,
            'norm':lambda x:' '.join(str(x).casefold().split()),
        }
        consolidar=_funcion_app('consolidar_documentos_pdf', ambiente)
        datos,fuentes,conflictos,texto,metodos=consolidar(
            [('a.pdf',b'a'),('b.pdf',b'b')], de.FIELD_ALIASES_DERIVADOS,
            'PANEL X', manual_procedimiento=True)
        for campo in CAMPOS:
            self.assertEqual(fuentes[campo], 'a.pdf')
            self.assertIn(campo, conflictos)
            self.assertEqual(len(conflictos[campo]),2)
            self.assertEqual([e[0] for e in conflictos[campo]],['a.pdf','b.pdf'])
        self.assertEqual(datos['Valor crítico'],'• Mayor a 90 U/L.')
        self.assertNotIn('110',datos['Valor crítico'])


if __name__ == '__main__':
    unittest.main()
