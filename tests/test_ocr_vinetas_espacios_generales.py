"""Regresiones OCR independientes del área, laboratorio y nombre del examen."""
from __future__ import annotations
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lenguaje_ocr import corregir_texto_lectura_optica
from ocr_documentos_escaneados import reconstruir_lineas_rapidocr


class ReconocimientoGeneralDeTexto(unittest.TestCase):
    def test_angulo_seguido_de_palabras_unidas(self):
        texto = ('INSTRUCCIONES\n'
                 '« Esrequisito presentar orden médica antes de la toma de muestra.\n'
                 '« Lamuestra debe trasladarse en un recipiente estéril.\n')
        esperado = ('INSTRUCCIONES\n'
                    '• Es requisito presentar orden médica antes de la toma de muestra.\n'
                    '• La muestra debe trasladarse en un recipiente estéril.\n')
        self.assertEqual(corregir_texto_lectura_optica(texto), esperado)
        self.assertEqual(corregir_texto_lectura_optica(esperado), esperado)

    def test_bullet_en_otro_documento_sin_encabezado_inmediato(self):
        texto = '« Esrequisito preparar la muestra antes del procesamiento.\n'
        self.assertEqual(corregir_texto_lectura_optica(texto),
                         '• Es requisito preparar la muestra antes del procesamiento.\n')

    def test_uniones_nuevas_que_no_estaban_en_listas_originales(self):
        ejemplos = {
            'Elpaciente debe estar en ayuno.': 'El paciente debe estar en ayuno.',
            'Esrequisito usar un tubo.': 'Es requisito usar un tubo.',
            'Lamuestradebe trasladarse.': 'La muestra debe trasladarse.',
            'Noserecibirá ninguna muestra.': 'No se recibirá ninguna muestra.',
            'muestradebe conservarse.': 'muestra debe conservarse.',
            'sangrevenosa': 'sangre venosa',
            'procedimientodeextracción': 'procedimiento de extracción',
            'Esrequisitoparalatoma': 'Es requisito para la toma',
        }
        for entrada, esperado in ejemplos.items():
            with self.subTest(entrada=entrada):
                self.assertEqual(corregir_texto_lectura_optica(entrada), esperado)

    def test_no_separar_palabras_correctas_o_elementos_medicos(self):
        ejemplos = (
            'vellosidad corial y procesamiento.',
            'La muestra se procesará y deberá refrigerarse.',
            'Elastasa, Lactato y bioensayo.',
            'BVC PCR/RT-PCR 1,5 mmol/L 80 mg/dL.',
            'Es requisito presentar la orden médica.',
            '« Es requisito conservar la muestra »',
            'La solicitud contiene e información clínica.',
            'e-mail para el paciente.',
        )
        for entrada in ejemplos:
            with self.subTest(entrada=entrada):
                self.assertEqual(corregir_texto_lectura_optica(entrada), entrada)

    def test_no_separar_cita_literal_en_el_inicio(self):
        texto = ('INSTRUCTIVO\n'
                 '« Esta frase es una cita textual y conserva las comillas »\n')
        self.assertEqual(corregir_texto_lectura_optica(texto), texto)

    def test_texto_real_de_citogenetica_preserva_palabras_medicas(self):
        texto = ('TRASLADO DE MUESTRA\n'
                 '• Eltransporte de la vellosidad corial debe efectuarse de inmediato.\n'
                 'RECEPCIÓN DE MUESTRA\n'
                 '+ Noserecibirá ninguna muestra después de las 12:00 horas.\n')
        salida = corregir_texto_lectura_optica(texto)
        self.assertIn('• El transporte de la vellosidad corial debe', salida)
        self.assertIn('• No se recibirá ninguna muestra', salida)
        self.assertNotIn('vello sidad', salida)
        self.assertEqual(salida, corregir_texto_lectura_optica(salida))

    def test_rapidocr_separa_fragmentos_en_mismo_renglon(self):
        def bbox(x0,y0,x1,y1):
            return [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
        tokens = [
            (bbox(15,10,70,26),'Es'),
            (bbox(80,11,180,27),'requisito'),
            (bbox(15,37,75,53),'La'),
            (bbox(85,37,180,53),'muestra'),
        ]
        self.assertEqual(reconstruir_lineas_rapidocr(tokens), 'Es requisito\nLa muestra')

    def test_rapido_no_rompe_lineas_si_detecta_caja_por_renglon(self):
        def bbox(y):
            return [[15,y],[180,y],[180,y+14],[15,y+14]]
        tokens = [(bbox(10),'Es requisito presentar orden.'),
                  (bbox(32),'La muestra se conserva.')]
        self.assertEqual(reconstruir_lineas_rapidocr(tokens),
                         'Es requisito presentar orden.\nLa muestra se conserva.')


if __name__ == '__main__':
    unittest.main()
