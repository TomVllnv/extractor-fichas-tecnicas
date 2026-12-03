import unittest
import sys
from pathlib import Path
import fitz
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import derivados_adaptativo as adapt
import derivados_perfiles as perfiles
import isp_extraccion as isp
import referencias_apa as apa

TEXTO = '''Nombre del trámite
DETERMINACIÓN DE ANTICUERPOS DE PRUEBA
Código
1234567
Descripción
Descripción del examen.
Detalles
Métodos: Técnica documentada.
Tipo de Muestra: Suero
Volumen muestra:
− Pediátrico: 1 mL
− Adulto: 3 mL.
Criterio de aceptación:
• Tubo rotulado con nombre completo del paciente.
• Tubo plástico estéril tapa rosca.
Condiciones de almacenamiento y transporte:
• Almacenamiento: conservar en refrigeración entre 2 y 8 °C.
• Transporte: triple embalaje con unidades refrigerantes.
Criterio de rechazo:
• Muestra sin formulario de solicitud.
• Tubos primarios quebrados o muestra derramada en el
contenedor secundario.
Beneficiarios
Usuarios públicos y privados.
Documentos requeridos
Formulario de envío.
Paso a paso: ¿cómo realizar el trámite?
1. Trámite online disponible.
Preparación de la muestra
Reunir antecedentes administrativos.
Recepción de muestras:
− Lunes a jueves: 08:00 a 17:00 hrs.
− Viernes: 08:00 a 16:00 hrs.
Pago de arancel
Cancelar en caja.
Entrega de la muestra
Sección de Gestión de Muestras del Instituto de Salud Pública de Chile (ISP).
Tiempo realización
10 días hábiles.
Vigencia
De acuerdo con la indicación médica.
Costo
Ver Costo
Versión 02
Fecha de actualización 15/01/2026
'''

class ISP(unittest.TestCase):
    def test_perfil_seleccion_manual_y_campos(self):
        r,s=adapt.extraer(TEXTO,None,'OTRO NOMBRE LIS',laboratorio='ISP')
        self.assertEqual(s.tipo,'instructivo_perfil')
        self.assertEqual(s.estado,'coincidencia')
        self.assertEqual(r['Plazo entrega resultados'],'10 días hábiles.')
        self.assertIn('− Adulto: 3 mL.',r['Muestra requerida y recipiente'])
        self.assertIn('• Tubo plástico',r['Muestra requerida y recipiente'])
        self.assertEqual(r['Criterios de rechazo'].count('•'),2)
        self.assertIn('contenedor secundario.',r['Criterios de rechazo'])
        self.assertIn('Viernes',r['Recepción de muestras'])
        self.assertIn('Formulario de envío.',r['Recepción de muestras'])
        self.assertIn('• Almacenamiento:',r['Estabilidad de la muestra'])
        for campo in ('Valor crítico','Código','Procesamiento de muestras','Preparación del paciente'):
            self.assertNotIn(campo,r)
        self.assertNotIn('Cancelar',str(r))
        self.assertNotIn('Vigencia',str(r))
    def test_perfil_solo_isp(self):
        for lab in ('Redlab','Hospital del Salvador','',None):
            p,_,incomp=perfiles.seleccionar_perfil(lab,TEXTO)
            self.assertFalse(incomp)
            self.assertNotEqual((p or {}).get('id'),'isp_ficha_tramite')
    def test_no_mezclar_prestaciones(self):
        self.assertTrue(isp.varias_prestaciones(TEXTO+'\nNombre del trámite\nOTRA PRUEBA\nCódigo\n9876543'))
        self.assertFalse(isp.varias_prestaciones(TEXTO.replace('DETERMINACIÓN DE ANTICUERPOS DE PRUEBA','DETERMINACIÓN DE ANTICUERPOS\nDE PRUEBA')))
    def test_referencia_isp_datos_visibles(self):
        with fitz.open() as doc:
            doc.new_page(); b=doc.tobytes()
        f=apa.fuente_pdf('archivo.pdf',b,texto_reconocido=TEXTO)
        self.assertEqual(f.autor,'Instituto de Salud Pública de Chile')
        self.assertEqual(f.titulo,'Determinación de anticuerpos de prueba')
        self.assertEqual(f.anio,'2026'); self.assertEqual(f.version,'02')
    def test_cartera_con_titulo_no_duplica_tipo(self):
        f=apa.FuenteBibliografica('cartera','Cartera de prestaciones · Acreditación',tipo='Cartera de acreditación')
        self.assertEqual(apa.referencia_apa_markdown(f),'*Cartera de prestaciones · Acreditación*. (s. f.).')
        self.assertEqual(apa.referencia_apa_html(f),'<em>Cartera de prestaciones · Acreditación</em>. (s. f.).')
        self.assertEqual(apa.referencias_excel_con_cursiva([f]),'Cartera de prestaciones · Acreditación. (s. f.).')

    def test_muestra_rotulo_exacto_y_variantes(self):
        for rotulo in ('Muestra requerida y recipiente','Muestra requerida',
                       'Tipo de muestra','Material biológico','Tipo de espécimen'):
            texto = f'{rotulo}: Plasma en tubo con citrato.\nMétodos: Técnica documentada.'
            r = isp.extraer_ficha_isp(texto)
            self.assertEqual(r['Muestra requerida y recipiente'],f'{rotulo}: Plasma en tubo con citrato.')
            self.assertEqual(r['Método de procesamiento'],'Técnica documentada.')

    def test_rotulos_muestra_partidos_y_sin_separador(self):
        texto = ('Tipo de\nmuestra Suero\nVolumen mínimo de\nmuestra: 2 mL\n'
                 'Tipo de recipiente Tubo estéril.\nCriterio de rechazo:\n'
                 '• Muestra sin formulario.\n• Tubo roto.')
        r = isp.extraer_ficha_isp(texto)
        self.assertEqual(r['Muestra requerida y recipiente'],
                         'Tipo de muestra: Suero\nVolumen mínimo de muestra: 2 mL\nTipo de recipiente: Tubo estéril.')
        self.assertEqual(r['Criterios de rechazo'],'• Muestra sin formulario.\n• Tubo roto.')

    def test_recipient_y_volumen_sin_criterios_de_aceptacion(self):
        texto='Muestra: Orina\nVolumen requerido: 5 mL\nRecipiente: Frasco estéril.'
        self.assertEqual(isp.extraer_ficha_isp(texto)['Muestra requerida y recipiente'],
                         'Muestra: Orina\nVolumen requerido: 5 mL\nRecipiente: Frasco estéril.')
        self.assertNotIn('Muestra requerida y recipiente',isp.extraer_ficha_isp(
            'Criterio de rechazo:\n• Muestra sin formulario.\n• Tubo roto.'))

    def test_propuesta_muestra_tras_proceso_y_procedencia(self):
        import io, re
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from openpyxl import Workbook, load_workbook
        from openpyxl.styles import Alignment
        from test_derivados_procesamiento_criticos import _funcion_app
        import derivados_extraccion as de
        import fuentes_documentales as fd
        import formato_tablas as fmt
        import procedencia_campos as pc
        aliases = de.FIELD_ALIASES_DERIVADOS
        campo='Muestra requerida y recipiente'
        ambiente={'FIELD_ALIASES_DERIVADOS':aliases,'fd':fd,'io':io,'re':re,
                  'datetime':datetime,'ZoneInfo':ZoneInfo,'Alignment':Alignment,
                  'load_workbook':load_workbook,'es_alias_hematologia':lambda a:False,
                  'es_alias_bioquimica':lambda a:False}
        for f in ('norm','nombre_examen_valido','buscar_hoja_por_examen',
                  'nombre_campo_visible','normalizar_etiquetas_ficha','apply_to_sheet',
                  'quitar_citas_superindices','convertir_subindices','es_linea_basura_o_encabezado',
                  'limpiar_valor_excel','ajustar_ancho_columnas','ajustar_alto_fila_con_listas','process'):
            _funcion_app(f,ambiente)
        wb=Workbook(); wb.active.title='PRUEBA LIS'
        for i, c in enumerate(aliases,1): wb.active.cell(i,1,c)
        mem=io.BytesIO(); wb.save(mem)
        texto=TEXTO.replace('Tipo de Muestra: Suero','Muestra requerida: Plasma')
        r,s=adapt.extraer(texto,None,'PRUEBA LIS',laboratorio='ISP')
        r=fmt.campos_verticales(r)
        for optico in (False,True):
            out, datos, *_=ambiente['process'](b'','ficha.pdf',mem.getvalue(),
                nombre_examen='PRUEBA LIS',field_aliases=aliases,
                datos_pdf_preextraidos=(r,texto,'Lectura'),manual_procedimiento=optico)
            self.assertEqual(datos[campo],r[campo])
            celdas=dict(load_workbook(io.BytesIO(out)).active.values)
            self.assertIn('Muestra requerida: Plasma',celdas[campo]); self.assertIn('3 mL',celdas[campo])
            self.assertIn('Tubo plástico',celdas[campo]); self.assertIn('\n',celdas[campo])
            _,fuente=pc.procedencia_campo(campo,datos[campo],campos_pdf=r,
                                         es_derivados=True,es_escaneado=optico)
            self.assertEqual(fuente,pc.PDF_ESCANEADO if optico else pc.PDF_TECNICO)

    def test_tabla_parcial_no_descarta_celda_de_muestra(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        # PDF con una ficha individual y una tabla detectada parcialmente:
        # la capa textual conserva Detalles y la tabla omite esa celda.
        with fitz.open() as doc:
            p = doc.new_page()
            p.insert_text((40, 60), 'Nombre del trámite: PRUEBA DOCUMENTAL', fontsize=10)
            p.insert_text((40, 85), 'Detalles', fontsize=10)
            p.insert_text((160, 105), 'Tipo de muestra: Plasma', fontsize=10)
            p.insert_text((160, 125), 'Volumen muestra: 2 mL', fontsize=10)
            p.insert_text((160, 145), 'Tipo de recipiente: Tubo con citrato.', fontsize=10)
            p.insert_text((40, 185), 'Tiempo realización: 5 días hábiles.', fontsize=10)
            b = doc.tobytes()
            texto = p.get_text('text', sort=True)
        tabla = SimpleNamespace(col_count=2, extract=lambda: [
            ['Nombre del trámite', 'PRUEBA DOCUMENTAL'],
            ['Tiempo realización', '5 días hábiles.']])
        with patch.object(fitz.Page, 'find_tables', return_value=SimpleNamespace(tables=[tabla])):
            datos, seleccion = adapt.extraer(texto, b, 'EXAMEN ACTIVO', laboratorio='ISP')
        self.assertEqual(seleccion.estado, 'coincidencia')
        self.assertEqual(datos['Muestra requerida y recipiente'],
                         'Tipo de muestra: Plasma\nVolumen muestra: 2 mL\nTipo de recipiente: Tubo con citrato.')
        self.assertEqual(datos['Plazo entrega resultados'], '5 días hábiles.')

    def test_alias_institucional_y_perfil_sin_membrete(self):
        for lab in ('Instituto de Salud Pública (ISP)', 'ISP - Instituto de Salud Pública de Chile'):
            datos, seleccion = adapt.extraer(TEXTO, None, 'EXAMEN ACTIVO', laboratorio=lab)
            self.assertEqual(seleccion.tipo, 'instructivo_perfil')
            self.assertIn('Tubo plástico', datos['Muestra requerida y recipiente'])
        # Selección expresa del laboratorio: un documento con pocos rótulos
        # no debe perder el perfil ni exigir coincidencias con su título.
        datos, seleccion = adapt.extraer('Tipo de muestra: Orina\nRecipiente: Frasco estéril.',
                                         None, 'EXAMEN ACTIVO', laboratorio='ISP')
        self.assertEqual(seleccion.tipo, 'instructivo_perfil')
        self.assertEqual(datos['Muestra requerida y recipiente'], 'Tipo de muestra: Orina\nRecipiente: Frasco estéril.')

    def test_ocr_no_se_reemplaza_por_capa_textual_parcial(self):
        with fitz.open() as doc:
            p = doc.new_page()
            p.insert_text((40, 60), 'Nombre del trámite: PRUEBA', fontsize=10)
            b = doc.tobytes()
        datos, seleccion = adapt.extraer(TEXTO, b, 'EXAMEN ACTIVO', laboratorio='ISP')
        self.assertEqual(seleccion.estado, 'coincidencia')
        self.assertIn('− Adulto: 3 mL.', datos['Muestra requerida y recipiente'])

    def test_tabla_no_reincorpora_paginas_excluidas(self):
        with fitz.open() as doc:
            p = doc.new_page()
            p.insert_text((40, 60), 'Nombre del trámite: PRUEBA DOCUMENTAL', fontsize=10)
            p.insert_text((40, 100), 'Tiempo realización: 5 días hábiles.', fontsize=10)
            p2 = doc.new_page()
            p2.insert_text((40, 60), 'Tipo de muestra: Plasma', fontsize=10)
            b = doc.tobytes()
            texto = doc[0].get_text('text')
        datos, seleccion = adapt.extraer(texto, b, 'EXAMEN ACTIVO',
                                         paginas_permitidas=(1, 1), laboratorio='ISP')
        self.assertEqual(seleccion.paginas, (1,))
        self.assertNotIn('Muestra requerida y recipiente', datos)

    def test_muestra_con_encabezados_y_vinetas(self):
        esperado = ('Tipo de muestra: Suero\nVolumen muestra:\n− Pediátrico: 1 mL\n'
                    '− Adulto: 3 mL.\nRecipiente:\n• Tubo plástico estéril tapa rosca.')
        datos, _ = adapt.extraer(TEXTO, None, 'EXAMEN ACTIVO', laboratorio='ISP')
        self.assertEqual(datos['Muestra requerida y recipiente'], esperado)

    def test_muestra_rotulos_repetidos_y_vacios(self):
        texto = ('Tipo de muestra: Suero\nVolumen mínimo: 2 mL\n'
                 'Tipo de muestra: Plasma\nVolumen requerido: 2 mL\nRecipiente:')
        r = isp.extraer_ficha_isp(texto)
        self.assertEqual(r['Muestra requerida y recipiente'],
                         'Tipo de muestra: Suero\nVolumen mínimo: 2 mL\n'
                         'Tipo de muestra: Plasma\nVolumen requerido: 2 mL')
