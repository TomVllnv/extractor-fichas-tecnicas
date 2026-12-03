"""Reconocimiento literal, sin depender del laboratorio o nombre LIS."""
from pathlib import Path
import sys
import unittest
import fitz
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import derivados_adaptativo as adapt
import derivados_estructurado as estr
from derivados_extraccion import FIELD_ALIASES_DERIVADOS

CLINICA = 'Descripción clínica documentada para esta prestación.'

def pdf_ficha():
    with fitz.open() as doc:
        p=doc.new_page()
        p.insert_text((40,40),'Hospital del Salvador')
        p.insert_text((40,60),'Ficha técnica')
        p.insert_text((40,80),'Nombre del examen: PRUEBA DOCUMENTAL')
        filas=[('Información clínica', CLINICA),('Tipo de muestra','Suero'),
               ('Método de procesamiento','Técnica documentada'),('Plazo de entrega','Tres días hábiles')]
        for i,(k,v) in enumerate(filas):
            y=110+i*32
            p.draw_rect(fitz.Rect(35,y,160,y+32))
            p.draw_rect(fitz.Rect(160,y,550,y+32))
            p.insert_text((40,y+19),k,fontsize=9)
            p.insert_text((165,y+19),v,fontsize=9)
        return doc.tobytes()

class InformacionClinica(unittest.TestCase):
    def test_alias_literal(self):
        self.assertIn('información clínica', FIELD_ALIASES_DERIVADOS['Información clínica'])

    def test_tabla_digital_columna_estrecha(self):
        b=pdf_ficha()
        with fitz.open(stream=b,filetype='pdf') as d:
            texto=d[0].get_text()
        self.assertEqual(estr.extraer_ficha_derivados(texto,b)['Información clínica'],CLINICA)
        datos,s=adapt.extraer(texto,b,'OTRO NOMBRE LIS',laboratorio='Hospital del Salvador')
        self.assertEqual(s.estado,'coincidencia')
        self.assertEqual(datos['Información clínica'],CLINICA)

    def test_ocr_etiqueta_en_linea_continua(self):
        for sep in (' ', ': ', '\n', ' | '):
            texto='Nombre del examen: PRUEBA\nInformación clínica'+sep+CLINICA+'\nTipo de muestra: Suero\nMétodo de procesamiento: Técnica documentada\nPlazo de entrega: Tres días hábiles'
            datos,s=adapt.extraer(texto,None,'OTRO LIS',laboratorio='Hospital del Salvador')
            self.assertEqual(s.estado,'coincidencia')
            self.assertEqual(datos['Información clínica'], CLINICA)

    def test_tabla_multi_solo_fila_seleccionada(self):
        datos=adapt._campos_tabla(['nombre del examen','informacion clinica','tipo de muestra'],[['PRUEBA',CLINICA,'Suero']])
        self.assertEqual(datos['Información clínica'],CLINICA)

    def test_no_inventar_si_falta(self):
        self.assertNotIn('Información clínica',estr.extraer_ficha_derivados('Tipo de muestra: Suero\nMétodo: Técnica documentada'))


class CamposDocumentalesGenerales(unittest.TestCase):
    """Cinco campos en formatos distintos, sin depender del nombre de prestación."""
    esperados = {
        'Método de procesamiento': 'QUIMIOLUMINISCENCIA',
        'Información clínica': 'Utilidad diagnóstica documentada.',
        'Valores de referencia': 'Adultos\n18 a 40 años: 1 - 5 U/L\nMayores de 40 años: 2 - 6 U/L',
        'Valor crítico': 'NO APLICA',
        'Condiciones de envío al Laboratorio': 'Mantener refrigerada.',
    }

    @staticmethod
    def pdf_columnas():
        with fitz.open() as doc:
            p = doc.new_page()
            p.insert_text((35,40), 'Redlab Laboratorio Clínico')
            p.insert_text((35,60), 'ENSAYO DOCUMENTAL')
            p.insert_text((35,100), 'Técnica utilizada:')
            p.insert_text((170,100), 'QUIMIOLUMINISCENCIA')
            p.insert_text((35,140), 'Información')
            p.insert_text((35,152), 'clínica:')
            p.insert_text((170,140), 'Utilidad diagnóstica documentada.')
            p.insert_text((35,185), 'Valores de referencia:')
            p.insert_text((170,185), 'Adultos')
            p.insert_text((170,200), '18 a 40 años: 1 - 5 U/L')
            p = doc.new_page()
            p.insert_text((35,40), 'Redlab Laboratorio Clínico')
            p.insert_text((170,75), 'Mayores de 40 años: 2 - 6 U/L')
            p.insert_text((35,120), 'Valor de alerta:')
            p.insert_text((170,120), 'NO APLICA')
            p.insert_text((35,160), 'Condiciones de envío')
            p.insert_text((35,172), 'al laboratorio:')
            p.insert_text((170,160), 'Mantener refrigerada.')
            return doc.tobytes()

    def test_pdf_columnas_estrechas_y_continuacion(self):
        b = self.pdf_columnas()
        with fitz.open(stream=b,filetype='pdf') as doc:
            texto='\n'.join(p.get_text() for p in doc)
        for lab, lis in [('Redlab','ENSAYO DOCUMENTAL'), ('Redlab','NOMBRE LIS DIFERENTE'),
                         ('Otro laboratorio','ENSAYO DOCUMENTAL')]:
            datos,s = adapt.extraer(texto,b,lis,laboratorio=lab)
            self.assertEqual(s.estado,'coincidencia')
            self.assertEqual(s.paginas,(1,2))
            for campo, esperado in self.esperados.items():
                self.assertEqual(datos[campo],esperado,campo)

    def test_lectura_textual_con_alias_saltos_y_resultados_en_mayusculas(self):
        texto = ('Redlab Laboratorio Clínico\nESTUDIO DOCUMENTAL\n'
                 'Método de análisis\nQUIMIOLUMINISCENCIA\n'
                 'Información\nclínica: Utilidad diagnóstica documentada.\n'
                 'Intervalos biológicos de referencia:\nAdultos\n18 a 40 años: 1 - 5 U/L\n'
                 'Redlab Laboratorio Clínico\nMayores de 40 años: 2 - 6 U/L\n'
                 'Valores de pánico:\nNO APLICA\n'
                 'Requisitos de transporte: Mantener refrigerada.\n')
        datos,s=adapt.extraer(texto,None,'EXAMEN ELEGIDO',laboratorio='Redlab')
        self.assertEqual(s.estado,'coincidencia')
        for campo, esperado in self.esperados.items():
            self.assertEqual(datos[campo],esperado,campo)

    def test_rangos_cualitativos_y_critico_explicito_sin_unidades(self):
        datos=estr.extraer_ficha_derivados('Valores de referencia:\n'
                    'Negativo: < 1\nPositivo: ≥ 1\nValor crítico: 9\n'
                    'Metodología: Técnica documentada.\n')
        self.assertEqual(datos['Valores de referencia'],'Negativo: < 1\nPositivo: ≥ 1')
        self.assertEqual(datos['Valor crítico'],'9')
        self.assertTrue(estr.son_valores_distintos('Valor crítico','9','10'))
        self.assertNotIn('Valor crítico',estr.extraer_ficha_derivados('Valores de referencia: 1 - 3'))

    def test_tabla_horizontal_solo_fila_asignada(self):
        titulos=['examen','valor de referencia','valor critico','utilidad diagnostica',
                 'tecnica utilizada','condiciones de envio de muestras']
        valores=['Prueba','1 - 3','NO APLICA','Utilidad documentada.','Método B','Refrigerar.']
        datos=adapt._campos_tabla(titulos,[valores])
        self.assertEqual(datos,{'Valores de referencia':'1 - 3','Valor crítico':'NO APLICA',
                                'Información clínica':'Utilidad documentada.',
                                'Método de procesamiento':'Método B',
                                'Condiciones de envío al Laboratorio':'Refrigerar.'})

    def test_lectura_parcial_complementa_sin_arrastrar_encabezados(self):
        from unittest.mock import patch
        texto=('Técnica utilizada: Técnica A\n'
               'Valores de referencia: Normal\nValor crítico: NO APLICA\n'
               'Información clínica: Indicación documentada.\n'
               'Condiciones de transporte:\nTemperatura: 2 a 8 °C\nEmbalaje: Triple embalaje\n'
               'Documentos requeridos: Formulario administrativo.\n')
        # Reproduce un detector geométrico que solo reconoce una fila.
        with patch.object(estr,'_filas_geometricas',return_value=[('tecnica utilizada','Técnica A')]), \
             patch.object(estr,'_filas_rotuladas_pdf',return_value=[]), \
             patch.object(estr,'_filas_columnas_pdf',return_value=[]), \
             patch.object(estr,'_campos_en_celdas',return_value={}):
            datos=estr.extraer_ficha_derivados(texto,b'PDF simulado')
        self.assertEqual(datos['Método de procesamiento'],'Técnica A')
        self.assertEqual(datos['Valores de referencia'],'Normal')
        self.assertEqual(datos['Valor crítico'],'NO APLICA')
        self.assertEqual(datos['Información clínica'],'Indicación documentada.')
        self.assertEqual(datos['Condiciones de envío al Laboratorio'],'Temperatura: 2 a 8 °C\nEmbalaje: Triple embalaje')
        self.assertNotIn('Formulario',str(datos))

    def test_no_incorporar_paginas_excluidas(self):
        b=self.pdf_columnas()
        with fitz.open(stream=b,filetype='pdf') as doc:
            t=doc[0].get_text()
        datos,s=adapt.extraer(t,b,'ENSAYO DOCUMENTAL',paginas_permitidas=(1,1),laboratorio='Redlab')
        self.assertEqual(s.paginas,(1,))
        self.assertNotIn('Mayores',datos.get('Valores de referencia',''))
        self.assertNotIn('Valor crítico',datos)
        self.assertNotIn('Condiciones de envío al Laboratorio',datos)

    def test_varias_prestaciones_no_mezclan_campos(self):
        t=('PRUEBA ALFA\nTipo de muestra: Suero\nMétodo utilizado: Método A\n'
           'Valores de referencia: 1 - 2\nInformación clínica: Utilidad A.\n'
           'PRUEBA BETA\nTipo de muestra: Plasma\nMétodo utilizado: Método B\n'
           'Valores de referencia: 3 - 4\nInformación clínica: Utilidad B.\n')
        a,_=adapt.extraer(t,None,'PRUEBA ALFA',laboratorio='Redlab')
        self.assertEqual(a['Valores de referencia'],'1 - 2')
        self.assertEqual(a['Información clínica'],'Utilidad A.')
        b,_=adapt.extraer(t,None,'PRUEBA BETA',laboratorio='Redlab')
        self.assertEqual(b['Método de procesamiento'],'Método B')
        c,s=adapt.extraer(t,None,'OTRO EXAMEN',laboratorio='Redlab')
        self.assertFalse(c)
        self.assertNotEqual(s.estado,'coincidencia')

    def test_conservacion_de_cinco_campos_excel_y_procedencia(self):
        import io
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Alignment
        import formato_tablas as fmt
        import procedencia_campos as pc
        from test_derivados_procesamiento_criticos import _funcion_app
        b=self.pdf_columnas()
        with fitz.open(stream=b,filetype='pdf') as d:
            t='\n'.join(p.get_text() for p in d)
        datos,_=adapt.extraer(t,b,'ENSAYO DOCUMENTAL',laboratorio='Redlab')
        datos=fmt.campos_verticales(datos)
        wb=Workbook()
        for i,campo in enumerate(self.esperados,1):
            wb.active.cell(i,1,campo)
        aplicar=_funcion_app('apply_to_sheet',{'norm':lambda s:str(s).strip().casefold(),'Alignment':Alignment})
        aplicar(wb.active,datos)
        buf=io.BytesIO();wb.save(buf)
        valores=dict(load_workbook(io.BytesIO(buf.getvalue())).active.values)
        for campo, esperado in self.esperados.items():
            self.assertEqual(valores[campo],esperado,campo)
            _,fuente=pc.procedencia_campo(campo,esperado,campos_pdf=datos,es_derivados=True)
            self.assertEqual(fuente,pc.PDF_TECNICO,campo)

    def test_ocr_visual_entrelaza_etiqueta_partida_y_columna_derecha(self):
        # Texto reconocido con Tesseract de la reproducción escaneada de dos páginas.
        t=('Redlab Laboratorio Clínico\nENSAYO DOCUMENTAL\n\n'
           'Técnica utilizada:             QUIMIOLUMINISCENCIA\n'
           'Información                     Utilidad diagnóstica documentada.\nclínica:\n\n'
           'Valores de referencia:       Adultos\n\n18a40años: 1 - 5 U/L\n'
           'Redlab Laboratorio Clínico\n\nMayores de 40 años: 2 - 6 U/L\n\n'
           'Valor de alerta:             NO APLICA\n\n'
           'Condiciones de envío       Mantener refrigerada.\nal laboratorio:')
        datos,s=adapt.extraer(t,None,'ENSAYO DOCUMENTAL',laboratorio='Redlab')
        self.assertEqual(s.estado,'coincidencia')
        for campo, esperado in self.esperados.items():
            self.assertEqual(datos[campo],esperado,campo)
