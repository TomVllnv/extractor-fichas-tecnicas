"""Pruebas del perfil hospitalario y regresiones de interfaz."""
import ast
from pathlib import Path
import unittest
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import derivados_adaptativo as adapt
import derivados_perfiles as perfiles

IC = """Laboratorio Citogenética UNIVERSIDAD DE CHILE
CARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRION VIVO
Instructivo para Toma de Muestras - Código: 304003
INSTRUCTIVO
Solicitar un tubo estéril con 5 ml de medio cultivo y 0,1 ml de heparina sódica.
La toma de muestra de vellosidad corial la efectúa el médico obstetra. Se debe tomar con técnica estéril al menos 15 - 20 mg.
La muestra no debe ser decidua materna; si no cumple se podrá rechazar la muestra.
TRASLADO DE MUESTRA
El transporte debe efectuarse de inmediato a temperatura ambiente (sin hielo).
ENTREGA DE EXAMENES
Un preinforme se entrega en 7 días hábiles y el informe final en 14 días hábiles.
"""
IP = """HOSPITAL CLINICO UNIVERSIDAD DE CHILE
Laboratorio Citogenética
CARIOGRAMA EN VELLOSIDAD CORIAL DE EMBRIÓN VIVO
Instructivo para pacientes
Código:304003
INSTRUCCIONES
Es requisito la realización de una ecografía diagnóstica en nuestro centro.
RESULTADO DE EXAMEN
En 7 días hábiles un preinforme y en los 20 días hábiles se entrega el informe final.
"""


class HospitalYArea(unittest.TestCase):
    def test_perfil_seleccion_laboratorio(self):
        perfil, _, incompatible = perfiles.seleccionar_perfil(
            'Hospital Clínico de la Universidad de Chile', IC)
        self.assertFalse(incompatible)
        self.assertEqual(perfil['id'], 'hospital_clinico_uchile_instructivo')

    def test_instructivos_mismo_examen_y_plazos_distintos(self):
        a, sa = adapt.extraer(IC, None, 'CARIograma en vellosidad corial de embrión vivo',
                            laboratorio='Hospital Clínico de la Universidad de Chile')
        b, sb = adapt.extraer(IP, None, 'CARIograma en vellosidad corial de embrión vivo',
                            laboratorio='Hospital Clínico de la Universidad de Chile')
        self.assertEqual(sa.estado, 'coincidencia')
        self.assertEqual(sb.estado, 'coincidencia')
        self.assertIn('14 días', a['Plazo entrega resultados'])
        self.assertIn('20 días', b['Plazo entrega resultados'])
        self.assertIn('Procedimiento de toma de muestras', a)
        self.assertIn('Preparación del paciente', b)

    def test_encargado_asocia_examen_y_perfil_sigue_siendo_institucional(self):
        datos, sel = adapt.extraer(IC, None, 'Cariograma en líquido amniótico',
                                  laboratorio='Hospital Clínico de la Universidad de Chile')
        self.assertEqual(sel.estado, 'coincidencia')
        self.assertIn('Muestra requerida y recipiente', datos)
        datos, sel = adapt.extraer(IC, None, 'Cariograma en vellosidad corial de embrión vivo',
                                  laboratorio='Barnafi Krause')
        self.assertEqual(datos, {})
        self.assertEqual(sel.estado, 'laboratorio_incompatible')

    def test_bloqueo_referencias_eliminado_y_area_aviso(self):
        texto = (ROOT / 'app.py').read_text(encoding='utf-8')
        ast.parse(texto)
        self.assertNotIn('params.data[\'Campo\'] !== \'Referencias\'', texto)
        self.assertIn('otras_areas_para_examen', texto)
        self.assertIn('instructivo_perfil', texto)


if __name__ == '__main__':
    unittest.main()
