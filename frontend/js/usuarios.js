// Panel de administración: resumen de cifras y cuentas de usuario.

import { api, enviar } from './api.js';
import { esRol, ROLES } from './estado.js';
import { $, boton, crear, fila, mostrarEstado, ventana } from './util.js';
import { cargarCatalogoMedicos, cargarDirectorio } from './medicos.js';

const CIFRAS = {
  doctores: 'Médicos',
  pacientes: 'Pacientes',
  citas_programadas: 'Citas programadas',
  citas_canceladas: 'Citas canceladas',
  citas_pendientes_reagendar: 'Por reagendar',
};

/** Recarga todo lo que ve el administrador: cifras, cuentas, médicos y directorio. */
export async function cargarAdministrador() {
  if (!esRol('administrador')) return;
  try {
    const [{ resumen }, { usuarios }] = await Promise.all([api('/api/resumen'), api('/api/usuarios')]);
    $('metrics').replaceChildren(...Object.entries(CIFRAS).map(([clave, nombre]) => {
      const cifra = crear('div');
      cifra.append(crear('strong', resumen[clave]), crear('small', nombre));
      return cifra;
    }));
    $('users').replaceChildren(...usuarios.map(filaDeUsuario));
    await cargarCatalogoMedicos();
    await cargarDirectorio();
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}

function filaDeUsuario(cuenta) {
  const tr = fila([cuenta.usuario, cuenta.nombre, ROLES[cuenta.rol], cuenta.activo ? 'Activo' : 'Inactivo']);
  const acciones = crear('td', '', 'actions');
  acciones.append(boton('Editar', () => editarUsuario(cuenta), ''),
                  boton('Eliminar', () => eliminarUsuario(cuenta), ''));
  tr.append(acciones);
  return tr;
}

function editarUsuario(cuenta) {
  $('editing-user').value = String(cuenta.id);
  $('user-form-title').textContent = `Editar usuario #${cuenta.id}`;
  $('account-login').value = cuenta.usuario;
  $('account-name').value = cuenta.nombre;
  $('account-role').value = cuenta.rol;
  $('account-password').value = '';  // vacía = no cambiar la contraseña
  $('account-doctor').value = cuenta.doctor_id || '';
  $('account-patient').value = cuenta.paciente_id || '';
  $('users-editor').scrollIntoView({ behavior: 'smooth' });
}

export function limpiarFormularioUsuario() {
  $('user-form').reset();
  $('editing-user').value = '';
  $('user-form-title').textContent = 'Registrar usuario';
}

export async function guardarUsuario(evento) {
  evento.preventDefault();
  const id = $('editing-user').value;  // vacío = cuenta nueva
  const cuenta = {
    usuario: $('account-login').value,
    nombre: $('account-name').value,
    rol: $('account-role').value,
    doctor_id: $('account-doctor').value || null,
    paciente_id: $('account-patient').value ? Number($('account-patient').value) : null,
    password: $('account-password').value,
  };
  try {
    const respuesta = await enviar(id ? `/api/usuarios/${id}/editar` : '/api/usuarios', cuenta);
    limpiarFormularioUsuario();
    await cargarAdministrador();
    mostrarEstado(`Usuario #${respuesta.id} guardado.`);
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}

async function eliminarUsuario(cuenta) {
  const aviso = cuenta.rol === 'doctor'
    ? ' Si es la última cuenta de ese médico, sus citas futuras quedarán pendientes de reagendar.' : '';
  if (!await ventana('Eliminar cuenta', `¿Eliminar la cuenta ${cuenta.usuario}?${aviso}`, true)) return;
  try {
    await enviar(`/api/usuarios/${cuenta.id}/eliminar`);
    await cargarAdministrador();
    mostrarEstado('Cuenta eliminada.');
  } catch (e) {
    mostrarEstado(e.message, true);
  }
}
