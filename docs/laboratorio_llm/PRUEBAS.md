# Pruebas de la mejora `batch_horizon`

Rama `feat/batch-horizon`. Todas las pruebas se ejecutaron el **4 de diciembre de 2026** en este entorno:

| Elemento | Versión |
|---|---|
| SO / CPU | macOS 27.2 (26B123), arm64 |
| Python (venv) | 3.12.13 · pytest 9.2.0 · pandas 2.3.3 · fastapi 0.162.0 · psycopg2 2.9.13 |
| Docker / Compose | Docker 29.5.3 · Compose v5.1.4 |
| PostgreSQL (contenedor) | 15.19, zona horaria `Etc/UTC` |

No se probó en Windows ni en Linux.

## 1. Pruebas automatizadas (sin infraestructura)

**Comando**, desde la raíz del repo:

```bash
venv/bin/python -m pytest -v
```

**Resultado observado:** `8 passed in 0.40s`.

| Prueba | Qué comprueba | Entrada | Esperado | Estado |
|---|---|---|---|---|
| `test_processed_until_is_latest_timestamp_in_file` | El horizonte es el timestamp **máximo**, no el de la última línea | JSONL temporal con 3 muestras desordenadas | `10:00:05.250000` | PASA |
| `test_processed_until_handles_timestamps_without_microseconds` | Regresión: un timestamp sin `.000000` en la primera línea no descarta el resto | `10:00:00` y `10:00:05.250000` | `10:00:05.250000` | PASA (falló antes de la corrección `3ca8445`) |
| `test_processed_until_is_none_for_empty_data` | Día sin datos | JSONL vacío | `None` | PASA |
| `test_existing_contract_is_preserved` | Los campos anteriores de `/unified` no cambian | Datos fijos | `patient_id`, `architecture_principle` y `clinical_view` idénticos | PASA |
| `test_horizon_splits_alerts_and_reports_age` | Separación de alertas y antigüedad | Horizonte 30 s antes de `now` | `age_seconds = 30.0`; solo la alerta posterior | PASA |
| `test_stale_batch_has_large_age` | Batch detenido | Horizonte 181 s antes de `now` | `age_seconds = 181.0` | PASA |
| `test_batch_never_ran_is_explicit` | Sin ejecuciones batch | `last_run = None` | `status = never_run`, todas las alertas después del horizonte | PASA |
| `test_run_without_timestamps_has_unknown_horizon` | Ejecución sin timestamps válidos | `processed_until = None` | `status = unknown_horizon` | PASA |

**Alcance:** estas pruebas validan el cálculo y la construcción de la respuesta. **No** demuestran que Kafka, Postgres o la API funcionen. Eso lo cubre la sección 2.

**Defecto encontrado durante la revisión:** `datetime.now().isoformat()` omite los microsegundos cuando valen 0. Pandas 2.3.3 deduce el formato de la primera fila y, con `errors='coerce'`, convierte en `NaT` las que no coinciden. Lo reproduje con la prueba de regresión antes de corregirlo con `format='ISO8601'`.

## 2. Pruebas de integración (pila real)

**Preparación:**

```bash
docker compose up -d
venv/bin/python serving/query_api.py            # versión nueva, :8000
venv/bin/python streaming/raw_to_datalake.py
venv/bin/python streaming/anomaly_detector.py
venv/bin/python data_sources/sensor_simulador.py
venv/bin/python batch/scheduler.py
```

Para comparar contratos, ejecuté en paralelo la versión **original** de `query_api.py` (`git show master:serving/query_api.py`) en el puerto `:8001`, contra la misma base de datos. Las respuestas completas están en [`evidencias/`](evidencias/).

**Incidente durante la preparación (no causado por el cambio):** en el primer intento Kafka terminó con `KeeperException$NodeExistsException` (Zookeeper aún tenía registrado el broker de la sesión anterior). Por eso sensor, ingesta y detector fallaron con `Error conectando a Kafka: Invalid file object: None`. Además, `init-kafka` imprimió "Topics creados exitosamente!" aunque había fallado. Lo resolví con `docker compose up -d kafka` (reinicio solo de Kafka) y repetí la prueba. No modifiqué código.

| # | Escenario | Comando | Esperado | Observado | Evidencia | Estado |
|---|---|---|---|---|---|---|
| 2.1 | Batch nunca ejecutado (la tabla `batch_runs` no existe) | `curl localhost:8000/unified/PACIENTE-100` a las 15:29:47 | `status: never_run`, sin error 500 | `status: never_run`, campos `null`. `clinical_view` idéntico al de `:8001` | `01_never_run_*.json` | PASA |
| 2.2 | Pipeline completo, 2 ciclos de batch | Igual, a las 15:33:47 | `status: ok`, `processed_until` reciente | `batch_runs` con 3 filas, una por minuto (233 → 5 106 → 9 977 registros). `processed_until` = 15:33:25.86, `age_seconds` = 22.2, 0 alertas después del horizonte (las 20 más recientes son de las 15:33:20). `clinical_view` idéntico al de `:8001` | `02_running_*.json`, tabla `batch_runs` | PASA |
| 2.3 | Scheduler detenido a las 15:34:13 (sensor, ingesta y detector siguen activos) | `kill <pid scheduler>`; `curl` a las 15:37:23 | `age_seconds > 180`; alertas nuevas después del horizonte | `processed_until` congelado en 15:33:25.86; `age_seconds` = **237.4**; **9** de las 20 alertas del día (15:33:56–15:33:59) quedan después del horizonte. La versión original (`:8001`) devuelve el mismo `clinical_view` y no tiene forma de indicar que el batch está detenido | `03_scheduler_stopped_*.json` | PASA |

**Conclusión de la integración:** en los tres escenarios, `clinical_view` es idéntico entre la versión original y la nueva (comparación programática de los JSON), y `batch_horizon` refleja el estado real del batch.

## 3. Lo que no se comprobó

- **Otros sistemas operativos:** solo macOS 27.2 arm64.
- **Clientes de `/unified`:** ningún componente del repositorio consume esa ruta. `grep` de `unified` y `8000` (sin `venv/`, `tests/` ni `docs/`) solo encuentra en `main_launcher.py` la comprobación del puerto 8000 y el enlace a `/docs`. Grafana lee Postgres directamente. No se revisaron clientes externos al repositorio.
- **Más de 20 alertas posteriores al horizonte:** la consulta original limita a 20 alertas del día, así que `speed_alerts_after_horizon` nunca muestra más de 20. No se cambió esa consulta para no alterar el contrato.
- **Varios pacientes:** el horizonte es global (una ejecución batch procesa a todos los pacientes); solo se probó con `PACIENTE-100`.
- **Cambio de día (medianoche):** no se probó qué ocurre cuando el scheduler empieza a procesar una nueva carpeta del Data Lake.
