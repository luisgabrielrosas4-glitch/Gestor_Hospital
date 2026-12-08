// Datos compartidos entre las pantallas mientras la página está abierta.
// Se pierden al recargar la página (por eso hay que volver a iniciar sesión).

export const app = {
  token: null,              // se envía al servidor en cada petición
  usuario: null,            // { id, usuario, nombre, rol, doctor_id, paciente_id, clave_paciente }
  pacienteDemoId: null,     // paciente de la cuenta de prueba «paciente»
  doctores: [],             // médicos activos
  pacientes: [],
  especialidadesHospital: [],
};

export const ROLES = {
  administrador: 'Administrador',
  doctor: 'Doctor',
  paciente: 'Paciente',
  recepcion: 'Recepción',
};

/** Recepción y administración: buscan horarios y registran, cancelan o reprograman citas. */
export function puedeGestionarCitas() {
  return ['administrador', 'recepcion'].includes(app.usuario?.rol);
}

export function esRol(rol) {
  return app.usuario?.rol === rol;
}
