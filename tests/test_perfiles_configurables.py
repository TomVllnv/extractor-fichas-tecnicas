import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import derivados_perfiles as dp
import derivados_adaptativo as adapt
import isp_extraccion as isp
from test_isp_tramites import TEXTO


class PerfilesConfigurables(unittest.TestCase):
    def test_editar_json_sin_python(self):
        original = copy.deepcopy(next(p for p in dp.perfiles() if p['id'] == 'isp_ficha_tramite'))
        nuevo = copy.deepcopy(original)
        nuevo['id'] = 'laboratorio_prueba'
        nuevo['laboratorios'] = ['Laboratorio de prueba']
        nuevo['etiquetas']['Material para análisis'] = '@muestra'
        texto = TEXTO.replace('Tipo de Muestra: Suero', 'Material para análisis: Plasma')
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'perfiles_derivados.json'
            ruta.write_text(json.dumps({'version': 1, 'perfiles': [original, nuevo]}), encoding='utf-8')
            dp.perfiles.cache_clear()
            try:
                with patch.object(dp, 'Path', return_value=ruta):
                    datos, estado = adapt.extraer(texto, None, 'EXAMEN ACTIVO', laboratorio='Laboratorio de prueba')
                    self.assertEqual(estado.estado, 'coincidencia')
                    self.assertIn('Plasma', datos['Muestra requerida y recipiente'])
                    datos_isp = isp.extraer_ficha_isp(texto)
                    self.assertNotIn('Plasma', datos_isp.get('Muestra requerida y recipiente', ''))
                    otro, _, conflicto = dp.seleccionar_perfil('Redlab', texto)
                    self.assertIsNone(otro)
                    self.assertFalse(conflicto)
            finally:
                dp.perfiles.cache_clear()

    def test_titulo_configurable_para_delimitar_prestaciones(self):
        perfil = copy.deepcopy(next(p for p in dp.perfiles() if p['id'] == 'isp_ficha_tramite'))
        perfil['etiquetas']['Identificación del trámite'] = '@titulo'
        self.assertTrue(isp.varias_prestaciones(
            'Identificación del trámite: EXAMEN UNO\nCódigo: 1\nIdentificación del trámite: EXAMEN DOS\nCódigo: 2', perfil))
        self.assertFalse(isp.varias_prestaciones(
            'Identificación del trámite: EXAMEN UNO\nCódigo: 1', perfil))

    def test_instructivo_encabezado_configurable(self):
        perfil = copy.deepcopy(next(p for p in dp.perfiles() if p['id'] == 'hospital_clinico_uchile_instructivo'))
        perfil['encabezados']['Información clínica'] = ['Finalidad documentada']
        datos = dp.extraer_perfil(perfil, 'Finalidad documentada: Detectar anticuerpos específicos.')
        self.assertEqual(datos['Información clínica'], 'Detectar anticuerpos específicos.')


class IdentidadLaboratorios(unittest.TestCase):
    def setUp(self):
        import sqlite3
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.ruta = Path(self.temporal.name) / 'prueba.db'
        self.con = sqlite3.connect(self.ruta)
        self.addCleanup(self.con.close)
        self.con.execute('CREATE TABLE laboratorios(id INTEGER PRIMARY KEY AUTOINCREMENT, '
                         'nombre TEXT NOT NULL COLLATE NOCASE UNIQUE, activo INTEGER NOT NULL DEFAULT 1)')
        self.con.executemany('INSERT INTO laboratorios(nombre,activo) VALUES(?,?)', [
            ('ISP', 1), ('Redlab', 1), ('Laboratorio Clínico UC CHRISTUS', 1),
            ('Barnafi Krause', 1), ('Hospital Clínico Universidad de Chile', 1), ('Inactivo', 0)])
        dp.migrar_identidad_laboratorios(self.con)
        self.con.commit()

    def test_renombrar_preserva_extraccion_isp_y_persistencia(self):
        import sqlite3
        antes, diagnostico = adapt.extraer(TEXTO, None, 'EXAMEN ACTIVO', laboratorio='ISP')
        self.assertTrue(antes)
        original = dp.registro_laboratorio(self.con, nombre='ISP')
        dp.renombrar_laboratorio(self.con, original[0], 'Institución renombrada')
        self.con.commit()
        with sqlite3.connect(self.ruta) as otra:
            dp.migrar_identidad_laboratorios(otra)
            actual = dp.registro_laboratorio(otra, nombre='Institución renombrada')
            self.assertEqual(actual, (original[0], 'Institución renombrada', 'ISP'))
            despues, estado = adapt.extraer(TEXTO, None, 'EXAMEN ACTIVO', laboratorio=actual[2])
            self.assertEqual(antes, despues)
            self.assertEqual(diagnostico.estado, estado.estado)
            self.assertIsNone(dp.registro_laboratorio(otra, nombre='ISP'))

    def test_redlab_y_cambios_repetidos_no_cambian_identidad(self):
        original = dp.registro_laboratorio(self.con, nombre='Redlab')
        for nombre in ('RED LAB', 'red lab', 'Laboratorio externo A'):
            dp.renombrar_laboratorio(self.con, original[0], nombre)
            dp.migrar_identidad_laboratorios(self.con)
            actual = dp.registro_laboratorio(self.con, identificador=original[0])
            self.assertEqual(actual, (original[0], nombre, 'Redlab'))
            self.assertIsNone(dp.seleccionar_perfil(actual[2], TEXTO)[0])

    def test_futuro_perfil_uc_tras_renombrado(self):
        original = dp.registro_laboratorio(self.con, nombre='Laboratorio Clínico UC CHRISTUS')
        dp.renombrar_laboratorio(self.con, original[0], 'Laboratorio Clínico UC')
        perfil = {'id': 'uc_prueba', 'tipo': 'ficha_etiqueta_valor',
                  'laboratorios': ['Laboratorio Clínico UC CHRISTUS'],
                  'senales_documentales': ['ficha de prueba'], 'senales_minimas': 1,
                  'etiquetas': {'Finalidad': 'Información clínica'}}
        actual = dp.registro_laboratorio(self.con, nombre='Laboratorio Clínico UC')
        with patch.object(dp, 'perfiles', return_value=(perfil,)):
            elegido, _, conflicto = dp.seleccionar_perfil(actual[2], 'Ficha de prueba')
            self.assertEqual(elegido, perfil)
            self.assertFalse(conflicto)
            self.assertNotEqual(dp.seleccionar_perfil('Redlab', 'Ficha de prueba')[0], perfil)

    def test_colisiones_y_nuevos_registros(self):
        original = dp.registro_laboratorio(self.con, nombre='ISP')
        for invalido in ('', 'Redlab', 'Inactivo'):
            with self.assertRaises(ValueError):
                dp.renombrar_laboratorio(self.con, original[0], invalido)
            self.assertEqual(dp.registro_laboratorio(self.con, nombre='ISP'), original)
        dp.insertar_laboratorio(self.con, 'Nuevo laboratorio')
        nuevo = dp.registro_laboratorio(self.con, nombre='Nuevo laboratorio')
        self.assertNotEqual(nuevo[0], original[0])
        self.assertEqual(nuevo[2], 'Nuevo laboratorio')
        self.assertEqual(self.con.execute('SELECT activo FROM laboratorios WHERE nombre=?', ('Inactivo',)).fetchone(), (0,))


class ManualesSeccionados(unittest.TestCase):
    LAB = 'Hospital Dr. Sótero del Río'
    TEXTO = '''MANUAL DE TOMA DE MUESTRAS Y TRASLADO
EXAMEN DE PRUEBA ALFA
CÓDIGO EXAMEN: 41
CÓDIGO FONASA: 999
USO PREFERENTE DE LA PRUEBA: Indicación alfa.
TIPO DE MUESTRA: Sangre.
TIPO DE TUBO: Tubo seco.
VOLUMEN MÍNIMO NECESARIO: 2 mL.
CONDICIONES DE ENVÍO Y TRASLADO Transportar a temperatura ambiente.
CRITERIOS DE RECHAZO:
• Muestra insuficiente.
• Muestra sin rótulo.
HORARIO DE RECEPCIÓN: lunes a viernes.
VALORES DE REFERENCIA:
Grupo A     46,XY
Grupo B     46,XX
TIEMPO DE ENTREGA DE RESULTADOS: 30 días hábiles.
REFERENCIAS:
Libro A 2018.
EXAMEN DE PRUEBA BETA
CÓDIGO EXAMEN: 42
CÓDIGO FONASA: 999
USO PREFERENTE DE LA PRUEBA: Indicación beta.
TIPO DE MUESTRA: Plasma.
VOLUMEN MÍNIMO NECESARIO: 5 mL.
TIEMPO DE ENTREGA DE RESULTADOS: 7 días hábiles.
VALOR DE ALERTA: No aplica.
VALORES DE REFERENCIA: No aplica.
ACTUALIZACIONES
Fecha Responsable Aprobado por:
22/05/2023 Autor
'''

    def test_manual_separa_secciones_y_conserva_campos(self):
        a, s = adapt.extraer(self.TEXTO, None, 'EXAMEN DE PRUEBA ALFA', laboratorio=self.LAB)
        self.assertEqual(s.estado, 'coincidencia')
        self.assertEqual(a['Plazo entrega resultados'], '30 días hábiles.')
        self.assertIn('Tipo de muestra: Sangre.', a['Muestra requerida y recipiente'])
        self.assertIn('Tipo de tubo: Tubo seco.', a['Muestra requerida y recipiente'])
        self.assertIn('Grupo A: 46,XY\nGrupo B: 46,XX', a['Valores de referencia'])
        self.assertEqual(a['Criterios de rechazo'].count('•'), 2)
        self.assertNotIn('Código', a)
        self.assertNotIn('Valor crítico', a)
        self.assertNotIn('Plasma', str(a))
        b, s = adapt.extraer(self.TEXTO, None, 'EXAMEN DE PRUEBA BETA', laboratorio=self.LAB)
        self.assertEqual(s.estado, 'coincidencia')
        self.assertEqual(b['Valor crítico'], 'No aplica.')
        self.assertEqual(b['Plazo entrega resultados'], '7 días hábiles.')
        self.assertNotIn('Sangre', str(b))
        self.assertNotIn('2023', str(b))

    def test_manual_ambiguo_y_seleccion_individual(self):
        a, s = adapt.extraer(self.TEXTO, None, 'EXAMEN DE PRUEBA', laboratorio=self.LAB)
        self.assertEqual(a, {})
        self.assertEqual(s.estado, 'ambiguo')
        seccion = self.TEXTO.split('EXAMEN DE PRUEBA BETA', 1)[1]
        a, s = adapt.extraer('EXAMEN DE PRUEBA BETA' + seccion, None,
                             'NOMBRE LIS DIFERENTE', laboratorio=self.LAB)
        self.assertEqual(a['Plazo entrega resultados'], '7 días hábiles.')
        self.assertEqual(s.tipo, 'instructivo_perfil')

    def test_perfil_exclusivo_y_reutilizable(self):
        p, _, _ = dp.seleccionar_perfil('Redlab', self.TEXTO)
        self.assertIsNone(p)
        p, _, _ = dp.seleccionar_perfil(self.LAB, self.TEXTO)
        self.assertEqual(p['motor'], 'manual_secciones')
        self.assertEqual(dp.extraer_perfil(p, self.TEXTO), {})

    def test_fecha_explicita_tabla_actualizaciones(self):
        import referencias_apa as apa
        self.assertEqual(apa._anio_tabla_actualizaciones('Actualizaciones\nFecha Responsable Aprobado por\n22/05/2023 Autor'), '2023')
        self.assertEqual(apa._anio_tabla_actualizaciones('Referencias\n22/05/2023 Autor'), '')


class FichasTabularesInstitucionales(unittest.TestCase):
    LAB = 'Hospital Dr. Lucio Córdova'

    def _pdf(self):
        import fitz
        with fitz.open() as d:
            for nombre, muestra, plazo in [('PRUEBA ALFA','Sangre','3 días hábiles'),('PRUEBA BETA','Plasma','9 días hábiles')]:
                p=d.new_page(width=612,height=792)
                p.insert_text((240,90),'FICHA TÉCNICA:',fontsize=10)
                p.insert_text((240,105),nombre,fontsize=10)
                for y,k,v in [(135,'Nombres del Examen',nombre),(165,'Recepción de muestras',''),(245,'Preparación del Paciente','No requiere.'),(270,'Muestra Requerida',muestra),(295,'Contenedor','Tubo EDTA.'),(320,'Valor Crítico','No aplica.'),(345,'Notas','El paciente debe estar en ayunas.')]:
                    p.insert_text((40,y),k,fontsize=10)
                    p.insert_text((205,y),':',fontsize=10)
                    if v: p.insert_text((220,y),v,fontsize=10)
                for x in (220,340,460,590): p.draw_line((x,155),(x,210))
                for y in (155,180,210): p.draw_line((220,y),(590,y))
                for x,h,v in [(223,'Recepción Laboratorio','Lunes a jueves'),(343,'Días de Procesamiento','Lunes a viernes'),(463,'Plazo Entrega de Resultados',plazo)]:
                    p.insert_text((x,173),h,fontsize=8)
                    p.insert_text((x,198),v,fontsize=9)
            return d.tobytes()

    def test_tablas_y_discrepancias_por_prestacion(self):
        import fitz
        b=self._pdf()
        with fitz.open(stream=b,filetype='pdf') as d: t='\n'.join(p.get_text(sort=True) for p in d)
        a,s=adapt.extraer(t,b,'PRUEBA ALFA',laboratorio=self.LAB)
        self.assertEqual(s.paginas,(1,))
        self.assertEqual(a['Plazo entrega resultados'],'3 días hábiles')
        self.assertEqual(a['Recepción de muestras'],'Lunes a jueves')
        self.assertIn('Muestra requerida: Sangre',a['Muestra requerida y recipiente'])
        self.assertIn('Contenedor: Tubo EDTA.',a['Muestra requerida y recipiente'])
        self.assertEqual(s.discrepancias_internas['Preparación del paciente'],['No requiere.','El paciente debe estar en ayunas.'])
        self.assertNotIn('Plasma',str(a))
        bdatos,s=adapt.extraer(t,b,'NOMBRE LIS DISTINTO',paginas_permitidas=(2,2),laboratorio=self.LAB)
        self.assertEqual(bdatos['Plazo entrega resultados'],'9 días hábiles')
        self.assertIn('Plasma',bdatos['Muestra requerida y recipiente'])
        self.assertEqual(s.paginas,(2,))

    def test_perfil_no_se_aplica_a_otra_institucion(self):
        p,_,_=dp.seleccionar_perfil('Redlab','Ficha técnica\nNombres del Examen\nRecepción de muestras')
        self.assertIsNone(p)

    def test_tabla_con_encabezados_fusionados_y_unidades(self):
        import formato_tablas as fmt
        m=[['Edad','Grupo A',None,'Ratio'],[None,'x109/L','%',None],['Adultos','1.2 (0.7-2.1)','72 (55-83)','1.9 (1.0-3.6)']]
        valor=fmt.matriz_vertical(m,desde_pdf=True)
        self.assertEqual(valor,'Edad: Adultos\nGrupo A - x109/L: 1.2 (0.7-2.1)\nGrupo A - %: 72 (55-83)\nRatio: 1.9 (1.0-3.6)')

    def test_sufijos_lis_y_delimitacion_no_mezclan_fichas(self):
        b=self._pdf()
        texto,metodo=dp.texto_anexo_digital(b,self.LAB)
        self.assertIn('fichas digitales',metodo)
        for nombre,pagina in [('PRUEBA ALFA - HDLC',1),('BETA PRUEBA (HLC)',2)]:
            with self.subTest(nombre=nombre):
                datos,estado=adapt.extraer(texto,b,nombre,laboratorio=self.LAB)
                self.assertEqual(estado.paginas,(pagina,))
                self.assertIn('Coincidencia documental',estado.detalle)
                self.assertEqual(datos['Plazo entrega resultados'],('3 días hábiles' if pagina==1 else '9 días hábiles'))
        for nombre in ('PRUEBA ALFA - HOSMET','PRUEBA','PRUEBA GAMA'):
            datos,estado=adapt.extraer(texto,b,nombre,laboratorio=self.LAB)
            self.assertEqual(datos,{})
        datos,estado=adapt.extraer(texto,b,'PRUEBA ALFA - HDLC',paginas_permitidas=(2,2),laboratorio=self.LAB)
        self.assertEqual(datos,{})
        self.assertIn('fuera del rango',estado.detalle)
        self.assertIsNone(dp.texto_anexo_digital(b,'Redlab'))

    def test_manual_original_lucio_cordova_si_disponible(self):
        """El manual externo no forma parte del paquete distribuido."""
        import os
        import fitz
        import derivados_extraccion as publicador
        import referencias_apa as apa
        ruta=os.environ.get('SIGIP_PDF_HDLC_PRUEBA')
        if not ruta:
            self.skipTest('Manual institucional externo no proporcionado')
        pdf=Path(ruta).read_bytes()
        texto,metodo=dp.texto_anexo_digital(pdf,self.LAB)
        self.assertIn('fichas digitales',metodo)
        casos=[('CD4 CD8 CD3 - HDLC',(1,2),'Hasta 03 días hábiles','Aquios'),
               ('CARGA VIRAL VIH - HDLC',(3,),'10 días hábiles','Cobas 6800'),
               ('GENOTIPO VIH - HLC',(4,),'Hasta 20 días hábiles','Secuenciamiento'),
               ('HLA-B*5701 - Lucio Córdova',(5,),'05 días hábiles','PCR en Tiempo Real')]
        for nombre,paginas,plazo,metodo_doc in casos:
            with self.subTest(nombre=nombre):
                campos,estado=publicador.extraer(texto,pdf,nombre,laboratorio=self.LAB)
                self.assertEqual(estado.estado,'coincidencia')
                self.assertEqual(estado.paginas,paginas)
                self.assertEqual(campos['Plazo entrega resultados'],plazo)
                self.assertIn(metodo_doc,campos['Método de procesamiento'])
                self.assertNotIn('Referencias',campos)
                if paginas==(1,2):
                    self.assertEqual(campos['Valores de referencia'].count('Edad:'),10)
                    self.assertIn('Edad: Adultos',campos['Valores de referencia'])
                    self.assertIn('Preparación del paciente',estado.discrepancias_internas)
                if paginas==(3,):
                    self.assertIn('Tubo PPT',campos['Muestra requerida y recipiente'])
                    self.assertIn('1000g por 10 minutos',campos['Procesamiento de muestras'])
                    self.assertIn('Preparación del paciente',estado.discrepancias_internas)
                if paginas==(4,):
                    self.assertIn('800-1600 g',campos['Procesamiento de muestras'])
                # La API nativa y el respaldo SVG devuelven exactamente los
                # mismos campos y discrepancias que la lectura por trazos.
                with patch.object(dp,'_matrices_ficha_por_trazos',return_value=[]):
                    otro,alterno=publicador.extraer(texto,pdf,nombre,laboratorio=self.LAB)
                self.assertEqual(otro,campos)
                self.assertEqual(alterno.discrepancias_internas,estado.discrepancias_internas)
                with patch.object(dp,'_trazos_anexo',side_effect=AttributeError('API antigua')), \
                     patch.object(fitz.Page,'find_tables',side_effect=AttributeError('API antigua')):
                    otro,alterno=publicador.extraer(texto,pdf,nombre,laboratorio=self.LAB)
                self.assertEqual(otro,campos)
                self.assertEqual(alterno.discrepancias_internas,estado.discrepancias_internas)
        for nombre in ('VIH - HDLC','PCR - HDLC','CARGA VIRAL VHB - HDLC','CARGA VIRAL VIH - HOSMET','HLA-B*5702 - HDLC'):
            with self.subTest(nombre=nombre):
                campos,estado=publicador.extraer(texto,pdf,nombre,laboratorio=self.LAB)
                self.assertEqual(campos,{})
                self.assertNotEqual(estado.estado,'coincidencia')
        campos,estado=publicador.extraer(texto,pdf,'CD4 CD8 CD3 - HDLC',paginas_permitidas=(2,2),laboratorio=self.LAB)
        self.assertEqual(estado.paginas,(2,))
        self.assertEqual(set(campos),{'Valores de referencia'})
        fuente=apa.fuente_pdf(Path(ruta).name,pdf)
        self.assertEqual(apa.referencia_apa_markdown(fuente),
            'Hospital Dr. Lucio Córdova, Laboratorio de Microbiología y Medicina Molecular. '
            '(2022). *Procedimiento de toma de muestras. Tomo IV: fichas técnicas de exámenes* '
            '(edición 2.0, código APL-1.2).')
        with patch.object(fitz.Page,'find_tables',side_effect=AttributeError('API antigua')):
            self.assertEqual(apa.fuente_pdf(Path(ruta).name,pdf),fuente)


class PerfilHosmetAnexo(unittest.TestCase):
    LAB = 'Hospital Metropolitano (HOSMET)'
    TEXTO = '''SERVICIO DE SALUD METROPOLITANO ORIENTE
HOSPITAL METROPOLITANO
MANUAL DE TOMA DE MUESTRAS
LABORATORIO CLÍNICO
Código: MAN-ACRED-APL 1.2
Exámenes procesados en Laboratorio de Hospital Metropolitano
Examen | Tipo de muestra | Contenedor primario | Volumen mínimo
Transporte (Hacia Laboratorio) | Conservación (Laboratorio)
Observaciones | Preparación del paciente
'''

    def setUp(self):
        self.perfil = copy.deepcopy(next(
            p for p in dp.perfiles() if p['id'] == 'hosmet_anexo_examenes'))

    def test_perfil_se_asocia_a_hosmet_y_no_a_otros_laboratorios(self):
        elegido, aviso, conflicto = dp.seleccionar_perfil(self.LAB, self.TEXTO)
        self.assertEqual(elegido['id'], 'hosmet_anexo_examenes')
        self.assertFalse(conflicto)
        self.assertFalse(aviso)
        self.assertIsNone(dp.seleccionar_perfil('Hospital Dr. Lucio Córdova', self.TEXTO)[0])

    def test_tabla_multimuestra_conserva_relacion_por_tipo_de_muestra(self):
        filas = [
            {'muestra': 'Suero', 'recipiente': 'Tubo tapa roja o amarilla',
             'volumen': 'Según tubo', 'transporte': 'Cadena de Frío',
             'conservacion': '2-8 °C', 'preparacion': 'No requiere',
             'observaciones': 'Procesamiento: miércoles'},
            {'muestra': 'Líquido Cefalorraquídeo', 'recipiente': 'Frasco estéril sin aditivos',
             'volumen': 'N/A', 'transporte': 'Temperatura ambiente',
             'conservacion': '-20 °C', 'preparacion': 'Según indicación médica',
             'observaciones': 'Procesamiento: miércoles'},
            {'muestra': 'Líquido Pleural', 'recipiente': 'Frasco estéril sin aditivos',
             'volumen': '1 mL', 'transporte': 'Cadena de Frío',
             'conservacion': '-80 °C', 'preparacion': 'Según indicación médica',
             'observaciones': 'Procesamiento: miércoles'},
        ]
        campos = dp.completar_anexo_examenes(filas, self.perfil)
        self.assertIn('Tipo de muestra: Suero', campos['Muestra requerida y recipiente'])
        self.assertIn('Tipo de muestra: Líquido Cefalorraquídeo', campos['Muestra requerida y recipiente'])
        self.assertIn('Temperatura ambiente', campos['Condiciones de envío al Laboratorio'])
        self.assertIn('Líquido Cefalorraquídeo', campos['Estabilidad de la muestra'])
        self.assertIn('-80 °C', campos['Estabilidad de la muestra'])
        self.assertIn('No requiere', campos['Preparación del paciente'])
        self.assertIn('Según indicación médica', campos['Preparación del paciente'])
        self.assertEqual(campos['Procesamiento de muestras'], 'Días de procesamiento: miércoles')
        for manual in ('Recepción de muestras', 'Plazo entrega resultados', 'Valor crítico',
                       'Valores de referencia', 'Código', 'Referencias'):
            self.assertNotIn(manual, campos)

    def test_observaciones_se_distribuyen_sin_inventar_campos(self):
        filas = [
            {'muestra': 'Plasma en Citrato de Sodio', 'recipiente': 'Tubo tapa celeste',
             'volumen': 'Según tubo', 'transporte': 'Temperatura ambiente',
             'conservacion': '2-8 °C', 'preparacion': 'No requiere',
             'observaciones': ('Incluir formulario para determinación de Anti Factor X Activado. '
                               'Recolectar la muestra 4 horas después de la administración del anticoagulante')},
            {'muestra': 'Deposición fresca', 'recipiente': 'Frasco estéril sin aditivos',
             'volumen': 'N/A', 'transporte': 'Temperatura ambiente',
             'conservacion': '2-8 °C', 'preparacion': 'No requiere',
             'observaciones': 'Muestra de deposición debe ser líquida'},
        ]
        campos = dp.completar_anexo_examenes(filas, self.perfil)
        self.assertIn('Documentación requerida', campos['Procedimiento de toma de muestras'])
        self.assertIn('Recolectar la muestra 4 horas después', campos['Procedimiento de toma de muestras'])
        self.assertIn('Requisito de muestra: Muestra de deposición debe ser líquida',
                      campos['Muestra requerida y recipiente'])

    def test_seleccion_exacta_y_ambiguedad_no_mezclan_prestaciones(self):
        grupos = {
            'acido urico': {'nombre': 'Ácido Úrico', 'filas': [
                {'muestra': 'Suero', 'recipiente': 'Tubo tapa roja', 'volumen': 'Según tubo',
                 'transporte': 'Cadena de Frío', 'conservacion': '2-8 °C',
                 'observaciones': 'No aplica', 'preparacion': 'No requiere'},
                {'muestra': 'Orina aislada', 'recipiente': 'Frasco estéril', 'volumen': '1 mL',
                 'transporte': 'Cadena de Frío', 'conservacion': '2-8 °C',
                 'observaciones': 'No aplica', 'preparacion': 'No requiere'},
            ]},
            'acido lactico': {'nombre': 'Ácido Láctico', 'filas': [
                {'muestra': 'Plasma en Oxalato de Potasio/Fluoruro de Sodio',
                 'recipiente': 'Tubo tapa gris', 'volumen': 'Según tubo',
                 'transporte': 'Cadena de Frío', 'conservacion': '2-8 °C',
                 'observaciones': 'Tomar sin ligadura', 'preparacion': 'Recomendado: reposo'},
            ]},
        }
        with patch.object(dp, 'leer_anexo_examenes', return_value=(grupos, {
                'acido urico': (1,), 'acido lactico': (1,)})):
            campos, estado = adapt._extraer_anexo_examenes(
                self.TEXTO, b'%PDF', 'Ácido Úrico', None, self.perfil)
            self.assertEqual(estado.estado, 'coincidencia')
            self.assertIn('Orina aislada', campos['Muestra requerida y recipiente'])
            self.assertNotIn('ligadura', str(campos))
            ambiguo, diagnostico = adapt._extraer_anexo_examenes(
                self.TEXTO, b'%PDF', 'Ácido', None, self.perfil)
            self.assertEqual(ambiguo, {})
            self.assertEqual(diagnostico.estado, 'ambiguo')
            ausente, diagnostico = adapt._extraer_anexo_examenes(
                self.TEXTO, b'%PDF', 'Carga Viral VIH', None, self.perfil)
            self.assertEqual(ausente, {})
            self.assertEqual(diagnostico.estado, 'sin_coincidencia')

    def test_sigla_y_analitos_diferentes(self):
        self.assertGreaterEqual(adapt._puntaje_examen_anexo(
            'TSH', 'Hormona Tiroestimulante (TSH)', self.perfil), 0.88)
        self.assertLessEqual(adapt._puntaje_examen_anexo(
            'Fármacos y/o Drogas: Niveles Plasmáticos de Amikacina',
            'Fármacos y/o Drogas: Niveles Plasmáticos de Vancomicina', self.perfil), 0.79)

    def _pdf_anexo_real(self):
        """PDF digital sintético: bordes, celdas y texto nativo, no mocks."""
        import fitz
        encabezados = list(self.perfil['columnas'])
        paginas = [
            (self.perfil['seccion'], [
                ['Ácido Úrico', 'Suero', 'Rojo', '1 mL', 'Frío', '-20 °C', 'No aplica', 'No requiere'],
                ['Ácido Láctico', 'Plasma', 'Gris', '2 mL', 'Frío', '2-8 °C', 'Tomar sin ligadura', 'Reposo'],
                ['Hormona Tiroestimulante (TSH)', 'Suero', 'Rojo', '1 mL', 'Frío', '2-8 °C', 'No aplica', 'No requiere'],
            ]),
            ('', [
                ['Ácido Úrico', 'Orina', 'Frasco', '2 mL', 'Ambiente', '20 °C', 'No aplica', 'No requiere'],
                ['TSH neonatal', 'Sangre', 'Tarjeta', '1 mL', 'Ambiente', '20 °C', 'No aplica', 'No requiere'],
            ]),
            ('Exámenes procesados en Laboratorio de otro hospital', [
                ['Ácido Úrico', 'Externa', 'Otro', '99 mL', 'Otro', '99 °C', 'No aplica', 'No requiere'],
            ]),
            ('', [
                ['Ácido Úrico', 'Externa', 'Otro', '98 mL', 'Otro', '98 °C', 'No aplica', 'No requiere'],
            ]),
            ('Prestaciones entregadas a centros asociados', [
                ['Ácido Úrico', 'Externa', 'Otro', '97 mL', 'Otro', '97 °C', 'No aplica', 'No requiere'],
            ]),
        ]
        with fitz.open() as doc:
            for titulo, filas in paginas:
                p = doc.new_page(width=1200, height=450)
                p.insert_text((20, 20), 'SERVICIO DE SALUD METROPOLITANO ORIENTE\n'
                              'HOSPITAL METROPOLITANO\nMANUAL DE TOMA DE MUESTRAS\n'
                              'LABORATORIO CLÍNICO\nCódigo: MAN-ACRED-APL 1.2\n'
                              'Versión: 6\nElaboración: abril 2025\nVigencia: agosto 2028', fontsize=9)
                if titulo:
                    p.insert_text((20, 130), titulo, fontsize=11)
                for i, fila in enumerate([encabezados] + filas):
                    for j, celda in enumerate(fila):
                        rect = fitz.Rect(20+j*145, 145+i*30, 20+(j+1)*145, 145+(i+1)*30)
                        p.draw_rect(rect, width=.5)
                        self.assertGreaterEqual(p.insert_textbox(rect+(3,3,-3,-3), celda, fontsize=9), 0)
            return doc.tobytes(), '\n'.join(p.get_text() for p in doc)

    def test_pdf_nativo_titulo_fuera_de_tabla_y_continuacion(self):
        pdf, texto = self._pdf_anexo_real()
        campos, estado = adapt.extraer(texto, pdf, 'Ácido Úrico', laboratorio=self.LAB)
        self.assertEqual(estado.estado, 'coincidencia')
        self.assertEqual(estado.paginas, (1, 2))
        self.assertTrue(estado.manual_delimitado)
        self.assertIn('Tipo de muestra: Suero', campos['Muestra requerida y recipiente'])
        self.assertIn('Tipo de muestra: Orina', campos['Muestra requerida y recipiente'])
        self.assertIn('-20 °C', campos['Estabilidad de la muestra'])
        self.assertIn('Conservación en laboratorio: 20 °C', campos['Estabilidad de la muestra'])
        for ajeno in ('Externa', '99 mL', '98 mL', '97 mL', 'ligadura', 'Gris'):
            self.assertNotIn(ajeno, str(campos))
        self.assertNotIn('Referencias', campos)

    def test_pdf_rango_manual_respeta_limite_y_contexto_previo(self):
        pdf, texto = self._pdf_anexo_real()
        campos, estado = adapt.extraer(texto, pdf, 'Ácido Úrico', (2, 2), self.LAB)
        self.assertEqual(estado.estado, 'coincidencia')
        self.assertEqual(estado.paginas, (2,))
        self.assertIn('Orina', campos['Muestra requerida y recipiente'])
        self.assertNotIn('Suero', str(campos))
        campos, estado = adapt.extraer(texto, pdf, 'Ácido Úrico', (3, 5), self.LAB)
        self.assertEqual(campos, {})
        self.assertNotEqual(estado.estado, 'coincidencia')

    def test_pdf_no_confunde_sigla_ambigua_en_paginas_distintas(self):
        pdf, texto = self._pdf_anexo_real()
        campos, estado = adapt.extraer(texto, pdf, 'TSH', laboratorio=self.LAB)
        self.assertEqual(campos, {})
        self.assertEqual(estado.estado, 'ambiguo')
        campos, estado = adapt.extraer(texto, pdf, 'TSH neonatal', laboratorio=self.LAB)
        self.assertEqual(estado.estado, 'coincidencia')
        self.assertIn('Tarjeta', campos['Muestra requerida y recipiente'])
        self.assertNotIn('Rojo', str(campos))

    def test_pdf_sin_nombre_de_examen_no_propone_datos(self):
        pdf, texto = self._pdf_anexo_real()
        campos, estado = adapt.extraer(texto, pdf, '', laboratorio=self.LAB)
        self.assertEqual(campos, {})
        self.assertNotEqual(estado.estado, 'coincidencia')
        campos, estado = adapt.extraer(texto, pdf, 'Examen inexistente', laboratorio=self.LAB)
        self.assertEqual(campos, {})
        self.assertNotEqual(estado.estado, 'coincidencia')

    def test_pdf_membrete_nativo_independiente_de_examen(self):
        import referencias_apa as apa
        pdf, _ = self._pdf_anexo_real()
        fuente = apa.fuente_pdf('manual.pdf', pdf, examen='Ácido Úrico')
        self.assertEqual(apa.referencia_apa_markdown(fuente),
                         'Servicio de Salud Metropolitano Oriente, Hospital Metropolitano, Laboratorio Clínico. '
                         '(2025). *Manual de toma de muestras: Laboratorio Clínico* '
                         '(versión 6, código MAN-ACRED-APL 1.2).')

    def test_pdf_respaldo_vectorial_si_falla_find_tables(self):
        import fitz
        pdf, texto = self._pdf_anexo_real()
        with patch.object(fitz.Page, 'find_tables', side_effect=RuntimeError('API no disponible')):
            campos, estado = adapt.extraer(texto, pdf, 'Ácido Úrico', laboratorio=self.LAB)
        self.assertEqual(estado.estado, 'coincidencia')
        self.assertEqual(estado.paginas, (1, 2))
        self.assertIn('-20 °C', campos['Estabilidad de la muestra'])
        self.assertIn('Orina', campos['Muestra requerida y recipiente'])
        self.assertNotIn('Externa', str(campos))

    def test_pdf_respaldo_con_celdas_fusionadas(self):
        import fitz
        with fitz.open() as doc:
            p = doc.new_page(width=1200, height=260)
            p.insert_text((20,20), self.perfil['seccion'], fontsize=10)
            encabezados = list(self.perfil['columnas'])
            def celda(i,j,texto,alto=1):
                r=fitz.Rect(20+j*145,40+i*30,20+(j+1)*145,40+(i+alto)*30)
                p.draw_rect(r,width=.5)
                self.assertGreaterEqual(p.insert_textbox(r+(3,3,-3,-3),texto,fontsize=9),0)
            for j,h in enumerate(encabezados): celda(0,j,h)
            celda(1,0,'Prueba A',2)
            celda(1,1,'Suero',2)
            celda(1,7,'Ayuno',2)
            for i,rec in [(1,'Rojo'),(2,'Amarillo')]:
                for j,v in [(2,rec),(3,'1 mL'),(4,'Frío'),(5,'2-8 °C'),(6,'No aplica')]: celda(i,j,v)
            for j,v in enumerate(['Prueba B','Plasma','Gris','2 mL','Ambiente','20 °C','No aplica','No requiere']): celda(3,j,v)
            pdf=doc.tobytes()
        with patch.object(fitz.Page,'find_tables',side_effect=RuntimeError('API no disponible')):
            grupos,paginas=dp.leer_anexo_examenes(pdf,None,self.perfil)
        self.assertEqual(len(grupos['prueba a']['filas']),2)
        self.assertEqual([f['preparacion'] for f in grupos['prueba a']['filas']],['Ayuno','Ayuno'])
        self.assertEqual(grupos['prueba b']['filas'][0]['preparacion'],'No requiere')

    def test_anexo_lectura_nativa_app_sin_parser_general(self):
        import ast
        import fitz
        pdf, _ = self._pdf_anexo_real()
        ruta = Path(__file__).resolve().parents[1] / 'app.py'
        nodo = next(n for n in ast.parse(ruta.read_text(encoding='utf-8')).body
                    if isinstance(n,ast.FunctionDef) and n.name=='extract_pdf_text')
        contexto = {'dper':dp,'fitz':fitz,'_superindices_visuales_en_pagina':
                    lambda *_: self.fail('No debe entrar al lector general para HOSMET digital')}
        exec(compile(ast.Module(body=[nodo],type_ignores=[]),str(ruta),'exec'),contexto)
        texto,metodo = contexto['extract_pdf_text'](pdf,'manual.pdf','Ácido Úrico',
                        rango_paginas=(1,5),laboratorio_anexo=self.LAB)
        self.assertIn('anexo digital por coordenadas',metodo)
        self.assertIn('Ácido Úrico',texto)
        import derivados_extraccion as publicador
        campos,estado=publicador.extraer(texto,pdf,'Ácido Úrico',(1,5),self.LAB)
        self.assertEqual(estado.estado,'coincidencia')
        self.assertIn('Ácido Úrico',estado.detalle)
        self.assertIn('2 fila(s)',estado.detalle)
        self.assertNotIn('Externa',str(campos))
        self.assertIsNone(dp.texto_anexo_digital(pdf,'Redlab'))

    def test_anexo_svg_sin_apis_de_tablas_ni_dibujos(self):
        import fitz
        pdf, _ = self._pdf_anexo_real()
        esperado=dp.leer_anexo_examenes(pdf,None,self.perfil)
        with patch.object(fitz.Page,'get_cdrawings',side_effect=AttributeError('API antigua')), \
             patch.object(fitz.Page,'get_drawings',side_effect=AttributeError('API antigua')), \
             patch.object(fitz.Page,'find_tables',side_effect=AttributeError('API antigua')) as tablas:
            resultado=dp.leer_anexo_examenes(pdf,None,self.perfil)
        self.assertEqual(esperado,resultado)
        tablas.assert_not_called()

    def test_anexo_no_devuelve_catalogo_parcial_si_falla_una_pagina(self):
        pdf,texto=self._pdf_anexo_real()
        lector=dp._matrices_anexo
        def fallar(pagina,*args):
            return [] if pagina.number==0 else lector(pagina,*args)
        with patch.object(dp,'_matrices_anexo',side_effect=fallar):
            campos,estado=adapt.extraer(texto,pdf,'Ácido Úrico',laboratorio=self.LAB)
        self.assertEqual(campos,{})
        self.assertEqual(estado.estado,'sin_datos')
        self.assertIn('páginas: 1',estado.detalle)
        self.assertIn('Ácido Úrico',estado.detalle)
        self.assertTrue(estado.manual_delimitado)

    def test_anexo_diagnostico_examen_ausente_distinto_de_tabla_ausente(self):
        pdf,texto=self._pdf_anexo_real()
        campos,estado=adapt.extraer(texto,pdf,'Nombre no documentado',laboratorio=self.LAB)
        self.assertEqual(campos,{})
        self.assertEqual(estado.estado,'sin_coincidencia')
        self.assertIn('Se reconoció la tabla',estado.detalle)
        self.assertIn('Nombre no documentado',estado.detalle)
        self.assertTrue(estado.manual_delimitado)

    def test_anexo_equivalencias_y_siglas_compuestas(self):
        pares=[('Vitamina D 25 OH','25 – OH -Vitamina D'),
               ('HCG B','Gonadotrofina Coriónica, Subunidad Beta (HCG-B)'),
               ('Adenosina deaminasa','Adenosin deaminasa (ADA)'),
               ('HbA1c','Hemoglobina Glicada'),
               ('Clearance de Creatinina','Clearence de Creatinina')]
        for a,b in pares:
            with self.subTest(a=a,b=b):
                self.assertGreaterEqual(adapt._puntaje_examen_anexo(a,b,self.perfil),0.88)
        self.assertLess(adapt._puntaje_examen_anexo('T4 Libre','Hormona Tetrayodotironina Total (T4 Total)',self.perfil),0.88)

    def test_anexo_sufijo_lis_del_laboratorio_activo(self):
        grupos = {
            'transferrina saturacion': {'nombre': 'Transferrina, %Saturación', 'filas': [
                {'muestra': 'Suero', 'recipiente': 'Tubo tapa roja o amarilla (con gel)',
                 'volumen': 'Según tubo', 'transporte': 'Cadena de frío',
                 'conservacion': '2-8 °C', 'observaciones': 'No aplica', 'preparacion': 'No requiere'}]},
            'cortisol am': {'nombre': 'Cortisol AM', 'filas': [{'muestra': 'Suero'}]},
            'cortisol pm': {'nombre': 'Cortisol PM', 'filas': [{'muestra': 'Suero'}]},
        }
        paginas = {k: (10,) for k in grupos}
        with patch.object(dp, 'leer_anexo_examenes', return_value=(grupos, paginas)):
            for nombre in ('TRANSFERRINA - HOSMET', 'TRANSFERRINA–HOSMET',
                           'Transferrina (HOSMET)', 'Transferrina HOSMET',
                           'Transferrina %Saturación - Hospital Metropolitano de Santiago (HOSMET)'):
                with self.subTest(nombre=nombre):
                    campos, estado = adapt.extraer(self.TEXTO, b'%PDF', nombre, laboratorio=self.LAB)
                    self.assertEqual(estado.estado, 'coincidencia')
                    self.assertEqual(estado.paginas, (10,))
                    self.assertIn(nombre, estado.detalle)
                    self.assertIn('Transferrina, %Saturación', estado.detalle)
                    self.assertEqual(campos, dp.completar_anexo_examenes(grupos['transferrina saturacion']['filas'], self.perfil))
            for nombre in ('TRANSFERRINA - REDLAB', 'TRANSFERRINA IgG - HOSMET', 'Cortisol - HOSMET'):
                with self.subTest(nombre=nombre):
                    campos, estado = adapt.extraer(self.TEXTO, b'%PDF', nombre, laboratorio=self.LAB)
                    self.assertEqual(campos, {})
                    self.assertNotEqual(estado.estado, 'coincidencia')
            _, estado = adapt.extraer(self.TEXTO, b'%PDF', 'Cortisol AM - HOSMET', laboratorio=self.LAB)
            self.assertIn('«Cortisol AM»', estado.detalle)
        self.assertEqual(adapt._nombre_lis_anexo('T4 Libre - HOSMET', self.perfil), 't4 libre')
        self.assertEqual(adapt._nombre_lis_anexo('TRANSFERRINA - HOSMET', {}), 'transferrina hosmet')
        self.assertEqual(adapt._nombre_lis_anexo('TRANSFERRINA - REDLAB', self.perfil), 'transferrina redlab')

    def test_manual_original_hosmet_si_disponible(self):
        """Prueba reproducible sin distribuir el manual institucional.

        SIGIP_PDF_HOSMET_PRUEBA debe contener la ruta al PDF original.
        """
        import os
        import fitz
        import derivados_extraccion as publicador
        import referencias_apa as apa
        ruta=os.environ.get('SIGIP_PDF_HOSMET_PRUEBA')
        if not ruta:
            self.skipTest('Manual institucional externo no proporcionado')
        pdf=Path(ruta).read_bytes()
        texto,metodo=dp.texto_anexo_digital(pdf,self.LAB)
        grupos,paginas=dp.leer_anexo_examenes(pdf,None,self.perfil)
        self.assertEqual(len(grupos),114)
        self.assertEqual(sum(len(g['filas']) for g in grupos.values()),158)
        self.assertEqual(set(p for ps in paginas.values() for p in ps),set(range(1,12)))
        with patch.object(fitz.Page,'find_tables',side_effect=AttributeError('API antigua')) as tablas, \
             patch.object(fitz.Page,'get_drawings',side_effect=AttributeError('API antigua')), \
             patch.object(fitz.Page,'get_cdrawings',side_effect=AttributeError('API antigua')):
            self.assertEqual((grupos,paginas),dp.leer_anexo_examenes(pdf,None,self.perfil))
        tablas.assert_not_called()
        for clave,g in grupos.items():
            with self.subTest(examen=g['nombre']):
                campos,estado=publicador.extraer(texto,pdf,g['nombre'],laboratorio=self.LAB)
                self.assertEqual(estado.estado,'coincidencia')
                self.assertEqual(estado.paginas,paginas[clave])
                self.assertEqual(campos,dp.completar_anexo_examenes(g['filas'],self.perfil))
        # Comprobar todos los nombres LIS con el sufijo institucional sin
        # volver a leer innecesariamente la matriz en cada subprueba.
        with patch.object(dp, 'leer_anexo_examenes', return_value=(grupos, paginas)):
            for clave, grupo in grupos.items():
                nombre = grupo['nombre'] + ' - HOSMET'
                with self.subTest(nombre_lis=nombre):
                    campos, estado = adapt._extraer_anexo_examenes(texto, pdf, nombre, None, self.perfil)
                    self.assertEqual(estado.estado, 'coincidencia')
                    self.assertEqual(estado.paginas, paginas[clave])
                    self.assertEqual(campos, dp.completar_anexo_examenes(grupo['filas'], self.perfil))
        # Caso informado en la interfaz: nombre abreviado y sufijo del centro.
        campos, estado = publicador.extraer(texto, pdf, 'TRANSFERRINA - HOSMET', laboratorio=self.LAB)
        self.assertEqual(estado.estado, 'coincidencia')
        self.assertEqual(estado.paginas, (10,))
        self.assertIn('Transferrina, %Saturación', estado.detalle)
        self.assertEqual(campos, {
            'Muestra requerida y recipiente': 'Tipo de muestra: Suero\nContenedor primario: Tubo tapa roja o amarilla (con gel)\nVolumen mínimo: Según tubo',
            'Condiciones de envío al Laboratorio': 'Cadena de frío',
            'Estabilidad de la muestra': '2-8 °C',
            'Preparación del paciente': 'No requiere',
        })
        for nombre in ('Cortisol - HOSMET', 'Ácido - HOSMET', 'Insulina - HOSMET',
                       'Carga viral VIH - HOSMET', 'TRANSFERRINA - REDLAB'):
            with self.subTest(nombre_lis=nombre):
                campos, estado = publicador.extraer(texto, pdf, nombre, laboratorio=self.LAB)
                self.assertEqual(campos, {})
                self.assertNotEqual(estado.estado, 'coincidencia')
        for nombre in ('Insulina','Carga Viral VIH','ANA'):
            campos,estado=publicador.extraer(texto,pdf,nombre,laboratorio=self.LAB)
            self.assertEqual(campos,{})
            self.assertEqual(estado.estado,'sin_coincidencia')
        self.assertEqual([f['muestra'] for f in grupos['acido urico']['filas']],
                         ['Suero','Orina aislada','Orina 24 horas'])
        fuente=apa.fuente_pdf(Path(ruta).name,pdf,examen='Ácido Úrico')
        self.assertEqual(apa.referencia_apa_markdown(fuente),
                         'Servicio de Salud Metropolitano Oriente, Hospital Metropolitano, Laboratorio Clínico. '
                         '(2025). *Manual de toma de muestras: Laboratorio Clínico* '
                         '(versión 6, código MAN-ACRED-APL 1.2).')


class IncaAnexoOptico(unittest.TestCase):
    LAB='Instituto de Neurocirugía Dr. Alfonso Asenjo (INCA)'
    PORTADA='Versión N*: 5\nFecha de Emisión: febrero 2023\nMANUAL TOMA DE MUESTRAS\nUnidad de Laboratorio\nINSTITUTO DE NEUROCIRUGIA ASENJO\nInstituto de Neurocirugía Dr. Alfonso Asenjo\nFecha de Revisión: febrero 2028'

    def setUp(self):
        self.perfil=dp.perfil_anexo_optico(self.LAB)

    def test_perfil_independiente_y_sufijo(self):
        self.assertEqual(self.perfil['id'],'inca_anexo_optico')
        self.assertEqual(dp.perfil_anexo_optico('INCA'),self.perfil)
        self.assertIsNone(dp.perfil_anexo_optico('HOSMET'))
        self.assertIsNone(dp.perfil_anexo_optico('Redlab'))
        self.assertEqual(adapt._nombre_lis_anexo('LITIO - INCA',self.perfil),'litio')
        self.assertEqual(adapt._nombre_lis_anexo('LITIO - REDLAB',self.perfil),'litio redlab')
        self.assertGreater(adapt._puntaje_examen_anexo('AST - INCA','GOT',self.perfil),.9)

    def test_ejecutor_y_portada(self):
        self.assertTrue(dp.ejecutor_anexo_optico('Laboratorio INCA- Lablink Infinity',self.perfil))
        self.assertTrue(dp.ejecutor_anexo_optico('Laboratorio Inca, resultado físico',self.perfil))
        self.assertFalse(dp.ejecutor_anexo_optico('Laboratorio Tórax - Resultado vía mail al Laboratorio INCA',self.perfil))
        self.assertFalse(dp.ejecutor_anexo_optico('Laboratorio Barnafi - Weblab BK',self.perfil))
        dp._validar_portada_optica(self.PORTADA,60,self.perfil)
        with self.assertRaises(dp.ErrorLecturaAnexo):
            dp._validar_portada_optica(self.PORTADA,59,self.perfil)
        with self.assertRaises(dp.ErrorLecturaAnexo):
            dp._validar_portada_optica(self.PORTADA.replace('NEUROCIRUGIA ASENJO','OTRA INSTITUCION').replace('Neurocirugía Dr. Alfonso Asenjo','Otro Centro'),60,self.perfil)

    def test_digital_no_invoca_ocr(self):
        import derivados_extraccion as publicador
        with patch.object(dp,'leer_anexo_optico') as lector:
            campos,estado=publicador.extraer(self.PORTADA,b'pdf','Litio - INCA',laboratorio=self.LAB,modalidad_optica=False)
            lector.assert_not_called()
        self.assertFalse(campos)
        self.assertNotEqual(estado.estado,'coincidencia')

    def test_referencia_usa_emision_no_revision(self):
        import referencias_apa as apa
        f=apa.fuente_pdf('nombre arbitrario.pdf',b'',texto_reconocido=self.PORTADA)
        self.assertEqual(apa.referencia_apa_markdown(f),'Instituto de Neurocirugía Dr. Alfonso Asenjo, Unidad de Laboratorio. (2023). *Manual toma de muestras* (versión 5).')
        self.assertFalse(f.codigo_documental)

    def test_campos_dudosos_no_se_proponen(self):
        import ocr_documentos_escaneados as oe
        valores=(('Litio',False),('Sangre total',False),('',True),('Las 24 horas',False),('Ayuno',False),('48 horas',False),('Laboratorio INCA',False))
        fila={'pagina':30,'rectangulos':(), 'celdas':('Litio',), 'propio':True}
        with patch.object(oe,'releer_fila_optica',return_value=valores):
            c,ps,omitidos=dp.completar_anexo_optico(b'pdf',[fila],self.perfil)
        self.assertEqual(ps,(30,)); self.assertEqual(c['Plazo entrega resultados'],'48 horas')
        self.assertNotIn('Estabilidad de la muestra',c); self.assertIn('Estabilidad de la muestra',omitidos)
        self.assertNotIn('Condiciones de envío al Laboratorio',c); self.assertNotIn('Referencias',c)

    def test_farmacos_agrupados_y_abreviaturas_lis(self):
        grupo1='Niveles Plasmáticos Primidona, Fenobarbital Fenitoina,Carbamazepi na Acido Valproico.'
        grupo2='Niveles Plasmáticos Oxcarbazepina, Lamotrigina Levetiracetam'
        for nombre,grupo,ajeno in (
            ('AC. VALPROICO NIVEL PLAS.',grupo1,grupo2),
            ('CARBAMAZEPINA NIVEL PLAS.',grupo1,grupo2),
            ('FENITOINA NIVEL PLAS.',grupo1,grupo2),
            ('FENOBARITAL NIVEL PLAS.',grupo1,grupo2),
            ('PRIMIDONA NIVEL PLAS.',grupo1,grupo2),
            ('OXCARBAZEPINA (TRILEPTAL)',grupo2,grupo1),
            ('LAMOTRIGINA NIVEL PLAS.',grupo2,grupo1),
            ('LEVETIRACETAM NIVEL PLAS.',grupo2,grupo1)):
            with self.subTest(lis=nombre):
                for variante in (nombre,nombre+' - INCA'):
                    self.assertGreaterEqual(adapt._puntaje_examen_anexo_optico(variante,grupo,self.perfil),.97)
                    self.assertLess(adapt._puntaje_examen_anexo_optico(variante,ajeno,self.perfil),.88)
        for nombre in ('LITIO EXT','LITIO, NIVEL PLAS.'):
            self.assertGreaterEqual(adapt._puntaje_examen_anexo_optico(nombre,'Litio',self.perfil),.97)
        for nombre in ('NIVELES PLASMATICOS','AC VALPROICO PED','CARBAMAZEPINA - REDLAB','CARBAMAZEPINA Y LAMOTRIGINA'):
            self.assertLess(adapt._puntaje_examen_anexo_optico(nombre,grupo1,self.perfil),.88)
            self.assertLess(adapt._puntaje_examen_anexo_optico(nombre,grupo2,self.perfil),.88)
        self.assertLess(adapt._puntaje_examen_anexo_optico('VANCOMICINA NIVEL PLASM PED','Niveles Plasmáticos Vancomicina',self.perfil),.88)
        self.assertLess(adapt._puntaje_examen_anexo_optico('CARBAMAZEPINA NIVEL PLAS.',grupo1,next(p for p in dp.perfiles() if p.get('motor')=='anexo_examenes')),.88)

    def test_grupo_duplicado_no_se_elige_automaticamente(self):
        grupos={
            'a':{'nombre':'Niveles Plasmáticos Ácido Valproico y Fenitoína','filas':[]},
            'b':{'nombre':'Niveles Plasmáticos Ácido Valproico y Primidona','filas':[]},
        }
        with patch.object(dp,'leer_anexo_optico',return_value=(grupos,(30,))), patch.object(dp,'completar_anexo_optico') as completar:
            c,s=adapt.extraer(self.PORTADA,b'pdf','AC. VALPROICO NIVEL PLAS.',laboratorio=self.LAB,modalidad_optica=True)
            self.assertFalse(c); self.assertEqual(s.estado,'ambiguo'); completar.assert_not_called()

    def test_manual_original_nombres_lis_farmacos(self):
        import os
        import derivados_extraccion as publicador
        ruta=os.environ.get('SIGIP_PDF_INCA_PRUEBA')
        if not ruta:self.skipTest('Manual institucional externo no proporcionado')
        pdf=Path(ruta).read_bytes()
        texto,_=dp.texto_anexo_optico(pdf,self.LAB)
        for nombres,plazo in (
            (('AC. VALPROICO NIVEL PLAS.','CARBAMAZEPINA NIVEL PLAS.','FENITOINA NIVEL PLAS.','FENOBARITAL NIVEL PLAS.','PRIMIDONA NIVEL PLAS.'),'48 horas'),
            (('OXCARBAZEPINA (TRILEPTAL)','LAMOTRIGINA NIVEL PLAS.','LEVETIRACETAM NIVEL PLAS.'),'72 horas'),
            (('LITIO EXT','LITIO, NIVEL PLAS.'),'48 horas')):
            for nombre in nombres:
                with self.subTest(lis=nombre):
                    c,s=publicador.extraer(texto,pdf,nombre,laboratorio=self.LAB,modalidad_optica=True)
                    self.assertEqual(s.estado,'coincidencia',s.detalle); self.assertEqual(s.paginas,(30,))
                    self.assertEqual(len(c),6); self.assertIn('Sangre Total',c['Muestra requerida y recipiente'])
                    self.assertIn(plazo,c['Plazo entrega resultados']); self.assertIn('12:00',c['Procesamiento de muestras'])
                    self.assertIn('4 horas',c['Estabilidad de la muestra']); self.assertIn('pre dosis',' '.join(c['Preparación del paciente'].split()))
                    self.assertNotIn('72 horas' if plazo=='48 horas' else '48 horas',c['Plazo entrega resultados'])
        for nombre in ('VANCOMICINA NIVEL PLASM PED','AC VALPROICO PED','NIVELES PLASMATICOS','CARBAMAZEPINA - REDLAB','LITIO ORINA'):
            with self.subTest(no_equivalente=nombre):
                c,s=publicador.extraer(texto,pdf,nombre,laboratorio=self.LAB,modalidad_optica=True)
                self.assertFalse(c); self.assertNotEqual(s.estado,'coincidencia')

    def test_manual_original_ocr_y_todas_las_prestaciones_propias(self):
        import os
        import ast
        import referencias_apa as apa
        ruta=os.environ.get('SIGIP_PDF_INCA_PRUEBA')
        if not ruta:self.skipTest('Manual institucional externo no proporcionado')
        pdf=Path(ruta).read_bytes()
        # Ejercitar la entrada real de lectura de la aplicación sin iniciar Streamlit.
        fuente=(Path(__file__).resolve().parents[1]/'app.py').read_text(encoding='utf8')
        nodo=next(n for n in ast.parse(fuente).body if isinstance(n,ast.FunctionDef) and n.name=='extract_pdf_text')
        contexto={'dper':dp}
        exec(compile(ast.Module(body=[nodo],type_ignores=[]),'app.py','exec'),contexto)
        texto,metodo=contexto['extract_pdf_text'](pdf,'INCA.pdf','Litio - INCA',manual_procedimiento=True,laboratorio_anexo=self.LAB)
        self.assertIn('OCR',metodo)
        grupos,paginas=dp.leer_anexo_optico(pdf,None,self.perfil)
        self.assertEqual(len(grupos),98)
        propios=[g for g in grupos.values() if any(f['propio'] for f in g['filas'])]
        self.assertEqual(len(propios),36)
        for g in propios:
            with self.subTest(examen=g['nombre']):
                c,s=adapt.extraer(texto,pdf,g['nombre']+' - INCA',laboratorio=self.LAB,modalidad_optica=True)
                self.assertEqual(s.estado,'coincidencia',s.detalle)
                self.assertTrue(c); self.assertNotIn('Referencias',c)
                self.assertTrue(set(s.paginas)<=set(f['pagina'] for f in g['filas'] if f['propio']))
        for nombre in ('Ferritina','Procalcitonina','Cortisol AM','Ácido úrico','VIH','LITIO - REDLAB'):
            with self.subTest(externo=nombre):
                c,s=adapt.extraer(texto,pdf,nombre+' - INCA' if nombre!='LITIO - REDLAB' else nombre,laboratorio=self.LAB,modalidad_optica=True)
                self.assertFalse(c); self.assertNotEqual(s.estado,'coincidencia')
        import derivados_extraccion as publicador
        c,s=publicador.extraer(texto,pdf,'LITIO - INCA',laboratorio=self.LAB,modalidad_optica=True)
        self.assertEqual(s.paginas,(30,)); self.assertIn('Tubo Tapa Roja',c['Muestra requerida y recipiente'])
        self.assertIn('48 horas',c['Plazo entrega resultados']); self.assertIn('12:00',c['Procesamiento de muestras'])
        c,s=adapt.extraer(texto,pdf,'GLUCOSA - INCA',laboratorio=self.LAB,modalidad_optica=True)
        self.assertEqual(s.paginas,(29,)); self.assertNotIn('Plazo entrega resultados',c)
        c,s=adapt.extraer(texto,pdf,'BUN - INCA',laboratorio=self.LAB,modalidad_optica=True)
        self.assertEqual(s.estado,'coincidencia'); self.assertIn('Nitrogeno Ureico Sanguineo',s.detalle)
        c,s=adapt.extraer(texto,pdf,'LITIO - INCA',paginas_permitidas=(28,29),laboratorio=self.LAB,modalidad_optica=True)
        self.assertFalse(c)
        f=apa.fuente_pdf('INCA.pdf',pdf,texto_reconocido=texto)
        self.assertEqual(f.anio,'2023');self.assertEqual(f.version,'5')


class PerfilINT(unittest.TestCase):
    LAB='Instituto Nacional del Tórax'

    def setUp(self):
        self.perfil=next(p for p in dp.perfiles() if p['id']=='int_anexo_examenes')

    def test_coincidencias_seguras(self):
        p=self.perfil
        for nombre,titulo in [('ADENOSINDEAMINASA (ADA)-INT','Adenosindeaminasa (ADA)'),
            ('CULTIVO ANAEROBIO HTX','CULTIVO ANAEROBIO'),
            ('CITOMEGALOVIRUS IGG - INT','IgG para Citomegalovirus'),
            ('LBA RCTO Y FORM. DIFERENCIAL','Recuento y fórmula lavado broncoalveolar')]:
            with self.subTest(nombre=nombre): self.assertGreaterEqual(adapt._puntaje_examen_anexo(nombre,titulo,p),.88)
        for nombre,titulo in [('ANTI LA','Anti Xa'),('CITOMEGALOVIRUS IGM','IgG para Citomegalovirus'),
            ('PROCALCITONINA - HOSMET','Procalcitonina'),('COMPLEMENTO C3 - C4 NIÑOS','Complemento C3 y C4'),
            ('VANCOMICINA NIVEL PLASM PED','Niveles de Vancomicina'),('PCR','Proteína C Reactiva (PCR)')]:
            with self.subTest(nombre=nombre): self.assertLess(adapt._puntaje_examen_anexo(nombre,titulo,p),.88)

    def test_columnas_y_plazos(self):
        campos=dp.completar_anexo_multiformato([{'muestra':'Sangre','recipiente':'Tubo rojo','preparacion':'No requiere ayuno','traslado_conservacion':'t° ambiente en\ncontenedor secundario\n4 horas 20-25°\n30 días -20°C','resultado_o_plazo':'Ambulatorio: 1 día'}])
        self.assertIn('Tubo rojo',campos['Muestra requerida y recipiente'])
        self.assertNotIn('30 días',campos['Condiciones de envío al Laboratorio'])
        self.assertIn('-20°C',campos['Estabilidad de la muestra'])
        self.assertEqual(campos['Plazo entrega resultados'],'Ambulatorio: 1 día')
        self.assertNotIn('Valores de referencia',campos)
        self.assertNotIn('Plazo entrega resultados',dp.completar_anexo_multiformato([{'resultado_o_plazo':'Negativo'}]))

    def test_manual_original_int(self):
        import os
        from referencias_apa import fuente_pdf
        ruta=os.environ.get('SIGIP_PDF_INT_PRUEBA')
        if not ruta: self.skipTest('Definir SIGIP_PDF_INT_PRUEBA para comprobar el PDF institucional.')
        b=Path(ruta).read_bytes()
        texto,metodo=dp.texto_anexo_digital(b,self.LAB)
        self.assertIn('catálogo digital',metodo)
        grupos,paginas=dp.leer_anexo_examenes(b,None,self.perfil)
        self.assertEqual(len(grupos),112)
        self.assertEqual(sum(len(g['filas']) for g in grupos.values()),132)
        for k,g in grupos.items():
            with self.subTest(nombre=g['nombre']):
                campos,s=adapt.extraer(texto,b,g['nombre']+' - INT',laboratorio=self.LAB,modalidad_optica=False)
                self.assertEqual(s.estado,'coincidencia',s.detalle)
                self.assertEqual(s.paginas,paginas[k]);self.assertTrue(campos)
                self.assertTrue(all(65<=n<=93 for n in s.paginas))
        for n,pags,frase in [('ADENOSINDEAMINASA (ADA)-INT',(65,),'líquido pleural'),('CULTIVO ANAEROBIO HTX',(83,84),'tejidos'),('ESTUDIO TBC EN ESPECTORACION',(88,89),'Expectoración'),('ESTUDIO TBC EN ORINA',(89,),'Orina'),('ESTUDIO TBC EN LIQUIDOS Y SEC.',(88,89),'Líquidos'),('PANEL VIRUS RESP MOLECULAR',(87,),'nasofaríngeo'),('PCR PNEUMOCYSTIS JIROVECII - INT',(87,88),'Lavado bronquial')]:
            with self.subTest(nombre=n):
                c,s=adapt.extraer(texto,b,n,laboratorio=self.LAB,modalidad_optica=False)
                self.assertEqual(s.estado,'coincidencia',s.detalle);self.assertEqual(s.paginas,pags)
                self.assertIn(frase, c['Muestra requerida y recipiente'].replace('\n',' '))
                if n=='ESTUDIO TBC EN ORINA': self.assertNotIn('Expectoración',c['Muestra requerida y recipiente'])
        for n in ('ANTI LA','CITOMEGALOVIRUS IGM','INSULINA - INT','AC. VALPROICO NIVEL PLAS.','PCR - INT','PROCALCITONINA - HOSMET','COMPLEMENTO C3 - C4 NIÑOS'):
            with self.subTest(nombre=n): self.assertFalse(adapt.extraer(texto,b,n,laboratorio=self.LAB)[0])
        self.assertFalse(adapt.extraer(texto,b,'CULTIVO CORRIENTE',paginas_permitidas=(82,83),laboratorio=self.LAB)[0])
        self.assertFalse(adapt.extraer(texto,b,'INSULINA',paginas_permitidas=(95,126),laboratorio=self.LAB)[0])
        ref=fuente_pdf('manual.pdf',b,texto_reconocido=texto)
        self.assertEqual((ref.autor,ref.anio,ref.version),('Instituto Nacional del Tórax','2025','01'))
