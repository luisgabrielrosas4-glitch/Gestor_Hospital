// Funciones pequeñas que usan todas las pantallas.

/** Elemento de la página por su id. */
export const $ = id => document.getElementById(id);

/** 540 -> '09:00' (las horas se manejan como minutos desde la medianoche). */
export function hora(minutos) {
  const h = String(Math.floor(minutos / 60)).padStart(2, '0');
  const m = String(minutos % 60).padStart(2, '0');
  return `${h}:${m}`;
}

/** Fecha 'AAAA-MM-DD' en la hora local de la computadora. */
export function fechaLocal(fecha = new Date()) {
  const mes = String(fecha.getMonth() + 1).padStart(2, '0');
  const dia = String(fecha.getDate()).padStart(2, '0');
  return `${fecha.getFullYear()}-${mes}-${dia}`;
}

export function esFechaPasada(fecha) {
  return Boolean(fecha && fecha < fechaLocal());
}

/** Mensaje en la franja de estado del panel; en rojo si es un error. */
export function mostrarEstado(texto, esError = false) {
  $('status').textContent = texto;
  $('status').classList.toggle('bad', esError);
}

/**
 * Ventana de aviso. Con confirmar=true muestra también "Cancelar".
 * Devuelve una promesa: true si se pulsó Aceptar.
 */
export function ventana(titulo, texto, confirmar = false) {
  const dialogo = $('action-dialog');
  if (!dialogo || typeof dialogo.showModal !== 'function') {  // navegadores muy viejos
    if (confirmar) return Promise.resolve(window.confirm(`${titulo}\n${texto}`));
    window.alert(`${titulo}\n${texto}`);
    return Promise.resolve(true);
  }
  return new Promise(resolver => {
    $('dialog-title').textContent = titulo;
    $('dialog-text').textContent = texto;
    $('dialog-cancel').hidden = !confirmar;

    const aceptar = () => terminar(true);
    const rechazar = () => terminar(false);
    const conEscape = evento => { evento.preventDefault(); terminar(false); };
    function terminar(valor) {
      $('dialog-ok').removeEventListener('click', aceptar);
      $('dialog-cancel').removeEventListener('click', rechazar);
      dialogo.removeEventListener('cancel', conEscape);
      dialogo.close();
      resolver(valor);
    }
    $('dialog-ok').addEventListener('click', aceptar);
    $('dialog-cancel').addEventListener('click', rechazar);
    dialogo.addEventListener('cancel', conEscape);
    dialogo.showModal();
  });
}

/** Crea un elemento con texto y clase: crear('span', 'Hola', 'nota'). */
export function crear(etiqueta, texto = '', clase = '') {
  const elemento = document.createElement(etiqueta);
  if (texto !== '') elemento.textContent = String(texto);
  if (clase) elemento.className = clase;
  return elemento;
}

/** Botón pequeño con su acción. */
export function boton(texto, alPulsar, clase = 'small-btn') {
  const b = crear('button', texto, clase);
  b.type = 'button';
  b.addEventListener('click', alPulsar);
  return b;
}

/** Fila de tabla con una celda de texto por valor. */
export function fila(valores) {
  const tr = document.createElement('tr');
  for (const valor of valores) tr.append(crear('td', valor ?? ''));
  return tr;
}

/** Reemplaza las opciones de un <select> y conserva la elegida si sigue existiendo. */
export function llenarSelect(select, opciones, primera = null) {
  const anterior = select.value;
  const lista = opciones.map(([texto, valor]) => new Option(texto, valor));
  if (primera) lista.unshift(new Option(primera, ''));
  select.replaceChildren(...lista);
  if (opciones.some(([, valor]) => String(valor) === anterior)) select.value = anterior;
}
