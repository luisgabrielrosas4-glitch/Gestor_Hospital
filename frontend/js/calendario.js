// Calendario mensual con las citas del paciente que inició sesión.

import { api } from './api.js';
import { esRol } from './estado.js';
import { $, crear, fechaLocal, hora, mostrarEstado } from './util.js';

const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
               'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];

let citas = [];                       // citas vigentes del paciente
let anio = new Date().getFullYear();  // mes que se muestra
let mes = new Date().getMonth();      // 0 = enero
let fechaElegida = fechaLocal();      // día cuyo detalle se muestra abajo

const fechaDe = (a, m, dia) => `${a}-${String(m + 1).padStart(2, '0')}-${String(dia).padStart(2, '0')}`;
const pendiente = cita => cita.estado === 'pendiente_reagendar';  // su médico fue dado de baja

export async function cargarCalendario() {
  if (!esRol('paciente')) return;
  try {
    // El servidor devuelve solo las citas de esta cuenta; aquí se quitan las canceladas.
    const respuesta = await api('/api/citas');
    citas = respuesta.citas.filter(c => ['programada', 'pendiente_reagendar'].includes(c.estado));
    pintar();
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}

export function cambiarMes(diferencia) {
  const nuevo = new Date(anio, mes + diferencia, 1);
  anio = nuevo.getFullYear();
  mes = nuevo.getMonth();
  fechaElegida = fechaDe(anio, mes, 1);
  pintar();
}

export function irAHoy() {
  const hoy = new Date();
  anio = hoy.getFullYear();
  mes = hoy.getMonth();
  fechaElegida = fechaLocal(hoy);
  pintar();
}

function pintar() {
  const titulo = `${MESES[mes]} ${anio}`;
  $('calendar-title').textContent = titulo.charAt(0).toUpperCase() + titulo.slice(1);

  // Casillas vacías antes del día 1 (la semana empieza en lunes).
  const vacias = (new Date(anio, mes, 1).getDay() + 6) % 7;
  const diasDelMes = new Date(anio, mes + 1, 0).getDate();
  const casillas = [];
  for (let i = 0; i < vacias; i++) {
    const vacia = crear('div', '', 'calendar-blank');
    vacia.setAttribute('aria-hidden', 'true');
    casillas.push(vacia);
  }
  for (let dia = 1; dia <= diasDelMes; dia++) casillas.push(casillaDelDia(dia));
  $('calendar-days').replaceChildren(...casillas);

  pintarDetalleDelDia();
}

function casillaDelDia(dia) {
  const fecha = fechaDe(anio, mes, dia);
  const delDia = citas.filter(c => c.fecha === fecha);
  const casilla = crear('button', '', 'calendar-day');
  casilla.type = 'button';
  if (fecha === fechaLocal()) casilla.classList.add('is-today');
  if (fecha === fechaElegida) casilla.classList.add('is-selected');
  casilla.setAttribute('aria-pressed', String(fecha === fechaElegida));
  casilla.setAttribute('aria-label', `${dia} de ${MESES[mes]}: ${delDia.length} cita(s)`);
  casilla.append(crear('strong', dia));

  for (const cita of delDia.slice(0, 2)) {  // en la casilla caben dos citas
    const nota = crear('span', pendiente(cita) ? 'Pendiente de reagendar' : `${hora(cita.inicio)} · ${cita.doctor_nombre}`,
                       'calendar-appointment');
    nota.title = `${hora(cita.inicio)} - ${hora(cita.inicio + cita.duracion)} | ${cita.doctor_nombre}`;
    casilla.append(nota);
  }
  if (delDia.length > 2) casilla.append(crear('small', `+${delDia.length - 2} más`));

  casilla.addEventListener('click', () => { fechaElegida = fecha; pintar(); });
  return casilla;
}

function pintarDetalleDelDia() {
  const [, mesElegido, diaElegido] = fechaElegida.split('-').map(Number);
  $('calendar-selected-title').textContent = `Citas del ${diaElegido} de ${MESES[mesElegido - 1]}`;

  const delDia = citas.filter(c => c.fecha === fechaElegida).sort((a, b) => a.inicio - b.inicio);
  if (!delDia.length) {
    $('calendar-selected-citas').replaceChildren(crear('p', 'No tienes citas para esta fecha.', 'muted'));
    return;
  }
  $('calendar-selected-citas').replaceChildren(...delDia.map(cita => {
    const evento = crear('div', '', 'calendar-event');
    evento.append(
      crear('strong', pendiente(cita) ? 'Por asignar nuevo horario' : `${hora(cita.inicio)} – ${hora(cita.inicio + cita.duracion)}`),
      crear('span', pendiente(cita) ? `Médico anterior: ${cita.doctor_nombre}` : cita.doctor_nombre),
      crear('small', pendiente(cita) ? 'Pendiente de reagendar' : 'Programada'),
    );
    return evento;
  }));
}

