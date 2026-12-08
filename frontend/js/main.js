// Punto de entrada de la página: conecta cada botón y formulario con su función.
//
// Archivos de esta carpeta:
//   estado.js          datos compartidos (sesión, listas de médicos y pacientes)
//   util.js            funciones pequeñas ($, hora, ventana de aviso...)
//   api.js             llamadas al servidor
//   sesion.js          iniciar/cerrar sesión y qué secciones ve cada rol
//   disponibilidad.js  buscar horarios y registrar citas
//   agenda.js          tabla de citas, cancelar y reprogramar
//   calendario.js      calendario del paciente
//   pacientes.js       registro de pacientes
//   medicos.js         alta, baja y directorio de médicos
//   usuarios.js        panel de administración y cuentas

import { $, fechaLocal, mostrarEstado } from './util.js';
import { cerrarSesion, iniciarSesion, mostrarAccesoDeMedico, usarCuentaDePrueba } from './sesion.js';
import { actualizarEspecialidades, alternarPacienteDemo, buscarHorarios, limpiarSeleccion,
         mostrarPacienteElegido, registrarCita } from './disponibilidad.js';
import { cargarAgenda, cerrarReprogramacion, guardarReprogramacion } from './agenda.js';
import { cambiarMes, cargarCalendario, irAHoy } from './calendario.js';
import { registrarPaciente } from './pacientes.js';
import { agregarEspecialidad, cargarCatalogoMedicos, cargarDirectorio, registrarDoctor } from './medicos.js';
import { guardarUsuario, limpiarFormularioUsuario } from './usuarios.js';

const al = (id, evento, funcion) => $(id).addEventListener(evento, funcion);

// Inicio de sesión
al('login-form', 'submit', iniciarSesion);
$('demo-grid').querySelectorAll('button').forEach(b => b.addEventListener('click', () => usarCuentaDePrueba(b.dataset.demo)));
al('doctor-login-back', 'click', () => mostrarAccesoDeMedico(false));
al('logout', 'click', () => cerrarSesion());

// Buscar horarios y registrar citas
al('doctor', 'change', () => { actualizarEspecialidades(); limpiarSeleccion(); });
for (const id of ['date', 'duration', 'appointment-specialty']) al(id, 'change', limpiarSeleccion);
al('search', 'click', buscarHorarios);
al('demo-patient', 'change', alternarPacienteDemo);
al('existing-patient', 'change', mostrarPacienteElegido);
al('book', 'click', registrarCita);

// Agenda y reprogramación
al('refresh', 'click', cargarAgenda);
al('reschedule-form', 'submit', guardarReprogramacion);
al('reschedule-close', 'click', cerrarReprogramacion);

// Calendario del paciente
al('calendar-prev', 'click', () => cambiarMes(-1));
al('calendar-next', 'click', () => cambiarMes(1));
al('calendar-today', 'click', irAHoy);
al('calendar-refresh', 'click', cargarCalendario);

// Pacientes, médicos y usuarios
al('patient-form', 'submit', registrarPaciente);
al('new-doctor-form', 'submit', registrarDoctor);
al('add-specialty', 'click', agregarEspecialidad);
al('directory-refresh', 'click', cargarDirectorio);
al('doctor-admin-refresh', 'click', () => cargarCatalogoMedicos().catch(e => mostrarEstado(e.message, true)));
al('user-form', 'submit', guardarUsuario);
al('user-form-reset', 'click', limpiarFormularioUsuario);

// No se pueden elegir fechas anteriores a hoy.
$('date').value = fechaLocal();
for (const id of ['date', 'reschedule-date']) $(id).min = fechaLocal();
