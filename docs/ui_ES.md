# Interfaz interactiva local-first (#6)

La interfaz para estudiantes es una app estática en el navegador ubicada en
`web/`, servida por un servidor HTTP local sin estado que usa solo la biblioteca
estándar (`src/siguiente_materia/web.py`, iniciado con `scripts/serve_ui.py`).
Lee el dataset canónico del Plan 2005 a través de la API JSON y delega todas
las reglas académicas en `siguiente_materia.engine`; el navegador guarda el
estado del estudiante en `localStorage` y nunca requiere autenticación.

## Camino rápido

1. Instalar el entorno bloqueado: `uv sync --frozen`
2. Iniciar el servidor local: `uv run python scripts/serve_ui.py`
3. Abrir <http://127.0.0.1:8000/> en el navegador.
4. Cargar estados de materias, límite de carga y objetivo; usar **Cargar
   ejemplo** para obtener un estado de muestra con un clic y luego **Analizar mi
   situación**.
5. Después del análisis base, elegir materias habilitadas para agregar o
   excluir en el comparador de escenarios y usar **Simular escenario**.

Opciones de línea de comandos: `--host` (por defecto `127.0.0.1`), `--port`
(por defecto `8000`) y `--plan-dir` (por defecto `data/plans/2005`). El servidor
carga y valida el plan antes de escuchar y muestra la URL; se detiene con
`Ctrl+C`.

## Flujo de la interfaz

| Área | Comportamiento |
|---|---|
| Plan y supuestos | Muestra nombre del plan, institución, versión/fecha de datos (`updated_at`), fuentes, disclaimer de herramienta no oficial y supuestos visibles de planificación (Fase 1: todas las materias se ofrecen en todos los cuatrimestres; regla de correlativas `regular`/`approved`; cuatrimestres relativos; un cuatrimestre por materia). |
| Situación del estudiante | Selector de estado por materia (`Pendiente`, `Cursando`, `Regular`, `Aprobada`), agrupado en obligatorias y optativas, con filtro de búsqueda por nombre. |
| Configuración | Límite de materias nuevas por cuatrimestre (`max_courses_per_term`) y selector de objetivo (`minimize_graduation_term`). |
| Acciones | **Analizar mi situación** llama al motor; **Cargar ejemplo** aprueba `Curso de ingreso`, deja el resto en pendiente, fija el límite en 4 y ejecuta el análisis; **Limpiar / reiniciar** borra `localStorage` y reinicia el formulario. |
| Resultados | Cuatrimestre de egreso estimado (o el caso de requisitos ya cumplidos cuando es 0), línea de tiempo proyectada simple, materias habilitadas, todas las alternativas óptimas de inscripción del próximo cuatrimestre (con aviso de truncamiento si `ties_truncated`) y camino crítico personalizado. |
| Comparador de escenarios | Se inicializa desde `eligible_for_enrollment`; las casillas fuerzan la inclusión o exclusión de materias del próximo cuatrimestre, llaman a la API y muestran cuatrimestre base, cuatrimestre del escenario, diferencia en cuatrimestres, factibilidad y explicación. **Limpiar escenario** reinicia las selecciones y el resultado. |

La persistencia usa la clave versionada de `localStorage`
`siguiente-materia:ui:v1`, que guarda estados, límite de carga y objetivo. El
contenido inválido se ignora y los ids de materias desconocidos se descartan al
cargar el plan.

## API HTTP

Todas las respuestas son JSON con codificación UTF-8; los errores devuelven
`{"error": mensaje}` con HTTP 400 (JSON inválido, formas de campos inválidas o
error de validación del motor), 404 (ruta desconocida) o 405 con cabecera
`Allow` (método no soportado).

| Método y ruta | Solicitud | Respuesta |
|---|---|---|
| `GET /api/plan` | — | `plan_id`, `name`, `institution`, `duration_unit`, `updated_at`, `sources`, `elective_groups`, `subjects` (`id`, `name`, `kind`, `elective_group`). Las reglas de correlativas se omiten a propósito. |
| `POST /api/analyze` | `{statuses, max_courses_per_term, objective}` | `plan_id`, `objective`, `graduation_term`, `eligible_for_enrollment`, `optimal_enrollment_sets`, `critical_path`, `ties_truncated`. |
| `POST /api/simulate` | `{statuses, max_courses_per_term, objective, add, remove}` | `base_graduation_term`, `scenario_graduation_term`, `delta_terms`, `feasible`, `explanation`. |

`GET /` sirve `web/index.html`; los archivos estáticos solo se resuelven dentro
de `web/`. Los cuerpos de las solicitudes se leen en memoria y nunca se
registran en logs ni se persisten.

## Privacidad y API de resolución sin estado

La regla 5 de AGENTS.md mantiene el estado del estudiante en local y prohíbe
datos personales del lado del servidor. Como el solver exacto CP-SAT se ejecuta
en Python del lado del servidor (decisión #5), esta porción agrega una pequeña
API de resolución **sin estado** como excepción explícita y documentada,
alineada con esa regla:

- El navegador envía solo un mapa anonimizado de ids canónicos de materias a
  estados, el límite de carga, el objetivo y los ids opcionales de escenario.
  Nunca envía nombre, cuenta, identificador ni texto libre.
- El servidor no conserva estado del estudiante, no escribe archivos y no
  registra cuerpos de solicitudes; cada solicitud se resuelve en memoria.
- Por defecto el servidor escucha en `127.0.0.1`, por lo que la app corre local
  sin exponer la API a una red.
- El estado del navegador vive en `localStorage`; la interfaz no usa analytics,
  fuentes externas, CDNs ni llamadas de red a terceros.

## Sin reglas de negocio duplicadas

La interfaz muestra `GET /api/plan` y las respuestas del analizador tal como
llegan. No codifica conjuntos de correlativas, elegibilidad, requisitos de
egreso ni lógica de elección de optativas; cambiar reglas o datos requiere
cambiar solo el dataset canónico y el motor Python. La línea de tiempo es un
render simple de `graduation_term` (cuatrimestres `1..N` más un marcador final;
el caso 0 muestra requisitos ya cumplidos) y no asigna materias a cada
cuatrimestre.

## Limitaciones actuales

- El solver exacto puede demorar varios segundos (aproximadamente 10–20 s sobre
  el Plan 2005 real para algunos estados); la interfaz muestra un estado de
  carga y deshabilita envíos duplicados.
- La línea de tiempo se deriva solo del cuatrimestre de egreso proyectado.
- Solo está disponible el objetivo `minimize_graduation_term`.
- La Fase 1 no sincroniza la oferta: se asume que todas las materias se ofrecen
  en todos los cuatrimestres.
- `updated_at` es metadata opcional; si falta, la interfaz indica que no hay
  fecha de actualización.
- El texto `explanation` del escenario se muestra tal como lo devuelve el motor
  (actualmente en inglés), rodeado de etiquetas en castellano neutral.
- El hosting/publicación se decide en #7; este servidor es el camino de
  ejecución local.
