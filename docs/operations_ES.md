# Operación y despliegue (#7)

[English](operations.md) | Español

**Estado en vivo: DESPLEGADO (solo validación).** El servicio de Render
`siguientemateria` está en vivo desde `main` y el smoke check del despliegue
pasa; la URL está registrada en el issue #7. El repositorio es privado y no
tiene credenciales de despliegue comprometidas. No compartir el enlace público
ampliamente antes de la aprobación de piloto/facultad del issue #8 y la
aprobación explícita de difusión.

## Camino rápido

1. Validar los datos y correr localmente: `uv sync --frozen`,
   `uv run python scripts/validate_plan.py`, `uv run python scripts/serve_ui.py`.
2. Construir y correr el contenedor: `docker build -t siguiente-materia .` y
   luego `docker run --rm -p 8000:8000 siguiente-materia`.
3. Verificar el servicio en ejecución:
   `uv run python scripts/smoke_deployment.py http://127.0.0.1:8000`.
4. Conectar un hosting de contenedores al repositorio privado y aplicar
   `render.yaml` (o configurar otro hosting Docker con `PORT` y health check
   `/api/plan`), luego correr el script de smoke contra la URL pública y
   registrarla en el issue #7.
5. Verificar la lista de privacidad/versión/fuentes/disclaimer de abajo y
   obtener aprobación humana antes de compartir la URL.

## Arquitectura y topología

La app es un **servicio Python único**, no un sitio estático:

- `scripts/serve_ui.py` inicia `siguiente_materia.web` (servidor
  `ThreadingHTTPServer` de la biblioteca estándar), que sirve la interfaz
  estática de `web/` en `/`, `/app.js`, `/styles.css` y `/graph.css`.
- El mismo proceso expone la API JSON sin estado: `GET /api/plan`,
  `POST /api/analyze` y `POST /api/simulate`.
- El solver exacto CP-SAT corre en Python con `ortools`. GitHub Pages u otro
  hosting solo estático no puede ejecutar el solver ni la API, aunque el
  repositorio se vuelva público; se requiere un hosting capaz de correr
  contenedores.
- No hay base de datos, ni sesiones, ni estado del estudiante en el servidor.
  El estado del navegador queda en `localStorage`.
- El contenedor escucha en `0.0.0.0:${PORT:-8000}`. El hosting provee HTTPS
  público e inyecta `PORT` (Render lo hace para servicios web). La ruta de
  health check es `GET /api/plan`.
- El dataset canónico del Plan 2005 en `data/plans/2005/` se incluye en la
  imagen y se lee una vez al inicio.

## Ejecución local y datos

Requisitos: [uv](https://docs.astral.sh/uv/), Python 3.13 y, para el camino de
contenedor, Docker.

```bash
uv sync --frozen
uv run python scripts/serve_ui.py
```

Abrir <http://127.0.0.1:8000/>. Usar `--host`, `--port` o `--plan-dir` para
cambiar los valores por defecto; ver [ui_ES.md](ui_ES.md).

El dataset canónico es la fuente versionada en texto plano
`data/plans/2005/plan.json`, `subjects.csv` y `prerequisites.csv`. Los archivos
legados CSV, ProjectLibre y R son solo referencias de migración y no se leen en
ejecución. No hay un artefacto generado ni un paso de build separado: para
cambiar datos del plan, editar esos archivos, actualizar `updated_at` y
`sources` en `plan.json` y validar:

```bash
uv run python scripts/validate_plan.py
```

La interfaz lee la versión/fecha de datos (`updated_at`), las fuentes y el
disclaimer desde `GET /api/plan`; los metadatos actuales del Plan 2005 son
`updated_at: 2026-12-18` con fuentes oficiales y de migración listadas en
`plan.json`.

Gate local completo:

```bash
uv run ruff check .
uv run ruff format --check .
uv run python scripts/check_conventions.py
uv run mypy scripts src tests
uv run pytest -q
uv run python scripts/validate_plan.py
node --check web/app.js
```

## Construcción y ejecución del contenedor

```bash
docker build -t siguiente-materia .
docker run --rm --name siguiente-materia -p 8000:8000 -e PORT=8000 siguiente-materia
```

El `Dockerfile` se basa en `python:3.13-slim-trixie`, copia el binario fijado
`ghcr.io/astral-sh/uv:0.13.14`, ejecuta `uv sync --frozen --no-dev` e inicia
`scripts/serve_ui.py` en `0.0.0.0` con `${PORT:-8000}`. Corre como usuario no
root `appuser` (uid `10001`) y copia solo `pyproject.toml`, `uv.lock`,
`README.md`, `LICENSE`, `src/`, `scripts/serve_ui.py`, `web/` y
`data/plans/2005/`.

`.dockerignore` deja fuera del contexto de build `.git`, `.venv`, cachés,
`.atl`, archivos de entorno locales, tests, docs, `odd/` y los archivos legados
(`cpm_carrera.R`, `plan_estudio.csv`, `plan_estudio.pod`). La imagen no incluye
secretos; la única variable de entorno de ejecución es `PORT`.

Verificar el contenedor en ejecución:

```bash
uv run python scripts/smoke_deployment.py http://127.0.0.1:8000
```

`scripts/smoke_deployment.py` usa solo la biblioteca estándar, no agrega
dependencias y acepta un `--timeout` opcional en segundos. Comprueba:

- `GET /` devuelve el HTML de la interfaz que carga `/app.js`;
- `GET /app.js` contiene las llamadas de plan/analyze/simulate y la clave de
  almacenamiento `siguiente-materia:ui:v1`;
- `GET /api/plan` devuelve el plan `2005` con 48 materias, 74 aristas de
  correlatividades, `updated_at` no vacío y `sources` no vacío;
- `POST /api/analyze` responde para un estado rápido casi completo (todas las
  materias aprobadas salvo una materia obligatoria hoja pendiente) con
  `graduation_term = 1` y esa hoja habilitada;
- `POST /api/simulate` excluyendo esa hoja del cuatrimestre 1 es factible y
  devuelve base `1`, escenario `2`, diferencia `1`.

El estado de smoke contiene solo ids canónicos de materias y estados; nunca
envía identidad.

## Blueprint de hosting (Render)

`render.yaml` define un servicio Render Blueprint:

| Campo | Valor |
|---|---|
| `type` | `web` |
| `runtime` | `docker` |
| `name` | `siguientemateria` |
| `plan` | `free` |
| `region` | `oregon` |
| `branch` | `main` |
| `dockerfilePath` / `dockerContext` | `./Dockerfile` / `.` |
| `healthCheckPath` | `/api/plan` |
| `autoDeployTrigger` | `checksPass` |

Estas claves siguen la referencia oficial de Render Blueprint (verificada el
2026-12-19). Render inyecta `PORT`; el comando del contenedor ya usa
`${PORT:-8000}`. `checksPass` ata los despliegues automáticos a los chequeos de
CI del repositorio; el Blueprint no compromete secretos.

Render fija el slug `onrender.com` cuando se crea el servicio; renombrar un
servicio existente no cambia su URL. El nombre de servicio de arriba
(`siguientemateria`) se eligió para mantener la URL pública sin un sufijo
aleatorio de colisión.

Pasos humanos únicos (sin credenciales en el repositorio):

1. **Elegir hosting y visibilidad.** El repositorio es privado. No cambiar la
   visibilidad solo para desplegar salvo aprobación humana explícita; Render
   puede conectarse a un repositorio privado de GitHub mediante su GitHub App.
2. **Crear la conexión de cuenta.** Iniciar sesión en Render con la cuenta
   dueña del repositorio, autorizar el acceso al repositorio de GitHub y crear
   un Blueprint desde `main` usando `render.yaml`. Para uso por CLI o API,
   mantener el token fuera de git (almacén local de secretos o entorno del
   hosting); nunca commitearlo ni pegarlo en un issue o documento.
3. **Desplegar.** Confirmar que el build usa el `Dockerfile` y que el health
   check `GET /api/plan` pasa. Una instancia gratuita se suspende por
   inactividad; la primera solicitud tras el reposo es un arranque en frío y
   puede tardar más.
4. **Verificar y registrar.** Correr
   `uv run python scripts/smoke_deployment.py https://<host-asignado>` y
   registrar la URL resultante en el issue #7. No publicar la URL en el README
   ni compartirla hasta completar la lista y las aprobaciones de abajo.
5. **Otro hosting de contenedores.** Construir el mismo `Dockerfile`, exponer un
   puerto HTTP, inyectar `PORT` (por defecto 8000), configurar health check
   `/api/plan` y repetir el mismo smoke y la lista. No se commitea configuración
   específica para alternativas.

## Lista de despliegue

- [x] Elegir el hosting de contenedores y la visibilidad del repositorio:
      servicio web Docker gratuito de Render; el repositorio sigue privado.
- [x] Configurar la conexión de cuenta/repositorio fuera de git; no se
      commitean secretos.
- [x] Construir la imagen desde el repositorio (`docker build`) y en Render.
- [x] Confirmar el manejo de `PORT` y configurar el health check en
      `/api/plan`.
- [x] Desplegar desde `main` y esperar que el health check pase.
- [x] Correr `uv run python scripts/smoke_deployment.py <url-desplegada>`; el
      código de salida fue `0` (2026-12-19, commit `a4a7398`).
- [x] Verificar de forma estructural privacidad, versión/fecha de datos, fuentes
      y disclaimer en la página/API desplegadas: disclaimer no oficial y
      supuestos visibles, `updated_at` `2026-12-18`, fuentes presentes, sin
      campos personales en `/api/plan`, clave `localStorage`
      `siguiente-materia:ui:v1`, sin URLs de terceros y sin archivos de secretos
      versionados.
- [ ] Antes de compartir ampliamente, completar el chequeo manual de DevTools
      del navegador (abajo).
- [x] Registrar la URL pública en el issue #7.
- [ ] Pedir aprobación humana antes de compartir el enlace; tampoco compartirlo
      antes de la aprobación de piloto/facultad del issue #8.

## Verificación de privacidad

- **Estado solo en el navegador.** Los estados, el límite de carga y el
  objetivo viven en `localStorage` bajo `siguiente-materia:ui:v1`; no hay
  cuentas ni perfil del lado del servidor.
- **Entrada anonimizada a la API.** Las solicitudes envían solo el mapa de ids
  canónicos de materias a estados (`pending`, `in_progress`, `regular`,
  `approved`), `max_courses_per_term`, `objective` y los ids opcionales de
  `add`/`remove`. Nunca envían nombre, cuenta, identificador ni texto libre.
- **Servidor sin estado.** Las solicitudes se resuelven en memoria; el servidor
  no escribe archivos ni guarda estado. El log de acceso de la biblioteca
  estándar registra solo método, ruta y estado (por ejemplo
  `POST /api/analyze`); los cuerpos de las solicitudes nunca se registran. No
  agregar logging de cuerpos.
- **Sin terceros en la interfaz.** Sin analytics, fuentes externas, CDNs ni
  llamadas de red a terceros; el navegador habla solo con la API del mismo
  origen.
- **Chequeos manuales tras desplegar.** En DevTools del navegador → Network,
  confirmar que solo hay llamadas del mismo origen a `/api/plan`,
  `/api/analyze` y `/api/simulate` con payloads de ids de materias. Confirmar
  que `/api/plan` no contiene datos personales y muestra `updated_at`,
  `sources`, nombre del plan e institución. Confirmar que la página muestra el
  disclaimer **Herramienta orientativa no oficial** y la lista de supuestos
  visibles. Confirmar que la imagen del contenedor y el repositorio no incluyen
  `.env` ni archivos de secretos (`.dockerignore` los excluye).

## Rollback y detención

- **Servidor local:** `Ctrl+C`. **Contenedor local:** `docker stop` /
  `docker rm` (o usar `docker run --rm` como arriba).
- **Servicio desplegado:** suspender o eliminar el servicio desde el panel o la
  CLI del hosting; en Render, usar el historial de despliegues para volver a un
  despliegue anterior o suspender/eliminar el servicio. Eliminar el servicio
  quita la URL pública. No hay base de datos ni estado del estudiante del lado
  del servidor para restaurar.
- **Retirar una URL rota:** suspender/detener el servicio primero y luego
  corregir hacia adelante con un commit de revert en `main` y redesplegar.
- **Rollback de datos:** revertir el commit de datos, correr
  `uv run python scripts/validate_plan.py` y redesplegar.

## Limitaciones conocidas

- El solver exacto puede tardar aproximadamente 10–20 s en algunos estados
  completos del Plan 2005; un plan gratuito de hosting tiene CPU limitada y
  arranques en frío tras inactividad.
- La Fase 1 asume que todas las materias se ofrecen en todos los cuatrimestres;
  todavía no hay sincronización de oferta.
- Solo está disponible el objetivo `minimize_graduation_term`.
- No se modelan créditos, equivalencias ni materias de duración de varios
  cuatrimestres.
- La línea de tiempo solo muestra el cuatrimestre de egreso proyectado; el
  layout del grafo es una heurística determinista del lado del cliente.
- El texto `explanation` del escenario está actualmente en inglés, rodeado de
  etiquetas en español de la interfaz.
- El MVP no tiene cuentas de usuario ni rate limiting a nivel de aplicación; los
  límites del hosting y el diseño sin estado son los únicos controles. Revisar
  esto antes de que crezca el tráfico público.
- El estado del navegador es por dispositivo/perfil y no se sincroniza.

## Estado del despliegue y compuertas pendientes

Al 2026-12-19, el servicio de Render está en vivo como `siguientemateria` (slug
`onrender.com` limpio) desde `main`, desplegado por sincronización de Blueprint
en el commit `dfeb8ed`; el smoke check del despliegue pasó y la URL está
registrada en el issue #7. El repositorio sigue privado y no se commitearon
secretos. Los criterios de aceptación de despliegue de #7 están cumplidos.

Compuertas humanas pendientes antes de compartir ampliamente (seguidas en #8):

- antes de compartir ampliamente, completar el chequeo manual de DevTools del
  navegador en "Verificación de privacidad";
- completar la revisión de facultad/coordinación y el piloto estudiantil del
  issue #8, y triagear el feedback en issues o ajustes;
- registrar la aprobación explícita antes de compartir el enlace ampliamente.

Los PR de despliegue referenciaron `Refs #7`; el issue #7 se cierra cuando se
cumplen sus criterios de aceptación de despliegue, mientras que las compuertas
de arriba siguen siendo de #8/difusión.

## Documentos relacionados

- [README del proyecto](../README_ES.md) ([English](../README.md))
- [Interfaz interactiva local-first](ui_ES.md) ([English](ui.md))
- [Motor de análisis personalizado](engine_ES.md) ([English](engine.md))
- [Modelo de datos y reglas de planificación](data-model_ES.md) ([English](data-model.md))
