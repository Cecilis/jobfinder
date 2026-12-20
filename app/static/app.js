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
  if (!original.trim()) {
    const status = document.getElementById(btn.dataset.status);
    if (status) status.textContent = 'Coloca el cursor en la línea que quieres afinar.';
    return;
  }
  const status = document.getElementById(btn.dataset.status);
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
    if (status) status.textContent = (data.metodo === 'IA' ? '✓ Redacción mejorada. ' : '') + (data.nota || '');
  } catch (e) {
    if (status) status.textContent = 'Error: ' + e.message;
  }
  btn.disabled = false;
});
