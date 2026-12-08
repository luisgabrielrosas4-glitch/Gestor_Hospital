// Médicos: alta con especialidades, baja/reactivación y directorio.

import { api, enviar } from './api.js';
import { app, esRol, puedeGestionarCitas } from './estado.js';
import { $, boton, crear, fila, mostrarEstado, ventana } from './util.js';
import { cargarAgenda } from './agenda.js';
import { cargarDoctores } from './disponibilidad.js';
import { cargarAdministrador } from './usuarios.js';

const estadoDelMedico = medico => (medico.activo ? 'Activo' : 'De baja');

// --- Alta de médicos (administración) ------------------------------------------------------------

export async function cargarEspecialidades() {
  app.especialidadesHospital = (await api('/api/especialidades')).especialidades;
  $('new-specialty').replaceChildren(...app.especialidadesHospital.map(e => new Option(e, e)));
  $('extra-specialties').replaceChildren();
}

/** Agrega un selector para otra especialidad, con su botón "Quitar". */
export function agregarEspecialidad() {
  const linea = crear('div', '', 'specialty-line');
  const selector = document.createElement('select');
  selector.required = true;
  selector.replaceChildren(new Option('Seleccionar especialidad', ''),
                           ...app.especialidadesHospital.map(e => new Option(e, e)));
  linea.append(selector, boton('Quitar', () => linea.remove(), 'button ghost'));
  $('extra-specialties').append(linea);
}

export async function registrarDoctor(evento) {
  evento.preventDefault();
  try {
    const adicionales = [...$('extra-specialties').querySelectorAll('select')].map(s => s.value);
    const especialidades = [$('new-specialty').value, ...adicionales];
    if (especialidades.some(e => !e) || new Set(especialidades).size !== especialidades.length) {
      throw new Error('Selecciona especialidades distintas, sin repetir.');
    }
    const { doctor } = await enviar('/api/doctores', {
      id: $('new-id').value, nombre: $('new-name').value, especialidad: especialidades[0], especialidades,
    });
    $('new-doctor-form').reset();
    $('extra-specialties').replaceChildren();
    await cargarDoctores();
    await cargarAdministrador();
    mostrarEstado(`Se agregó ${doctor.nombre} (${doctor.id}) al catálogo.`);
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}

// --- Baja y reactivación (administración) ----------------------------------------------------------

export async function cargarCatalogoMedicos() {
  if (!esRol('administrador')) return;
  const { doctores } = await api('/api/doctores/admin');
  $('doctor-admin-list').replaceChildren(...doctores.map(d => {
    const tr = fila([d.id, d.nombre, d.especialidad, estadoDelMedico(d), d.citas_programadas]);
    const td = crear('td');
    td.append(boton(d.activo ? 'Dar de baja' : 'Reactivar', () => cambiarEstadoDoctor(d)));
    tr.append(td);
    return tr;
  }));
}

async function cambiarEstadoDoctor(medico) {
  const id = encodeURIComponent(medico.id);
  try {
    if (medico.activo) {
      const impacto = await api(`/api/doctores/${id}/impacto`);
      const aprobado = await ventana('Dar de baja al médico',
        `${medico.nombre} tiene ${impacto.citas_por_reagendar} cita(s) que quedarán pendientes de reagendar.\n` +
        `Su historial de ${impacto.citas_historicas} cita(s) se conservará.\n¿Continuar?`, true);
      if (!aprobado) return;
      const respuesta = await enviar(`/api/doctores/${id}/baja`);
      await ventana('Médico dado de baja',
        `Citas por reagendar: ${respuesta.pendientes_reagendar.length}. El historial se conserva.`);
    } else {
      if (!await ventana('Reactivar médico', `¿Volver a permitir citas para ${medico.nombre}?`, true)) return;
      await enviar(`/api/doctores/${id}/reactivar`);
      await ventana('Médico reactivado', `${medico.nombre} vuelve a estar disponible para nuevas citas.`);
    }
    await cargarDoctores();
    await cargarAgenda();
    await cargarAdministrador();  // también recarga el catálogo y el directorio
  } catch (e) {
    mostrarEstado(e.message, true);
    await ventana('No se pudo completar', e.message);
  }
}

// --- Directorio (recepción y administración) ----------------------------------------------------------

export async function cargarDirectorio() {
  if (!puedeGestionarCitas()) return;
  try {
    const { doctores } = await api('/api/doctores/directorio');
    $('directory-doctors').replaceChildren(...doctores.map(d =>
      fila([d.id, d.nombre, d.especialidad, estadoDelMedico(d), d.citas_programadas, d.citas_por_reagendar])));
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}
