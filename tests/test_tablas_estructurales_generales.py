"""Tablas sin reglas por examen, área, campo o laboratorio.

Pruebas con PDF generados, sin extraer ni inventar datos clínicos.
"""
import io
import sys
import unittest
from pathlib import Path

import fitz
from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import formato_tablas as fmt
from ocr_documentos_escaneados import reconstruir_lineas_rapidocr


def dibujar(pag, filas, y=60, *, bordes=True):
    ancho = 165
    for i, fila in enumerate(filas):
        for j, celda in enumerate(fila):
            x = 45 + j * ancho
            top = y + i * 32
            if bordes:
                pag.draw_rect(fitz.Rect(x, top, x + ancho, top + 32), color=(0, 0, 0))
            if celda:
                pag.insert_text((x + 5, top + 18), celda, fontsize=9)


class TablasEstructuraGeneral(unittest.TestCase):
    def test_tabla_sin_titulos_explicitos_con_grupo_y_filas_continuadas(self):
        filas = [
            ['Grupo A', 'Fase inicial', '0.13 - 1.05'],
            ['', 'Fase intermedia', '0.27 - 2.41'],
            ['Grupo B', 'Fase inicial', '0.29 - 2.06'],
        ]
        self.assertEqual(fmt.matriz_vertical(filas),
                         'Grupo A\nFase inicial: 0.13 - 1.05\n'
                         'Fase intermedia: 0.27 - 2.41\n\n'
                         'Grupo B\nFase inicial: 0.29 - 2.06')

    def test_tabla_dos_columnas_sin_cabeceras_de_datos(self):
        filas = [['Transporte', '2 a 8 °C'], ['Recepción', '24 horas']]
        self.assertEqual(fmt.matriz_vertical(filas),
                         'Transporte: 2 a 8 °C\nRecepción: 24 horas')
        # Solo una fila textual no demuestra que exista una tabla.
        self.assertEqual(fmt.matriz_vertical([['Suero', '72 h']]), '')
        # La matriz delimitada por PDF sí puede contener una única fila.
        self.assertEqual(fmt.matriz_vertical([['Suero', '72 h']], desde_pdf=True),
                         'Suero: 72 h')

    def test_cabecera_tipo_grupo_rango_no_es_dato(self):
        filas = [['Grupo', 'Rango'], ['Adultos', '20 - 40'], ['Niños', '8 - 15']]
        salida = fmt.matriz_vertical(filas)
        self.assertEqual(salida, 'Grupo: Adultos\nRango: 20 - 40\n\n'
                                 'Grupo: Niños\nRango: 8 - 15')
        self.assertNotIn('Grupo: Rango', salida)

    def test_dos_niveles_de_encabezados_con_celda_fusionada(self):
        filas = [
            ['Muestra', 'Estabilidad', '', ''],
            ['Tipo', 'Ambiente', 'Refrigerada', 'Congelada'],
            ['Suero', '2 horas', '72 horas', '3 meses'],
        ]
        salida = fmt.matriz_vertical(filas)
        self.assertIn('Tipo: Suero', salida)
        self.assertIn('Estabilidad - Refrigerada: 72 horas', salida)
        self.assertNotIn('Congelada: 72 horas', salida)

    def test_tres_tablas_mismo_campo_se_conservan_sin_unir_las_celdas(self):
        with fitz.open() as doc:
            pag = doc.new_page()
            dibujar(pag, [['Edad', 'Grupo A'], ['1 a 5 años', '0.79 - 16.71'],
                          ['6 a 10 años', '0.13 - 2.28']], 55)
            dibujar(pag, [['Grupo B', 'Fase inicial', '0.13 - 1.05'],
                          ['', 'Fase siguiente', '0.27 - 2.41']], 210)
            dibujar(pag, [['Grupo C', '0.29 - 2.06']], 355)
            entrada = ('Edad Grupo A 1 a 5 años 0.79 - 16.71 '
                       '6 a 10 años 0.13 - 2.28 Grupo B Fase inicial 0.13 - 1.05 '
                       'Fase siguiente 0.27 - 2.41 Grupo C 0.29 - 2.06')
            salida = fmt.recuperar_matrices_en_campos(
                {'Cualquier campo futuro': entrada}, doc.tobytes())['Cualquier campo futuro']
        self.assertIn('Grupo A: 0.79 - 16.71', salida)
        self.assertIn('Fase inicial: 0.13 - 1.05', salida)
        self.assertIn('Fase siguiente: 0.27 - 2.41', salida)
        self.assertIn('Grupo C: 0.29 - 2.06', salida)
        self.assertNotIn(' | ', salida)
        wb = Workbook()
        wb.active['A1'] = salida
        archivo = io.BytesIO(); wb.save(archivo)
        self.assertEqual(load_workbook(io.BytesIO(archivo.getvalue())).active['A1'].value,
                         salida)

    def test_matriz_sin_bordes_en_pdf_digital(self):
        with fitz.open() as doc:
            pag = doc.new_page()
            dibujar(pag, [['Tipo', 'Ambiente', 'Refrigerada'],
                          ['Suero', '2 horas', '72 horas'],
                          ['Plasma', '1 hora', '12 horas']], bordes=False)
            datos = {'Estabilidad de la muestra':
                     'Tipo Ambiente Refrigerada Suero 2 horas 72 horas Plasma 1 hora 12 horas'}
            resultado = fmt.recuperar_matrices_en_campos(datos, doc.tobytes())
        self.assertIn('Tipo: Suero\nAmbiente: 2 horas\nRefrigerada: 72 horas',
                      resultado['Estabilidad de la muestra'])
        self.assertIn('Tipo: Plasma', resultado['Estabilidad de la muestra'])

    def test_no_reemplazar_prosa_ni_adjudicar_una_tabla_ambigua(self):
        with fitz.open() as doc:
            pag = doc.new_page()
            dibujar(pag, [['Tipo', 'Ambiente', 'Refrigerada'],
                          ['Suero', '2 horas', '72 horas']], 55)
            base = 'La muestra de suero debe permanecer estable bajo condiciones de transporte.'
            val = fmt.recuperar_matrices_en_campos({'Información clínica': base}, doc.tobytes())
            self.assertEqual(val['Información clínica'], base)
            misma = 'Tipo Ambiente Refrigerada Suero 2 horas 72 horas'
            ambiguos = fmt.recuperar_matrices_en_campos(
                {'Campo A': misma, 'Campo B': misma}, doc.tobytes())
            self.assertEqual(ambiguos, {'Campo A': misma, 'Campo B': misma})

    def test_rapidocr_espacios_y_columnas_no_se_confunden(self):
        def caja(x0, y0, x1, y1):
            return [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]
        tokens = [
            (caja(15,10,70,26), 'Muestra'),
            (caja(180,10,260,26), 'Refrigerada'),
            (caja(15,38,60,54), 'Suero'),
            (caja(180,38,240,54), '72 horas'),
            (caja(15,66,70,82), 'Plasma'),
            (caja(180,66,240,82), '12 horas'),
        ]
        texto = reconstruir_lineas_rapidocr(tokens)
        self.assertEqual(texto, 'Muestra\tRefrigerada\nSuero\t72 horas\nPlasma\t12 horas')
        self.assertEqual(fmt.valor_vertical(texto),
                         'Muestra: Suero\nRefrigerada: 72 horas\n\n'
                         'Muestra: Plasma\nRefrigerada: 12 horas')

    def test_tabla_texto_fragmentado_y_numeros_no_inferidos(self):
        filas = [['PARÁMETROS', 'LIMITESINFERIORESDE REFERENCIA'],
                 ['Volumen(ml)', '1 4(1 3 1 5),, -,'],
                 ['Concentración es perm ática(millones/ml)', '16(15 18) –'],
                 ['Morfología es perm ática(formasnormales)%', '4(3 9 4), -'],
                 ['Concentraciónleucocitos(millones/ml)', '<1']]
        salida = fmt.matriz_vertical(filas)
        self.assertIn('PARÁMETROS: Volumen (ml)', salida)
        self.assertIn('PARÁMETROS: Concentración espermática (millones/ml)', salida)
        self.assertIn('PARÁMETROS: Morfología espermática (formas normales) %', salida)
        self.assertIn('PARÁMETROS: Concentración leucocitos (millones/ml)', salida)
        for _, valor in filas[1:]:
            self.assertIn('LIMITES INFERIORES DE REFERENCIA: ' + valor, salida)
        datos = {'Valores de referencia': salida}
        self.assertEqual(fmt.campos_verticales(datos), datos)
        self.assertEqual(fmt.campos_con_numeros_dudosos(datos), ['Valores de referencia'])

    def test_recuperar_decimales_y_rangos_por_posicion_pdf(self):
        # PDF de prueba con puntuación emitida al final de la secuencia de
        # dibujo, pero situada correctamente en su celda visible.
        from unittest.mock import patch
        from pymupdf.table import Table
        with fitz.open() as doc:
            pag = doc.new_page()
            for y in (100, 130, 160, 190):
                pag.draw_line((50,y), (550,y))
            for x in (50, 270, 550):
                pag.draw_line((x,100), (x,190))
            for x,y,txt in ((55,120,'PARAMETROS'),
                            (275,120,'LIMITESINFERIORESDE REFERENCIA'),
                            (55,150,'Volumen(ml)'),
                            (55,180,'Concentracionleucocitos(millones/ml)')):
                pag.insert_text((x,y), txt, fontsize=10)
            for y, txt in ((150, '1,4 (1,3 - 1,5)'), (180, '39 (35 - 40)')):
                posiciones = []
                x = 275
                for c in txt:
                    if c != ' ':
                        posiciones.append((x,c))
                    x += fitz.get_text_length(c, fontsize=10)
                for x,c in sorted(posiciones, key=lambda p: p[1] in ',.-'):
                    pag.insert_text((x,y), c, fontsize=10)
            tabla = pag.find_tables().tables[0]
            original = tabla.extract()
            lectura = fmt.recuperar_matrices_en_campos(
                {'Valores de referencia':fmt.matriz_vertical(original)}, doc.tobytes())
            self.assertIn('1,4 (1,3 - 1,5)', lectura['Valores de referencia'])
            self.assertIn('39 (35-40)', lectura['Valores de referencia'].replace('39 (35 - 40)', '39 (35-40)'))
            # El mismo resultado debe obtenerse si el detector entrega la
            # secuencia desordenada descrita por el usuario.
            defectuosa = [original[0], ['Volumen(ml)', '1 4(1 3 1 5),, -,'],
                          [original[2][0], '39(35 40) -']]
            with patch.object(Table, 'extract', return_value=defectuosa):
                lectura = fmt.recuperar_matrices_en_campos(
                    {'Valores de referencia':fmt.matriz_vertical(defectuosa)}, doc.tobytes())
            self.assertIn('1,4 (1,3 - 1,5)', lectura['Valores de referencia'])
            self.assertIn('39 (35 - 40)', lectura['Valores de referencia'])
            self.assertEqual(fmt.campos_con_numeros_dudosos(lectura), [])
            # Si se perdió una coma, no inventar el carácter ausente.
            sin_coma = [original[0], ['Volumen(ml)', '1 4(1 3 1 5), -,' ], original[2]]
            self.assertEqual(fmt._filas_con_numeros_verificados(pag, tabla, sin_coma)[1][1],
                             sin_coma[1][1])
            wb = Workbook()
            wb.active['A1'] = lectura['Valores de referencia']
            archivo = io.BytesIO(); wb.save(archivo)
            self.assertEqual(load_workbook(io.BytesIO(archivo.getvalue())).active['A1'].value,
                             lectura['Valores de referencia'])

    def test_aviso_numerico_no_confunde_valores_validos(self):
        for texto in ('≥7,2', '<1', '4 (3,9 - 4)', '39 (35–40)',
                      '-20 ± 2 °C', 'No aplica', '46,XY', '0,13–2,28'):
            self.assertEqual(fmt.campos_con_numeros_dudosos({'Valores de referencia':texto}), [])
        for texto in ('≥7 2,', '39(35 40) –', '1 4(1 3 1 5),, -,'):
            self.assertEqual(fmt.campos_con_numeros_dudosos({'Valores de referencia':texto}),
                             ['Valores de referencia'])

    def test_no_cambiar_editor_ni_procedencias(self):
        codigo = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertIn("grid_options['rowHeight'] = 42", codigo)
        self.assertIn('wrapText=False', codigo)
        self.assertIn('autoHeight=False', codigo)
        self.assertIn('texto.readOnly = esAnterior', codigo)
        self.assertIn('parsed_pdf_data = fmt.recuperar_matrices_en_campos(', codigo)


if __name__ == '__main__':
    unittest.main()
