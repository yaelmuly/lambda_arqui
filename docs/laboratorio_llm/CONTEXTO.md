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
| Docker/Compose, WSL o VM | Docker 29.5.3 y Compose v5.1.4 (registradas el 5 nov; `PENDIENTE` volver a comprobar). Infraestructura en contenedores; scripts Python en el anfitrión. |
| Capacidad del agente | Lectura, edición y ejecución de comandos comprobadas sobre la copia local. No tiene acceso a la cuenta de GitHub (`gh` sin sesión); el push usa la credencial de git del equipo. |

## Estado actual

- **Funciona:** recorrido completo `sensor → Kafka → speed/batch → Postgres → /unified` ejecutado el 5 nov 2026 (81 475 muestras en batch, 20 alertas speed).
- **Ajustes realizados:** override de MLflow por `OSError: Read-only file system: '/mlruns'`; `pandas<3` y `mlflow<3` en el venv. Registro en `docs/superpowers/plans/2026-11-05-levantar-sistema-lambda.md`.
- **Pruebas ejecutadas:** ninguna automatizada todavía (no existe `tests/`).
- **Efectos en las vistas:** ninguno aún; previstos en `AVANCE_SABADO.md` §4.
- **Decisión de mejora:** horizonte batch (`batch_horizon`) en `GET /unified/{patient_id}`.
- **Pendientes o límites:** motivo exacto del puerto `5434`; Docker Desktop debe estar encendido para las pruebas de integración.

## Comandos confirmados

| Acción | Directorio y terminal | Comando | Resultado |
|---|---|---|---|
| Estado de partida | raíz del repo, zsh | `git status --short`, `git rev-parse HEAD` | `master` @ `a2ca335`; override y docs sin seguimiento |
| Versión de Python | raíz del repo, zsh | `venv/bin/python -V` | `Python 3.12.13` |
| Entrenar modelo | raíz del repo, zsh | `venv/bin/python batch/train_model.py` | `model_ecg` registrado en MLflow (5 nov) |

## Continuación

**Siguiente tarea:** presentar el plan de implementación de `batch_horizon`, esperar aprobación e implementar en `feat/batch-horizon` empezando por las pruebas.
**Resultado esperado:** `pytest` en verde y `/unified/PACIENTE-100` con el bloque `batch_horizon` en la pila real.
**Última actualización:** 4 dic 2026 · `PENDIENTE` confirmación de Yael.
