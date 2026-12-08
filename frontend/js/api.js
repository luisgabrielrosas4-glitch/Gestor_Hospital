// Comunicación con el servidor Python (src/api.py).

import { app } from './estado.js';

let alPerderSesion = () => {};

/** sesion.js registra aquí qué hacer si el servidor responde 401 (sesión vencida). */
export function cuandoSePierdaLaSesion(funcion) {
  alPerderSesion = funcion;
}

/** Llama a la API y devuelve su respuesta JSON; lanza Error con el mensaje del servidor si falla. */
export async function api(direccion, metodo = 'GET', cuerpo = null) {
  const encabezados = { Accept: 'application/json' };
  if (app.token) encabezados.Authorization = `Bearer ${app.token}`;
  if (cuerpo !== null) encabezados['Content-Type'] = 'application/json';

  let respuesta;
  try {
    respuesta = await fetch(direccion, {
      method: metodo,
      headers: encabezados,
      body: cuerpo === null ? undefined : JSON.stringify(cuerpo),
    });
  } catch {
    throw new Error('No se pudo conectar con Python. Inicia el servidor mediante python app.py.');
  }

  let datos;
  try {
    datos = await respuesta.json();
  } catch {
    throw new Error('Respuesta inesperada del servidor');
  }
  if (!respuesta.ok || !datos.ok) {
    if (respuesta.status === 401 && direccion !== '/api/auth/login') alPerderSesion();
    throw new Error(datos.error || `Error HTTP ${respuesta.status}`);
  }
  return datos;
}

/** POST con cuerpo JSON (por defecto vacío). */
export function enviar(direccion, cuerpo = {}) {
  return api(direccion, 'POST', cuerpo);
}
