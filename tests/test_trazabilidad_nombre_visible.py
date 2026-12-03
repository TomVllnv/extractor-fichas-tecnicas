import sqlite3
from pathlib import Path
import tempfile
import unittest
import gestion_compartida as gp


class TrazabilidadNombreVisible(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ruta = str(Path(self.tmp.name) / 'datos.db')
        gp.inicializar(self.ruta)
        gp.crear_usuario(self.ruta, 'ADMIN', 'Administración', 'ClaveSegura123!')
        gp.crear_usuario(self.ruta, 'usuario1', 'NOMBRE APELLIDO', 'ClaveSegura123!')

    def tearDown(self):
        self.tmp.cleanup()

    def test_guardar_nombre_visible_sin_perder_identidad_ni_revision(self):
        gp.ejecutar_cambio(self.ruta,'area:Derivados','usuario1',0,'Actualizar ficha',lambda con: None)
        gp.registrar_acceso(self.ruta,'usuario1','Inicio de sesión')
        estado = gp.estado_recurso(self.ruta,'area:Derivados')
        self.assertEqual(estado['nombre_visible'],'NOMBRE APELLIDO')
        self.assertEqual(estado['usuario'],'usuario1')
        self.assertEqual(estado['revision'],1)
        self.assertEqual(gp.historial(self.ruta)[0][1],'NOMBRE APELLIDO')
        self.assertEqual(gp.historial_actividad(self.ruta)[0][1],'NOMBRE APELLIDO')
        with sqlite3.connect(self.ruta) as con:
            self.assertEqual(con.execute('SELECT usuario,nombre_actor FROM auditoria_cambios').fetchone(),('usuario1','NOMBRE APELLIDO'))
            con.execute("UPDATE usuarios_aplicacion SET usuario='cuenta_nueva',nombre_visible='NUEVO NOMBRE' WHERE usuario='usuario1'")
        gp.ejecutar_cambio(self.ruta,'area:Derivados','cuenta_nueva',1,'Actualizar ficha',lambda con: None)
        self.assertEqual([f[1] for f in gp.historial(self.ruta)],['NUEVO NOMBRE','NOMBRE APELLIDO'])
        self.assertEqual(gp.historial_actividad(self.ruta)[0][1],'NOMBRE APELLIDO')

    def test_migracion_legada_aditiva_e_idempotente(self):
        with sqlite3.connect(self.ruta) as con:
            for tabla in ('revisiones_recursos','auditoria_cambios','eventos_acceso'):
                con.execute(f'ALTER TABLE {tabla} DROP COLUMN nombre_actor')
            con.execute("INSERT INTO auditoria_cambios(fecha,usuario,recurso,accion,revision_anterior,revision_nueva) VALUES('2025','usuario1','area:Derivados','Actualizar',0,1)")
            con.execute("INSERT INTO auditoria_cambios(fecha,usuario,recurso,accion,revision_anterior,revision_nueva) VALUES('2025','cuenta_sin_identificar','area:Derivados','Actualizar',1,2)")
            con.execute("INSERT INTO eventos_acceso(fecha,usuario,evento) VALUES('2025','usuario1','Inicio')")
            con.execute("INSERT INTO revisiones_recursos(recurso,revision,actualizado_en,actualizado_por) VALUES('area:Derivados',2,'2025','usuario1')")
        gp.inicializar(self.ruta)
        gp.inicializar(self.ruta)
        self.assertEqual(gp.estado_recurso(self.ruta,'area:Derivados')['nombre_visible'],'NOMBRE APELLIDO')
        self.assertEqual([f[1] for f in gp.historial(self.ruta)],['Nombre visible no registrado','NOMBRE APELLIDO'])
        self.assertEqual(gp.historial_actividad(self.ruta)[0][1],'NOMBRE APELLIDO')
        self.assertEqual(gp.total_historial(self.ruta),2)
        self.assertTrue(gp.autenticar(self.ruta,'usuario1','ClaveSegura123!'))
