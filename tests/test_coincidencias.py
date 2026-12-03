"""Pruebas sin modificar la base institucional. Ejecutar: python -m unittest discover -s tests"""
import sqlite3
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fuentes_documentales as fd
import cartera_crs as crs


class CoincidenciasGlobales(unittest.TestCase):
    def test_analito_prevalece_sobre_tecnica(self):
        objetivo = 'CITOMEGALOVIRUS PCR'
        sangre = fd.similitud_sugerencia_clinica(objetivo, 'CITOMEGALOVIRUS EN SANGRE PCR')[1]
        igg = fd.similitud_sugerencia_clinica(objetivo, 'CITOMEGALOVIRUS IGG')[1]
        carga = fd.similitud_sugerencia_clinica(objetivo, 'CARGA VIRAL CITOMEGALOVIRUS - HCM')[1]
        ajeno = fd.similitud_sugerencia_clinica(objetivo, 'ENTEROVIRUS PCR')[1]
        self.assertGreater(sangre, igg)
        self.assertGreater(igg, ajeno)
        self.assertGreater(carga, ajeno)
        self.assertGreaterEqual(igg, 0.55)
        self.assertLess(ajeno, 0.55)

    def test_otros_nombres_y_exacto(self):
        self.assertEqual(fd.similitud_sugerencia_clinica('FIBRINOGENO', 'FIBRINOGENO')[1], 1.0)
        self.assertGreater(fd.similitud_sugerencia_clinica('TOXOPLASMA IGG', 'TOXOPLASMA IGM')[1],
                           fd.similitud_sugerencia_clinica('TOXOPLASMA IGG', 'RUBEOLA IGG')[1])

    def test_carteras_ordenadas_y_variantes_visibles(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / 'test.db')
            with sqlite3.connect(db) as con:
                con.execute('CREATE TABLE cartera_examenes (nombre_examen TEXT, laboratorio TEXT)')
                con.execute('CREATE TABLE prestaciones_acreditacion (id INTEGER, prestacion TEXT, area TEXT, prestacion_norm TEXT, area_norm TEXT)')
                nombres = ['ENTEROVIRUS PCR', 'CITOMEGALOVIRUS IGG', 'GARDNERELLA PCR',
                           'CITOMEGALOVIRUS EN SANGRE PCR', 'CITOMEGALOVIRUS IGM',
                           'CARGA VIRAL CITOMEGALOVIRUS - HCM']
                for i, n in enumerate(nombres, 1):
                    con.execute('INSERT INTO cartera_examenes VALUES (?,?)', (n, 'Derivados'))
                    con.execute('INSERT INTO prestaciones_acreditacion VALUES (?,?,?,?,?)',
                                (i, n, 'Derivados', fd.normalizar(n), fd.area_equivalente('Derivados')))
            for candidatos in (crs.candidatos_cartera(db, 'CITOMEGALOVIRUS PCR', 'Derivados', 12, .55),
                               fd.candidatos_acreditacion(db, 'CITOMEGALOVIRUS PCR', 'Derivados', 12, .55)):
                nombres = [v[0] if len(v) == 3 else v[1] for v in candidatos]
                puntajes = [v[2] if len(v) == 3 else v[3] for v in candidatos]
                self.assertIn('CITOMEGALOVIRUS IGG', nombres)
                self.assertIn('CITOMEGALOVIRUS IGM', nombres)
                self.assertIn('CARGA VIRAL CITOMEGALOVIRUS - HCM', nombres)
                self.assertNotIn('ENTEROVIRUS PCR', nombres)
                self.assertEqual(puntajes, sorted(puntajes, reverse=True))


if __name__ == '__main__':
    unittest.main()
