"""OCR especializado de documentos escaneados: no se usa en fichas técnicas.

Tesseract con idioma español es preferente por su segmentación en palabras.
Si no existe la aplicación de escritorio/binario, RapidOCR sigue disponible.
No se insertan espacios DENTRO de una palabra reconocida por conjetura.
"""
from __future__ import annotations

import re
from functools import lru_cache


@lru_cache(maxsize=1)
def _tesseract_disponible():
    try:
        import pytesseract
        idiomas = pytesseract.get_languages(config="")
        idioma = "spa+eng" if "spa" in idiomas and "eng" in idiomas else (
            "spa" if "spa" in idiomas else "eng" if "eng" in idiomas else "")
        return idioma
    except (ImportError, OSError, RuntimeError):
        return ""


def reconstruir_lineas_rapidocr(resultados):
    """Recupera espacios entre fragmentos OCR según sus cajas geométricas.

    RapidOCR puede devolver una caja por línea, por palabra o por fragmento.
    Las cajas del mismo renglón se unen con un espacio, en lugar de insertar
    saltos de línea artificiales. Los renglones/párrafos conservan sus saltos.
    No se añaden espacios dentro de la caja reconocida: para esos casos se
    utiliza el corrector conservador de ``lenguaje_ocr``.
    """
    registros = []
    for linea in resultados or ():
        if len(linea) < 2 or not str(linea[1] or "").strip():
            continue
        texto = str(linea[1]).strip()
        try:
            puntos = linea[0]
            xs = [float(p[0]) for p in puntos]
            ys = [float(p[1]) for p in puntos]
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            alto = max(y1 - y0, 1.0)
        except (TypeError, ValueError, IndexError):
            x0, x1, y0, alto = 0.0, float(len(texto) * 8), float(len(registros) * 20), 15.0
        registros.append((y0, x0, x1, alto, texto))
    registros.sort(key=lambda par: (par[0], par[1]))
    resultado = []
    anterior = None
    for y, x, x1, alto, texto in registros:
        if anterior is not None:
            ant_y, ant_x, ant_x1, ant_alto, ant_texto = anterior
            # Renglón común aunque los caracteres tengan diferente tamaño.
            centro = y + alto / 2.0
            centro_anterior = ant_y + ant_alto / 2.0
            misma_fila = (abs(centro - centro_anterior) <= .38 * max(alto, ant_alto)
                          and x >= ant_x - 2)
            if misma_fila:
                # Un hueco ancho entre cajas alineadas suele indicar otra
                # COLUMNA, no una palabra contigua. Mantener una tabulación
                # permite al formateador reconstruir matrices sin adivinar
                # la relación clínica entre valores. Los espacios normales
                # entre palabras siguen siendo un solo espacio.
                separacion = x - ant_x1
                resultado.append('\t' if separacion > max(45.0, 3.5 * max(alto, ant_alto))
                                 else ' ')
            else:
                delta = y - ant_y
                resultado.append('\n\n' if delta > 2.0 * max(alto, ant_alto) else '\n')
        resultado.append(texto)
        anterior = (y, x, x1, alto, texto)
    return "".join(resultado).strip()


def leer_pagina_escaneada(imagen_rgb, motor_rapid=None):
    """Devuelve (texto, motor) sin OCR redundante por defecto.

    Solo lo llama el modo de documentos escaneados. Tesseract se utiliza
    cuando está disponible; si falla se conserva la lectura RapidOCR.
    """
    idioma = _tesseract_disponible()
    if idioma:
        try:
            import pytesseract
            from PIL import Image
            texto = pytesseract.image_to_string(
                Image.fromarray(imagen_rgb), lang=idioma,
                config="--psm 3 -c preserve_interword_spaces=1",
            ).replace("\r\n", "\n").strip()
            if len(re.sub(r"\s", "", texto)) >= 10:
                return texto, "Tesseract"
        except (ImportError, OSError, RuntimeError, ValueError):
            pass

    if motor_rapid is None:
        from rapidocr_onnxruntime import RapidOCR
        motor_rapid = RapidOCR()
    resultado, _ = motor_rapid(imagen_rgb)
    return reconstruir_lineas_rapidocr(resultado), "RapidOCR"


# OCR geométrico para anexos multiprestación escaneados. No se ejecuta en
# otros perfiles ni se interpretan como filas los textos de índices/formularios.
def _ocr_tsv(imagen, psm=11):
    import csv
    import io
    import os
    import subprocess
    import cv2
    import pytesseract
    idioma = _tesseract_disponible()
    if 'spa' not in idioma.split('+'):
        raise RuntimeError('El perfil óptico requiere Tesseract con el idioma español (spa).')
    ok, png = cv2.imencode('.png', imagen)
    if not ok:
        raise RuntimeError('No se pudo preparar la imagen OCR.')
    env = dict(os.environ, OMP_THREAD_LIMIT='1')
    proc = subprocess.run([pytesseract.pytesseract.tesseract_cmd, 'stdin', 'stdout',
                           '-l', 'spa', '--psm', str(psm), '--dpi', '300', 'tsv'],
                          input=png.tobytes(), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, env=env, timeout=60, check=True)
    return [r for r in csv.DictReader(io.StringIO(proc.stdout.decode('utf-8', errors='replace')), delimiter='\t', quoting=csv.QUOTE_NONE)
            if r.get('text', '').strip() and r.get('level') == '5']


def _lineas_geometricas(palabras):
    """Orden geométrico dentro de una sola celda, no entre columnas."""
    registros = sorted(palabras, key=lambda p: (int(p['top'])+int(p['height'])/2, int(p['left'])))
    lineas = []
    for p in registros:
        y = int(p['top'])+int(p['height'])/2
        h = int(p['height'])
        if lineas and abs(y-lineas[-1][0]) <= max(5, .45*h):
            lineas[-1][1].append(p)
        else:
            lineas.append((y, [p]))
    return '\n'.join(' '.join(p['text'].strip() for p in sorted(ps, key=lambda p:int(p['left'])))
                     for _,ps in lineas).strip()


def _imagen_pagina_optica(pagina, dpi=300):
    import fitz
    import numpy as np
    pix = pagina.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height,pix.width)


@lru_cache(maxsize=2)
def portada_anexo_optico(datos):
    import fitz
    with fitz.open(stream=datos,filetype='pdf') as doc:
        if not len(doc):
            raise RuntimeError('El PDF no contiene páginas.')
        return _lineas_geometricas(_ocr_tsv(_imagen_pagina_optica(doc[0],260))), len(doc)


def _matrices_opticas(imagen, columnas):
    """Detectar rejillas completas; rechazar rejillas de anchura incorrecta."""
    import cv2
    import numpy as np
    h,w = imagen.shape
    oy,ox = int(.11*h),int(.10*w)
    g = imagen[oy:int(.83*h),ox:int(.90*w)].copy()
    H,W = g.shape
    b = cv2.adaptiveThreshold(g,255,cv2.ADAPTIVE_THRESH_MEAN_C,cv2.THRESH_BINARY_INV,31,12)
    hor = cv2.morphologyEx(b,cv2.MORPH_OPEN,np.ones((1,max(3,int(W*.14))),np.uint8))
    ver = cv2.morphologyEx(b,cv2.MORPH_OPEN,np.ones((max(3,int(H*.06)),1),np.uint8))
    m = cv2.dilate(cv2.bitwise_or(hor,ver),np.ones((3,3),np.uint8))
    _,_,stats,_ = cv2.connectedComponentsWithStats(m)
    comps = sorted((tuple(map(int,a[:4])) for a in stats[1:] if a[2]>W*.8 and a[3]>H*.08), key=lambda a:a[1])
    limpio = g.copy(); limpio[m>0] = 255
    def agrupar(a,t):
        ix = np.flatnonzero(a>t)
        return [int(np.mean(z)) for z in np.split(ix,np.where(np.diff(ix)>8)[0]+1) if len(z)]
    matrices=[]
    for x,y,an,al in comps:
        xs = agrupar(np.count_nonzero(ver[y:y+al,x:x+an],axis=0),al*.10)
        ys = agrupar(np.count_nonzero(hor[y:y+al,x:x+an],axis=1),an*.65)
        if len(xs)!=columnas+1 or len(ys)<3 or min(np.diff(xs))<an*.06:
            continue
        palabras=_ocr_tsv(limpio[y:y+al,x:x+an])
        filas=[[[] for _ in range(columnas)] for _ in range(len(ys)-1)]
        for p in palabras:
            cx=int(p['left'])+int(p['width'])/2; cy=int(p['top'])+int(p['height'])/2
            i=int(np.searchsorted(ys,cy)-1); j=int(np.searchsorted(xs,cx)-1)
            if 0<=i<len(filas) and 0<=j<columnas:
                filas[i][j].append(p)
        matrices.append([([_lineas_geometricas(v) for v in fila],
                           tuple((ox+x+xs[j],oy+y+ys[i],ox+x+xs[j+1],oy+y+ys[i+1])
                                 for j in range(columnas))) for i,fila in enumerate(filas)])
    return matrices


@lru_cache(maxsize=4)
def catalogo_anexo_optico(datos, paginas, columnas):
    """Cache en memoria de celdas y coordenadas; no guarda datos en SQLite."""
    import fitz
    from concurrent.futures import ThreadPoolExecutor
    # PyMuPDF no garantiza seguridad entre hilos: rasterizar en el hilo
    # principal y paralelizar solo el OCR de matrices ya renderizadas.
    with fitz.open(stream=datos,filetype='pdf') as doc, ThreadPoolExecutor(max_workers=2) as pool:
        pendientes=[(n,pool.submit(_matrices_opticas,_imagen_pagina_optica(doc[n-1]),columnas)) for n in paginas]
        return tuple((n,f.result()) for n,f in pendientes)


def releer_fila_optica(datos, pagina, rectangulos, originales, *, confirmar_texto=False):
    """Releer las celdas del examen; omitir datos numéricos discrepantes."""
    import fitz
    import cv2
    import numpy as np
    from concurrent.futures import ThreadPoolExecutor
    with fitz.open(stream=datos,filetype='pdf') as doc:
        imagen=_imagen_pagina_optica(doc[pagina-1])
    def limpia(t):
        t=re.sub(r'(?m)(?:^|\s)[|¦](?=\s|$)',' ',t)
        t=re.sub(r'(?i)\bt[:?%!°ºª*2t]\s+(?=ambiente\b)','T° ',t)
        # Solo corregir símbolos de grado cuando ambos límites y la C son legibles.
        t=re.sub(r'(?i)\b(\d+)\s*[*º°]\s*a\s*(\d+)\s*[*º°]\s*C\b',r'\1 °C a \2 °C',t)
        return '\n'.join(' '.join(l.split()) for l in t.splitlines() if l.strip()).strip()
    def numeros(t):
        return sorted(re.findall(r'\d+(?:[.,:]\d+)?',t))
    def leer(item):
        i,(x0,y0,x1,y1),original=item
        rec=imagen[max(0,y0-2):y1+2,max(0,x0-2):x1+2].copy()
        if rec.size==0: return '',bool(original)
        H,W=rec.shape
        b=cv2.adaptiveThreshold(rec,255,cv2.ADAPTIVE_THRESH_MEAN_C,cv2.THRESH_BINARY_INV,31,12)
        hor=cv2.morphologyEx(b,cv2.MORPH_OPEN,np.ones((1,max(3,int(W*.65))),np.uint8))
        ver=cv2.morphologyEx(b,cv2.MORPH_OPEN,np.ones((max(3,int(H*.65)),1),np.uint8))
        rec[cv2.dilate(hor|ver,np.ones((3,3),np.uint8))>0]=255
        rec=cv2.copyMakeBorder(rec,15,15,15,15,cv2.BORDER_CONSTANT,value=255)
        palabras=_ocr_tsv(rec,11 if i in (0,6) else 6)
        valor=limpia(_lineas_geometricas(palabras)); inicial=limpia(original)
        # La identidad se confirma contra la primera pasada. Alternar la
        # segmentación y conservar una lectura independiente que coincida.
        if i in (0,6):
            import unicodedata
            def tokens(t):
                t=unicodedata.normalize('NFKD',t.casefold())
                return re.sub(r'[^a-z0-9]+',' ',''.join(c for c in t if not unicodedata.combining(c))).split()
            def coincide(t):
                a,b=tokens(t),tokens(inicial)
                if i==0: return bool(a and sorted(a)==sorted(b))
                # El nombre del ejecutor (primeras palabras), no el destino
                # del informe, determina la pertenencia institucional.
                return len(a)>=2 and len(b)>=2 and a[:2]==b[:2]
            def fiable(ps):
                cs=[float(p['conf']) for p in ps if p['text'].strip() not in ('|','¦')]
                return bool(cs and sum(cs)/len(cs)>=65)
            if not coincide(valor) or not fiable(palabras):
                raw=imagen[y0+3:y1-3,x0+3:x1-3]
                raw=cv2.copyMakeBorder(cv2.normalize(raw,None,0,255,cv2.NORM_MINMAX),15,15,15,15,cv2.BORDER_CONSTANT,value=255)
                variantes=[(raw,11),(raw,6),(rec,6)]
                if i==0 and len(tokens(inicial))<=2:
                    variantes.append((cv2.resize(raw,None,fx=3,fy=3,interpolation=cv2.INTER_CUBIC),11))
                for img,modo in variantes:
                    ps=_ocr_tsv(img,modo); v=limpia(_lineas_geometricas(ps))
                    if coincide(v) and fiable(ps):
                        palabras,valor=ps,v; break

        if confirmar_texto and 1<=i<=5:
            # Una coincidencia numérica sola no detecta palabras omitidas ni
            # ruido de los bordes. Para estas filas verificar la celda completa.
            import unicodedata
            def firma(t):
                t=unicodedata.normalize('NFKD',t.casefold())
                t=''.join(c for c in t if not unicodedata.combining(c))
                return re.findall(r'[a-z0-9]+',t), re.findall(r'(?<!\w)[+−-]?\d+(?:[.,:]\d+)?',t)
            def confirma(t,ps):
                if not t or firma(t)!=firma(inicial): return False
                cs=[float(p['conf']) for p in ps if p['text'].strip() not in ('|','¦')]
                if not cs or sum(cs)/len(cs)<65: return False
                # t2 puede ser una lectura del signo de grado, no una cifra,
                # exclusivamente en la expresión explícita t° ambiente.
                for j,p in enumerate(ps):
                    token=p['text'].strip().lower()
                    if (i==2 and token=='t2' and j+1<len(ps)
                            and ps[j+1]['text'].strip().lower()=='ambiente'
                            and 'T° ambiente' in t):
                        continue
                    if float(p['conf'])<55 and re.search(r'\d',token): return False
                return True
            if confirma(valor,palabras): return inicial,False
            raw=imagen[y0+3:y1-3,x0+3:x1-3]
            if raw.size:
                raw=cv2.copyMakeBorder(cv2.normalize(raw,None,0,255,cv2.NORM_MINMAX),15,15,15,15,cv2.BORDER_CONSTANT,value=255)
                for img,modo in ((raw,6),(raw,11),(rec,11)):
                    ps=_ocr_tsv(img,modo); v=limpia(_lineas_geometricas(ps))
                    if confirma(v,ps): return inicial,False
            # No completar una lectura discrepante con valores prefijados.
            return '',bool(inicial and not re.fullmatch(r'[.\-—–_]+',inicial))

        # Dos pasadas conservan el rótulo original cuando una confunde
        # la marca de temperatura pero ambas coinciden en las cifras.
        if i==2 and 'T° ambiente' in inicial and numeros(valor)==numeros(inicial) and 'T° ambiente' not in valor:
            valor=inicial
        if i in (2,5) and (re.search(r'(?i)\bt[?%!°ºª*2t]\s*$',valor) or valor.rstrip().endswith(':')):
            return '',True
        if not valor or re.fullmatch(r'[.\-—–_]+',valor):
            return '',bool(inicial and not re.fullmatch(r'[.\-—–_]+',inicial))
        # La lectura del nombre y del ejecutor tiene comprobación adicional
        # en el perfil. No convertir cifras por conjetura de diccionario.
        conf=[float(p['conf']) for p in palabras if p['text'].strip() not in ('|','¦')]
        if not conf or sum(conf)/len(conf)<65 or (i in (1,2,3,4,5) and numeros(valor)!=numeros(inicial)):
            return '',True
        if i in (1,2,3,4,5) and any(float(p['conf'])<55 and re.search(r'\d',p['text']) for p in palabras):
            return '',True
        if i==3 and inicial.startswith('Las 24 horas') and re.match(r'(?i)^\S+ 24 horas',valor) and numeros(valor)==numeros(inicial):
            valor=inicial
        if i==5 and inicial.startswith('SPC:') and re.match(r'^\S+ \d',valor) and numeros(valor)==numeros(inicial):
            valor=inicial
        return valor,False
    with ThreadPoolExecutor(max_workers=2) as pool:
        return tuple(pool.map(leer,[(i,r,o) for i,(r,o) in enumerate(zip(rectangulos,originales))]))


@lru_cache(maxsize=4)
def cabecera_anexo_optico(datos,pagina):
    import fitz
    with fitz.open(stream=datos,filetype='pdf') as doc:
        imagen=_imagen_pagina_optica(doc[pagina-1],240)
        return _lineas_geometricas(_ocr_tsv(imagen[:int(imagen.shape[0]*.23)]))
