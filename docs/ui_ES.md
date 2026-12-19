# Interfaz interactiva local-first (#6, #20)

La interfaz para estudiantes es la única app gráfica local-first en `web/`,
servida por un servidor HTTP local sin estado que usa solo la biblioteca
estándar (`src/siguiente_materia/web.py`, iniciado con `scripts/serve_ui.py`).
Representa el dataset canónico del Plan 2005 como un DAG de correlatividades en
capas, con edición de estados, búsqueda, zoom y paneles de análisis y
escenarios. La vista de lista anterior se eliminó al adoptarse la vista gráfica
como interfaz única (#20).

Todas las reglas académicas se delegan en `siguiente_materia.engine`; el
navegador guarda el estado localmente y nunca requiere autenticación.

## Camino rápido

1. Instalar el entorno bloqueado: `uv sync --frozen`
2. Iniciar el servidor local: `uv run python scripts/serve_ui.py`
3. Abrir <http://127.0.0.1:8000/>.
4. Cargar estados de materias, límite de carga y objetivo; usar **Cargar
   ejemplo** para obtener un estado de muestra con un clic y luego **Analizar mi
   situación**.
5. Después del análisis base, elegir materias habilitadas para agregar o
   excluir en el comparador de escenarios y usar **Simular escenario**.

Opciones de línea de comandos: `--host` (por defecto `127.0.0.1`), `--port`
(por defecto `8000`) y `--plan-dir` (por defecto `data/plans/2005`). El servidor
carga y valida el plan antes de escuchar y muestra la URL; se detiene con
`Ctrl+C`.

## Interfaz

- **Lienzo del grafo**: DAG en capas de izquierda a derecha. Los niveles siguen
  el camino de correlativas más largo desde las raíces; las filas se ordenan
  con una heurística de baricentro para reducir cruces. Los nombres largos se
  envuelven y cada materia es un nodo `<button>` accesible con `aria-label`;
  Tab recorre los nodos y Enter/Espacio selecciona uno. Las aristas son una capa
  SVG `aria-hidden` con puntas de flecha. El diseño es responsive (grafo y
  panel lateral en pantallas anchas, apilados en pantallas angostas).
- **Controles del grafo**: botones de acercar, alejar y restablecer zoom, más
  desplazamiento vertical/horizontal dentro del área del grafo. La leyenda
  explica los estados de los nodos, **Habilitada**, **Crítica** y las aristas
  normales/del camino crítico. La búsqueda por nombre/id resalta las materias
  coincidentes y atenúa el resto.
- **Situación del estudiante**: seleccionar un nodo abre el editor de estado de
  esa materia (`Pendiente`, `Cursando`, `Regular`, `Aprobada`); los cambios
  actualizan el color del nodo y se guardan de inmediato.
- **Configuración**: límite de materias nuevas por cuatrimestre
  (`max_courses_per_term`) y selector de objetivo (`minimize_graduation_term`).
- **Acciones**: **Analizar mi situación** llama al motor; **Cargar ejemplo**
  aprueba `Curso de ingreso`, deja el resto en pendiente, fija el límite en 4 y
  ejecuta el análisis; **Limpiar / reiniciar** borra `localStorage` y reinicia
  el formulario.
- **Plan y supuestos**: nombre del plan, institución, versión/fecha de datos
  (`updated_at`), fuentes, disclaimer de herramienta no oficial y supuestos
  visibles de planificación (Fase 1: todas las materias se ofrecen en todos los
  cuatrimestres; regla de correlativas `regular`/`approved`; cuatrimestres
  relativos; un cuatrimestre por materia).
- **Resultados**: cuatrimestre de egreso estimado (o el caso de requisitos ya
  cumplidos cuando es 0), línea de tiempo proyectada simple, materias
  habilitadas, todas las alternativas óptimas de inscripción del próximo
  cuatrimestre (con aviso de truncamiento si `ties_truncated`) y camino crítico
  personalizado. El grafo agrega anillos/etiquetas **Habilitada** a las materias
  habilitadas, anillos/etiquetas **Crítica** a los nodos del camino crítico y
  resalta las aristas de ese camino.
- **Comparador de escenarios**: se inicializa desde `eligible_for_enrollment`;
  las casillas fuerzan la inclusión o exclusión de materias del próximo
  cuatrimestre, llaman a la API y muestran cuatrimestre base, cuatrimestre del
  escenario, diferencia en cuatrimestres, factibilidad y explicación. **Limpiar
  escenario** reinicia las selecciones y el resultado.

La persistencia usa la clave versionada de `localStorage`
`siguiente-materia:ui:v1`, que guarda estados, límite de carga y objetivo. El
contenido inválido se sanea y los ids de materias desconocidos se descartan al
cargar el plan.

## API HTTP

Todas las respuestas son JSON con codificación UTF-8; los errores devuelven
`{"error": mensaje}` con HTTP 400 (JSON inválido, formas de campos inválidas o
error de validación del motor), 404 (ruta desconocida) o 405 con cabecera
`Allow` (método no soportado).

| Método y ruta | Solicitud | Respuesta |
|---|---|---|
| `GET /api/plan` | — | `plan_id`, `name`, `institution`, `duration_unit`, `updated_at`, `sources`, `elective_groups`, `subjects` (`id`, `name`, `kind`, `elective_group`) y `prerequisites` (aristas `subject_id`, `prerequisite_id` en orden determinista). La lógica de reglas de correlativas se omite a propósito del payload. |
| `POST /api/analyze` | `{statuses, max_courses_per_term, objective}` | `plan_id`, `objective`, `graduation_term`, `eligible_for_enrollment`, `optimal_enrollment_sets`, `critical_path`, `ties_truncated`. |
| `POST /api/simulate` | `{statuses, max_courses_per_term, objective, add, remove}` | `base_graduation_term`, `scenario_graduation_term`, `delta_terms`, `feasible`, `explanation`. |

`GET /` sirve `web/index.html`, que carga `/styles.css`, `/graph.css` y
`/app.js`. Los archivos estáticos solo se resuelven dentro de `web/`. Los
cuerpos de las solicitudes se leen en memoria y nunca se registran en logs ni se
persisten.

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
cambiar solo el dataset canónico y el motor Python. El layout del grafo usa las
aristas de correlatividades solo para posicionar nodos y dibujar flechas; la
elegibilidad, el camino crítico y el cuatrimestre de egreso siempre provienen de
`/api/analyze` y `/api/simulate`. La línea de tiempo es un render simple de
`graduation_term` (cuatrimestres `1..N` más un marcador final; el caso 0 muestra
requisitos ya cumplidos) y no asigna materias a cada cuatrimestre.

## Limitaciones actuales

- El solver exacto puede demorar varios segundos (aproximadamente 10–20 s sobre
  el Plan 2005 real para algunos estados); la interfaz muestra un estado de
  carga y deshabilita envíos duplicados.
- La línea de tiempo se deriva solo del cuatrimestre de egreso proyectado.
- El layout del grafo es solo visual: los niveles y el orden por baricentro son
  una heurística determinista del lado del cliente sobre datos canónicos, sin
  garantía de minimizar cruces. En pantallas angostas el grafo se desplaza y
  hace zoom en lugar de reflujar.
- Solo está disponible el objetivo `minimize_graduation_term`.
- La Fase 1 no sincroniza la oferta: se asume que todas las materias se ofrecen
  en todos los cuatrimestres.
- `updated_at` es metadata opcional; si falta, la interfaz indica que no hay
  fecha de actualización.
- El texto `explanation` del escenario se muestra tal como lo devuelve el motor
  (actualmente en inglés), rodeado de etiquetas en castellano neutral.
- El hosting/publicación se decide en #7; este servidor es el camino de
  ejecución local.
