"""Pruebas de guardado selectivo, autorización y concurrencia real SQLite."""
import ast
import io
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
import cola_fichas as cf
import gestion_compartida as gp

ROOT = Path(__file__).resolve().parents[1]
CODIGO = (ROOT/'app.py').read_text(encoding='utf-8')
ARBOL = ast.parse(CODIGO)


def cargar(nombres, entorno):
    nodos = [n for n in ast.parse(CODIGO).body if isinstance(n, ast.FunctionDef) and n.name in nombres]
    for nodo in nodos:
        nodo.decorator_list = []
    exec(compile(ast.Module(body=nodos, type_ignores=[]), 'app.py', 'exec'), entorno)


def norm(s):
    return re.sub(r'\s*:\s*$', '', str(s or '').strip().casefold())


def libro(datos):
    wb = Workbook()
    wb.remove(wb.active)
    for nombre, campos in datos.items():
        ws = wb.create_sheet(nombre[:31])
        ws.append(['Código', '0001'])
        ws.append(['Nombre LIS', nombre])
        ws.append(['Muestra', campos[0]])
        ws.append(['Estabilidad', campos[1]])
        ws.append(['Referencias', campos[2] if len(campos) > 2 else None])
        ws['B3'].font = Font(bold=True, name='Calibri', sz=12)
        ws.row_dimensions[3].height = 36
    b = io.BytesIO(); wb.save(b); wb.close(); return b.getvalue()


def ver(raw):
    w = load_workbook(io.BytesIO(raw), rich_text=True)
    try:
        return {s['B2'].value: tuple(s.cell(r,2).value for r in range(3,6)) for s in w}
    finally:
        w.close()


class FusionFichas(unittest.TestCase):
    campos = ['Código', 'Nombre LIS', 'Muestra', 'Estabilidad', 'Referencias']
    def setUp(self):
        self.base = libro({'A': ('origen','antiguo'), 'B': ('b','b'), 'C': ('c','c')})
        self.propuesta = libro({'A': ('mío','antiguo'), 'B': ('NO GUARDAR','b'), 'C': ('c','c')})
        self.vigente = libro({'A': ('otro','actualizado'), 'B': ('b nuevo','b'), 'D': ('d','d')})

    def plan(self, base=None, propuesta=None, vigente=None, examenes=('A',)):
        return cf.plan_guardado_fichas(base if base is not None else self.base,
            propuesta if propuesta is not None else self.propuesta,
            vigente if vigente is not None else self.vigente, examenes, self.campos, normalizar=norm)

    def test_forzar_solo_cambios_propios_y_fichas_confirmadas(self):
        p = self.plan()
        self.assertEqual(p['planes'][0]['campos'], ['muestra'])
        self.assertEqual(p['diferencias'][0]['Valor anterior'], 'otro')
        self.assertEqual(p['diferencias'][0]['Valor nuevo'], 'mío')
        resultado = cf.aplicar_plan_guardado(self.vigente, self.propuesta, p, normalizar=norm)
        self.assertEqual(ver(resultado), {'A': ('mío','actualizado',None), 'B': ('b nuevo','b',None), 'D': ('d','d',None)})

    def test_nueva_ficha_y_borrado_deliberado(self):
        nombre = 'EXAMEN CON NOMBRE LIS DE MAS DE TREINTA Y UN CARACTERES'
        propuesta = libro({'A': (None,'antiguo'), nombre: ('suero','4 h')})
        p = self.plan(propuesta=propuesta, examenes=('A',nombre))
        resultado = cf.aplicar_plan_guardado(self.vigente, propuesta, p, normalizar=norm)
        self.assertEqual(ver(resultado)['A'], (None,'actualizado',None))
        self.assertEqual(ver(resultado)[nombre], ('suero','4 h',None))
        w = load_workbook(io.BytesIO(resultado))
        self.assertTrue(w[nombre[:31]]['B3'].font.bold)
        self.assertEqual(w[nombre[:31]].row_dimensions[3].height,36)
        w.close()

    def test_sin_base_nueva_no_incorpora_hojas_ajenas(self):
        p = cf.plan_guardado_fichas(None, self.propuesta, None, ('A',), self.campos, normalizar=norm)
        res = cf.aplicar_plan_guardado(None, self.propuesta, p, normalizar=norm)
        self.assertEqual(set(ver(res)), {'A'})

    def test_texto_enriquecido_y_cero(self):
        ref = CellRichText('Documento ',TextBlock(InlineFont(i=True),'título'))
        propuesta = libro({'A': (0,'antiguo',ref)})
        p = self.plan(propuesta=propuesta)
        res = cf.aplicar_plan_guardado(self.vigente,propuesta,p,normalizar=norm)
        datos = ver(res)['A']
        self.assertEqual(datos[0],0); self.assertIsInstance(datos[2],CellRichText)
        self.assertTrue(datos[2][1].font.i)

    def test_no_copiar_otra_hoja_con_titulo_truncado_igual(self):
        x = 'NOMBRE MUY LARGO DE PRESTACION ABC UNO'
        y = 'NOMBRE MUY LARGO DE PRESTACION ABC DOS'
        propuesta = libro({x: ('x','x')})
        vigente = libro({y: ('y','y')})
        p = cf.plan_guardado_fichas(None,propuesta,vigente,(x,),self.campos,normalizar=norm)
        res = cf.aplicar_plan_guardado(vigente,propuesta,p,normalizar=norm)
        self.assertEqual(set(ver(res)),{x,y})
        w = load_workbook(io.BytesIO(res))
        self.assertTrue(all(len(t) <= 31 for t in w.sheetnames)); w.close()

    def test_guardado_repetido_no_reaplica_cambios_ya_guardados(self):
        p = cf.plan_guardado_fichas(self.propuesta,self.propuesta,self.vigente,('A',),self.campos,normalizar=norm)
        self.assertEqual(p['planes'][0]['campos'],[])
        self.assertEqual(ver(cf.aplicar_plan_guardado(self.vigente,self.propuesta,p,normalizar=norm)),ver(self.vigente))

    def test_concurrencia_real_y_auditoria(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = str(Path(d)/'test.db')
            gp.inicializar(ruta)
            gp.crear_usuario(ruta,'u1','PRIMER USUARIO','ClaveSegura123!')
            gp.crear_usuario(ruta,'u2','SEGUNDO USUARIO','ClaveSegura123!')
            with sqlite3.connect(ruta) as con:
                con.execute('CREATE TABLE libros (contenido BLOB)')
                con.execute('INSERT INTO libros VALUES (?)',(self.base,))
            def guardar(raw):
                return lambda con: con.execute('UPDATE libros SET contenido=?',(raw,))
            recurso='area:Derivados'
            gp.ejecutar_cambio(ruta,recurso,'u2',0,'Modificación',guardar(self.vigente))
            plan=self.plan(); resultado=cf.aplicar_plan_guardado(self.vigente,self.propuesta,plan,normalizar=norm)
            # Una autorización antigua jamás se convierte en un bypass general.
            with self.assertRaises(gp.ConflictoConcurrente):
                gp.ejecutar_cambio(ruta,recurso,'u1',0,'Forzar',guardar(resultado))
            gp.ejecutar_cambio(ruta,recurso,'u1',1,'Actualización forzada de ficha técnica: A',guardar(resultado),detalle='Revisión autorizada 1')
            with sqlite3.connect(ruta) as con:
                self.assertEqual(ver(con.execute('SELECT contenido FROM libros').fetchone()[0])['B'][0],'b nuevo')
                self.assertEqual(con.execute('SELECT revision_anterior,revision_nueva,nombre_actor FROM auditoria_cambios ORDER BY id DESC LIMIT 1').fetchone(),(1,2,'PRIMER USUARIO'))
            self.assertIn('forzada',gp.historial(ruta)[0][3])
            with self.assertRaises(gp.ConflictoConcurrente):
                gp.ejecutar_cambio(ruta,recurso,'u2',1,'Forzar',guardar(self.base))


    def test_lista_de_examenes_conserva_altas_y_filtros(self):
        import os
        from datetime import datetime
        from zoneinfo import ZoneInfo
        with tempfile.TemporaryDirectory() as tmp:
            ruta=str(Path(tmp)/'test.db')
            with sqlite3.connect(ruta) as con:
                con.execute('CREATE TABLE plantillas_area(area TEXT PRIMARY KEY,excel_bytes BLOB,fecha_actualizacion TEXT,nombre_archivo TEXT)')
                con.execute('CREATE TABLE examenes_area(area TEXT,nombre_examen TEXT,UNIQUE(area,nombre_examen))')
                con.execute("INSERT INTO examenes_area VALUES('Derivados','B')")
                con.execute("INSERT INTO examenes_area VALUES('Derivados','ALTA CONCURRENTE')")
                con.execute("INSERT INTO examenes_area VALUES('Otra área','AJENO')")
                env=dict(AREA_CONFIG={'Derivados':{}},DB_PATH=ruta,sqlite3=sqlite3,datetime=datetime,ZoneInfo=ZoneInfo,os=os,
                         nombres_hojas_plantilla=lambda a,b:['A','B','C'],nombre_area_visible=lambda a:a)
                cargar({'guardar_plantilla_area_db','actualizar_lista_area_conexion'},env)
                env['guardar_plantilla_area_db']('Derivados',self.propuesta,conexion=con,examenes_actualizados=['A'])
                self.assertEqual(set(con.execute('SELECT nombre_examen FROM examenes_area WHERE area=?',('Derivados',)).fetchall()),{('A',),('B',),('ALTA CONCURRENTE',)})
                con.execute("DELETE FROM examenes_area WHERE area='Derivados'")
                env['guardar_plantilla_area_db']('Derivados',self.propuesta,conexion=con,examenes_actualizados=['A'])
                self.assertEqual(set(con.execute('SELECT nombre_examen FROM examenes_area WHERE area=?',('Derivados',)).fetchall()),{('A',),('B',),('C',)})
                self.assertEqual(con.execute("SELECT nombre_examen FROM examenes_area WHERE area='Otra área'").fetchone(),('AJENO',))


class AperturaGuardado(unittest.TestCase):
    def setUp(self):
        self.estado = {'area_activa':'Derivados','usuario_acceso':'u','revision_plantilla_origen':{'revision':0},'_libro_origen_guardado':b'base'}
        self.st = MagicMock(); self.st.session_state=self.estado
        self.abrir_modal=Mock()
        self.preparar=Mock()
        self.orden=Mock()
        self.orden.attach_mock(self.preparar, 'preparar')
        self.orden.attach_mock(self.abrir_modal, 'abrir')
        self.env={'st':self.st,'cf':cf,'uuid4':uuid4,'AREA_CONFIG':{'Derivados':{}},'modal_confirmar_actualizacion_planilla':self.abrir_modal,'preparar_vista_guardado':self.preparar}
        cargar({'solicitar_actualizacion_planilla','_cerrar_planilla_por_x','ejecutar_gestor_dialogos','_cerrar_discrepancias_por_x'},self.env)

    def test_callback_anticipado_sin_segundo_rerun(self):
        self.env['solicitar_actualizacion_planilla']('Derivados',b'validado','A')
        self.assertEqual(self.estado['_solicitud_guardado_ficha']['contenido'],b'validado')
        self.assertTrue(self.env['ejecutar_gestor_dialogos'](solo_examenes=True))
        self.abrir_modal.assert_called_once_with()
        self.assertEqual([llamada[0] for llamada in self.orden.mock_calls], ['preparar', 'abrir'])
        self.st.rerun.assert_not_called()
        self.assertFalse(self.env['ejecutar_gestor_dialogos'](solo_examenes=True))
        self.env['_cerrar_planilla_por_x']()
        self.assertNotIn('_solicitud_guardado_ficha',self.estado)

    def test_error_preparacion_abre_dialogo_cancelable(self):
        self.env['solicitar_actualizacion_planilla']('Derivados',b'validado','A')
        self.preparar.side_effect=ValueError('libro dañado')
        self.assertTrue(self.env['ejecutar_gestor_dialogos'](solo_examenes=True))
        self.abrir_modal.assert_called_once_with(error_preparacion='libro dañado')
        self.st.rerun.assert_not_called()

    def test_marcador_final_despues_de_contenido(self):
        self.env['_contenido_confirmar_actualizacion_planilla']=Mock()
        orden=Mock()
        orden.attach_mock(self.env['_contenido_confirmar_actualizacion_planilla'], 'contenido')
        orden.attach_mock(self.st.html, 'html')
        cargar({'modal_confirmar_actualizacion_planilla'},self.env)
        self.env['modal_confirmar_actualizacion_planilla']()
        self.assertEqual([llamada[0] for llamada in orden.mock_calls], ['contenido','html'])
        self.assertIn('data-sigip-guardado-listo', self.st.html.call_args.args[0])

    def test_no_bypass_de_discrepancias(self):
        self.estado['conflictos_pendientes']={'A':{'pdf':'a'}}
        self.env['solicitar_actualizacion_planilla']('Derivados',b'validado','A')
        self.assertFalse(self.env['ejecutar_gestor_dialogos'](solo_examenes=True))
        self.abrir_modal.assert_not_called()

    def test_cache_de_resumen_invalidada_por_revision(self):
        estado = {'revision':1}
        gp_mock=SimpleNamespace(estado_recurso=Mock(side_effect=lambda *a: dict(estado)))
        leer=Mock(side_effect=lambda *a:(b'vigente',dict(estado)))
        plan=Mock(return_value={'resumen_actualizacion':{}})
        env=dict(st=self.st,gp=gp_mock,DB_PATH='db',obtener_plantilla_con_revision=leer,cf=SimpleNamespace(plan_guardado_fichas=plan),get_field_aliases=lambda a:[],norm=norm)
        cargar({'preparar_vista_guardado'},env)
        sol={'area':'Derivados','uid':'a','base':None,'contenido':b'nuevo','examenes':['A']}
        primera=env['preparar_vista_guardado'](sol)
        self.assertIs(env['preparar_vista_guardado'](sol),primera)
        plan.assert_called_once(); leer.assert_called_once()
        estado['revision']=2
        self.assertEqual(env['preparar_vista_guardado'](sol)['vigente']['revision'],2)
        self.assertEqual(plan.call_count,2)

    def test_autorizacion_vinculada_revision(self):
        self.assertIn('key=f"forzar_planilla_{clave_revision}"',CODIGO)
        self.assertIn('key=f"confirmar_planilla_generada_{clave_revision}"',CODIGO)
        self.assertIn('key=f"btn_confirmar_guardado_ficha_{clave_revision}"',CODIGO)
        self.assertIn('except gp.ConflictoConcurrente:',CODIGO)


if __name__ == '__main__':
    unittest.main()
