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
    browser.close()
print('OK: Chromium validó edición, guardado, cancelación, Esc, lectura protegida, cambio de Aplicar, Suprimir, Ctrl+Z y laboratorio fijo.')
