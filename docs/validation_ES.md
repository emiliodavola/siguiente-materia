# Validación con casos reales y piloto (#8)

Este documento cubre el trabajo de validación del lado del repositorio para el
issue #8: una batería de casos de estudiantes del Plan 2005 revisada a mano,
pruebas automatizadas del motor y end-to-end HTTP, limitaciones conocidas y los
kits manuales para la revisión de facultad/coordinación y el piloto estudiantil.

**Estado:** la suite automatizada de validación está implementada y pasa
localmente. **La revisión de facultad/coordinación y el piloto estudiantil son
actividades humanas PENDIENTES.** No se registra ni se inventa aquí ningún
revisor, sesión con estudiantes, feedback, aprobación o autorización para
difundir. No compartir el enlace de la aplicación hasta cumplir la condición de
aprobación al final de este documento.

## Camino rápido

1. Ejecutar la evidencia automatizada en [Evidencia automatizada](#evidencia-automatizada).
2. Revisar la [tabla de casos revisados a mano](#batería-de-casos-revisados-a-mano)
   contra las reglas y supuestos documentados.
3. Completar la [lista de revisión manual](#lista-de-revisión-manual-y-de-facultadcoordinación)
   con una persona de facultad/coordinación.
4. Ejecutar el [kit de piloto estudiantil](#kit-de-piloto-estudiantil) con un
   grupo pequeño y traducir el feedback en issues o ajustes concretos.
5. Registrar la aprobación explícita antes de difundir el enlace. Hasta
   entonces el trabajo es solo local y el issue #8 permanece abierto (`Refs #8`
   en el PR).

## Batería de casos revisados a mano

Los casos nombrados viven en `tests/test_validation_cases.py`. Cada test lleva
valores esperados literales derivados de las reglas de correlatividades y del
conteo a mano, y luego los confirma contra el Plan 2005 canónico
(`data/plans/2005/`, 42 materias obligatorias, 6 optativas y 74 aristas de
correlatividades). Los estados omitidos quedan en `pending`. En los fixtures
casi completos, las dos optativas ya aprobadas son `bioestadistica` y
`psicometria`.

| Escenario | Estado de entrada y límite | Resultado esperado | Razonamiento a mano | Test que lo cubre |
|---|---|---|---|---|
| **Inicial** | Solo `curso_de_ingreso` aprobada; carga 4 | Cuatrimestre de egreso 11; habilitadas las 11 dependientes directas de `curso_de_ingreso`; `algebra_2` y `bioestadistica` excluidas; camino crítico de 7 materias `algebra_1` → `teoria_de_las_probabilidades` → `estadistica_inferencial_1` → `estadistica_inferencial_2` → `metodos_estadisticos_no_parametricos` → `introduccion_a_la_biometria` → `bioestadistica` | Quedan 41 obligatorias pendientes más 2 optativas: 43 aprobaciones. Con carga 4, `ceil(43 / 4) = 11`. La cadena restante más larga necesita 7 cuatrimestres, por lo que manda la capacidad. | `test_inicial_only_curso_de_ingreso_approved_load_four` |
| **Intermedio** | 23 materias obligatorias aprobadas (primeros dos años, ver fixture); ninguna optativa aprobada; carga 4 | Cuatrimestre de egreso 6; habilitadas las 6 materias de frontera (`analisis_demografico`, `estadistica_inferencial_2`, `informatica_3_imagen`, `informatica_estadistica_1`, `seminario_de_aplicaciones_estadisticas_1`, `teoria_y_tecnicas_de_muestreo`); `analisis_y_metodos_estadisticos` excluida; camino crítico `estadistica_inferencial_2` → `metodos_estadisticos_no_parametricos` → `introduccion_a_la_biometria` → `bioestadistica`; empates truncados en el tope del test | Quedan 19 obligatorias más 2 optativas: 21 aprobaciones. Con carga 4, `ceil(21 / 4) = 6`. La cadena restante más larga necesita 4 cuatrimestres, por lo que nuevamente manda la capacidad. | `test_intermedio_partial_approved_plan_load_four` |
| **Avanzado** | Todas las obligatorias aprobadas salvo `analisis_exploratorio_de_datos` pendiente y `taller_pasantia_consultoria_aplicaciones_estadisticas_2` regular; dos optativas aprobadas; carga 2 | Cuatrimestre de egreso 1; habilitadas incluyen `analisis_exploratorio_de_datos` y excluyen la materia regular; conjunto óptimo de cuatrimestre 1: `("analisis_exploratorio_de_datos",)`; camino crítico `("analisis_exploratorio_de_datos",)` | La materia regular tiene cursada completa y correlativas aprobadas, así que su final se aprueba en el cuatrimestre 1 sin consumir cupo. La pendiente tiene correlativas aprobadas y se cursa y aprueba en el cuatrimestre 1, por lo que debe estar en el conjunto de cuatrimestre 1 para egresar en un cuatrimestre. | `test_avanzado_near_completion_with_pending_and_regular` |
| **Regular pendiente** | Todas las obligatorias aprobadas salvo `taller_pasantia_consultoria_aplicaciones_estadisticas_1` regular y `taller_pasantia_consultoria_aplicaciones_estadisticas_2` pendiente; dos optativas aprobadas; carga 2 | Cuatrimestre de egreso 2; `taller_pasantia_consultoria_aplicaciones_estadisticas_2` está habilitada en el cuatrimestre 1; conjuntos óptimos de cuatrimestre 1: `()` y `("taller_pasantia_consultoria_aplicaciones_estadisticas_2",)`; camino crítico de 2 materias `taller_pasantia_consultoria_aplicaciones_estadisticas_1` → `taller_pasantia_consultoria_aplicaciones_estadisticas_2` | `regular` satisface la inscripción, así que la dependiente puede cursarse en el cuatrimestre 1. La aprobación exige que la correlativa esté `approved` en un cuatrimestre anterior: `taller...1` aprueba al final del cuatrimestre 1, entonces `taller...2` no puede aprobar hasta el cuatrimestre 2. Cursar la dependiente en el cuatrimestre 1 o esperar al cuatrimestre 2 egresa igual en el cuatrimestre 2. | `test_regular_pendiente_enrolls_dependent_but_approval_waits_a_term` |
| **Límite bajo** | Todas las obligatorias aprobadas salvo `analisis_exploratorio_de_datos`, `ingles_3` y `taller_pasantia_consultoria_aplicaciones_estadisticas_2` pendientes; dos optativas aprobadas; cargas 1, 2 y 3; escenario que quita `analisis_exploratorio_de_datos` con carga 3 | Cuatrimestres de egreso 3, 2 y 1 respectivamente; la lista de habilitadas no cambia con la carga; conjuntos óptimos: 3 conjuntos unitarios con carga 1, 6 conjuntos de tamaño 1 o 2 con carga 2 y la única terna con carga 3; el escenario da base 1 → escenario 2, delta +1 | Las tres materias restantes son independientes y tienen correlativas aprobadas, así que cada una necesita un cupo y se aprueba en el mismo cuatrimestre. Carga 1 necesita 3 cuatrimestres; carga 2 necesita `ceil(3 / 2) = 2`; carga 3 necesita 1. Con carga 3 la terna es obligatoria en el cuatrimestre 1, por lo que excluir una materia la demora al cuatrimestre 2. | `test_limite_bajo_cap_changes_graduation_term_monotonically` |
| **Optativas** | Todas las obligatorias aprobadas; 0, 1 (`bioestadistica`) o 2 (`bioestadistica`, `psicometria`) optativas aprobadas; carga 2 | 0 aprobadas: egreso 1, 15 pares óptimos, camino crítico `("bioestadistica",)`; 1 aprobada: egreso 1, 5 conjuntos unitarios de las optativas restantes, camino crítico `("econometria",)`; 2 aprobadas: egreso 0, conjunto óptimo y camino crítico vacíos | Elegir 2 de 6 da `C(6, 2) = 15` pares. Cada optativa aprobada cuenta para las 2 exigidas: con una aprobada queda 1 entre las 5 restantes (5 conjuntos unitarios óptimos) y con dos aprobadas el requisito ya está cumplido antes del cuatrimestre 1. Todas las correlativas de las optativas son obligatorias ya aprobadas. | `test_optativas_choose_two_of_six_and_approved_ones_count` |
| **En curso** | Todas las obligatorias aprobadas salvo `teoria_de_la_decision_estadistica` en curso y `analisis_exploratorio_de_datos` pendiente; dos optativas aprobadas; carga 2 | Cuatrimestre de egreso 2; la dependiente pendiente no está habilitada en el cuatrimestre 1; conjunto óptimo de cuatrimestre 1 vacío `()`; camino crítico de 2 materias `teoria_de_la_decision_estadistica` → `analisis_exploratorio_de_datos` | La materia en curso completa la cursada en el cuatrimestre 1 y pasa a regular al final del cuatrimestre 1; `in_progress` no satisface la correlativa de inscripción, así que la dependiente recién se inscribe en el cuatrimestre 2 y aprueba en el cuatrimestre 2. | `test_in_progress_does_not_unlock_dependent_in_term_one` |

**Comportamiento actual de elegibilidad observado en los fixtures:** en estados
casi completos, las cuatro optativas no aprobadas siguen apareciendo en
`eligible_for_enrollment` cuando sus correlativas están satisfechas, incluso si
ya hay dos optativas aprobadas. Se pueden cursar, pero no son obligatorias; los
conjuntos óptimos solo programan las materias requeridas. Es determinista y
está cubierto por los tests; el piloto debería verificar si el texto de la UI
aclara esa distinción.

### Fixtures de estado

- **`inicial`**: `curso_de_ingreso` aprobada; todas las demás materias
  pendientes.
- **`intermedio`**: obligatorias aprobadas: `curso_de_ingreso`,
  `introduccion_a_la_problematica_del_mundo_contemporaneo`,
  `problemas_de_historia_del_siglo_xx`, `algebra_1`, `analisis_matematico_1`,
  `estadistica_descriptiva`, `ingles_1`, `informatica_1`,
  `cultura_contemporanea`, `cuestiones_de_sociologia_economia_y_politica`,
  `sistemas_de_informacion_estadistica`, `metodologia_de_la_investigacion`,
  `algebra_2`, `analisis_matematico_2`, `informatica_2`, `ingles_2`,
  `teoria_de_las_probabilidades`, `analisis_matematico_3`,
  `estadistica_inferencial_1`, `informatica_3_administrativa`, `ingles_3`,
  `introduccion_a_la_economia`, `investigacion_operativa`; ninguna optativa
  aprobada.
- **`avanzado`**: todas las obligatorias aprobadas salvo
  `analisis_exploratorio_de_datos` pendiente y
  `taller_pasantia_consultoria_aplicaciones_estadisticas_2` regular; dos
  optativas aprobadas.
- **`regular_pendiente`**: todas las obligatorias aprobadas salvo
  `taller_pasantia_consultoria_aplicaciones_estadisticas_1` regular y
  `taller_pasantia_consultoria_aplicaciones_estadisticas_2` pendiente; dos
  optativas aprobadas.
- **`limite_bajo`**: todas las obligatorias aprobadas salvo
  `analisis_exploratorio_de_datos`, `ingles_3` y
  `taller_pasantia_consultoria_aplicaciones_estadisticas_2` pendientes; dos
  optativas aprobadas.
- **`optativas`**: todas las obligatorias aprobadas; 0, 1 o 2 optativas
  aprobadas según la tabla.
- **`in_progress`**: todas las obligatorias aprobadas salvo
  `teoria_de_la_decision_estadistica` en curso y
  `analisis_exploratorio_de_datos` pendiente; dos optativas aprobadas.

## Evidencia automatizada

Ejecutar desde la raíz del repositorio con el entorno bloqueado:

| Comando | Qué cubre |
|---|---|
| `uv run pytest -q tests/test_validation_cases.py tests/test_validation_e2e.py --durations=15` | Batería nueva de validación: 7 tests de motor con casos del Plan 2005 revisados a mano y el flujo HTTP end-to-end con la UI/API real. |
| `uv run pytest -q` | Suite existente completa más los tests nuevos de validación. |
| `uv run pytest -q tests/test_validation_cases.py --durations=15` | Chequeo de tiempo de la batería revisada a mano. |
| `uv run python scripts/validate_plan.py` | Validación del Plan 2005 canónico: IDs únicos, correlativas conocidas, grafo acíclico, materias alcanzables y grupo de optativas válido. |
| `uv run ruff check .` | Reglas de lint del repositorio. |
| `uv run ruff format --check .` | Chequeo de formato. |
| `uv run python scripts/check_conventions.py` | Reglas 9–10 de AGENTS.md: docstrings y anotaciones de tipo explícitas. |
| `uv run mypy scripts src tests` | Chequeo estático de tipos. |
| `node --check web/app.js` | Solo chequeo de sintaxis del script del navegador; no ejercita el comportamiento en navegador. |

**Test HTTP end-to-end (`tests/test_validation_e2e.py`):** inicia el servidor
real con `create_server` y el Plan 2005 real, sirve `web/`, y verifica `GET /`
(200, HTML estático y assets), `GET /app.js` (200), `GET /api/plan` (200,
`plan_id` 2005, 48 materias, 74 aristas de correlatividades, `updated_at`), un
`POST /api/analyze` rápido con estado casi completo (200, cuatrimestre,
habilitadas, conjuntos óptimos, camino crítico) y `POST /api/simulate` (200,
cuatrimestre base 1, cuatrimestre de escenario 2, delta +1, factible). No usa
automatización de navegador ni red externa.

**Última observación local (2026-12-19):** los tests nuevos de validación
pasaron (`8 passed in 12.66s`; el test nuevo más lento fue el inicial con
10.33s, el intermedio 1.21s y el HTTP end-to-end 0.55s), y la suite completa
pasó (`45 passed in 29.66s`). Volver a ejecutar los comandos y registrar
evidencia fresca antes de compartir; los tiempos varían levemente según la
máquina.

## Limitaciones conocidas

- **Sin sincronización de oferta (Fase 1).** Se asume que todas las materias se
  ofrecen en todos los cuatrimestres. La máscara de disponibilidad existe en el
  motor pero no está conectada a la oferta real de la universidad, por lo que
  las proyecciones pueden diferir cuando una materia no se ofrece en un
  cuatrimestre.
- **Solo materias de un cuatrimestre.** Todas las materias del Plan 2005 tienen
  `duration_terms = 1`; el motor rechaza otras duraciones. No se modelan
  materias anuales o de varios cuatrimestres, ni recursar una materia.
- **Supuestos explícitos y datos mantenidos a mano.** La regla de
  correlatividades (`regular`/`approved` para cursar, `approved` para aprobar o
  rendir final), las correlatividades en AND, los cuatrimestres relativos, que
  los finales no consuman cupo, la ausencia de reglas de créditos y las seis
  optativas con `choose: 2` y sus correlativas son supuestos/datos mantenidos
  pendientes de validación de facultad. Las equivalencias no se modelan más allá
  de tratarlas como `approved`; no se representan reglas especiales con OR. El
  plan no tiene reglas de créditos en esta versión.
- **Solver exacto del lado del servidor y tiempo de ejecución.** El motor usa
  CP-SAT exacto con límite de 60 segundos por resolución. El estado inicial real
  puede demorar aproximadamente 10–20 segundos en los casos medidos aquí; los
  estados casi completos son rápidos. Los conjuntos óptimos de cuatrimestre 1
  están acotados por `max_optimal_enrollment_sets` y `ties_truncated` indica si
  hay más empates. Si el solver no puede probar optimalidad, lanza
  `AnalysisError`.
- **Alcance de la lista de habilitadas.** Como se indica en la tabla, toda
  materia pendiente y disponible con correlativas satisfechas aparece como
  habilitada, incluso cuando el requisito de dos optativas ya está cumplido;
  esas optativas extra no se programan como materias requeridas en los
  conjuntos óptimos.
- **El comportamiento manual del navegador no está automatizado.** Los tests
  cubren la API HTTP y el servicio de la UI estática, no la edición del DOM,
  la persistencia en `localStorage`, el layout del grafo, zoom/búsqueda/
  navegación por teclado ni accesibilidad en un navegador real. `node --check`
  solo verifica sintaxis. Eso queda en la lista manual y en las tareas del
  piloto.
- **Explicación de escenario en otro idioma.** El texto `explanation` del
  escenario que devuelve el motor está actualmente en inglés; las etiquetas de
  la UI alrededor están en castellano neutral. Es un punto de claridad conocido
  para el piloto.
- **Metadata/hosting.** `updated_at` es metadata opcional (actualmente
  `2026-12-18`); si falta, la UI indica que no hay fecha de actualización. El
  hosting/publicación y cualquier URL remota se deciden en #7; el servidor de
  validación escucha en `127.0.0.1` por defecto y no guarda estado del
  estudiante.
- **La validación humana sigue pendiente.** No hay aprobación de
  facultad/coordinación ni feedback del piloto en esta rama. No interpretar los
  tests automatizados en verde como aprobación para difundir el enlace.

## Lista de revisión manual y de facultad/coordinación

**Estado: PENDIENTE — no completada.** No hay revisor registrado.

- Nombre / rol de quien revisa: `______________________________`
- Institución o rol de coordinación: `______________________________`
- Fecha de revisión: `______________________________`
- Decisión: `pending`

Lista de quien revisa:

- [ ] **Reglas:** confirmar la regla de correlatividades
      `regular`/`approved`, las correlatividades en AND, las correlativas de
      optativas y `choose: 2` contra el plan real; señalar reglas especiales,
      equivalencias o materias anuales faltantes.
- [ ] **Supuestos:** confirmar los supuestos visibles de Fase 1 (todas las
      materias se ofrecen en todos los cuatrimestres, un cuatrimestre por
      materia, cuatrimestres relativos, los finales no consumen cupo, sin modelo
      de créditos ni recursadas).
- [ ] **Expectativas de los casos:** revisar los estados y los cuatrimestres de
      egreso esperados, habilitadas incluidas/excluidas, caminos críticos,
      conjuntos óptimos y delta del escenario en la tabla revisada a mano.
      Prestar atención al conteo de capacidad, al aplazamiento de aprobación con
      `regular`, al aplazamiento de inscripción con `in_progress` y al conteo de
      optativas.
- [ ] **Texto para estudiantes y disclaimer:** revisar que las etiquetas
      (`Habilitada`, `Crítica`, estados), los supuestos, la versión/fecha de
      datos, las fuentes y el disclaimer de herramienta no oficial/sin aval sean
      claros y no impliquen un registro oficial ni una garantía.
- [ ] **Casos reales faltantes:** identificar escenarios adicionales que deban
      convertirse en test o issue (equivalencias, pases, materias anuales,
      reglas especiales de correlatividades, etc.).

Aprobación (completar solo cuando la revisión ocurra realmente):

- [ ] Aprobado para difundir ampliamente (después del triage del piloto)
- [ ] Cambios solicitados — issue de seguimiento: `#__________`
- [ ] No revisado

Firma de quien revisa: `______________________________` Fecha: `______________`

Registrar cualquier discrepancia como issue de GitHub referenciando #8. No
editar datos del plan ni reglas del motor en silencio; los cambios necesitan
tests y la documentación `_ES` correspondiente.

## Kit de piloto estudiantil

**Estado: PENDIENTE — no se reclutaron estudiantes, no hubo sesiones ni
feedback.**

### Alcance, privacidad y configuración

- Grupo sugerido: **5–10 estudiantes** con situaciones variadas (inicial,
  intermedio, avanzado y regular pendiente si es posible). La coordinación
  selecciona participantes; este repositorio no registra nombres, correos,
  legajos, antecedentes académicos ni datos demográficos.
- Ejecución local:
  1. `uv sync --frozen`
  2. `uv run python scripts/serve_ui.py`
  3. Abrir `http://127.0.0.1:8000/` (usar `--port` o `--plan-dir` si hace falta).
  4. Detener el servidor con `Ctrl+C`.
- Privacidad: el estado del estudiante queda en `localStorage` del navegador bajo
  `siguiente-materia:ui:v1`; no hay cuentas ni analytics. El servidor local no
  guarda estado, recibe solo IDs anonimizados de materias/estados, límite de
  carga, objetivo e IDs opcionales de escenario, no escribe nada y escucha en
  `127.0.0.1` por defecto. El feedback debe contener **ningún dato personal**
  (nombres, contactos, legajos, antecedentes académicos ni capturas que
  identifiquen personas). Si se considera hosting remoto, resolver primero
  privacidad/aprobación de #7.
- **Condición para compartir:** no difundir el enlace antes de que los chequeos
  automatizados estén en verde, la revisión manual/de facultad esté documentada,
  el feedback se haya traducido en issues o ajustes y se registre la aprobación
  explícita para compartir. Hasta entonces la app es solo para pruebas locales.

### Tareas a observar (sesión manual en navegador)

1. **Primera impresión y confianza:** abrir `/`; verificar que se lean el nombre
   del plan, la institución, la versión/fecha de datos (`2026-12-18`), las
   fuentes, el disclaimer de herramienta no oficial y los supuestos visibles.
   Preguntar qué entiende la persona antes de hacer clic.
2. **Caso inicial:** usar **Cargar ejemplo** o marcar solo `Curso de ingreso`
   como `Aprobada`, carga 4 y objetivo `minimize_graduation_term`; ejecutar
   **Analizar mi situación**. Comparar con egreso 11, las 11 habilitadas y el
   camino crítico; verificar si las alternativas/truncamiento se entienden.
3. **Caso intermedio:** cargar los estados del fixture `intermedio` (o un
   subconjunto representativo) con carga 4 y analizar. Verificar egreso 6, las
   habilitadas de frontera, el camino crítico y si las marcas de habilitada y
   crítica del grafo se entienden.
4. **Casos regular y en curso:** marcar `taller...1` como `Regular` y
   `taller...2` como `Pendiente` (carga 2), analizar y pedir a la persona que
   explique el cuatrimestre proyectado y la elegibilidad. Opcionalmente repetir
   con `teoria_de_la_decision_estadistica` como `Cursando` y
   `analisis_exploratorio_de_datos` pendiente. Anotar si se distingue `Regular`
   de `Aprobada`.
5. **Caso avanzado y persistencia:** cargar el fixture `avanzado` (pendiente
   `analisis_exploratorio_de_datos`, regular `taller...2`, carga 2); analizar y
   verificar egreso 1 y las marcas del grafo. Recargar la página para confirmar
   la persistencia; usar **Limpiar / reiniciar** para confirmar el reinicio.
6. **Comparador de escenarios:** usar el fixture `limite_bajo` con carga 3,
   analizar base (cuatrimestre 1), excluir `analisis_exploratorio_de_datos`,
   ejecutar **Simular escenario** y verificar base 1, escenario 2, delta +1,
   factibilidad y explicación. Limpiar el escenario después.
7. **Interacción y accesibilidad:** usar búsqueda, zoom, restablecer zoom, Tab y
   Enter/Espacio en nodos del grafo; revisar contraste de la leyenda, corte de
   nombres largos y desplazamiento en el tamaño de pantalla de la persona.
   Anotar problemas sin registrar identidad.
8. **Texto y expectativas:** pedir que señale etiquetas, supuestos o momentos
   confusos donde esperaba otro paso siguiente u otro resultado.

### Preguntas de feedback

Hacerlas en castellano neutral y registrar solo respuestas anonimizadas:

1. Antes de leer la leyenda, ¿qué pensaba que significaban **Habilitada** y
   **Crítica**?
2. ¿El cuatrimestre de egreso proyectado y las materias habilitadas coincidieron
   con lo que esperaba de su situación? ¿Qué le sorprendió?
3. Después de un análisis, ¿quedó claro qué hacer a continuación? ¿Qué paso fue
   confuso?
4. ¿Podría explicar la diferencia entre **Regular** y **Aprobada** para las
   correlatividades después de probar el caso regular?
5. ¿Algún texto le pareció un registro oficial o una garantía, o implicó aval de
   la universidad? Citar el texto exacto.
6. ¿El comparador de escenarios ayudó a comparar alternativas? ¿Fueron claros el
   delta y la explicación?
7. ¿Qué situación académica real faltó o no estuvo representada (equivalencias,
   materias anuales, pases, reglas especiales, etc.)?
8. ¿Encontró algún error, layout roto o comportamiento confuso? Describir el
   navegador/tipo de dispositivo solo si aporta; no incluir datos personales.

### Dónde registrar el feedback

- Abrir o actualizar un issue de GitHub referenciando #8 (o comentar en #8
  usando la plantilla de issue). Usar un ítem por issue o una lista numerada
  clara.
- Para cada ítem registrar: etiqueta anonimizada de participante (por ejemplo
  `P1`), fixture/carga/objetivo, comportamiento observado versus esperado,
  navegador y tipo de dispositivo si corresponde, y severidad.
- No pegar nombres, correos, legajos, antecedentes académicos ni capturas con
  datos personales. No commitear archivos de feedback con datos personales.
  Agregar solo notas anonimizadas en el issue/PR.

### Severidad y reglas de decisión

| Severidad | Ejemplos | Regla de decisión |
|---|---|---|
| **Bloqueante** | Regla/resultado incorrecto contra un caso revisado a mano; problema de privacidad/seguridad; disclaimer o versión de datos faltante | Detener el piloto y la difusión; abrir issue; corregir con un test de regresión antes de continuar. |
| **Alta** | Confusión repetida sobre elegibilidad, `Regular`/`Aprobada` o conteo de optativas; texto que implica garantía oficial; discrepancia en resultado de escenario | Abrir issue; corregir y agregar/ajustar evidencia automatizada antes de difundir ampliamente. |
| **Media** | Claridad, layout, localización o accesibilidad sin cambio de resultado | Abrir issue y planificar el arreglo; agrupar con otros ajustes del piloto. |
| **Baja** | Error de tipeo o cosmético | Abrir issue/backlog; seguimiento opcional. |

Regla de triage: cada ítem de feedback debe convertirse en un issue o en un
ajuste documentado con su motivo. Nunca cambiar datos o comportamiento del motor
en silencio, y preservar alternativas/trade-offs cuando las recomendaciones
empatan.

### Seguimiento de actividades pendientes

| Actividad | Responsable | Estado | Evidencia |
|---|---|---|---|
| Suite automatizada de validación | Implementada en esta rama | HECHA (evidencia local) | Comandos y resultados observados en [Evidencia automatizada](#evidencia-automatizada). |
| Revisión de facultad/coordinación | Persona revisora/coordinación a designar | **PENDIENTE** | La lista de arriba no tiene aprobación todavía. |
| Sesiones del piloto estudiantil (5–10 sugeridos) | Coordinación humana a designar | **PENDIENTE** | No se registraron estudiantes, sesiones ni feedback. |
| Triage del feedback en issues/ajustes | Mantenimiento/equipo a designar | **PENDIENTE** | Todavía no se recibió feedback. |
| Aprobación explícita para compartir el enlace | Responsable de la tarea/mantenimiento a designar | **PENDIENTE** | No difundir el enlace; el issue #8 permanece abierto. |

---

[English](validation.md)
