/* JobFinder — interacciones ligeras, sin frameworks */

// Aviso flotante: se oculta solo después de unos segundos.
const flash = document.querySelector('.flash');
if (flash) setTimeout(() => flash.classList.add('hide'), 4500);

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
    if (escribirUrl && encontrado) {
      const u = new URL(location.href);
      u.searchParams.set('tab', id);
      history.replaceState(null, '', u);
    }
  }
  botones.forEach(b => b.addEventListener('click', () => activar(b.dataset.tab)));
  activar(new URLSearchParams(location.search).get('tab') || botones[0].dataset.tab, false);
})();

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
});
