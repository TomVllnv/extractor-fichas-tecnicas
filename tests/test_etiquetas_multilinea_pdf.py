"""Regresión: etiqueta partida en página de continuación, separador independiente."""
import sys
import unittest
from pathlib import Path
import fitz
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import derivados_adaptativo as adapt
import derivados_estructurado as estr
import referencias_apa as apa
import procedencia_campos as pc

CLINICA='Descripción clínica de la prestación. Útil para el diagnóstico.'

def ficha():
    with fitz.open() as doc:
        p=doc.new_page()
        p.draw_rect(fitz.Rect(35,35,560,65), fill=(.55,.67,.86), color=None)
        p.insert_text((42,53),'PRUEBA DOCUMENTAL (ANA)',fontname='hebo',fontsize=10)
        for y,lab,val in [(100,'Nombre del examen','Nombre alternativo'),(140,'Tipo de muestra','Suero'),(180,'Método utilizado','Técnica documentada'),(220,'Preparación del paciente','No requiere preparación')]:
            p.insert_text((40,y),lab,fontsize=10);p.insert_text((175,y),':',fontsize=10);p.insert_text((195,y),val,fontsize=10)
        p=doc.new_page()
        p.insert_text((40,100),'Información\nClínica',fontsize=10)
        p.insert_text((125,100),':',fontsize=10)
        p.insert_text((145,100),'Descripción clínica de la prestación.\nÚtil para el diagnóstico.',fontsize=10)
        p.insert_text((40,165),'Valor crítico',fontsize=10);p.insert_text((125,165),':',fontsize=10);p.insert_text((145,165),'NO APLICA',fontsize=10)
        p.insert_text((145,770),'Teléfono de contacto',fontsize=10)
        return doc.tobytes()

class EtiquetasMultilinea(unittest.TestCase):
    def test_etiqueta_partida_separador_independiente(self):
        b=ficha()
        with fitz.open(stream=b,filetype='pdf') as d:
            t='\n'.join(p.get_text() for p in d)
        self.assertEqual(estr.extraer_ficha_derivados(t,b)['Información clínica'],CLINICA)
        r,s=adapt.extraer(t,b,'PRESTACION LIS',laboratorio='Hospital del Salvador')
        self.assertEqual(s.paginas,(1,2))
        self.assertEqual(r['Información clínica'],CLINICA)
        self.assertEqual(r['Valor crítico'],'NO APLICA')
        _,fuente=pc.procedencia_campo('Información clínica',CLINICA,campos_pdf=r)
        self.assertEqual(fuente,pc.PDF_TECNICO)

    def test_pagina_excluida_no_aporta_clinica(self):
        b=ficha()
        with fitz.open(stream=b,filetype='pdf') as d:
            t=d[0].get_text()
        r,s=adapt.extraer(t,b,'PRESTACION LIS',paginas_permitidas=(1,1),laboratorio='Hospital del Salvador')
        self.assertNotIn('Información clínica',r)
        self.assertFalse(estr._filas_rotuladas_pdf(b,t) and any(e=='informacion clinica' for e,v in estr._filas_rotuladas_pdf(b,t)))

    def test_titulo_destacado_antes_de_alias(self):
        f=apa.fuente_pdf('nombre_archivo.pdf',ficha())
        self.assertEqual(f.titulo,'Prueba documental (ANA)')
        self.assertNotIn('Nombre alternativo',apa.referencia_apa(f))


class CitasEnEtiquetas(unittest.TestCase):
    def test_etiqueta_con_citas_no_contamina_valor(self):
        texto = 'Información clínica 1,2: Para evaluar la calidad de la muestra.\nValor crítico: 9\nIntervalos de referencia: 1 - 2'
        r = estr.extraer_ficha_derivados(texto)
        self.assertEqual(r['Información clínica'], 'Para evaluar la calidad de la muestra.')
        self.assertEqual(r['Valor crítico'], '9')
        self.assertEqual(r['Valores de referencia'], '1 - 2')
