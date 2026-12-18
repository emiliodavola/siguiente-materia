# Motor de análisis personalizado (#5)

Implementa `siguiente_materia.engine`: elegibilidad personalizada, camino
crítico, proyección de egreso, conjuntos óptimos de inscripción para el próximo
cuatrimestre y escenarios what-if sobre un `StudyPlan` validado.

## API pública

```python
from siguiente_materia.engine import (
    OBJECTIVE_MINIMIZE_GRADUATION_TERM,
    StudentStatus,
    AnalysisError,
    AnalysisResult,
    ScenarioComparison,
    analyze,
    simulate_change,
)
```

**`analyze(plan, statuses=None, *, max_courses_per_term, objective=..., availability=None, forced_enrollment=(), excluded_enrollment=(), max_optimal_enrollment_sets=50) -> AnalysisResult`**

- `statuses`: mapa id de materia → `pending | in_progress | regular | approved` (las materias faltantes quedan `pending`).
- `max_courses_per_term`: entero positivo; limita nuevas cursadas por cuatrimestre.
- `objective`: objetivo seleccionable; actualmente soportado: `minimize_graduation_term`.
- `availability`: mapa opcional de cuatrimestre relativo → ids de materias ofrecidas. Si se omite, todas las materias se ofrecen todos los cuatrimestres (supuesto Fase 1). Si se provee, un cuatrimestre faltante no ofrece materias.
- `forced_enrollment` / `excluded_enrollment`: restricciones de inscripción del cuatrimestre 1 usadas para escenarios what-if.
- `max_optimal_enrollment_sets`: tope de conjuntos óptimos de cuatrimestre 1 devueltos (por defecto 50).

**`AnalysisResult`**

| Campo | Significado |
|---|---|
| `plan_id` | Id del plan del dataset canónico. |
| `objective` | Id del objetivo seleccionado. |
| `graduation_term` | Cuatrimestre mínimo; `0` significa que los requisitos ya están cumplidos antes del cuatrimestre 1. |
| `eligible_for_enrollment` | Materias pendientes y disponibles cuyas correlativas están `regular` o `approved` en el cuatrimestre 1. |
| `optimal_enrollment_sets` | Tuplas ordenadas lexicográficamente con las materias a inscribir en el cuatrimestre 1 que alcanzan `graduation_term`. |
| `critical_path` | Una cadena de correlativas más larga entre las materias requeridas restantes para la primera elección óptima de optativas en orden lexicográfico. |
| `ties_truncated` | `True` si la cantidad de conjuntos óptimos superó `max_optimal_enrollment_sets`. |

**`simulate_change(plan, statuses=None, *, max_courses_per_term, add=(), remove=(), ...) -> ScenarioComparison`**

Compara el análisis base con un escenario que fuerza materias de `add` a la
inscripción del cuatrimestre 1 y excluye materias de `remove` de esa
inscripción. `ScenarioComparison` expone `base`, `scenario`, `delta_terms`
(escenario menos base, en cuatrimestres), `feasible` y una `explanation`
legible. Un escenario inválido o infactible deja `feasible=False`,
`scenario=None`, `delta_terms=None`.

`AnalysisError` se lanza ante solicitudes inválidas, estados incoherentes del
estudiante, objetivos/duraciones no soportadas o un análisis base infactible.

## Modelo de cuatrimestres y supuestos

- Los cuatrimestres son relativos y empiezan en 1: cuatrimestre 1 es el próximo
  a planificar; 0 es “antes del cuatrimestre 1”. `max_courses_per_term` limita
  **cursadas nuevas**; los finales y aprobaciones no consumen carga.
- Todas las materias del Plan 2005 tienen `duration_terms == 1`; el motor
  rechaza otras duraciones hasta diseñar materias multcuatrimestrales.
- **Inicio del cuatrimestre:** se pueden inscribir materias `pending` cuyas
  correlativas estén `regular` o `approved` (también sujeto a la máscara de
  disponibilidad y al límite de carga).
- **Fin del cuatrimestre:** las materias `pending` inscriptas pasan a
  `regular`; las `in_progress` iniciales completan cursada en el cuatrimestre 1
  y pasan a `regular` al final del cuatrimestre 1. Una materia `regular` se
  aprueba si todas sus correlativas ya estaban `approved` al **inicio** de ese
  cuatrimestre. Así, se puede cursar una correlativa mientras la previa está
  `regular`, pero no aprobarla hasta que la previa haya sido aprobada en un
  cuatrimestre anterior.
- Las correlativas `regular` y `approved` habilitan a cursar; se exige
  `approved` para aprobar/rendir final. Las correlativas son AND.
- Los estados del estudiante deben ser coherentes: una materia `approved` exige
  todas sus correlativas `approved`; una `regular` o `in_progress` exige
  correlativas `regular` o `approved`.
- **Optativas:** cada grupo exige `choose` optativas aprobadas. Las ya aprobadas
  cuentan; las restantes se enumeran como combinaciones. El Plan 2005 tiene seis
  optativas y elige dos.
- **Camino crítico:** cadena de correlativas más larga entre las materias
  obligatorias más la primera elección óptima de optativas en orden
  lexicográfico; excluye las aprobadas. Es un cuello de botella legible, no un
  segundo optimizador.
- **Objetivo:** en este corte solo se implementa `minimize_graduation_term`.
  Objetivos adicionales pueden registrarse por id sin cambiar el dataset.
- **Solver:** modelo exacto CP-SAT con `ortools` (dependencia de runtime). Se
  construye un modelo por combinación de optativas; las combinaciones
  infactibles se omiten; los conjuntos óptimos de cuatrimestre 1 se enumeran
  hasta el tope configurado. Es un solver server-side; la decisión cliente vs
  API para la UI queda para #6.

## Escenarios de ejemplo cubiertos por tests

`tests/test_engine.py` cubre: proyección de cadena de correlativas y camino
crítico; estado aprobado que avanza la cadena; `regular` que permite cursar
pero no aprobar el mismo cuatrimestre; límites de carga 1/2/3 y conjuntos
empatados; seis optativas eligiendo dos; correlativas de optativas;
`in_progress` que no desbloquea dependientes al inicio; estado ya completo;
escenario de quitar una materia que demora el egreso; inscripción forzada
infactible; máscara de disponibilidad; análisis real del Plan 2005; rechazo de
solicitudes inválidas y estados incoherentes.
