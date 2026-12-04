# Contexto del laboratorio Lambda

Datos observados en el equipo y confirmados por el estudiante. `PENDIENTE` = aún sin comprobar.

## Proyecto y entorno

| Dato | Valor confirmado |
|---|---|
| Repositorio, rama y commit evaluado | Base: clon de `github.com/jrruiz68/lambda-architecture`, `master` @ `a2ca335`. Entrega: `github.com/yaelmuly/lambda_arqui` (`main` = base + documentación; mejora en `feat/batch-horizon`). |
| Cambios locales que debemos conservar | `docker-compose.override.yml` (MLflow sirve artefactos por HTTP; Postgres en `5434`); `.env` con `DB_PORT=5434` (no se sube); `venv/` con `pandas 2.3.3` y `mlflow 2.22.5`; datos generados en `data/` y `batch/mlruns`. Detalle en `AVANCE_SABADO.md` §1. |
| SO y versión; arquitectura CPU | macOS 27.2 (26B123), arm64 |
| Terminal y shell | zsh. Agente: Claude Code (Opus 5.5), app de escritorio y extensión de VS Code |
| Python, intérprete y entorno virtual | Python 3.12.13 en `venv/` (`venv/bin/python`) |
| Docker/Compose, WSL o VM | Docker 29.5.3 y Compose v5.1.4 (comprobadas el 4 dic). PostgreSQL 15.19 en contenedor, zona horaria `Etc/UTC` (el anfitrión usa hora local UTC−6). Infraestructura en contenedores; scripts Python en el anfitrión. |
| Capacidad del agente | Lectura, edición y ejecución de comandos comprobadas sobre la copia local. No tiene acceso a la cuenta de GitHub (`gh` sin sesión); el push usa la credencial de git del equipo. |

## Estado actual

- **Funciona:** mejora `batch_horizon` implementada en `feat/batch-horizon` (código final `3ca8445`). Comprobada con pytest (8/8) y en la pila real (pruebas 2.1–2.3 de `PRUEBAS.md`).
- **Ajustes realizados:** ninguno de portabilidad nuevo. Se conservaron el override de MLflow y `pandas<3`/`mlflow<3`.
- **Pruebas ejecutadas:** ver [PRUEBAS.md](PRUEBAS.md); respuestas JSON en `evidencias/`.
- **Efectos en las vistas:** estática, tabla `batch_runs` y relaciones batch→`batch_runs`→API; física, sin cambios; dinámica, `INSERT batch_runs` por ciclo y una lectura extra en `/unified`. Diagramas finales en `REPORTE_INDIVIDUAL.md` §4.
- **Decisión de mejora:** horizonte batch en `GET /unified/{patient_id}`.
- **Pendientes o límites:** solo macOS 27.2 arm64; un paciente; cambio de día no probado; `speed_alerts_after_horizon` está limitado a 20 (consulta original); motivo del puerto `5434` inferido (Postgres de Homebrew en `5433` y `5432` ocupado), no confirmado.

## Revisión del diff (4 dic 2026)

| # | Hallazgo | Decisión |
|---|---|---|
| 1 | `pd.to_datetime` deducía el formato de la primera fila: un timestamp sin microsegundos convertía en `NaT` a los demás | Corregido en `3ca8445` (`format='ISO8601'`), con prueba de regresión |
| 2 | `ORDER BY run_at` toma la última ejecución; una ejecución manual de una fecha anterior haría retroceder el horizonte | Sin cambio: el script solo se ejecuta sin argumentos desde el scheduler |
| 3 | Al cambiar de día sin datos nuevos no se registra la ejecución | Correcto: el horizonte se queda en el día anterior y `age_seconds` crece |
| 4 | `age_seconds` negativo si los relojes difieren | Sin cambio: sensor y API comparten el reloj del anfitrión |
| 5 | 8 avisos de `ruff` en archivos tocados | Ya existían; fuera de alcance |

## Comandos confirmados

| Acción | Directorio y terminal | Comando | Resultado |
|---|---|---|---|
| Estado de partida | raíz del repo, zsh | `git status --short`, `git rev-parse HEAD` | `master` @ `a2ca335` |
| Pruebas unitarias | raíz del repo, zsh | `venv/bin/python -m pytest -v` | `8 passed` |
| Infraestructura | raíz del repo, zsh | `docker compose up -d` | 6 servicios arriba (Postgres en `5434`) |
| Kafka caído (`NodeExistsException`) | raíz del repo, zsh | `docker compose up -d kafka` | Kafka arriba; tópico `ecg_raw` presente |
| Consulta unificada | cualquier directorio | `curl localhost:8000/unified/PACIENTE-100` | Incluye `batch_horizon` |
| Ver horizonte | raíz del repo, zsh | `docker compose exec -T postgres psql -U admin -d medical_iot -c "SELECT * FROM batch_runs;"` | Una fila por ciclo batch |

## Continuación

**Siguiente tarea:** Yael revisa y completa las secciones ✍️ de `REPORTE_INDIVIDUAL.md`, marca las listas de revisión y decide si fusiona `feat/batch-horizon` en `main`.
**Resultado esperado:** reporte entregado con el commit final y sin secciones ✍️ pendientes.
**Última actualización:** 4 dic 2026 · `PENDIENTE` confirmación de Yael.
