# siguiente-materia

[English](README.md) | Español

Herramienta interactiva y local-first para que estudiantes hispanohablantes registren su situación académica por materia y decidan qué materias cursar para minimizar demoras en el avance de la carrera.

> **Herramienta orientativa no oficial.** No reemplaza la información académica de la universidad ni constituye un registro oficial. Las proyecciones y recomendaciones se basan en datos versionados y supuestos explícitos que deben mostrarse junto a cada resultado.

## Estado del proyecto

Repositorio en etapa de bootstrap. El plan de trabajo y los criterios de aceptación están en los issues:

- [#1 — Fase 1: MVP interactivo sin sincronización de oferta](https://github.com/emiliodavola/siguiente-materia/issues/1)
- [#2 — Fase 2: sincronización de oferta y plan nuevo (mediano plazo)](https://github.com/emiliodavola/siguiente-materia/issues/2)

La Fase 1 asume que todas las materias se ofrecen en todos los cuatrimestres; la disponibilidad queda modelada como una máscara reemplazable para la Fase 2. El estado del estudiante se guarda localmente en el navegador, sin cuentas ni backend.

El prototipo legado de CPM (script R, datos CSV y archivo ProjectLibre) queda fuera de esta versión inicial como referencia local hasta ser reemplazado en los issues #3 y #4.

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

Abrir <http://127.0.0.1:8000/> (vista lista) o
<http://127.0.0.1:8000/graph.html> (vista gráfica). Usar `--host`, `--port` o
`--plan-dir` para cambiar los valores por defecto; ver [docs/ui_ES.md](docs/ui_ES.md).

Los tests se ejecutan con `uv run pytest`. Las convenciones del repositorio están en [AGENTS.md](AGENTS.md).

## Licencia y seguridad

- Licencia MIT: ver [LICENSE](LICENSE).
- Reporte de vulnerabilidades: ver [SECURITY.md](SECURITY.md).
