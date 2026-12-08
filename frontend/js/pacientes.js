// Registro y lista de pacientes (recepción y administración).

import { api, enviar } from './api.js';
import { app, puedeGestionarCitas } from './estado.js';
import { $, fila, llenarSelect, mostrarEstado } from './util.js';
import { mostrarPacienteElegido } from './disponibilidad.js';

export async function cargarPacientes() {
  if (!puedeGestionarCitas()) return;
  app.pacientes = (await api('/api/pacientes')).pacientes;
  $('patients').replaceChildren(...app.pacientes.map(p => fila([p.clave, p.nombre, p.telefono, p.correo])));

  // Los mismos pacientes se ofrecen al registrar una cita y al crear una cuenta de paciente.
  const opciones = app.pacientes.map(p => [`${p.clave} · ${p.nombre}`, p.id]);
  llenarSelect($('existing-patient'), opciones, 'Nuevo paciente');
  llenarSelect($('account-patient'), opciones, 'Seleccionar');
  mostrarPacienteElegido();
}

export async function registrarPaciente(evento) {
  evento.preventDefault();
  try {
    const { paciente } = await enviar('/api/pacientes', {
      nombre: $('patient-new-name').value,
      telefono: $('patient-new-phone').value,
      correo: $('patient-new-email').value,
    });
    $('patient-form').reset();
    await cargarPacientes();
    $('existing-patient').value = String(paciente.id);  // listo para agendarle una cita
    mostrarPacienteElegido();
    mostrarEstado(`Paciente ${paciente.clave} registrado.`);
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}
