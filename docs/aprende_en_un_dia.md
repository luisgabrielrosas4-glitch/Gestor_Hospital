# Aprende MedAgenda en un día

Esta guía lleva a cualquier persona, de cero a entender **todo** el proyecto, en una jornada de unas 7 horas. Solo necesitas saber lo básico de Python, HTML, JavaScript y SQL. No hace falta experiencia con servidores web ni con SQL Server.

Cómo usarla:

- Sigue los bloques **en orden**. Cada uno dice qué archivos abrir, qué buscar en ellos y termina con preguntas para comprobar que lo entendiste. Las respuestas están ocultas: piensa primero y luego ábrelas.
- Ten el código abierto al lado. La guía no copia los archivos completos; te dice **dónde mirar**.
- Si un bloque te toma más tiempo, no pasa nada: el orden importa más que el reloj.

| Hora | Bloque | Tiempo |
|---|---|---|
| 9:00 | [0. Usar la aplicación](#bloque-0--usar-la-aplicación-45-min) | 45 min |
| 9:45 | [1. El mapa: tres capas](#bloque-1--el-mapa-tres-capas-30-min) | 30 min |
| 10:15 | [2. La base de datos](#bloque-2--la-base-de-datos-45-min) | 45 min |
| 11:00 | [3. El servidor y la API](#bloque-3--el-servidor-y-la-api-60-min) | 60 min |
| 12:00 | Comida | 60 min |
| 13:00 | [4. Las reglas del hospital](#bloque-4--las-reglas-del-hospital-75-min) | 75 min |
| 14:15 | [5. Horarios libres (programación funcional)](#bloque-5--horarios-libres-programación-funcional-45-min) | 45 min |
| 15:00 | [6. Cuentas, sesiones y permisos](#bloque-6--cuentas-sesiones-y-permisos-30-min) | 30 min |
| 15:30 | [7. Las pantallas](#bloque-7--las-pantallas-60-min) | 60 min |
| 16:30 | [8. Las pruebas](#bloque-8--las-pruebas-20-min) | 20 min |
| 16:50 | [9. Ejercicios finales](#bloque-9--ejercicios-finales-40-min) | 40 min |

Al final hay un [glosario](#glosario) y una [lista para saber si ya lo dominas](#ya-lo-dominas-si).

---

## Bloque 0 · Usar la aplicación (45 min)

Antes de leer código, úsala. Así cada archivo que abras después tendrá sentido.

1. Doble clic en `INICIAR.bat`. Se abre el navegador en `http://127.0.0.1:8000`. Si no tienes SQL Server, el mismo archivo ofrece instalarlo.
2. Entra con cada cuenta (contraseña `Demo2026!` para todas) y anota qué ve cada una:

| Cuenta | Rol | Qué debe poder hacer |
|---|---|---|
| `recepcion` | Recepción | Buscar horarios, registrar, reprogramar y cancelar citas; registrar pacientes; ver el directorio |
| `admin` | Administrador | Todo lo de recepción, más resumen, médicos y cuentas |
| Botón **Doctor** con `MED001` | Doctor | Solo la tabla con las citas de su consultorio |
| `paciente` | Paciente | Un calendario con sus propias citas |

3. Como **recepción**: busca horarios de la Dra. Ana López para mañana, registra una cita, reprográmala a otra hora y cancélala.
4. Como **admin**: da de baja a un médico que tenga citas y mira qué pasa con ellas en la tabla. Luego reactívalo.

**Qué deberías haber notado**

- Las citas tienen tres estados: `programada`, `cancelada` y `pendiente_reagendar` (aparece cuando se da de baja al médico).
- No se pueden elegir fechas pasadas ni horarios que se empalmen.
- La jornada es de 08:00 a 14:00.

---

## Bloque 1 · El mapa: tres capas (30 min)

Todo el proyecto son tres capas que se hablan en una sola dirección:

```
  NAVEGADOR                     SERVIDOR PYTHON                        BASE DE DATOS
  frontend/                     src/                                   SQL Server
 ┌──────────────┐  fetch JSON  ┌────────────┐   ┌──────────────┐      ┌──────────────┐
 │ index.html   │ ───────────► │ servidor.py│ ─►│ api.py       │      │ doctores     │
 │ js/*.js      │              │ (HTTP)     │   │ (rutas y     │      │ pacientes    │
 │ estilos.css  │ ◄─────────── │            │ ◄─│  permisos)   │      │ citas        │
 └──────────────┘    JSON      └────────────┘   └──────┬───────┘      │ usuarios ... │
                                                       │              └──────▲───────┘
                                          ┌────────────▼─────────────┐       │
                                          │ servicios/  (reglas)     │ ──────┘
                                          │ horarios.py (cálculo)    │  SQL
                                          │ autenticacion.py         │
                                          └──────────────────────────┘
```

Lee, en este orden:

1. `README.md`, secciones **Qué hace** y **Cómo está organizado el código**.
2. `app.py` (45 líneas): es el punto de entrada. Conecta con SQL Server, busca un puerto libre y abre el navegador.
3. `src/__init__.py`: el mapa de los archivos de Python.
4. `docs/diagrama_clases.svg`: las clases y cómo se relacionan.

**La idea más importante del día:** el navegador **nunca** toca la base de datos. Solo pide cosas al servidor con direcciones como `/api/citas`, y el servidor decide si se puede y responde en JSON.

<details><summary>Pregunta: ¿qué archivo ejecutas para arrancar y qué hace antes de abrir el navegador?</summary>

`app.py` (o `INICIAR.bat`, que lo llama). Antes de abrir el navegador crea `hospital()` y `autenticacion()`, que se conectan a SQL Server y preparan las tablas. Si eso falla, el programa termina sin abrir nada. Si no hay SQL Server, sale con el código 3 para que `INICIAR.bat` ofrezca instalarlo.
</details>

<details><summary>Pregunta: ¿por qué el navegador no puede leer la tabla de citas directamente?</summary>

Porque solo el servidor tiene la conexión a SQL Server. Así el servidor puede revisar la sesión y el rol antes de entregar datos, por ejemplo, para que un paciente nunca vea citas ajenas.
</details>

---

## Bloque 2 · La base de datos (45 min)

Abre `sqlserver/schema.sql`. Son 7 tablas:

| Tabla | Qué guarda | Columnas clave |
|---|---|---|
| `doctores` | Médicos | `id` (`MED001`), `nombre`, `especialidad` principal, `activo` |
| `especialidades_hospital` | Catálogo de especialidades | `nombre` |
| `doctor_especialidades` | Qué especialidades atiende cada médico (puede ser más de una) | `doctor_id`, `especialidad` |
| `pacientes` | Pacientes | `id` (se muestra como `PAC-000001`), `nombre`, `telefono`, `correo` |
| `citas` | Citas | `doctor_id`, `paciente_id`, `fecha`, `inicio`, `duracion`, `estado`, `especialidad` |
| `usuarios` | Cuentas para entrar | `usuario`, `rol`, `password_hash`, `salt`, `doctor_id` o `paciente_id` |
| `suspensiones_doctor` | Qué cuentas se desactivaron al dar de baja a un médico | `doctor_id`, `usuario_id` |

Tres detalles que conviene entender ya:

- **Las horas son minutos desde la medianoche.** `inicio = 540` significa 09:00 (9 × 60). `duracion = 30` son 30 minutos. Así comparar y sumar horas es aritmética simple.
- **Nada se borra.** Cancelar cambia `estado` a `cancelada`; dar de baja a un médico pone `activo = 0`. El historial siempre se conserva.
- **El archivo se puede ejecutar muchas veces.** Cada `CREATE TABLE` está dentro de `IF OBJECT_ID(...) IS NULL`, así que solo crea lo que falta. Se ejecuta solo cada vez que arranca la aplicación.

Después mira `src/basedatos/`:

- `deteccion.py` busca el SQL Server instalado y arma la "cadena de conexión". También crea la base `GestorHospital` si no existe. No necesitas entenderlo línea por línea: solo saber que existe y que guarda la conexión encontrada en `sqlserver/conexion.txt`.
- `conexion.py` es **cómo habla el resto del código con SQL Server**. Fíjate en tres cosas:
  - `con.execute(sql, parametros)` ejecuta SQL. Los valores van como `?` y aparte, nunca pegados al texto: eso evita la inyección SQL.
  - `con.insertar(...)` inserta y devuelve el `id` nuevo (por eso esos `INSERT` llevan `OUTPUT INSERTED.id`).
  - `con.transaccion()` agrupa varias operaciones: o se guardan todas o ninguna. Además pide un bloqueo (`sp_getapplock`) para que **dos personas no reserven el mismo horario al mismo tiempo**.

<details><summary>Pregunta: una cita tiene inicio = 630 y duracion = 45. ¿A qué hora empieza y termina?</summary>

630 / 60 = 10 h con 30 min de resto, así que empieza a las 10:30. Termina en 630 + 45 = 675, que son las 11:15.
</details>

<details><summary>Pregunta: ¿qué pasaría sin el bloqueo de la transacción si dos recepcionistas pulsan "Confirmar" a la vez para el mismo horario?</summary>

Las dos podrían revisar "¿está libre?" antes de que la otra guarde, ver que sí, y guardar las dos: quedarían dos citas empalmadas. Con el bloqueo, la segunda espera a que termine la primera y entonces ya ve el horario ocupado. La prueba `test_18_concurrencia_una_sola_cita` comprueba justo esto.
</details>

---

## Bloque 3 · El servidor y la API (60 min)

### `src/servidor.py`

Lee primero el comentario de arriba: describe los 4 pasos que se repiten en **cada** petición. Luego sigue el método `_atender`:

1. Si la dirección empieza con `/api/`, llama a `_llamar_api`.
2. Si no, entrega un archivo de `frontend/` (`index.html`, `.js`, `.css`). `_enviar_archivo` comprueba que el archivo esté dentro de `frontend/`, para que nadie pueda pedir otro archivo del disco.

Ahora `_llamar_api`, que es el corazón del servidor:

```python
ruta, variables = api.buscar_ruta(metodo, direccion.path)   # ¿existe esa dirección?
usuario = None if ruta.publica else auth.validar(token)     # ¿hay sesión?   -> si no, 401
datos = self._leer_json() if metodo == 'POST' else {}
if ruta.roles:
    auth.exigir(usuario, *ruta.roles)                       # ¿su rol puede? -> si no, 403
peticion = api.Peticion(hospital(), auth, usuario, token, variables, consulta, datos)
resultado = ruta.funcion(peticion)                          # hacer el trabajo
```

Por último `_enviar_error`: convierte cada tipo de error en un código HTTP. Compáralo con `src/errores.py`:

| Error en Python | Código HTTP | Cuándo |
|---|---|---|
| `ReglaNegocioError` | 400 | Los datos no cumplen una regla ("Ese horario ya está ocupado") |
| `SinSesion` | 401 | No inició sesión o la sesión venció |
| `AccesoDenegado` | 403 | Su rol no puede hacer eso |
| Cualquier otro | 500 | Un error de programación |

### `src/api.py`

Aquí está **cada cosa que el sistema sabe hacer**, una función corta por dirección. Mira cómo se declara una:

```python
@ruta('POST', '/api/citas/{id}/cancelar', roles=[ADMIN, RECEPCION])
def cancelar(p: Peticion):
    return p.hospital.cancelar(p.variables['id'], p.datos.get('motivo', 'Cancelada por recepción'))
```

- `@ruta(...)` es un **decorador**: al cargar el archivo, agrega la función a la lista `RUTAS`. Así, para saber qué hace la API basta con leer este archivo de arriba abajo.
- `{id}` es una parte variable: con `/api/citas/7/cancelar`, `p.variables['id']` vale `'7'`.
- `roles=[...]` dice quién puede usarla. Sin `roles`, basta con haber iniciado sesión. Con `publica=True`, ni eso (solo el login).
- La función **no tiene reglas del hospital**: solo toma los datos de la petición y llama al servicio. Las reglas viven en `servicios/`.

Haz una lista de las 24 rutas y, para cada una, quién puede usarla. Es la mejor forma de memorizar qué hace el sistema.

<details><summary>Pregunta: un paciente pide GET /api/resumen. ¿Qué responde el servidor y en qué línea se decide?</summary>

403. La ruta `resumen` tiene `roles=[ADMIN]`; en `_llamar_api`, `auth.exigir(usuario, *ruta.roles)` lanza `AccesoDenegado` y `_enviar_error` lo convierte en 403.
</details>

<details><summary>Pregunta: GET /api/citas no tiene roles. ¿Cómo evita que un paciente vea citas ajenas?</summary>

Dentro de la función `ver_citas`: si el rol es doctor, pide solo las de su `doctor_id`; si es paciente, filtra las citas cuyo `paciente_id` sea el suyo. Los permisos no son solo "puede o no puede": a veces es "puede, pero solo lo suyo".
</details>

<details><summary>Pregunta: ¿por qué hay que leer el cuerpo de un POST aunque se vaya a responder con error?</summary>

Porque el servidor usa HTTP/1.1, que reutiliza la conexión para varias peticiones. Si el cuerpo se queda sin leer, la siguiente petición en esa conexión empezaría a leerse desde la mitad de ese cuerpo y fallaría. Por eso `_atender` llama a `_leer_cuerpo()` antes que nada.
</details>

---

## Bloque 4 · Las reglas del hospital (75 min)

Es el bloque más importante. Abre `src/servicios/__init__.py`:

```python
class HospitalService(Medicos, Pacientes, Citas, ServicioBase):
```

`HospitalService` no tiene código propio: **hereda** de cuatro clases, una por tema, cada una en su archivo. Para quien lo usa es un solo objeto (`p.hospital.agendar(...)`), pero el código está repartido para leerlo por partes.

Lee en este orden:

1. **`base.py`**: `_conexion()` abre una conexión y la cierra al terminar; `ahora()` y `hoy()` usan la hora de Ciudad de México; `_cargar_datos_iniciales()` agrega los médicos de `data/medicos_iniciales.json` si faltan.
2. **`consultas.py`**: comprobaciones pequeñas que usan varios servicios. La más importante:

   ```python
   def se_empalma(citas, inicio, duracion):
       return any(inicio < c.inicio + c.duracion and c.inicio < inicio + duracion for c in citas)
   ```

   Dos tramos se cruzan si cada uno empieza antes de que el otro termine. Si solo se tocan (uno termina a las 9:30 y otro empieza a las 9:30), **no** cuenta como empalme.
3. **`citas.py`**, método por método:
   - `agendar()`: lee su comentario. Enumera todas las razones para rechazar una cita. Luego busca en el código dónde se revisa cada una. Fíjate en que todo lo que lee y escribe está dentro de **una** `con.transaccion()`.
   - `cancelar()`: solo cambia el estado; antes comprueba que la cita siga vigente (`cita_vigente`).
   - `reprogramar()`: casi igual que agendar, pero con `excluir_id=cita_id`, para que la cita no choque consigo misma.
   - `disponibilidad()`: obtiene las citas ocupadas y delega el cálculo a `horarios.py` (bloque 5).
4. **`medicos.py`**: sobre todo `dar_baja_doctor()`. Al dar de baja a un médico, sus citas futuras pasan a `pendiente_reagendar`, sus cuentas se desactivan y se anotan en `suspensiones_doctor`. Así `reactivar_doctor()` vuelve a activar justo esas cuentas.
5. **`pacientes.py`** (19 líneas) y **`src/validaciones.py`**: cada función recibe un dato del navegador, lo limpia y lo devuelve, o lanza `ReglaNegocioError` con el mensaje que verá el usuario.

### Recorrido completo: "Confirmar cita"

Sigue este camino en el código, con el dedo, archivo por archivo:

| Paso | Archivo | Qué pasa |
|---|---|---|
| 1 | `frontend/js/main.js` | El botón `#book` está conectado a `registrarCita()` |
| 2 | `frontend/js/disponibilidad.js` | `registrarCita()` arma `{doctor_id, fecha, inicio, duracion, ...}` y hace `enviar('/api/citas', cita)` |
| 3 | `frontend/js/api.js` | `api()` hace el `fetch` con el token en `Authorization: Bearer ...` |
| 4 | `src/servidor.py` | `_llamar_api` encuentra la ruta, valida la sesión y exige rol admin o recepción |
| 5 | `src/api.py` | `agendar(p)` pasa los datos a `p.hospital.agendar(...)` |
| 6 | `src/servicios/citas.py` | Valida fecha, hora y paciente; abre la transacción; comprueba médico activo, especialidad, empalmes del médico y del paciente; inserta la cita |
| 7 | `src/servicios/consultas.py` | `texto_confirmacion()` arma el mensaje "Cita #N registrada..." |
| 8 | De vuelta | El servidor responde `201` con JSON; `registrarCita()` recarga la agenda y muestra la confirmación |

Si una regla falla en el paso 6, se lanza `ReglaNegocioError`, la transacción se deshace, el servidor responde 400 con el mensaje y el navegador lo muestra en una ventana.

<details><summary>Pregunta: hay una cita de 10:00 a 10:30. ¿Se puede agendar otra de 10:30 a 11:00 con el mismo médico? ¿Y de 10:15 a 10:45?</summary>

De 10:30 a 11:00 sí: solo se tocan. De 10:15 a 10:45 no: `615 < 630` y `600 < 645`, así que se empalman.
</details>

<details><summary>Pregunta: ¿por qué reprogramar usa excluir_id?</summary>

Porque si mueves una cita 15 minutos más tarde, su horario nuevo se empalma con el viejo. Sin excluirla, la cita chocaría consigo misma y nunca se podría mover un poco.
</details>

<details><summary>Pregunta: ¿qué cambia en la base cuando el administrador da de baja a MED002?</summary>

`doctores.activo = 0` para MED002; sus citas programadas de hoy en adelante pasan a `pendiente_reagendar`; sus cuentas activas se anotan en `suspensiones_doctor` y quedan con `activo = 0`. No se borra nada.
</details>

---

## Bloque 5 · Horarios libres (programación funcional) (45 min)

Abre `src/horarios.py`. Es el único archivo escrito con **programación funcional**, y lo dice en su comentario de arriba:

- **Datos inmutables:** `Cita`, `Intervalo`, `Exito` y `Error` son `@dataclass(frozen=True)`. No se modifican; se crean nuevos.
- **Funciones puras:** no leen la base ni cambian nada fuera de ellas. Con los mismos datos siempre dan el mismo resultado. Por eso se pueden probar sin SQL Server.
- **Sin excepciones:** devuelven `Exito(valor)` o `Error(mensaje)`.
- **Funciones encadenadas** con `map`, `filter`, `reduce` y `componer`.

`buscar_disponibilidad()` hace 4 pasos. Haz el ejemplo **en papel** antes de leer el código. Jornada de 08:00 a 14:00, citas de 09:00 a 09:30 y de 10:00 a 11:00, consultas de 30 minutos:

| Paso | Función | Resultado |
|---|---|---|
| 1. Citas a intervalos | `cita_a_intervalo` | `[09:00-09:30, 10:00-11:00]` |
| 2. Ordenar y unir los que se tocan | `ordenar_por_inicio`, `fusionar` | `[09:00-09:30, 10:00-11:00]` |
| 3. Huecos de la jornada | `calcular_huecos` | `[08:00-09:00, 09:30-10:00, 11:00-14:00]` |
| 4. Partir cada hueco en espacios de 30 min | `dividir_hueco` | `08:00, 08:30, 09:30, 11:00, 11:30, ... 13:30` |

`componer(f, g, h)` crea una función que aplica `f`, luego `g`, luego `h`. Así se arma el cálculo completo con los 4 pasos en orden.

El truco de `calcular_huecos`: agrega dos "marcas" de duración cero al inicio (08:00) y al final (14:00) de la jornada. Entonces cada hueco es simplemente "del fin de una marca al inicio de la siguiente".

Pruébalo tú mismo, sin base de datos:

```
py -3
>>> from src.horarios import *
>>> r = buscar_disponibilidad([Cita(540, 30), Cita(600, 60)], HORARIO_LABORAL, 30)
>>> [formatear_hora(i.inicio) for i in r.valor]
```

<details><summary>Pregunta: ¿qué hace fusionar con [08:00-09:00, 08:30-09:30]?</summary>

Como el segundo empieza (08:30) antes de que termine el primero (09:00), los une en uno solo: `[08:00-09:30]`.
</details>

<details><summary>Pregunta: ¿por qué es útil que estas funciones sean puras?</summary>

Porque se pueden probar con datos inventados, sin servidor ni base de datos, y siempre dan el mismo resultado. `tests/test_horarios.py` las prueba así, y esas pruebas corren aunque no tengas SQL Server.
</details>

---

## Bloque 6 · Cuentas, sesiones y permisos (30 min)

Abre `src/autenticacion.py` y lee su comentario de arriba. Lo esencial:

- **Contraseñas:** nunca se guardan. Se guarda una "sal" aleatoria y el resultado de `PBKDF2-HMAC-SHA256` con 210 000 repeticiones (`_hash`). Al entrar, se calcula otra vez con la contraseña escrita y se compara con `hmac.compare_digest`.
- **Tres formas de entrar** (`login`): usuario, clave de paciente (`PAC-000001`) o ID de médico (`MED001`). Siempre con contraseña.
- **Sesión:** al entrar se crea un `token` aleatorio y se guarda en memoria (`self._sesiones`) con su vencimiento (2 horas). El navegador lo manda en cada petición. Si reinicias el servidor, todas las sesiones se pierden.
- **Mismo mensaje de error** para usuario inexistente y contraseña incorrecta: así nadie puede averiguar qué cuentas existen.
- `exigir(usuario, *roles)` lanza `AccesoDenegado` si el rol no está en la lista.

<details><summary>Pregunta: si alguien roba la tabla usuarios, ¿puede leer las contraseñas?</summary>

No. Solo tiene la sal y el resultado del hash. Para adivinar una contraseña tendría que probar candidatas una por una, y cada intento cuesta 210 000 repeticiones del cálculo.
</details>

<details><summary>Pregunta: ¿por qué hay que volver a iniciar sesión al recargar la página?</summary>

El navegador guarda el token solo en memoria (`app.token` en `frontend/js/estado.js`) y al recargar se pierde.
</details>

---

## Bloque 7 · Las pantallas (60 min)

Todo está en `frontend/`. Solo hay **una página**, `index.html`: las secciones se muestran u ocultan según el rol.

1. Abre `index.html` y ubica las `<section id="...-area">`. Cada una tiene un comentario que dice qué archivo de `js/` la controla.
2. Abre `js/main.js`. **Empieza siempre aquí**: lista los archivos y conecta cada botón con su función. Si quieres saber qué pasa al pulsar algo, busca su `id` aquí.
3. Lee los archivos compartidos:
   - `estado.js`: datos de la sesión (`app.token`, `app.usuario`, listas de médicos y pacientes).
   - `api.js`: `api()` y `enviar()`, las únicas funciones que hablan con el servidor. Si la respuesta es un error, lanzan `Error` con el mensaje del servidor.
   - `util.js`: ayudas pequeñas: `$('id')`, `hora(540)` → `'09:00'`, `ventana()` para avisos y confirmaciones.
4. `sesion.js`: `iniciarSesion()` guarda el token; `mostrarPanel()` decide qué secciones ve cada rol (las líneas con `.hidden = ...`); `cargarDatosDelRol()` pide solo lo que ese rol necesita.
5. El resto, uno por pantalla: `disponibilidad.js`, `agenda.js`, `calendario.js`, `pacientes.js`, `medicos.js` y `usuarios.js`. Todos siguen el mismo patrón:

   ```js
   async function algo() {
     try {
       const datos = await api('/api/...');   // pedir al servidor
       // pintar los datos en la página
     } catch (e) {
       mostrarEstado(e.message, true);        // mostrar el error del servidor
     }
   }
   ```

Importante: **ocultar una sección no es seguridad**. Aunque alguien la mostrara a mano, el servidor seguiría respondiendo 403. La protección real está en `roles=[...]` de `api.py`.

<details><summary>Pregunta: ¿qué secciones ve un doctor y por qué el selector de médico aparece bloqueado?</summary>

Solo `agenda-area` ("Mis consultas"). En `mostrarPanel()`, todas las demás quedan ocultas porque el doctor no gestiona citas ni es paciente o administrador. El selector se bloquea con `$('doctor').disabled = esDoctor` y, además, el servidor rechaza que consulte la disponibilidad de otro médico.
</details>

<details><summary>Pregunta: quieres saber qué hace el botón "Actualizar agenda". ¿Cómo lo encuentras en menos de un minuto?</summary>

Busca su `id` en `index.html` (`refresh`), luego busca `'refresh'` en `main.js`: está conectado a `cargarAgenda`, que vive en `agenda.js`.
</details>

---

## Bloque 8 · Las pruebas (20 min)

Correr todas las pruebas: doble clic en `ejecutar_pruebas.bat`, o `py -3 -m unittest discover -s tests -v`.

- Usan una base aparte, `GestorHospital_Pruebas`, que se borra y se crea de nuevo en cada prueba. Nunca tocan tu base real: `tests/apoyo.py` se niega a usar una base cuyo nombre no contenga "prueba" o "test".
- Sin SQL Server, las que necesitan la base se marcan como omitidas (`skipped`) y las demás se ejecutan.

Qué prueba cada archivo:

| Archivo | Qué comprueba |
|---|---|
| `test_horarios.py` | El cálculo funcional de horarios (no usa la base) |
| `test_operaciones_basicas.py` | Consultar horarios, agendar, cancelar y sus validaciones, incluida la concurrencia |
| `test_identidades_y_empalmes.py` | Empalmes por médico y por paciente; claves de paciente |
| `test_especialidades_sqlserver.py` | Varias especialidades por médico y reagendar con otro médico |
| `test_autenticacion.py` | Login y permisos por rol, con peticiones HTTP reales |
| `test_cambios_roles.py`, `test_vistas_calendario.py` | Qué ve y puede hacer cada rol |
| `test_cuatro_perfiles.py` | Que solo existan los cuatro roles actuales |
| `test_requisitos_completos.py`, `test_pruebas_maestra.py` | Los requisitos de la práctica, uno por prueba |
| `test_fechas_windows.py` | Fechas y zona horaria de Ciudad de México |
| `test_deteccion_sqlserver.py` | La detección automática de SQL Server |

Un buen hábito: antes de cambiar una regla, busca su prueba. Si cambias la regla, la prueba te dirá si rompiste algo.

---

## Bloque 9 · Ejercicios finales (40 min)

Hazlos en una copia del proyecto. Cada uno toca varias capas, igual que un cambio real.

**1. Nueva regla: citas de máximo 45 minutos para Pediatría.** ¿En qué archivo y función la pondrías?

<details><summary>Solución</summary>

En `src/servicios/citas.py`, dentro de `agendar()` (y también en `reprogramar()`), después de obtener la especialidad:

```python
if especialidad == 'Pediatría' and duracion > 45:
    raise ReglaNegocioError('En Pediatría las citas duran máximo 45 minutos')
```

No va en `api.py` (ahí no hay reglas) ni solo en JavaScript (se podría saltar). Después agrega una prueba en `tests/test_operaciones_basicas.py`.
</details>

**2. Nueva ruta: `GET /api/citas/hoy`**, solo para recepción y administración, que devuelva las citas de hoy.

<details><summary>Solución</summary>

En `src/api.py`:

```python
@ruta('GET', '/api/citas/hoy', roles=[ADMIN, RECEPCION])
def citas_de_hoy(p: Peticion):
    return {'ok': True, 'citas': p.hospital.listar_citas(fecha=p.hospital.hoy().isoformat())}
```

No hace falta tocar `servidor.py`: el decorador la registra sola. `listar_citas` ya acepta `fecha`.
</details>

**3. Cambiar la jornada a 07:00–15:00.** ¿Cuántos lugares hay que cambiar?

<details><summary>Solución</summary>

Tres: `HORARIO_LABORAL = Intervalo(420, 900)` en `src/horarios.py` (lo usan el cálculo y `validaciones.horario`); los mensajes de texto de `validaciones.horario`; y el texto "08:00 — 14:00" de `frontend/index.html`. Luego ajusta las pruebas que mencionan esas horas.
</details>

**4. Guardar la fecha de nacimiento del paciente.** Enumera los archivos que cambian, de la base a la pantalla.

<details><summary>Solución</summary>

1. `sqlserver/schema.sql`: agregar la columna. Como la tabla ya existe en bases viejas, se agrega con `IF COL_LENGTH('dbo.pacientes','nacimiento') IS NULL ALTER TABLE ...`.
2. `src/validaciones.py`: validar la fecha (puedes reutilizar `fecha()`).
3. `src/servicios/pacientes.py` y `citas.py` (`agendar` también registra pacientes): incluirla en el `INSERT`.
4. `src/api.py`: leer `d.get('nacimiento')` en `registrar_paciente` y en `agendar`.
5. `frontend/index.html`: el campo; `frontend/js/pacientes.js` y `disponibilidad.js`: enviarlo.
6. Pruebas.

Es el recorrido de las tres capas al revés.
</details>

**5. Depurar.** Un compañero dice: "Al reprogramar una cita al mismo horario que ya tenía, sale *El nuevo horario ya está ocupado*". ¿Qué revisarías primero?

<details><summary>Solución</summary>

Que `reprogramar()` pase `excluir_id=cita_id` a `citas_del_doctor` y a `exigir_paciente_libre`. Si falta, la cita choca consigo misma.
</details>

---

## Glosario

| Término | Qué significa aquí |
|---|---|
| **API** | Las direcciones `/api/...` que el navegador usa para pedir o cambiar datos. Están todas en `src/api.py`. |
| **Ruta** | Una dirección de la API junto con su método (GET o POST), su función y quién puede usarla. |
| **GET / POST** | GET consulta sin cambiar nada; POST cambia algo (crear, cancelar...). |
| **JSON** | El formato de texto en que viajan los datos: `{"ok": true, "citas": [...]}`. |
| **Token** | Texto aleatorio que identifica una sesión. Va en `Authorization: Bearer <token>`. |
| **Rol** | `administrador`, `recepcion`, `doctor` o `paciente`. Decide qué rutas puede usar la cuenta. |
| **Servicio** | Clase con las reglas de un tema (`Citas`, `Medicos`...). `HospitalService` las junta. |
| **Herencia múltiple / mixins** | `HospitalService(Medicos, Pacientes, Citas, ServicioBase)`: una clase que junta los métodos de varias. |
| **Decorador** | `@ruta(...)`, que se pone encima de una función para registrarla sin modificarla. |
| **Transacción** | Grupo de operaciones que se guardan todas o ninguna (`con.transaccion()`). |
| **Bloqueo (`sp_getapplock`)** | Hace que las operaciones que escriben citas pasen una a la vez. |
| **Empalme** | Dos citas cuyos horarios se cruzan. Tocarse en el borde no cuenta. |
| **Minutos desde medianoche** | Cómo se guardan las horas: 480 = 08:00, 840 = 14:00. |
| **Función pura** | Función que solo depende de sus datos de entrada y no cambia nada fuera de ella. |
| **`pendiente_reagendar`** | Estado de una cita cuyo médico se dio de baja; recepción debe asignarla a otro médico. |
| **Clave de paciente** | `PAC-000001`: el id del paciente con formato. Sirve para identificarlo, no es contraseña. |
| **Hash con sal** | Cómo se guardan las contraseñas: un resultado irreversible más un valor aleatorio propio de cada cuenta. |

---

## Ya lo dominas si…

- [ ] Puedes dibujar de memoria las tres capas y decir qué archivo hay en cada una.
- [ ] Sabes explicar qué pasa, archivo por archivo, desde que se pulsa "Confirmar cita" hasta que aparece en la tabla.
- [ ] Sabes dónde está cada regla: empalmes, fechas pasadas, médico dado de baja y especialidad.
- [ ] Puedes calcular a mano los horarios libres de un día con dos o tres citas.
- [ ] Sabes por qué un paciente no puede ver citas ajenas aunque modifique la página.
- [ ] Puedes agregar una ruta nueva sin tocar `servidor.py`.
- [ ] Sabes correr las pruebas y qué archivo de pruebas revisar después de cada cambio.

Si marcaste todo, ya puedes trabajar en el proyecto. Para seguir: `docs/guion_laboratorio.md` tiene las pruebas manuales por requisito y `sqlserver/INSTRUCCIONES.md` explica la conexión con SQL Server a detalle.
