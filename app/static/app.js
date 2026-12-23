/* JobFinder — interacciones ligeras, sin frameworks */

// Aviso flotante: se oculta solo después de unos segundos.
const flash = document.querySelector('.flash');
if (flash) setTimeout(() => flash.classList.add('hide'), 4500);

// Ajusta la altura de las textareas para ver todo su contenido sin scroll interno.
function growTextarea(area) {
  if (!area || area.offsetParent === null) return;
  const borders = area.offsetHeight - area.clientHeight;
  area.style.height = 'auto';
  area.style.height = (area.scrollHeight + borders + 2) + 'px';
}

function growVisibleTextareas(root = document) {
  root.querySelectorAll('textarea').forEach(growTextarea);
}

(function autoGrow() {
  document.addEventListener('input', (event) => {
    if (event.target instanceof HTMLTextAreaElement) growTextarea(event.target);
  });
  document.addEventListener('toggle', (event) => {
    if (event.target instanceof HTMLDetailsElement) growVisibleTextareas(event.target);
  }, true);
  window.addEventListener('resize', () => growVisibleTextareas());
  window.addEventListener('load', () => growVisibleTextareas());
  growVisibleTextareas();
})();

// Al enviar un formulario: bloquea los botones de esa acción y muestra un loader.
(function submitLoader() {
  document.addEventListener('submit', (event) => {
    const form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (event.defaultPrevented) return;
    if (form.dataset.submitting === '1') {
      event.preventDefault();
      return;
    }
    form.dataset.submitting = '1';
    form.classList.add('is-submitting');
    form.setAttribute('aria-busy', 'true');
    const submitter = event.submitter || form.querySelector('button[type="submit"], button:not([type])');
    form.querySelectorAll('button[type="submit"], button:not([type]), input[type="submit"]').forEach((btn) => {
      btn.disabled = true;
      btn.classList.add('is-busy');
    });
    if (submitter) {
      submitter.classList.add('loading');
      submitter.classList.remove('is-busy');
      submitter.setAttribute('aria-disabled', 'true');
    }
  });

  // Si el usuario vuelve con el botón "Atrás" desde la caché, restablece la UI.
  window.addEventListener('pageshow', () => {
    document.querySelectorAll('form.is-submitting').forEach((form) => {
      delete form.dataset.submitting;
      form.classList.remove('is-submitting');
      form.removeAttribute('aria-busy');
      form.querySelectorAll('button, input[type="submit"]').forEach((btn) => {
        btn.disabled = false;
        btn.classList.remove('is-busy', 'loading');
        btn.removeAttribute('aria-disabled');
      });
    });
  });
})();

// Pestañas de "Mi data": el estado vive en ?tab= para sobrevivir a recargas.
(function tabs() {
  const botones = document.querySelectorAll('.tab');
  if (!botones.length) return;
  const paneles = document.querySelectorAll('.tab-panel');
  function activar(id, escribirUrl = true) {
    let encontrado = false;
    botones.forEach(b => {
      const on = b.dataset.tab === id;
      b.classList.toggle('active', on);
      if (on) encontrado = true;
    });
    paneles.forEach(p => { p.hidden = p.dataset.tab !== id; });
    growVisibleTextareas();
    if (escribirUrl && encontrado) {
      const u = new URL(location.href);
      u.searchParams.set('tab', id);
      history.replaceState(null, '', u);
    }
  }
  botones.forEach(b => b.addEventListener('click', () => activar(b.dataset.tab)));
  activar(new URLSearchParams(location.search).get('tab') || botones[0].dataset.tab, false);
})();

// Combo de ofertas: ir a la oferta seleccionada (empresa - fecha - cargo).
(function irOferta() {
  const sel = document.getElementById('ir-oferta');
  if (!sel) return;
  sel.addEventListener('change', () => {
    if (sel.value) location.href = sel.value;
  });
})();

// Copiar una respuesta anterior similar al campo de la pregunta actual.
document.addEventListener('click', (event) => {
  const btn = event.target.closest('[data-usar-respuesta]');
  if (!btn) return;
  const target = document.getElementById(btn.dataset.usarRespuesta);
  const block = btn.closest('.similar-answer');
  const data = block ? block.querySelector('.similar-answer-data') : null;
  if (!target || !data) return;
  try {
    target.value = JSON.parse(data.textContent);
    growTextarea(target);
    target.focus();
  } catch (e) { /* respuesta no disponible */ }
});

// Filtros locales de la tabla de postulaciones.
(function filtros() {
  const q = document.getElementById('f-q');
  if (!q) return;
  const estado = document.getElementById('f-estado');
  const modalidad = document.getElementById('f-modalidad');
  const filas = document.querySelectorAll('tr[data-row]');
  const aplicar = () => {
    const texto = q.value.trim().toLowerCase();
    filas.forEach(f => {
      const okTexto = !texto || f.dataset.row.includes(texto);
      const okEstado = !estado.value || f.dataset.estado === estado.value;
      const okModo = !modalidad.value || f.dataset.modalidad === modalidad.value;
      f.hidden = !(okTexto && okEstado && okModo);
    });
  };
  [q, estado, modalidad].forEach(el => el && el.addEventListener('input', aplicar));
})();

// Afinar la línea del logro donde esté el cursor, sin salir de la página.
document.addEventListener('click', async (event) => {
  const btn = event.target.closest('[data-afinar]');
  if (!btn) return;
  const form = btn.closest('form');
  const area = form ? form.querySelector(`textarea[name="${btn.dataset.target}"]`) : null;
  if (!area) return;
  const contextInput = form.querySelector('input[name="cargo"]');
  const context = contextInput ? contextInput.value : '';
  const pos = area.selectionStart ?? area.value.length;
  const before = area.value.slice(0, pos);
  const start = before.lastIndexOf('\n') + 1;
  const endIdx = area.value.indexOf('\n', pos);
  const end = endIdx === -1 ? area.value.length : endIdx;
  const original = area.value.slice(start, end);
  const status = document.getElementById(btn.dataset.status);
  if (!original.trim()) {
    if (status) status.textContent = 'Coloca el cursor en la línea que quieres afinar.';
    return;
  }
  btn.disabled = true;
  btn.classList.add('loading');
  if (status) status.textContent = 'Afinando...';
  try {
    const res = await fetch('/api/afinar', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({texto: original, contexto: context})
    });
    const data = await res.json();
    area.value = area.value.slice(0, start) + data.texto + area.value.slice(end);
    area.focus();
    area.setSelectionRange(start, start + data.texto.length);
    if (status) status.textContent = (data.metodo === 'IA' ? '✓ Mejorado. ' : '') + (data.nota || '');
  } catch (e) {
    if (status) status.textContent = 'Error: ' + e.message;
  }
  btn.disabled = false;
  btn.classList.remove('loading');
});
