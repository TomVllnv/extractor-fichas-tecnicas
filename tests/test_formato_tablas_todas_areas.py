"""El formato tabular debe ser reutilizable en todas las áreas y campos."""
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import formato_tablas as fmt
import derivados_adaptativo as dad


class TablasGenerales(unittest.TestCase):
    def test_matriz_estabilidad_y_ciclos(self):
        filas = [
            ['Muestra', 'T° Ambiente (20 ± 5 °C)', 'Refrigerada (2 a 8 °C)',
             'Congelada (-20 ± 2 °C)', 'Ciclos de descongelación'],
            ['Suero', 'Sin información', '72 hrs', '3 meses', '2'],
        ]
        self.assertEqual(fmt.matriz_vertical(filas),
                         'Muestra: Suero\nT° Ambiente (20 ± 5 °C): Sin información\n'
                         'Refrigerada (2 a 8 °C): 72 hrs\n'
                         'Congelada (-20 ± 2 °C): 3 meses\n'
                         'Ciclos de descongelación: 2')

    def test_tabla_de_referencia_otro_campo(self):
        filas = [['Grupo', 'Inferior', 'Superior'],
                 ['Adulto', '4,0', '11,0'], ['Pediátrico', '5,0', '15,0']]
        self.assertEqual(fmt.matriz_vertical(filas),
                         'Grupo: Adulto\nInferior: 4,0\nSuperior: 11,0\n\n'
                         'Grupo: Pediátrico\nInferior: 5,0\nSuperior: 15,0')

    def test_tabla_dos_columnas_parametro_valor(self):
        filas = [['Parámetro', 'Valor'], ['Temperatura', '2 a 8 °C'],
                 ['Tiempo', '48 hrs']]
        self.assertEqual(fmt.matriz_vertical(filas),
                         'Temperatura: 2 a 8 °C\nTiempo: 48 hrs')

    def test_huecos_no_desplazan_columnas(self):
        filas = [['Tipo', 'Ambiente', 'Congelación', 'Descongelaciones'],
                 ['Suero', '2 horas', '', '2']]
        texto = fmt.matriz_vertical(filas)
        self.assertIn('Ambiente: 2 horas', texto)
        self.assertIn('Descongelaciones: 2', texto)
        self.assertNotIn('Congelación:', texto)

    def test_no_adivina_encabezado_de_tabla_sin_evidencia(self):
        self.assertEqual(fmt.matriz_vertical([['Suero', '72 h']]), '')
        self.assertEqual(fmt.matriz_vertical([['Muestra'], ['Suero']]), '')

    def test_cadenas_tabulares_con_encabezados(self):
        texto = 'Suero: 4 mL | Recipiente: Tubo rojo | Transporte: Refrigerado'
        self.assertEqual(fmt.valor_vertical(texto),
                         'Suero: 4 mL\nRecipiente: Tubo rojo\nTransporte: Refrigerado')

    def test_no_altera_prosa_ni_listas_simples(self):
        for texto in ('PCR | ELISA', 'El paciente puede esperar A | B.',
                      'Hb < 8 g/dL | Hto < 24 %', '• Mantener el tubo en frío'):
            self.assertEqual(fmt.valor_vertical(texto), texto)

    def test_todos_los_campos_sin_modificar_referencias_manual(self):
        datos = {
            'Estabilidad de la muestra': 'Ambiente: 2 h | Refrigerada: 72 h',
            'Valores de referencia': 'Adulto: 4–10 | Pediátrico: 5–15',
            'Procesamiento de muestras': 'Centrifugación: 10 min | Conservación: Frío',
            'Referencias': 'Instituto de Salud | Santiago: Chile',
            'Nombre LIS': 'PCR | ADN',
        }
        res = fmt.campos_verticales(datos)
        self.assertEqual(res['Estabilidad de la muestra'], 'Ambiente: 2 h\nRefrigerada: 72 h')
        self.assertEqual(res['Valores de referencia'], 'Adulto: 4–10\nPediátrico: 5–15')
        self.assertIn('\n', res['Procesamiento de muestras'])
        self.assertEqual(res['Referencias'], datos['Referencias'])
        self.assertEqual(res['Nombre LIS'], datos['Nombre LIS'])

    def test_cartera_tabular_en_derivados_sin_barras(self):
        res = dad._campos_tabla(
            ['tipo de muestra', 'recipiente', 'volumen minimo', 'transporte'],
            [['Suero', 'Tubo estéril', '2 mL', 'Frío']])
        self.assertIn('Muestra: Suero\nRecipiente: Tubo estéril\nVolumen mínimo: 2 mL',
                      res['Muestra requerida y recipiente'])
        self.assertNotIn(' | ', res['Muestra requerida y recipiente'])

    def test_matriz_pdf_digital_ya_asociada_con_campo(self):
        import fitz
        with fitz.open() as pdf:
            pagina = pdf.new_page()
            for j, col in enumerate(['Muestra', 'Ambiente', 'Refrigerada', 'Ciclos']):
                x=40+j*130
                pagina.insert_text((x+4, 70), col, fontsize=9)
                pagina.draw_rect(fitz.Rect(x,55,x+130,90), color=(0,0,0))
            for j, val in enumerate(['Suero','Sin información','72 horas','2 ciclos']):
                x=40+j*130
                pagina.insert_text((x+4, 112), val, fontsize=9)
                pagina.draw_rect(fitz.Rect(x,90,x+130,132), color=(0,0,0))
            data=pdf.tobytes()
        salida = fmt.recuperar_matrices_en_campos(
            {'Estabilidad de la muestra': 'Suero: Sin información | Refrigerada: 72 horas | Ciclos: 2 ciclos'},
            data)
        self.assertIn('Refrigerada: 72 horas', salida['Estabilidad de la muestra'])
        self.assertIn('Ciclos: 2 ciclos', salida['Estabilidad de la muestra'])
        self.assertNotIn(' | ', salida['Estabilidad de la muestra'])

    def test_no_sobrescribe_datos_clinicos_por_coincidencias_fortuitas(self):
        import fitz
        with fitz.open() as pdf:
            pagina = pdf.new_page()
            for j, col in enumerate(['Grupo', 'Edad', 'Valor']):
                x=40+j*150
                pagina.insert_text((x+4, 70), col)
                pagina.draw_rect(fitz.Rect(x,55,x+150,90),color=(0,0,0))
            for j, val in enumerate(['Adulto','40 años','No aplica']):
                x=40+j*150
                pagina.insert_text((x+4,110), val)
                pagina.draw_rect(fitz.Rect(x,90,x+150,130),color=(0,0,0))
            data=pdf.tobytes()
        campos={'Información clínica':'La muestra debe mantenerse refrigerada, evitando un manejo no adecuado.'}
        self.assertEqual(fmt.recuperar_matrices_en_campos(campos,data),campos)

    def test_la_app_normaliza_antes_de_guardar_procedencias(self):
        app = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertIn('encontrados = fmt.campos_verticales(encontrados)', app)
        self.assertIn('parsed_pdf_data = fmt.campos_verticales(parsed_pdf_data)', app)
        self.assertLess(app.index('parsed_pdf_data = fmt.campos_verticales(parsed_pdf_data)'),
                        app.index('if info_cartera:\n                                for campo in campos_comparables:'))


class CitasEnRotulos(unittest.TestCase):
    def test_cita_aplanada_al_inicio_de_clinica(self):
        texto = 'Para evaluar la calidad de la muestra seminal se realiza el Espermiograma.'
        for prefijo in ('1,2: ', '¹,²: ', '¹²: '):
            with self.subTest(prefijo=prefijo):
                self.assertEqual(fmt.campos_verticales({'Información clínica': prefijo + texto})['Información clínica'], texto)

    def test_conservar_datos_numericos_y_exponentes(self):
        datos = {'Valor crítico': '1,2: 5 mg/L', 'Valores de referencia': '≥ 7,2',
                 'Información clínica': '10⁶ células por mL. Factor V.'}
        salida = fmt.campos_verticales(datos)
        self.assertEqual(salida, datos)


if __name__ == '__main__':
    unittest.main()
