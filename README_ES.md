# siguiente-materia

[English](README.md) | Español

Herramienta interactiva y local-first para que estudiantes hispanohablantes registren su situación académica por materia y decidan qué materias cursar para minimizar demoras en el avance de la carrera.

> **Herramienta orientativa no oficial.** No reemplaza la información académica de la universidad ni constituye un registro oficial. Las proyecciones y recomendaciones se basan en datos versionados y supuestos explícitos que deben mostrarse junto a cada resultado.

## Estado del proyecto

La Fase 1 del MVP está implementada y desplegada en Render para validación. El plan de trabajo y los criterios de aceptación están en los issues:

- [#1 — Fase 1: MVP interactivo sin sincronización de oferta](https://github.com/emiliodavola/siguiente-materia/issues/1)
- [#2 — Fase 2: sincronización de oferta y plan nuevo (mediano plazo)](https://github.com/emiliodavola/siguiente-materia/issues/2)

La Fase 1 asume que todas las materias se ofrecen en todos los cuatrimestres; la disponibilidad queda modelada como una máscara reemplazable para la Fase 2. El estado del estudiante se guarda localmente en el navegador, sin cuentas ni estado del estudiante en el servidor; el solver exacto CP-SAT corre en una API JSON pequeña y sin estado.

El prototipo legado de CPM (script R, datos CSV y archivo ProjectLibre) queda como referencia histórica solo local; la aplicación no lo usa.

La Fase 1 del MVP está desplegada en Render para validación; el enlace público no se comparte hasta la aprobación de piloto/facultad del issue #8. Ver [docs/operations_ES.md](docs/operations_ES.md) para la topología de despliegue, el estado actual y las compuertas pendientes.

## Desarrollo

Requisitos: [uv](https://docs.astral.sh/uv/) y Python 3.13.

```bash
uv sync --frozen
uv run pre-commit install
```

Ejecutar la interfaz web local-first (app estática en el navegador más API JSON
sin estado con la biblioteca estándar):

```bash
uv run python scripts/serve_ui.py
```

Abrir <http://127.0.0.1:8000/> para ver la interfaz gráfica interactiva. Usar
`--host`, `--port` o `--plan-dir` para cambiar los valores por defecto; ver
[docs/ui_ES.md](docs/ui_ES.md).

Validar los datos canónicos y ejecutar los tests:

```bash
uv run python scripts/validate_plan.py
uv run pytest -q
```

Los tests se ejecutan con `uv run pytest`. Las convenciones del repositorio están en [AGENTS.md](AGENTS.md).

## Despliegue y operación

El solver exacto corre en Python, así que la app se despliega como un servicio de contenedor único (interfaz estática más API sin estado), no en hosting solo estático como GitHub Pages.

```bash
docker build -t siguiente-materia .
docker run --rm -p 8000:8000 siguiente-materia
uv run python scripts/smoke_deployment.py http://127.0.0.1:8000
```

El blueprint de hosting (`render.yaml`), el estado del despliegue, la verificación de privacidad, el rollback y las compuertas pendientes están en [docs/operations_ES.md](docs/operations_ES.md) ([English](docs/operations.md)). El Blueprint de Render está aplicado y el servicio desplegado pasa el smoke check; la URL está registrada en el issue #7 y no se comparte ampliamente hasta la aprobación de piloto/facultad del issue #8.

## Licencia y seguridad

- Licencia MIT: ver [LICENSE](LICENSE).
- Reporte de vulnerabilidades: ver [SECURITY.md](SECURITY.md).
