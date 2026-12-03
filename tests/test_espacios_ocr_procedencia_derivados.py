"""Regresiones: espacios OCR y procedencia de campos extraídos en Derivados."""
import sys
from pathlib import Path
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))

from lenguaje_ocr import corregir_texto_lectura_optica
from procedencia_campos import procedencia_campo, PDF_ESCANEADO, PDF_TECNICO, MANUAL


class EspaciosOCR(unittest.TestCase):
    def test_articulos_pegados_a_palabras_documentales(self):
        ejemplos = {
            'Lamuestra fue recolectada.': 'La muestra fue recolectada.',
            'Lasmuestras se transportan.': 'Las muestras se transportan.',
            'Elresultado requiere revisión.': 'El resultado requiere revisión.',
            'lasmuestras deben refrigerarse.': 'las muestras deben refrigerarse.',
            'LAMUESTRA debe transportarse.': 'LA MUESTRA debe transportarse.',
            'Larecepción de muestras.': 'La recepción de muestras.',
        }
        for original, esperado in ejemplos.items():
            with self.subTest(original=original):
                self.assertEqual(corregir_texto_lectura_optica(original), esperado)

    def test_palabras_validas_valores_codigos_y_ocr_sin_confianza(self):
        ejemplos = (
            'Lactato 9.2 mmol/L y el valor 75 mg/dL.',
            'Elastasa y Lactosa.',
            'La muestra se analiza.',
            'LH 2.4 mUI/mL.',
            'Elbioensayo',  # Término desconocido: no inventar un espacio.
            'Se toma la muestra e informa al laboratorio.',
        )
        for texto in ejemplos:
            with self.subTest(texto=texto):
                self.assertEqual(corregir_texto_lectura_optica(texto), texto)

    def test_vinetas_y_espacios_en_misma_lectura(self):
        texto = 'INSTRUCTIVO\n• Lamuestra debe llegar inmediatamente.\n• Elresultado será registrado.\n'
        resultado = corregir_texto_lectura_optica(texto)
        self.assertIn('• La muestra debe llegar inmediatamente.', resultado)
        self.assertIn('• El resultado será registrado.', resultado)
        self.assertEqual(corregir_texto_lectura_optica(resultado), resultado)


class ProcedenciaDerivados(unittest.TestCase):
    def test_propuestas_escaneadas_y_digitales_tres_campos(self):
        for campo, valor in (
            ('Recepción de muestras', '• Se recibirán muestras hasta las 12:00.'),
            ('Procesamiento de muestras', '• Centrifugar durante 10 minutos.'),
            ('Valor crítico', 'Mayor que 80 U/L: comunicar al médico.'),
        ):
            for escaneado, fuente in ((True, PDF_ESCANEADO), (False, PDF_TECNICO)):
                with self.subTest(campo=campo, escaneado=escaneado):
                    fuentes, aplicada = procedencia_campo(
                        campo, valor, es_derivados=True, es_escaneado=escaneado,
                        campos_pdf={campo: valor})
                    self.assertEqual(fuentes, [fuente, MANUAL])
                    self.assertEqual(aplicada, fuente)
                    # Sin evidencia, no se inventa procedencia
                    self.assertIsNone(procedencia_campo(
                        campo, valor+' adicional', es_derivados=True,
                        es_escaneado=escaneado, campos_pdf={campo: valor})[1])
                    self.assertEqual(procedencia_campo(
                        campo, valor, es_derivados=True, es_escaneado=escaneado,
                        campos_pdf={campo: valor}, campos_editados={campo})[1], MANUAL)
                    self.assertEqual(procedencia_campo(
                        campo, valor, es_derivados=False, es_escaneado=escaneado,
                        campos_pdf={campo: valor})[0], [MANUAL])

    def test_eleccion_explicita_segundo_pdf_prevalece(self):
        for campo in ('Procesamiento de muestras', 'Valor crítico', 'Recepción de muestras'):
            with self.subTest(campo=campo):
                valor_pdf1 = 'Primera información.'
                valor_pdf2 = 'Información elegida del segundo documento.'
                fuentes, aplicada = procedencia_campo(
                    campo, valor_pdf2, es_derivados=True, es_escaneado=True,
                    campos_pdf={campo: valor_pdf1},
                    fuentes_resueltas={campo: {
                        'fuente': 'pdf', 'archivo': 'documento_b.pdf', 'valor': valor_pdf2}})
                self.assertEqual(fuentes, [PDF_ESCANEADO, MANUAL])
                self.assertEqual(aplicada, PDF_ESCANEADO)
                self.assertIsNone(procedencia_campo(
                    campo, valor_pdf2 + ' modificado', es_derivados=True,
                    es_escaneado=True, campos_pdf={campo: valor_pdf1},
                    fuentes_resueltas={campo: {'fuente': 'pdf', 'valor': valor_pdf2}})[1])

    def test_sin_propuesta_derivados_no_atribuye_pdf(self):
        for campo in ('Procesamiento de muestras','Valor crítico'):
            fuentes, utilizada = procedencia_campo(
                campo, 'Valor preexistente', es_derivados=True, es_escaneado=True)
            self.assertEqual(fuentes, [PDF_ESCANEADO, MANUAL])
            self.assertIsNone(utilizada)

    def test_interfaz_aplica_resultado_comun_a_todos_los_campos(self):
        fuente = (BASE/'app.py').read_text(encoding='utf8')
        self.assertIn('for fuente in prioridades', fuente)
        self.assertIn('es_derivados=(area_res == "Derivados")', fuente)
        self.assertIn('fuentes_resueltas=st.session_state.get(', fuente)


if __name__ == '__main__':
    unittest.main()
