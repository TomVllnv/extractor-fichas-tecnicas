"""Interacciones ligeras para la ficha técnica de Streamlit.

El puente conserva el desplazamiento al aplicar Referencias o actualizar una
plantilla. Los diálogos se gestionan exclusivamente por Streamlit. No lee ni envía
PDF, datos de pacientes, credenciales ni SQLite.
Solo mantiene observadores/temporizadores mientras espera una acción concreta.
"""
from __future__ import annotations

SOPORTE_NAVEGACION = r"""<!doctype html><html><body style='margin:0'>
<script>
(() => {
  'use strict';
  let host;
  try { host = window.parent; void host.document.body; } catch (_) { return; }
  const doc = host.document;
  const ID = '__testeoInterfazFluidaV3';
  if (host[ID]) {
    // El iframe puede recrearse durante un rerun, pero el oyente principal
    // permanece registrado una sola vez en la ventana de Streamlit.
    host[ID].recuperar();
    return;
  }

  const UI = { pendiente: null, observador: null, reloj: null,
               fotograma: false, cambioArea: null };
  host[ID] = UI;

  // El portal nativo aparece antes de que lleguen sus elementos. Ocultar
  // temporalmente SOLO durante una petición de apertura iniciada por el
  // encargado, desde el clic (no desde la llegada tardía del contenedor).
  const ATR_APERTURA = 'data-sigip-apertura-guardado';
  const estiloApertura = doc.createElement('style');
  estiloApertura.id = 'sigip-apertura-guardado-en-conjunto';
  estiloApertura.textContent = `
    body[${ATR_APERTURA}] [data-testid="stDialog"] {
      opacity: 0 !important;
      pointer-events: none !important;
      transition: none !important;
      animation: none !important;
    }
    body[${ATR_APERTURA}] [data-testid="stDialog"] * {
      pointer-events: none !important;
      transition: none !important;
      animation: none !important;
    }
    [data-testid="stDialog"] [data-testid="stHtml"]:has([data-sigip-guardado-listo]),
    [data-testid="stDialog"] [data-testid="stElementContainer"]:has([data-sigip-guardado-listo]) {
      display: none !important;
    }`;
  doc.head.appendChild(estiloApertura);

  const encontrarScroll = () => {
    const candidatos = [doc.querySelector('[data-testid="stMain"]'),
      doc.querySelector('section.main'),
      doc.querySelector('[data-testid="stAppViewContainer"]')];
    for (const elemento of candidatos) {
      if (elemento && elemento.scrollHeight > elemento.clientHeight + 20) return elemento;
    }
    return doc.scrollingElement || doc.documentElement;
  };
  const marcadorReferencias = () => doc.querySelector(
    '[class*="st-key-contenedor_referencias"] details > summary'
  );
  const marcadorAnalisis = () => doc.querySelector(
    '[class*="st-key-analyze_pdf"] button'
  );
  const mensajeAnalisis = () => Array.from(doc.querySelectorAll('[data-testid="stAlert"]'))
    .find(nodo => /Se analizaron \d+ PDF|Se procesó correctamente el archivo|No se pudo analizar el documento|Selecciona un examen antes de continuar|Selecciona un laboratorio de procesamiento antes de analizar/.test(nodo.textContent || ''));
  const dialogoGuardado = () => doc.querySelector(
    '[data-testid="stDialog"] .st-key-sigip_dialogo_guardado'
  );
  const guardadoListo = () => {
    const contenido = dialogoGuardado();
    const marca = contenido?.querySelector('[data-sigip-guardado-listo]');
    if (!marca) return false;
    // El dataframe puede montarse de forma diferida aun después de recibir
    // el último mensaje del servidor. Esperar a su superficie de lectura.
    if (marca.getAttribute('data-sigip-guardado-tabla') === '1') {
      const tabla = contenido.querySelector('[data-testid="stDataFrame"]');
      if (!tabla) return false;
      const superficie = tabla.querySelector('canvas,[role="grid"],table');
      if (!superficie || superficie.getBoundingClientRect().width <= 0) return false;
    }
    return true;
  };
  const cerrarEspera = () => {
    const dato = UI.pendiente;
    if (dato && dato.tipo === 'actualizar') {
      if (dato.reposo) host.clearTimeout(dato.reposo);
      if (dato.scroll) dato.scroll.removeAttribute('data-sigip-scroll-actualizacion');
      doc.body.removeAttribute(ATR_APERTURA);
    }
    if (UI.observador) UI.observador.disconnect();
    if (UI.reloj) host.clearTimeout(UI.reloj);
    UI.observador = null;
    UI.reloj = null;
    UI.pendiente = null;
  };
  const restaurar = (respaldo = false) => {
    const dato = UI.pendiente;
    if (!dato) return;
    const scroll = encontrarScroll();
    if (dato.tipo === 'referencias') {
      const nuevo = marcadorReferencias();
      // Restaurar una vez cuando Streamlit haya montado el NUEVO panel.
      // No corregir la posición continuamente mientras el usuario navega.
      if (!respaldo && (!nuevo || nuevo === dato.anterior)) return;
      if (nuevo && dato.referenciaY != null) {
        const diferencia = nuevo.getBoundingClientRect().top - dato.referenciaY;
        if (Math.abs(diferencia) > 2) scroll.scrollTop += diferencia;
      } else if (Math.abs(scroll.scrollTop - dato.posicion) > 2) {
        scroll.scrollTop = dato.posicion;
      }
    } else if (dato.tipo === 'analizar') {
      // Al terminar la extracción, Streamlit añade la revisión bajo el botón.
      // Recuperar la posición relativa al botón evita saltos hacia el grid,
      // incluso si se insertaron advertencias encima durante el análisis.
      const mensaje = mensajeAnalisis();
      if (!respaldo && (!mensaje || mensaje === dato.alertaAnterior)) return;
      if (dato.recuperando) return;
      dato.recuperando = true;
      // Dejar que se monte el resultado antes de corregir la posición.
      host.requestAnimationFrame(() => host.requestAnimationFrame(() => {
        if (UI.pendiente !== dato) return;
        const boton = marcadorAnalisis();
        if (boton && dato.referenciaY != null) {
          const desplazamiento = boton.getBoundingClientRect().top - dato.referenciaY;
          if (Math.abs(desplazamiento) > 2) scroll.scrollTop += desplazamiento;
        } else if (Math.abs(scroll.scrollTop - dato.posicion) > 2) {
          scroll.scrollTop = dato.posicion;
        }
        cerrarEspera();
      }));
      return;
    } else {
      // La primera apertura no debe mostrar una carcasa vacía. Esperar al
      // último marcador enviado por Python y al final del rerun principal.
      // El respaldo temporal siempre libera la interfaz ante cualquier fallo.
      if (!respaldo) {
        if (dato.reposo) host.clearTimeout(dato.reposo);
        dato.reposo = null;
        const portal = doc.querySelector('[data-testid="stDialog"]');
        const contenido = dialogoGuardado();
        const app = doc.querySelector('[data-testid="stApp"]');
        const ejecutando = app?.getAttribute('data-test-script-state') === 'running';
        if (ejecutando) dato.vioEjecucion = true;
        if (dato.apertura) {
          if (portal && !contenido) {
            // El título nativo no siempre es un encabezado HTML: en BaseWeb
            // también puede ser el primer contenedor de Markdown del portal.
            const titulo = portal.querySelector('[slot="title"],h1,h2,h3,[data-testid="stDialogHeader"],[data-testid="stMarkdownContainer"]');
            if (titulo && titulo.textContent.trim() &&
                !/confirmar actualizaci[oó]n en base de datos/i.test(titulo.textContent)) {
              cerrarEspera();
              return;
            }
          }
          if (!guardadoListo() || ejecutando) {
            // El servidor puede terminar antes de que React monte todos los
            // deltas. No liberar por la mera ausencia momentánea del portal.
            // Si el callback fue rechazado o la UI cambió de estructura, el
            // respaldo devuelve el control sin dejar un diálogo invisible.
            if (dato.vioEjecucion && !ejecutando) {
              dato.reposo = host.setTimeout(() => {
                if (UI.pendiente === dato) restaurar(true);
              }, portal ? 1800 : 600);
            }
            return;
          }
          // Dos fotogramas para aplicar estilos y dimensiones finales antes
          // de revelar el portal entero (incluida su cabecera y fondo).
          if (dato.revelando) return;
          dato.revelando = true;
          host.requestAnimationFrame(() => host.requestAnimationFrame(() => {
            if (UI.pendiente !== dato) return;
            dato.revelando = false;
            if (!guardadoListo() ||
                doc.querySelector('[data-testid="stApp"][data-test-script-state="running"]')) {
              restaurar(false);
              return;
            }
            restaurar(true);
          }));
          return;
        }
        // Al confirmar/cancelar, restaurar el fondo después del cierre nativo.
        if (!!contenido === dato.dialogoAnterior || ejecutando) return;
        dato.reposo = host.setTimeout(() => {
          if (UI.pendiente === dato) restaurar(true);
        }, 100);
        return;
      }
      const principal = dato.scroll && dato.scroll.isConnected ? dato.scroll : scroll;
      if (Math.abs(principal.scrollTop - dato.posicion) > 2) {
        principal.scrollTo({top: dato.posicion, behavior: 'instant'});
      }
    }
    cerrarEspera();
  };
  UI.recuperar = () => restaurar(false);

  const registrar = (tipo, apertura = false) => {
    cerrarEspera();
    const scroll = encontrarScroll();
    const marcador = tipo === 'referencias' ? marcadorReferencias() :
      tipo === 'analizar' ? marcadorAnalisis() : null;
    UI.pendiente = {
      tipo, posicion: scroll.scrollTop || 0,
      anterior: marcador,
      referenciaY: marcador ? marcador.getBoundingClientRect().top : null,
      alertaAnterior: tipo === 'analizar' ? mensajeAnalisis() : null,
      dialogoAnterior: tipo === 'actualizar' ? !!dialogoGuardado() : false,
      scroll: tipo === 'actualizar' ? scroll : null,
      reposo: null, apertura, vioEjecucion: false, revelando: false
    };
    if (tipo === 'actualizar') scroll.setAttribute('data-sigip-scroll-actualizacion', '');
    if (apertura) doc.body.setAttribute(ATR_APERTURA, '');
    UI.observador = new MutationObserver(() => {
      if (UI.fotograma) return;
      UI.fotograma = true;
      host.requestAnimationFrame(() => {
        UI.fotograma = false;
        restaurar(false);
      });
    });
    UI.observador.observe(doc.body, tipo === 'actualizar' ? {
      childList: true, subtree: true, attributes: true,
      attributeFilter: ['data-test-script-state']
    } : {childList: true, subtree: true});
    // El OCR puede tardar más que las transiciones de referencias.
    UI.reloj = host.setTimeout(() => restaurar(true), tipo === 'analizar' ? 30000 : tipo === 'actualizar' ? (apertura ? 20000 : 6000) : 2500);
  };


  const ocultarBienvenidaDuranteCambio = () => {
    // Streamlit puede conservar unos instantes la vista anterior mientras
    // vuelve a procesar todo el sidebar. Solo ocultar la bienvenida antigua,
    // no las fichas ni otros cambios de área ya iniciados.
    const principal = doc.querySelector('[data-testid="stMain"]') ||
      doc.querySelector('section.main');
    if (!principal || !principal.textContent.includes(
        '¡Bienvenido/a al Sistema Integrado de Gestión de Información Preanalítica (SIGIP)!')) return;
    if (UI.cambioArea) UI.cambioArea();
    principal.style.visibility = 'hidden';
    let observador = null;
    let respaldo = null;
    const mostrar = () => {
      if (observador) observador.disconnect();
      if (respaldo) host.clearTimeout(respaldo);
      principal.style.removeProperty('visibility');
      UI.cambioArea = null;
    };
    UI.cambioArea = mostrar;
    observador = new MutationObserver(() => {
      // Mostrar solo cuando la nueva vista por área ya tiene sus pestañas.
      if (principal.querySelector('[role="tablist"]') &&
          !principal.textContent.includes('¡Bienvenido/a al Sistema Integrado de Gestión de Información Preanalítica (SIGIP)!')) mostrar();
    });
    observador.observe(principal, {childList: true, subtree: true});
    respaldo = host.setTimeout(mostrar, 6000);
  };

  const alPulsar = evento => {
    const boton = evento.target && evento.target.closest && evento.target.closest('button');
    if (!boton) return;
    if (boton.closest('[class*="st-key-abrir_area_"]')) {
      ocultarBienvenidaDuranteCambio();
      return;
    }
    const analizar = boton.closest('[class*="st-key-analyze_pdf"]');
    if (analizar && !boton.disabled) {
      registrar('analizar');
      return;
    }
    const aplicar = boton.closest('[class*="st-key-btn_aplicar_referencias_apa"]');
    if (aplicar && !boton.disabled) {
      // Registrar la posición, pero dejar que Streamlit procese el clic.
      // No cerrar el expander, ni interceptar o repetir la pulsación.
      registrar('referencias');
      return;
    }
    const actualizar = boton.closest('[class*="st-key-btn_trigger_save_template"], .st-key-guardar_cola_tras_omision');
    const aceptar = boton.closest('[class*="st-key-btn_confirmar_guardado_ficha"]');
    const cancelar = boton.closest('[class*="st-key-btn_cancelar_guardado_ficha"]');
    const cierreNativo = boton.matches('[aria-label="Close"]') &&
      boton.closest('[data-testid="stDialog"]')?.contains(dialogoGuardado());
    if (!boton.disabled && actualizar) registrar('actualizar', true);
    else if (!boton.disabled && (aceptar || cancelar || cierreNativo)) registrar('actualizar');
  };

  doc.addEventListener('click', alPulsar, true);
  // Esc sigue cerrando el modal por su mecanismo nativo.
  doc.addEventListener('keydown', evento => {
    if (evento.key === 'Escape' && dialogoGuardado()) registrar('actualizar');
    else if (evento.key === 'Escape' && UI.pendiente?.apertura) cerrarEspera();
  }, true);
  // Respetar el desplazamiento manual; el scroll dentro del diálogo no
  // interrumpe la restauración puntual de la página que quedó detrás.
  const movimientoManual = evento => {
    if (UI.pendiente?.tipo === 'actualizar' &&
        (UI.pendiente.apertura || evento.target?.closest?.('[data-testid="stDialog"]'))) return;
    cerrarEspera();
  };
  doc.addEventListener('wheel', movimientoManual, {passive: true, capture: true});
  doc.addEventListener('touchmove', movimientoManual, {passive: true, capture: true});
})();
</script></body></html>"""


def activar():
    """Habilita navegación sin realizar operaciones en los documentos o SQLite."""
    import streamlit as st
    st.components.v1.html(SOPORTE_NAVEGACION, height=0, scrolling=False)
