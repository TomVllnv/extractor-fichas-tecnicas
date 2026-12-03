"""El encargado elige la prestación; los títulos no bloquean documentos individuales."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import derivados_adaptativo as adapt
from instructivos_institucionales import verificar_alcance_documental

HOSPITAL = 'Hospital Clínico de la Universidad de Chile'
BK = 'Barnafi Krause'
INSTRUCTIVO = '''Hospital Clínico Universidad de Chile
NOMBRE DEL EXAMEN: FERRITINA
Instructivo para toma de muestras - Código: 543210
MUESTRA REQUERIDA: Suero en tubo seco.
PROCEDIMIENTO DE TOMA DE MUESTRAS
• Extraer sangre venosa por punción aséptica.
TRASLADO DE MUESTRA
• Trasladar a temperatura ambiente.
ENTREGA DE EXAMENES
• El informe final se entrega en 3 días hábiles.
'''
FICHA_BK = '''Laboratorio Barnafi Krause - Código BK: 34567
Formulario para entrega de información a pacientes ambulatorios
Nombre del examen: HEMOGLOBINA GLICOSILADA
Tiempo de respuesta: 2 días
Principio del método: HPLC
Propósito del examen: monitorización glicémica
Tipo de muestra requerida: Sangre total
Indicaciones toma de muestra: sangre en tubo EDTA
Condiciones de transporte: Refrigerado
Preparación del paciente: No requiere ayuno
Rango de referencia
Valor de referencia: 4.5-6%
'''


class PrevaleceSeleccionManual(unittest.TestCase):
    def test_instructivo_unico_no_exige_nombre_coincidente(self):
        for examen in ('FERRITINA', 'FERRITINA LIS BVC', 'OTRO EXAMEN SELECCIONADO'):
            with self.subTest(examen=examen):
                datos, s = adapt.extraer(INSTRUCTIVO, None, examen, laboratorio=HOSPITAL)
                self.assertEqual(s.estado, 'coincidencia')
                self.assertEqual(datos['Muestra requerida y recipiente'], 'Suero en tubo seco.')

    def test_perfil_bk_y_nombre_distinto_no_bloquean_ficha_individual(self):
        datos, s = adapt.extraer(FICHA_BK, None, 'PRESTACION ASIGNADA MANUALMENTE', laboratorio=BK)
        self.assertEqual(s.estado, 'coincidencia')
        self.assertIn('Muestra requerida y recipiente', datos)
        self.assertIn('Plazo entrega resultados', datos)

    def test_documento_con_dos_nombres_explicitos_requiere_separacion(self):
        mezcla = '''EXAMEN: FERRITINA
MUESTRA REQUERIDA: Suero en tubo seco.
EXAMEN: TSH
MUESTRA REQUERIDA: Sangre en tubo EDTA.
'''
        permitido, detalle = verificar_alcance_documental(mezcla)
        self.assertFalse(permitido)
        self.assertIn('varias prestaciones', detalle)
        datos, s = adapt.extraer(mezcla, None, 'FERRITINA', laboratorio=HOSPITAL)
        self.assertFalse(datos)
        self.assertEqual(s.estado, 'varias_prestaciones')

    def test_sin_examen_activo_no_se_acepta(self):
        datos, s = adapt.extraer(INSTRUCTIVO, None, '', laboratorio=HOSPITAL)
        self.assertEqual(datos, {})
        self.assertNotEqual(s.estado, 'coincidencia')

    def test_instructivos_con_mismo_codigo_en_varias_paginas(self):
        repetido = INSTRUCTIVO + '\n' + INSTRUCTIVO
        permitido, _ = verificar_alcance_documental(repetido)
        self.assertTrue(permitido)

    def test_nunca_arrastra_codigo_lis_desde_el_pdf(self):
        datos, s = adapt.extraer(INSTRUCTIVO, None, 'NOMBRE LIS ELEGIDO', laboratorio=HOSPITAL)
        self.assertEqual(s.estado, 'coincidencia')
        self.assertNotIn('Nombre LIS', datos)
        self.assertNotIn('Código', datos)


if __name__ == '__main__':
    unittest.main()
