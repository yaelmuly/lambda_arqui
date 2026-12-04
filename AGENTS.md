# Acuerdos para el laboratorio con agentes

## Contexto

Lee `docs/laboratorio_llm/CONTEXTO.md` al comenzar. Comprueba directorio, rama, commit y cambios existentes. Examina código y configuración antes de afirmar qué hace el sistema. Si falta información, identifícala como pendiente.

## Entorno del proyecto

- Intérprete: `venv/bin/python` (Python 3.12). No reinstales dependencias: `pandas<3` y `mlflow<3` son necesarios para entrenar el modelo.
- Infraestructura: `docker compose up -d` (aplica también `docker-compose.override.yml`). Postgres se publica en `localhost:5434`.
- Pruebas: `venv/bin/python -m pytest tests/`.

## Trabajo

- Realiza la tarea solicitada y conserva los cambios previos del equipo.
- Usa el intérprete, terminal y entorno confirmados para el proyecto.
- Explica el propósito del cambio, revisa el diff y ejecuta una comprobación pertinente.
- Distingue resultado esperado, resultado observado e hipótesis.
- Si una prueba no se ejecutó, decláralo. No inventes mediciones ni compatibilidad.
- Resuelve problemas de ejecución con cambios acotados; evita reinstalaciones o actualizaciones masivas sin evidencia.
- Antes de modificar código, presenta el plan, el alcance, los archivos afectados y el efecto previsto en las vistas estática, física y dinámica. Espera confirmación.
- Conserva responsabilidades, interfaces, contratos y flujos existentes salvo que la mejora acordada autorice explícitamente el cambio. No afirmes que una arquitectura se preservó sin comprobarlo.
- No publiques secretos ni hagas push, borrados de datos o cambios globales sin que se solicite esa acción.

## Documentación

Mantén en `docs/laboratorio_llm/` las vistas estática, física y dinámica de la arquitectura observada y final, los ajustes de portabilidad, las pruebas y la propuesta. `REPORTE_INDIVIDUAL.md` lo completa y revisa el estudiante. Genera documentos a partir del código y de resultados reales. No atribuyas decisiones o aprendizajes al estudiante sin su confirmación.

Al cerrar una sesión, actualiza `CONTEXTO.md` con el estado, comandos que funcionaron, límites y siguiente tarea concreta. Mantenlo breve; no copies toda la conversación.
