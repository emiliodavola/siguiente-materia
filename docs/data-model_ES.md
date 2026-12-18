# Modelo de datos y reglas de planificación — Plan 2005

Registro de decisiones del issue #3. Implementación: dataset y validadores (#4), motor (#5), UI (#6).

## Alcance y fuentes

- Plan inicial: **Licenciatura en Estadística, Plan 2005** (material público del programa de UNTREF; ver fuentes).
- Los archivos CSV y ProjectLibre legados son solo insumos de migración. Los datos canónicos del plan viven en `data/plans/2005/` y se versionan en Git.
- La lista de optativas está confirmada por el maintainer: Bioestadística, Estadística Actuarial y de Seguros, Técnicas de Investigación en Ciencias Sociales, Psicometría, Econometría y Técnicas de Muestreo Aplicado. Sus correlativas fueron aportadas por el maintainer y quedan codificadas en `prerequisites.csv`.
- La entrada legada `Biometría` de ProjectLibre se reemplaza por la optativa confirmada `Bioestadística` (misma correlativa: Introducción a la Biometría).

## Formato y layout canónico

Los CSV y JSON UTF-8 de texto plano son la fuente de verdad. No se usa Parquet como fuente: el plan tiene alrededor de 50 filas y CSV se mantiene legible, fácil de diferenciar y sin dependencias para el control de versiones. Los artefactos derivados de la aplicación pueden usar otro formato.

```text
data/plans/2005/
  plan.json
  subjects.csv
  prerequisites.csv
```

**`plan.json`**

```json
{
  "schema_version": 1,
  "plan_id": "2005",
  "name": "Licenciatura en Estadística — Plan 2005",
  "institution": "Universidad Nacional de Tres de Febrero",
  "duration_unit": "term",
  "updated_at": "2026-12-18",
  "elective_groups": [{"id": "optativas", "choose": 2}],
  "sources": []
}
```

`updated_at` es metadata opcional (fecha ISO `YYYY-MM-DD`) que la interfaz
muestra como fecha de versión de los datos; si falta, la interfaz indica que no
hay fecha de actualización registrada. `sources` enumera referencias de origen
que se muestran en la interfaz. El lector de metadata web exige que
`updated_at`, cuando está presente, sea un string no vacío, y que `sources`,
cuando está presente, sea una lista de strings; el validador canónico del plan
mantiene sus reglas actuales para estos campos de visualización.

**`subjects.csv`**

| Columna | Significado |
|---|---|
| `id` | Identificador estable ASCII en minúsculas y snake_case; único. Lo usan las correlativas y el estado del estudiante. |
| `name` | Nombre canónico para mostrar. |
| `kind` | `mandatory` o `elective`. |
| `elective_group` | Id del grupo para optativas; vacío en materias obligatorias. |
| `duration_terms` | Entero positivo de cuatrimestres; `1` para todas las materias del Plan 2005 salvo corrección. |

**`prerequisites.csv`**

| Columna | Significado |
|---|---|
| `subject_id` | Materia que se desbloquea. |
| `prerequisite_id` | Materia requerida. |

Cada fila es una dependencia AND. Las filas de correlativas no llevan niveles de exigencia por arista: todas siguen la regla global de abajo.

El nodo legado sintético `FINAL` **no es una materia**; el egreso se define con la regla de requisitos de graduación. `CURSO DE INGRESO` se mantiene como una sola materia, igual que en los datos legados, salvo que el responsable del plan la divida.

## Estado del estudiante

Un estado por materia; una materia no listada queda en `pending`.

| Estado | Significado | Satisface para cursar | Satisface para aprobar/final |
|---|---|---|---|
| `pending` | Sin iniciar. | No | No |
| `in_progress` | Cursando actualmente; cursada aún no completada. | No | No |
| `regular` | Cursada/regularizada completa; final pendiente. | Sí | No |
| `approved` | Final aprobado. | Sí | Sí |

Las equivalencias se tratan como `approved` en el MVP; no se modelan datos explícitos de equivalencias todavía.

## Regla de correlatividades

Decisión del usuario: *“podés cursar una correlativa pero no podés aprobarla o solicitar el examen final hasta que no hayas aprobado el examen final la materia previa.”*

Para cada correlativa `P` de la materia `S`:

- **Cursar `S`** requiere que cada correlativa esté en estado `regular` o `approved`.
- **Aprobar `S` o rendir su examen final** requiere que cada correlativa esté `approved`.

Todas las correlativas son AND; no hay relaciones OR representadas en el Plan 2005. El estudiante puede estar `regular` en `S` con el final de una correlativa pendiente, pero no puede aprobar `S` hasta que esa correlativa esté `approved`.

## Optativas

- Las materias optativas pertenecen a un grupo definido en `plan.json`. El Plan 2005 exige elegir **2** optativas (`choose: 2`), según la decisión del usuario *“elegir solo 2 de todas las disponibles”*.
- La regla de correlatividades aplica a cada optativa de forma individual.
- El conjunto de optativas disponibles depende del estado del estudiante (correlativas `regular`/`approved`); no es una lista fija para todos.
- Elegir qué optativas cursar forma parte de la decisión de planificación.
- Correlativas confirmadas de las optativas:

| Optativa | Correlativas |
|---|---|
| Bioestadística | Introducción a la biometría |
| Estadística actuarial y de seguros | Análisis demográfico; Introducción a la economía |
| Técnicas de investigación en ciencias sociales | Metodología de la investigación; Seminario de aplicaciones estadísticas 1; Métodos estadísticos no paramétricos |
| Psicometría | Metodología de la investigación; Métodos estadísticos no paramétricos |
| Econometría | Introducción a la economía; Estadística inferencial 2 |
| Técnicas de muestreo aplicado | Técnicas de investigación de mercado; Teoría y técnicas de muestreo; Estadística aplicada al control de la calidad; Introducción a la opinión pública |

## Requisito de egreso

El estudiante egresa cuando todas las materias obligatorias están `approved` y se aprueba la cantidad exigida de optativas de cada grupo electivo.

El Plan 2005 no tiene reglas de créditos en los datos legados; no se modelan créditos. Reglas de créditos futuras requieren subir la versión del esquema.

## Objetivo e insumos de planificación

- Toda solicitud de análisis recibe un identificador de `objective`. El objetivo es elegible por el usuario.
- La Fase 1 arranca con `minimize_graduation_term`: minimizar el índice de cuatrimestre en el que se cumple el requisito de egreso. Los empates devuelven todas las alternativas óptimas con sus trade-offs, nunca una respuesta única arbitraria.
- Los objetivos adicionales se registran por identificador estable; la lista de objetivos extra de la Fase 1 sigue siendo una decisión de producto.
- Insumos: estados del estudiante, `max_courses_per_term`, cuatrimestre inicial y máscara de disponibilidad. En la Fase 1 la máscara marca todas las materias disponibles en todos los cuatrimestres; la Fase 2 reemplaza esta máscara por la oferta universitaria.
- Duración por defecto: un cuatrimestre por materia. En esta versión no se modela recursar una materia.

## Reglas de validación (#4)

El validador canónico debe verificar al menos:

- `plan.json`: `schema_version` soportada, `plan_id`/`name` no vacíos, `duration_unit` válida, grupos electivos con `choose >= 1`.
- `subjects.csv`: IDs únicos, slug válido, nombres no vacíos, `kind` en `{mandatory, elective}`, optativas con `elective_group` conocido, obligatorias sin grupo, `duration_terms >= 1`.
- `prerequisites.csv`: ambos IDs existen, sin autodependencia, sin filas duplicadas, sin ciclos (DAG), todas las materias alcanzables desde materias sin correlativas.
- Grupos electivos: `choose` no supera la cantidad de optativas del grupo.
- Los errores se informan como `archivo:línea: mensaje`; el dataset solo carga si pasan todas las reglas.
- Comando de validación: `uv run python scripts/validate_plan.py` (por defecto `data/plans/2005`; acepta otro directorio de plan).

## Casos de ejemplo (base para tests del motor)

Estos son los “casos de ejemplo”: estados concretos de estudiantes con resultados esperados, usados como fixtures de test en #5.

1. **Estudiante inicial.** Solo `CURSO DE INGRESO` está aprobado. Las materias habilitadas son las que no tienen correlativas o las satisfacen con esa aprobación; el cuatrimestre de egreso se calcula desde ese estado.
2. **Regular vs aprobado.** Un estudiante tiene `regular` la materia `A` y `B` requiere `A`. Puede inscribirse en `B`, pero no puede aprobar `B` ni rendir su final hasta que `A` esté `approved`.
3. **Límites de carga.** El mismo estado se evalúa con `max_courses_per_term = 1`, `2` y `3`. El cuatrimestre proyectado debe ser monotónicamente no creciente al crecer el límite, y la inscripción debe respetar el límite.
4. **Cadena de correlativas.** Una cadena larga de correlativas no se acorta cursando dependientes antes de tiempo; el cuatrimestre proyectado refleja un cuatrimestre por paso de la cadena.
5. **Optativas.** Un estudiante que cumple correlativas para una sola optativa no puede elegir dos hasta que otra optativa sea elegible; cuando varias opciones cumplen el requisito, se muestran todas las alternativas óptimas.
6. **En curso.** Una materia marcada `in_progress` no desbloquea sus dependientes hasta pasar a `regular`.

## Datos abiertos y responsables de validación

- **Datos de optativas:** lista y conjuntos de correlativas confirmados por el maintainer (2026-12-18); codificados en el dataset canónico.
- **Objetivos adicionales de la Fase 1:** confirmar qué objetivos además de `minimize_graduation_term` deben poder elegirse.
- **Correlativas especiales:** confirmar si alguna relación difiere de la regla global `regular`/`approved` (por ejemplo reglas OR especiales o equivalencias).
- **Normalización de nombres:** el maintainer valida los nombres normalizados de materias producidos desde los archivos legados.

## Fuentes

- Página de la carrera UNTREF y PDF del Plan 2005: <https://untref.edu.ar/carrera/estadistica>
- Archivos legados de migración del Plan 2005: insumos CSV y ProjectLibre locales (fuera de este commit de bootstrap).
