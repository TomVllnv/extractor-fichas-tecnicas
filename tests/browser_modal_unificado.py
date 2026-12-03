"""Prueba manual automatizable del modal con Chromium, sin sesión institucional."""
from pathlib import Path
import re
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
source = (root / 'app.py').read_text(encoding='utf-8')

def js_bloque(nombre):
    m = re.search(r"grid_options\['" + re.escape(nombre) + r"'\] = JsCode\(\"\"\"(.*?)\"\"\"\)", source, re.S)
    assert m, nombre
    return m.group(1).strip()

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = browser.new_page(viewport={'width':1080, 'height':750})
    page.set_content('<!doctype html><html lang="es"><body><p>Prueba de interfaz</p></body></html>')
    page.evaluate('''([d,k]) => {
        window.abrir = (new Function('return (' + d + ')'))();
        window.teclado = (new Function('return (' + k + ')'))();
        window.cambios = [];
        window.fila = {
           'Campo':'Estabilidad de la muestra',
           'Actualizar':true,
           'Valor anterior':'• Original\\n• Detalle anterior',
           'Información extraída':'Muestra: Suero\\nRefrigerada: 72 hrs'
        };
        window.nodo = {data:window.fila, setDataValue: function(campo, valor){
            window.cambios.push({campo, valor}); this.data[campo] = valor;
        }};
        window.parametros = {
            data:window.fila, node:window.nodo, context:{laboratorioFijo:false},
            column:{colDef:{field:'Información extraída'}},
            api:{__fichasUndoTecla:(e) => {window.undoCalled = true;}}
        };
    }''', [js_bloque('onCellDoubleClicked'), js_bloque('onCellKeyDown')])

    # Editar: mismo estilo del visor, contenido íntegro, guardar una sola vez.
    page.evaluate('window.abrir(window.parametros)')
    modal = page.locator('dialog#sigip-edicion-campo')
    assert modal.is_visible()
    entrada = modal.locator('textarea')
    assert not entrada.evaluate('(e)=>e.readOnly')
    assert entrada.input_value() == 'Muestra: Suero\nRefrigerada: 72 hrs'
    assert 'Editar campo · Estabilidad de la muestra' in modal.inner_text()
    propuesta = 'Muestra: Suero\nT° Ambiente: Sin información\n• Refrigerada: 72 hrs'
    entrada.fill(propuesta)
    modal.get_by_role('button', name='Guardar cambios').click()
    modal.wait_for(state="detached", timeout=2500)
    assert page.evaluate('window.fila["Información extraída"]') == propuesta
    assert page.evaluate('window.cambios.length') == 1

    # Cancelar tras modificar -> sin segunda escritura.
    page.evaluate('window.abrir(window.parametros)')
    modal = page.locator('dialog#sigip-edicion-campo')
    modal.locator('textarea').fill('ESTO NO SE DEBE GUARDAR')
    modal.get_by_role('button', name='Cancelar').click()
    modal.wait_for(state="detached", timeout=2500)
    assert page.evaluate('window.fila["Información extraída"]') == propuesta
    assert page.evaluate('window.cambios.length') == 1

    # Escape y guardar sin cambios nunca escriben.
    page.evaluate('window.abrir(window.parametros)')
    page.keyboard.press('Escape')
    page.locator('dialog').first.wait_for(state='detached', timeout=2500)
    page.evaluate('window.abrir(window.parametros)')
    page.locator('dialog').get_by_role('button', name='Guardar cambios').click()
    assert page.evaluate('window.cambios.length') == 1

    # Valor antiguo: lectura solamente, nunca se presenta Guardar cambios.
    page.evaluate('window.fila["Actualizar"] = false')
    page.evaluate('window.abrir(window.parametros)')
    modal = page.locator('dialog#sigip-lectura-valor-anterior')
    assert modal.is_visible()
    entrada = modal.locator('textarea')
    assert entrada.evaluate('(e)=>e.readOnly')
    assert entrada.input_value() == '• Original\n• Detalle anterior'
    assert modal.get_by_role('button', name='Guardar cambios').count() == 0
    modal.get_by_role('button', name='Cerrar').click()
    assert page.evaluate('window.cambios.length') == 1

    # Al cambiar Aplicar mientras el modal está abierto, no se guarda.
    page.evaluate('window.fila["Actualizar"] = true')
    page.evaluate('window.abrir(window.parametros)')
    modal = page.locator('dialog#sigip-edicion-campo')
    modal.locator('textarea').fill('No guardar si desmarca Aplicar')
    page.evaluate('window.fila["Actualizar"] = false')
    modal.get_by_role('button', name='Guardar cambios').click()
    assert page.evaluate('window.cambios.length') == 1
    assert page.evaluate('window.fila["Información extraída"]') == propuesta

    # Suprimir conserva el gesto anterior solo para la propuesta.
    page.evaluate('window.fila["Actualizar"] = true')
    page.evaluate('''() => window.teclado({...window.parametros,
        event:{key:'Delete', preventDefault(){} }
    })''')
    assert page.evaluate('window.fila["Información extraída"]') == ''
    assert page.evaluate('window.cambios.length') == 2
    page.evaluate('window.fila["Actualizar"] = false')
    page.evaluate('''() => window.teclado({...window.parametros,
        event:{key:'Delete', preventDefault(){} }
    })''')
    assert page.evaluate('window.cambios.length') == 2
    page.evaluate('''() => window.teclado({...window.parametros,
        event:{key:'z', ctrlKey:true, preventDefault(){} }
    })''')
    assert page.evaluate('window.undoCalled') is True

    # Doble clic en otras columnas no abre editor.
    page.evaluate('window.abrir({...window.parametros, column:{colDef:{field:"Estado"}}})')
    page.locator('dialog').first.wait_for(state='detached', timeout=2500)

    # El laboratorio fijo no se puede editar.
    page.evaluate('''() => {
        window.fila.Campo='Laboratorio de procesamiento';
        window.fila.Actualizar=true;
        window.parametros.context.laboratorioFijo=true;
        window.abrir(window.parametros);
    }''')
    page.locator('dialog').first.wait_for(state='detached', timeout=2500)
    # AG Grid usa un iframe alto dentro de la página desplazable de Streamlit.
    # El centro debe corresponder al viewport superior, no al del iframe.
    page.set_content('''<!doctype html><html><body style="margin:0">
        <div style="height:1000px"></div>
        <iframe id="grid" style="display:block;width:650px;height:1100px;border:0;margin-left:270px" srcdoc="<button id='celda'>Campo</button>"></iframe>
        <div style="height:1400px"></div></body></html>''')
    frame = page.locator('#grid').element_handle().content_frame()
    assert frame is not None
    frame.locator('#celda').wait_for()
    frame.evaluate('''([d,k]) => {
        window.abrir = (new Function('return (' + d + ')'))();
        window.teclado = (new Function('return (' + k + ')'))();
        window.cambios = [];
        window.fila = {
           'Campo':'Estabilidad de la muestra',
           'Actualizar':true,
           'Valor anterior':'• Original\\n• Detalle anterior',
           'Información extraída':'Muestra: Suero\\nRefrigerada: 72 hrs'
        };
        window.nodo = {data:window.fila, setDataValue: function(campo, valor){
            window.cambios.push({campo, valor}); this.data[campo] = valor;
        }};
        window.parametros = {
            data:window.fila, node:window.nodo, context:{laboratorioFijo:false},
            column:{colDef:{field:'Información extraída'}},
            api:{__fichasUndoTecla:(e) => {window.undoCalled = true;}}
        };
    }''', [js_bloque('onCellDoubleClicked'), js_bloque('onCellKeyDown')])
    def comprobar_centro():
        rect = page.locator('dialog[open]').bounding_box()
        assert rect is not None
        vw = page.evaluate('window.innerWidth')
        vh = page.evaluate('window.innerHeight')
        assert abs(rect['x'] + rect['width']/2 - vw/2) <= 2, (rect, vw, vh)
        assert abs(rect['y'] + rect['height']/2 - vh/2) <= 2, (rect, vw, vh)
        assert rect['x'] >= 0 and rect['y'] >= 0
        assert rect['x'] + rect['width'] <= vw + 1
        assert rect['y'] + rect['height'] <= vh + 1

    for scroll in (850, 1450):
        page.evaluate('(y) => window.scrollTo(0,y)', scroll)
        frame.evaluate('window.abrir(window.parametros)')
        comprobar_centro()
        assert frame.locator('dialog').count() == 0
        for viewport in ({'width':1440,'height':900}, {'width':800,'height':550}, {'width':375,'height':320}, {'width':1080,'height':750}):
            page.set_viewport_size(viewport)
            comprobar_centro()
        modal = page.locator('dialog[open]')
        modal.locator('textarea').fill('Cambio desde el iframe')
        modal.get_by_role('button', name='Guardar cambios').click()
        modal.wait_for(state='detached')
        assert frame.evaluate('window.fila["Información extraída"]') == 'Cambio desde el iframe'

    frame.evaluate('window.fila["Actualizar"] = false; window.abrir(window.parametros)')
    comprobar_centro()
    assert page.locator('dialog textarea').evaluate('(e)=>e.readOnly')
    page.keyboard.press('Escape')
    page.locator('dialog').wait_for(state='detached')

    # Un rerun que destruya el componente no debe dejar un modal huérfano.
    frame.evaluate('window.abrir(window.parametros)')
    page.locator('#grid').evaluate('(e) => e.remove()')
    page.locator('dialog').wait_for(state='detached', timeout=3000)
    browser.close()
print('OK: Chromium validó edición, guardado, cancelación, Esc, lectura protegida, cambio de Aplicar, Suprimir, Ctrl+Z laboratorio fijo y centrado en la ventana principal con desplazamiento, redimensionado y desmontaje del iframe.')

# La capa de navegación nunca debe ocultar un diálogo que sigue siendo modal.
import sys
sys.path.insert(0, str(root))
from interfaz_fluida import SOPORTE_NAVEGACION

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    page = browser.new_page()
    page.set_content('<html><head></head><body><iframe id="puente"></iframe><main></main></body></html>')
    page.locator('#puente').evaluate('(e, html) => e.srcdoc = html', SOPORTE_NAVEGACION)
    page.wait_for_function('window.__testeoInterfazFluidaV3 !== undefined')
    page.evaluate('''() => {
      window.confirmaciones = 0;
      window.vista = document.createElement('dialog');
      vista.setAttribute('role','dialog');
      vista.innerHTML = `<h2>Comparación y Resolución de Discrepancias</h2>
        <div class="st-key-aplicar_unificado"><button>Aplicar y actualizar ficha</button></div>`;
      vista.querySelector('button').addEventListener('click', () => window.confirmaciones++);
      document.body.append(vista);
      vista.showModal();
    }''')
    page.get_by_role('button', name='Aplicar y actualizar ficha').click()
    assert page.evaluate('confirmaciones') == 1
    assert page.locator('dialog').is_visible()
    assert page.evaluate('getComputedStyle(vista).pointerEvents') != 'none'
    # Representar cierre nativo tras la respuesta: no queda bloqueo ni CSS residual.
    page.evaluate('vista.close(); vista.remove(); document.querySelector("main").innerHTML="<button id=libre>Continuar</button>"')
    page.locator('#libre').click()
    assert page.locator('dialog').count() == 0
    assert page.locator('[data-sigip-discrepancias-retirada]').count() == 0
    browser.close()
print('OK: la capa de navegación no oculta ni intercepta el diálogo de discrepancias.')

# Simular el render progresivo del guardado en el navegador. Las dos estructuras
# representan el panel BaseWeb (role en el panel) y el posterior (role interior).
# No requiere Streamlit instalado ni una base institucional.
css_guardado = source.split('/* SIGIP: estabilidad visual de la confirmación de guardado.', 1)[1].split('/* Referencias conserva', 1)[0]
css_guardado = '/*' + css_guardado
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    for estructura, viewport in [('baseweb', {'width':1080, 'height':750}),
                                  ('interior', {'width':390, 'height':650})]:
        page = browser.new_page(viewport=viewport)
        page.set_content('''<!doctype html><html><head><style>
          body {margin:0} [data-testid="stMain"] {height:100vh;overflow:auto;scroll-behavior:smooth}
          .alto {height:1000px} [data-testid="stDialog"] {position:fixed;inset:0;display:flex;
          align-items:flex-start;justify-content:center;padding:3rem 1rem;box-sizing:border-box;
          background:rgba(0,0,0,.35);overflow:auto}
          .panel {background:white;width:min(650px,100%);border-radius:12px;box-sizing:border-box;}
          [role="dialog"] {padding:16px;box-sizing:border-box;transition:height .3s}
        </style></head><body><div data-testid="stApp" data-test-script-state="notRunning">
          <main data-testid="stMain"><div class="alto"></div>
          <div class="st-key-btn_trigger_save_template"><button>Actualizar en base de datos</button></div>
          <div class="alto"></div></main></div><iframe id="puente" style="display:none"></iframe></body></html>''')
        page.add_style_tag(content=css_guardado)
        page.locator('#puente').evaluate('(e, html) => e.srcdoc = html', SOPORTE_NAVEGACION)
        page.wait_for_function('window.__testeoInterfazFluidaV3 !== undefined')
        page.evaluate('''estructura => {
          window.main = document.querySelector('main');
          window.app = document.querySelector('[data-testid="stApp"]');
          main.scrollTo({top:850,behavior:'instant'});
          window.acciones = 0;
          window.abrirGuardado = () => {
            app.dataset.testScriptState='running';
            const fondo = document.createElement('div'); fondo.dataset.testid='stDialog';
            fondo.innerHTML = estructura === 'baseweb' ?
              '<div class="panel" role="dialog"><button aria-label="Close">X</button><h2>Confirmar actualización en base de datos</h2></div>' :
              '<div class="panel"><div role="dialog"><button aria-label="Close">X</button><h2>Confirmar actualización en base de datos</h2></div></div>';
            document.body.append(fondo);
            window.panel = fondo.querySelector('[role="dialog"]');
            window.fondo = fondo;
            window.cerrarGuardado = () => {app.dataset.testScriptState='running'; fondo.remove();};
            fondo.querySelector('button').addEventListener('click', cerrarGuardado);
            // El contenedor y los datos llegarán en mensajes posteriores.
          };
          document.querySelector('.st-key-btn_trigger_save_template button').addEventListener('click', abrirGuardado);
        }''', estructura)
        page.get_by_role('button', name='Actualizar en base de datos').click()
        # Conserva la posición capturada al pulsar, incluso con scroll suave original.
        posicion = page.evaluate('window.__testeoInterfazFluidaV3.pendiente.posicion')
        assert page.evaluate("getComputedStyle(main).scrollBehavior") == 'auto'
        # Incluso la primera carcasa del portal permanece invisible.
        assert page.evaluate('getComputedStyle(fondo).opacity') == '0'
        page.wait_for_timeout(100)
        assert page.evaluate('getComputedStyle(fondo).opacity') == '0'
        page.evaluate('''() => {
          window.contenido = document.createElement('div');
          contenido.className='st-key-sigip_dialogo_guardado';
          panel.append(contenido);
          contenido.innerHTML='<p>Resumen</p><div data-testid="stDataFrame" style="height:800px">Tabla larga</div>'; main.scrollTop=100;
        }''')
        page.wait_for_timeout(300)  # El script aún está en ejecución: no restaurar antes.
        assert page.evaluate('!!window.__testeoInterfazFluidaV3.pendiente')
        assert page.evaluate('getComputedStyle(fondo).opacity') == '0'
        page.evaluate('''() => {
          contenido.insertAdjacentHTML('beforeend','<label><input type="checkbox"> Confirmación</label><div class="st-key-btn_confirmar_guardado_ficha_prueba"><button>Forzar actualización</button></div><div class="st-key-btn_cancelar_guardado_ficha"><button>Cancelar</button></div>');
          contenido.querySelector('.st-key-btn_confirmar_guardado_ficha_prueba button').onclick=()=>{acciones++; cerrarGuardado();};
          contenido.querySelector('.st-key-btn_cancelar_guardado_ficha button').onclick=cerrarGuardado;
          contenido.insertAdjacentHTML('beforeend','<div data-testid="stElementContainer"><div data-testid="stHtml"><span data-sigip-guardado-listo="1" data-sigip-guardado-tabla="1" style="display:none"></span></div></div>');
        }''')
        # Marcador recibido, pero el ciclo principal sigue reconstruyendo el fondo.
        page.wait_for_timeout(120)
        assert page.evaluate('getComputedStyle(fondo).opacity') == '0'
        page.evaluate("app.dataset.testScriptState='notRunning'")
        # El grid todavía no ha montado su superficie aunque el servidor terminó.
        page.wait_for_timeout(200)
        assert page.evaluate('getComputedStyle(fondo).opacity') == '0'
        page.evaluate("contenido.querySelector('[data-testid=stDataFrame]').append(document.createElement('canvas'))")
        page.wait_for_function('window.__testeoInterfazFluidaV3.pendiente === null', timeout=2500)
        assert abs(page.evaluate('main.scrollTop')-posicion) < 2
        assert page.evaluate('getComputedStyle(fondo).opacity') == '1'
        assert page.evaluate("getComputedStyle(contenido.querySelector('[data-testid=stElementContainer]')).display") == 'none'
        geometria = page.locator('[role="dialog"]').bounding_box()
        page.wait_for_timeout(350)
        final = page.locator('[role="dialog"]').bounding_box()
        assert abs(geometria['height']-final['height']) < 2 and abs(geometria['y']-final['y']) < 2
        assert page.evaluate('panel.scrollHeight>panel.clientHeight')
        assert page.evaluate("!main.hasAttribute('data-sigip-scroll-actualizacion')")
        # El desplazamiento interior y la autorización siguen funcionando.
        page.get_by_role('checkbox').check()
        assert page.evaluate('panel.scrollTop>0')
        # Los reruns locales de los controles no disparan otra apertura oculta.
        page.evaluate("app.dataset.testScriptState='running'")
        page.wait_for_timeout(80)
        assert page.evaluate('getComputedStyle(fondo).opacity') == '1'
        page.evaluate("app.dataset.testScriptState='notRunning'")
        assert abs(page.evaluate('main.scrollTop')-posicion)<2
        page.get_by_role('button',name='Forzar actualización').click()
        page.evaluate('''() => {main.scrollTop=30; app.dataset.testScriptState='notRunning';}''')
        page.wait_for_function('window.__testeoInterfazFluidaV3.pendiente === null', timeout=2500)
        assert page.evaluate('acciones')==1
        assert abs(page.evaluate('main.scrollTop')-posicion)<2
        assert page.locator('[data-testid="stDialog"]').count()==0
        # Los demás diálogos no reciben altura fija ni la marca de scroll.
        page.evaluate('''() => {const f=document.createElement('div'); f.dataset.testid='stDialog'; f.innerHTML='<div class="panel" role="dialog">Otro diálogo</div>'; document.body.append(f);}''')
        assert page.locator('[role="dialog"]').evaluate('(e)=>e.getBoundingClientRect().height')<100
        page.evaluate("document.querySelector('[data-testid=stDialog]').remove()")
        # Una petición rechazada no debe dejar un bloqueo que afecte a otros diálogos.
        page.evaluate("document.querySelector('.st-key-btn_trigger_save_template button').replaceWith(Object.assign(document.createElement('button'),{textContent:'Actualizar en base de datos'}))")
        page.get_by_role('button', name='Actualizar en base de datos').click()
        page.evaluate("app.dataset.testScriptState='running'")
        page.wait_for_timeout(100)
        page.evaluate("app.dataset.testScriptState='notRunning'")
        page.wait_for_function("!document.body.hasAttribute('data-sigip-apertura-guardado')", timeout=2000)
        page.evaluate("""const f=document.createElement('div'); f.dataset.testid='stDialog'; f.innerHTML='<div role="dialog"><h2>Administrar exámenes</h2><button>Continuar</button></div>'; document.body.append(f);""")
        assert page.locator('[data-testid="stDialog"]').evaluate('(e)=>getComputedStyle(e).opacity') == '1'
        page.get_by_role('button',name='Continuar').click()
        page.close()
    browser.close()
print('OK: apertura conjunta sin carcasa visible en escritorio/móvil, scroll interior, controles locales, cierre nativo y recuperación del fondo.')
