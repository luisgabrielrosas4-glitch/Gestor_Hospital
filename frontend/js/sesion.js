// Inicio y cierre de sesión, y qué secciones ve cada rol.
//
//                        Buscar horarios  Agenda  Calendario  Pacientes  Directorio  Administración
//   administrador              sí           sí        —          sí          sí           sí
//   recepcion                  sí           sí        —          sí          sí           —
//   doctor                     —          la suya     —          —           —            —
//   paciente                   —            —         sí         —           —            —
//
// Esto solo decide qué se muestra; los permisos reales los revisa el servidor (src/api.py).

import { cuandoSePierdaLaSesion, enviar } from './api.js';
import { app, esRol, puedeGestionarCitas, ROLES } from './estado.js';
import { $, mostrarEstado } from './util.js';
import { cargarAgenda } from './agenda.js';
import { cargarCalendario } from './calendario.js';
import { cargarDoctores, cargarPacienteDemo, limpiarSeleccion } from './disponibilidad.js';
import { cargarDirectorio, cargarEspecialidades } from './medicos.js';
import { cargarPacientes } from './pacientes.js';
import { cargarAdministrador } from './usuarios.js';

const TITULOS = {
  administrador: ['Administración', 'Consulta las citas y administra el catálogo de médicos.'],
  doctor: ['Mi agenda', 'Consulta las citas asignadas a tu consultorio.'],
  paciente: ['Mis citas', 'Fechas, horarios y médicos de tus consultas.'],
  recepcion: ['Recepción', 'Busca horarios, registra citas y administra las reservas.'],
};

let accesoDeMedico = false;  // true si se usa el formulario "ID del médico"

/** Cambia entre el formulario normal y el de médicos (ID de médico + contraseña). */
export function mostrarAccesoDeMedico(activo) {
  accesoDeMedico = activo;
  $('doctor-login').hidden = !activo;
  $('user-login').hidden = activo;
  $('username').required = !activo;
  $('doctor-id-login').required = activo;
  $('password').value = '';
  $('login-error').hidden = true;
  (activo ? $('doctor-id-login') : $('username')).focus();
}

/** Botones de "Usuarios de prueba": llenan el formulario. */
export function usarCuentaDePrueba(cuenta) {
  if (cuenta === 'doctor') {
    mostrarAccesoDeMedico(true);
    return;
  }
  mostrarAccesoDeMedico(false);
  $('username').value = cuenta;
  $('password').value = 'Demo2026!';
  $('login-error').hidden = true;
}

export async function iniciarSesion(evento) {
  evento.preventDefault();
  $('login-error').hidden = true;
  $('login-button').disabled = true;
  try {
    const credenciales = accesoDeMedico
      ? { doctor_id: $('doctor-id-login').value.trim().toUpperCase(), password: $('password').value }
      : { usuario: $('username').value, password: $('password').value };
    const datos = await enviar('/api/auth/login', credenciales);
    app.token = datos.token;
    app.usuario = datos.usuario;
    $('password').value = '';
    mostrarPanel();
    mostrarEstado('Sesión iniciada.');
    await cargarDatosDelRol();
  } catch (e) {
    if (app.token) {
      mostrarEstado(e.message, true);
    } else {
      $('login-error').textContent = e.message;
      $('login-error').hidden = false;
    }
  } finally {
    $('login-button').disabled = false;
  }
}

function mostrarPanel() {
  const { usuario } = app;
  const [titulo, descripcion] = TITULOS[usuario.rol];
  const gestiona = puedeGestionarCitas();
  const esDoctor = esRol('doctor');
  const esPaciente = esRol('paciente');
  const esAdmin = esRol('administrador');

  $('login-screen').hidden = true;
  $('dashboard').hidden = false;
  $('logout').hidden = false;
  $('user-pill').hidden = false;
  $('user-pill').textContent = `${usuario.nombre} · ${ROLES[usuario.rol]}`;
  $('dashboard-heading').textContent = esDoctor ? `${usuario.nombre} · ${usuario.doctor_id}` : titulo;
  $('dashboard-description').textContent = descripcion;
  $('patient-key').textContent = usuario.clave_paciente ? `Clave de paciente: ${usuario.clave_paciente}` : '';
  $('patient-key').hidden = !esPaciente;

  // Secciones por rol (ver la tabla al inicio de este archivo).
  $('availability-area').hidden = !gestiona;
  $('booking-form').hidden = !gestiona;
  $('agenda-area').hidden = esPaciente;
  $('patient-calendar-area').hidden = !esPaciente;
  $('patients-area').hidden = !gestiona;
  $('directory-area').hidden = !gestiona;
  $('admin-area').hidden = !esAdmin;
  $('doctors-admin-area').hidden = !esAdmin;
  $('users-editor').hidden = !esAdmin;
  $('reprogram-area').hidden = true;

  $('agenda-heading').textContent = esDoctor ? 'Mis consultas' : 'Citas registradas';
  $('action-head').hidden = !gestiona;
  $('doctor').disabled = esDoctor;
  limpiarSeleccion();
}

async function cargarDatosDelRol() {
  if (puedeGestionarCitas()) await cargarDoctores();
  if (esRol('paciente')) await cargarCalendario();
  else await cargarAgenda();
  if (puedeGestionarCitas()) {
    await cargarPacientes();
    await cargarPacienteDemo();
  }
  if (esRol('administrador')) {
    await cargarEspecialidades();
    await cargarAdministrador();
  }
  if (puedeGestionarCitas()) await cargarDirectorio();
}

/** Vuelve a la pantalla de inicio. Con avisarAlServidor=true también invalida el token. */
export function cerrarSesion(avisarAlServidor = true) {
  const tokenAnterior = app.token;
  app.token = null;
  app.usuario = null;
  app.pacienteDemoId = null;
  $('dashboard').hidden = true;
  $('login-screen').hidden = false;
  $('user-pill').hidden = true;
  $('logout').hidden = true;
  $('password').value = '';
  $('login-error').hidden = true;
  mostrarAccesoDeMedico(false);
  for (const id of ['patients-area', 'patient-calendar-area', 'users-editor', 'reprogram-area', 'directory-area']) {
    $(id).hidden = true;
  }
  if (avisarAlServidor && tokenAnterior) {
    fetch('/api/auth/logout', {
      method: 'POST',
      headers: { Authorization: `Bearer ${tokenAnterior}`, 'Content-Type': 'application/json' },
      body: '{}',
    }).catch(() => {});
  }
}

// Si el servidor dice que la sesión ya no vale (401), volver al inicio sin avisarle.
cuandoSePierdaLaSesion(() => cerrarSesion(false));

