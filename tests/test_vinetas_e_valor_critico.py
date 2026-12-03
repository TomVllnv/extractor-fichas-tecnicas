"""Regresiones de viñetas OCR confundidas con e y límites críticos explícitos.

Casos sintéticos para distintos exámenes: no se fijan valores clínicos en el motor.
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lenguaje_ocr import corregir_texto_lectura_optica
import instructivos_institucionales as instructivos
import derivados_estructurado as estructurado
import derivados_adaptativo as adaptativo

HOSPITAL = 'Hospital Clínico de la Universidad de Chile'


class VinetasErroneas(unittest.TestCase):
    def test_dos_vinetas_como_e_se_reconstruyen(self):
        texto = ('INSTRUCTIVO\n'
                 'e Solicitar un tubo estéril antes de efectuar la toma.\n'
                 'e Recolectar la muestra con técnica aséptica indicada.\n')
        esperado = ('INSTRUCTIVO\n'
                    '• Solicitar un tubo estéril antes de efectuar la toma.\n'
                    '• Recolectar la muestra con técnica aséptica indicada.\n')
        self.assertEqual(corregir_texto_lectura_optica(texto), esperado)
        self.assertEqual(corregir_texto_lectura_optica(esperado), esperado)

    def test_e_aislada_o_e_con_raya(self):
        texto = ('INSTRUCTIVO\ne\nSolicitar un tubo estéril antes de efectuar la toma.\n'
                 'e- Recolectar la muestra mediante técnica aséptica.\n')
        resultado = corregir_texto_lectura_optica(texto)
        self.assertEqual(resultado.count('• '), 2)
        self.assertIn('• Solicitar un tubo', resultado)
        self.assertIn('• Recolectar', resultado)

    def test_e_cercana_a_una_vineta_reconocida(self):
        texto = ('RECEPCIÓN DE MUESTRAS\n'
                 '• Coordinar previamente la recepción de las muestras.\n'
                 'e Verificar la identificación antes de procesar.\n')
        self.assertIn('• Verificar', corregir_texto_lectura_optica(texto))

    def test_no_reescribe_conjunciones_ni_unidades(self):
        texto = ('Las solicitudes incluyen ensayos\n'
                 'e información de identificación.\n'
                 'E 12 unidades\n'
                 'e-mail: ejemplo@example.org\n'
                 'No hubo viñetas en este párrafo.\n')
        self.assertEqual(corregir_texto_lectura_optica(texto), texto)

    def test_sin_evidencia_no_inventa_vineta(self):
        texto = 'Descripción de un parámetro.\ne Solicitar un tubo estéril antes de efectuar la toma.\n'
        self.assertEqual(corregir_texto_lectura_optica(texto), texto)

    def test_pdf_escaneado_del_hospital_con_e_y_campos(self):
        texto = '''Hospital Clínico Universidad de Chile
EXAMEN: PANEL DE ESTUDIO X
INSTRUCTIVO
e Solicitar un tubo estéril con medio de transporte, antes del procedimiento.
e Extraer muestra de sangre venosa mediante técnica estéril y depositar en tubo.
TRASLADO DE MUESTRA
e Trasladar de inmediato la muestra a temperatura ambiente sin hielo.
RECEPCIÓN DE MUESTRAS
e Recibir las muestras durante el horario previamente coordinado.
ENTREGA DE EXÁMENES
e El informe final se entregará en 3 días hábiles.
'''
        datos, sel = adaptativo.extraer(texto, None, 'EXAMEN ELEGIDO', laboratorio=HOSPITAL)
        self.assertEqual(sel.estado, 'coincidencia')
        for campo in ('Muestra requerida y recipiente',
                      'Procedimiento de toma de muestras',
                      'Condiciones de envío al Laboratorio',
                      'Recepción de muestras', 'Plazo entrega resultados'):
            self.assertTrue(datos[campo].startswith('• '), (campo, datos))
        self.assertNotIn('Valor crítico', datos)


class CriticosDocumentados(unittest.TestCase):
    def test_encabezado_valores_de_panico_en_instructivo(self):
        t = '''Hospital Clínico Universidad de Chile
EXAMEN: PERFIL Y
VALORES DE PÁNICO
e Valor inferior a 2,5 mmol/L: avisar al médico de inmediato.
e Valor superior a 8,5 mmol/L: comunicar al médico responsable.
VALORES DE REFERENCIA
Intervalo normal entre 3,5 y 5,5 mmol/L.
'''
        datos, sel = adaptativo.extraer(t, None, 'PERFIL SIN REGLAS CLÍNICAS', laboratorio=HOSPITAL)
        self.assertEqual(sel.estado, 'coincidencia')
        self.assertIn('2,5 mmol/L', datos['Valor crítico'])
        self.assertIn('8,5 mmol/L', datos['Valor crítico'])
        self.assertTrue(datos['Valor crítico'].startswith('• '))
        self.assertIn('3,5', datos['Valores de referencia'])
        self.assertNotIn('3,5', datos['Valor crítico'])

    def test_mencion_explicita_en_instructivo_general(self):
        t = ('INSTRUCTIVO\n'
             'e Si el resultado supera el valor crítico de 120 unidades, avisar al médico.\n'
             '• Trasladar la muestra de forma inmediata y segura.\n')
        datos = instructivos.extraer_instructivo(t)
        self.assertEqual(datos['Valor crítico'],
                         '• Si el resultado supera el valor crítico de 120 unidades, avisar al médico.')

    def test_etiquetas_de_alerta_en_ficha_estructurada(self):
        for etiqueta in ('Resultados críticos', 'Valor de alarma', 'Valores de pánico', 'Umbral de alerta'):
            with self.subTest(etiqueta=etiqueta):
                datos = estructurado.extraer_ficha_derivados(
                    f'{etiqueta}: Superior a 95 U/L.\nValores de referencia: Hasta 60 U/L.\n')
                self.assertEqual(datos['Valor crítico'], 'Superior a 95 U/L.')
                self.assertEqual(datos['Valores de referencia'], 'Hasta 60 U/L.')

    def test_sin_critico_explicito_no_se_infiere(self):
        texto = '''Hospital Clínico Universidad de Chile
EXAMEN: PRUEBA DE CONTROL
CRITERIOS DE RECHAZO
• No se reciben muestras después de las 12:00 horas.
VALORES DE REFERENCIA
• Intervalo de referencia entre 4 y 8 unidades.
'''
        datos = instructivos.extraer_instructivo(texto)
        self.assertNotIn('Valor crítico', datos)
        self.assertIn('Criterios de rechazo', datos)
        self.assertIn('Valores de referencia', datos)


if __name__ == '__main__':
    unittest.main()
