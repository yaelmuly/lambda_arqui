# Reporte individual de mejora arquitectónica con apoyo de un LLM

> **Cómo se elaboró:** el agente redactó este reporte a partir del código, los commits y las pruebas ejecutadas. Las decisiones y la reflexión (§3.3, §6 y §7) se basan en las respuestas de Yael; el agente no agregó aprendizajes por su cuenta.

## 1. Datos de identificación y versión evaluada

| Dato | Información |
|---|---|
| Nombre de quien entrega | Yael Muñoz Leanos |
| Grupo y equipo, si aplica | Individual |
| Repositorio o copia evaluada | `github.com/yaelmuly/lambda_arqui` (copia de `github.com/jrruiz68/lambda-architecture`) |
| Rama | `feat/batch-horizon` (base: `main`) |
| Commit inicial | `a2ca335` · 2026-09-08 ("Correcion en Readme") |
| Commit final | Código: `3ca8445` (2026-12-04). Entrega: último commit de `feat/batch-horizon` en GitHub |
| Fecha de elaboración | 2026-12-04 |
| Agente/modelo y forma de acceso | Claude Code, modelo Claude Opus 5.5 (app de escritorio y extensión de VS Code), con acceso a la copia local |
| Sistema operativo usado | macOS 27.2 (26B123), arm64 |

## 2. Resumen ejecutivo

- **Necesidad o problema observado:** `GET /unified/{patient_id}` combinaba la vista batch y la speed sin indicar hasta dónde llegaba el batch. Si el scheduler se detenía, la API respondía igual y nada lo avisaba.
- **Mejora propuesta e implementada:** cada ejecución batch registra en una tabla nueva, `batch_runs`, hasta qué muestra procesó (`processed_until`). `/unified` agrega un bloque `batch_horizon` con ese límite, su antigüedad (`age_seconds`) y las alertas de la speed layer posteriores a él.
- **Resultado comprobado:** 8 pruebas unitarias pasan. En la pila real (Docker), con el scheduler detenido 190 s, la API reportó `age_seconds = 237.4` y separó 9 alertas posteriores al horizonte. `clinical_view` resultó idéntico al de la versión original en los tres escenarios.
- **Limitación más importante:** solo se probó en macOS 27.2 arm64 y con un paciente. `speed_alerts_after_horizon` hereda el límite de 20 alertas de la consulta original.

## 3. Estado inicial y alcance

### 3.1 Estado del proyecto antes de intervenir

- **Commit y rama de partida:** `master` @ `a2ca335`.
- **Cambios locales previos que se conservaron:** `docker-compose.override.yml` (MLflow sirve artefactos por HTTP; Postgres en `5434`), `.env` con `DB_PORT=5434` (no se sube), `venv/` con `pandas 2.3.3` y `mlflow 2.22.5`, datos en `data/` y `batch/mlruns`. Detalle en [AVANCE_SABADO.md](AVANCE_SABADO.md) §1.
- **Entorno donde se inspeccionó y ejecutó:** macOS 27.2 arm64; Python 3.12.13 (venv); Docker 29.5.3 y Compose v5.1.4; PostgreSQL 15.19 en contenedor (zona horaria `Etc/UTC`).
- **Comportamiento inicial observado:** el 5 de noviembre de 2026, `GET /unified/PACIENTE-100` devolvió el historial batch y 20 alertas, sin información sobre la frescura del batch. El 4 de diciembre lo confirmé de nuevo con la versión original corriendo en `:8001` (archivos `evidencias/*_master.json`).

### 3.2 Alcance de la mejora

- **Problema y evidencia:** `serving/query_api.py::get_unified_view()` no consultaba cuándo corrió el batch y filtraba las alertas por `DATE(timestamp) = hoy`. `batch/batch_daily_processor.py` no guardaba ningún registro de sus ejecuciones.
- **Persona, proceso o calidad beneficiada:** quien consulta o opera el sistema (observabilidad) y la corrección de la vista unificada de Lambda.
- **Qué sí incluye:** la tabla `batch_runs`, el bloque `batch_horizon` en `/unified` y pruebas automatizadas.
- **Qué queda fuera:** intervalo del scheduler, modelo de ML, speed layer, Kafka, formato del Data Lake, esquemas de `cardiac_anomalies` y `vitals_daily_batch`, Grafana y `main_launcher.py`.
- **Criterios de aceptación definidos antes de implementar** (en [AVANCE_SABADO.md](AVANCE_SABADO.md) §4):
  1. `processed_until` es igual al timestamp más reciente del Data Lake procesado (pytest con JSONL temporal).
  2. La respuesta separa las alertas antes y después del horizonte, calcula `age_seconds` y avisa cuando no hay batch (pytest con datos fijos).
  3. Con el scheduler detenido 3 minutos, `age_seconds > 180` en la pila real.
  4. Los campos anteriores de `/unified` no cambian.

### 3.3 Decisión de diseño

| Alternativa considerada | Ventaja | Costo o riesgo | Decisión |
|---|---|---|---|
| Reto C del manual: endpoint de salud (`/health`) | Sencillo | Solo diría si la API está viva; no resuelve el límite entre las capas batch y speed | Descartada |
| Calcular el horizonte en la API leyendo el Data Lake | No requiere tabla nueva | La serving layer leería archivos del batch, lo que rompe la separación de responsabilidades y la vista física (la API tendría que acceder al disco del batch) | Descartada |
| **Tabla `batch_runs` escrita por el batch y leída por la API** | Cada capa conserva su responsabilidad; usa el Postgres existente; se puede probar | Agrega una tabla | **Elegida** |
| `run_at` con `now()` de Postgres | Menos código | Postgres corre en UTC y los datos en hora local (UTC−6): habría un desfase de 6 h | Descartada; se usa `datetime.now()` de Python |

**Decisión final del estudiante:** elegí el horizonte batch porque ataca el núcleo de la arquitectura Lambda: el punto donde se juntan la vista batch y la vista speed. Un endpoint de salud solo diría si la API está viva. Además, cabía en mi tiempo disponible (6 horas por semana): no agrega servicios y se puede probar con y sin infraestructura. Autoricé cambiar `batch_daily_processor.py` y `query_api.py` y agregar pruebas, sin tocar el resto de las capas.
**Contratos o límites que se debían preservar:** campos existentes de `/unified` (`patient_id`, `architecture_principle`, `clinical_view.*`); rutas `/realtime`, `/batch` y `/summary`; esquemas de `cardiac_anomalies` y `vitals_daily_batch`; tópico `ecg_raw` y formato JSONL; invocación del procesador como script desde `scheduler.py` (`subprocess.run`).

## 4. Arquitectura antes y después

Las tres vistas corresponden al commit de código final `3ca8445`. Las vistas *antes* están en [AVANCE_SABADO.md](AVANCE_SABADO.md) §2.

### 4.1 Vista estática: componentes y dependencias

```mermaid
flowchart LR
  subgraph FUENTE["Fuente de datos"]
    RAW[("data/raw/100")]
    SIM["sensor_simulador.py"]
  end

  KAFKA{{"Kafka · ecg_raw"}}

  subgraph SPEED["Speed layer"]
    DET["anomaly_detector.py"]
  end

  subgraph BATCH["Batch layer"]
    LAKE["raw_to_datalake.py"]
    DL[("Data Lake · JSONL por día")]
    SCH["scheduler.py"]
    BP["batch_daily_processor.py<br/>load_day_records()<br/>compute_processed_until()"]
    TR["train_model.py"]
    MLF["MLflow · model_ecg"]
  end

  subgraph SERVING["Serving layer"]
    PG[("PostgreSQL<br/>cardiac_anomalies<br/>vitals_daily_batch<br/><b>batch_runs (nueva)</b>")]
    API["query_api.py<br/>get_unified_view()<br/><b>fetch_last_batch_run()</b><br/><b>build_unified_response()</b>"]
    GRAF["Grafana"]
  end

  RAW --> SIM
  RAW --> TR
  SIM -->|"muestras JSON"| KAFKA
  KAFKA -->|"latest"| DET
  KAFKA -->|"earliest"| LAKE
  LAKE -->|"append"| DL
  SCH -->|"subprocess cada 60 s"| BP
  DL -->|"lee el día"| BP
  BP -->|"upsert resumen"| PG
  BP ==>|"<b>INSERT horizonte</b>"| PG
  TR --> MLF
  MLF -->|"carga modelo"| DET
  DET -->|"INSERT predicciones"| PG
  PG -->|"consultas"| API
  PG ==>|"<b>última fila de batch_runs</b>"| API
  PG --> GRAF
```

| Elemento del diagrama | Responsabilidad observada | Archivo, función o configuración | Cambio realizado |
|---|---|---|---|
| `batch_daily_processor.py` | Agrega el día del Data Lake y ahora registra su horizonte | `load_day_records()`, `compute_processed_until()`, `run_batch_processor()` | Sí: extracción de la lectura (sin cambiar su lógica) y registro en `batch_runs` |
| `batch_runs` | Bitácora de ejecuciones batch: `run_at`, `target_date`, `processed_until`, `total_records` | `CREATE TABLE IF NOT EXISTS` en `run_batch_processor()` | Nuevo |
| `query_api.py` | Sirve las vistas; `/unified` describe ahora el límite batch/speed | `build_batch_horizon()`, `build_unified_response()`, `fetch_last_batch_run()`, `get_unified_view()` | Sí: bloque `batch_horizon` añadido; el resto de la respuesta no cambia |
| `scheduler.py`, `anomaly_detector.py`, `raw_to_datalake.py`, `sensor_simulador.py`, `train_model.py` | Sin cambios | — | No |

**Descripción y evidencia:** las únicas relaciones nuevas son `batch_daily_processor → batch_runs` (escritura) y `batch_runs → query_api` (lectura). El batch sigue sin conocer a la speed layer, y la API sigue sin leer el Data Lake. Verificado con `git diff --stat master..HEAD`: solo cambian `batch/batch_daily_processor.py`, `serving/query_api.py`, `tests/`, `pytest.ini` y `requirements-dev.txt`.

### 4.2 Vista física: despliegue y entorno de ejecución

```mermaid
flowchart TB
  subgraph HOST["Equipo · macOS 27.2 arm64 · Python 3.12.13 (venv)"]
    direction LR
    PY["Scripts Python<br/>sensor · ingesta · detector<br/>scheduler / batch · query_api :8000"]
    T["pytest (sin servicios)"]
    FS[("data/datalake")]
  end

  subgraph DOCKER["Docker 29.5.3 · Compose v5.1.4"]
    ZK["zookeeper"]
    K["kafka :9092"]
    PG["postgres 15.19 :5434<br/>(TZ Etc/UTC)<br/>+ tabla batch_runs"]
    ML["mlflow :5001"]
    GF["grafana :3000"]
  end

  PY -->|"lee / escribe"| FS
  PY -->|"localhost:9092"| K
  PY -->|"localhost:5434"| PG
  PY -->|"localhost:5001"| ML
  K --> ZK
  GF -->|"postgres:5432"| PG
```

| Nodo o entorno | Elementos que ejecuta/aloja | Tecnología y versión confirmadas | Evidencia o estado |
|---|---|---|---|
| Equipo (anfitrión) | Scripts Python, API, pytest | macOS 27.2 arm64, Python 3.12.13, pytest 9.2.0 | `venv/bin/python -m pytest -v` |
| Contenedor `postgres` | Tablas, incluida `batch_runs` | PostgreSQL 15.19, `Etc/UTC` | `SHOW server_version; SHOW timezone;` |
| Contenedores `kafka`, `zookeeper`, `mlflow`, `grafana` | Sin cambios | Docker 29.5.3 | `docker compose ps` |

**Descripción:** la vista física **no cambia**: no hay contenedores, puertos ni procesos nuevos. La tabla nueva vive en el mismo Postgres. La diferencia de zona horaria entre el anfitrión (UTC−6) y el contenedor (UTC) es la razón por la que `run_at` se genera en Python.

### 4.3 Vista dinámica: escenario en tiempo de ejecución

**Escenario elegido:** el scheduler se detiene mientras sensor, ingesta y detector siguen funcionando. Después se consulta `GET /unified/PACIENTE-100`.
**Resultado esperado:** `processed_until` deja de avanzar, `age_seconds` supera 180 y las alertas nuevas quedan después del horizonte.
**Resultado observado:** prueba 2.3 de [PRUEBAS.md](PRUEBAS.md). `processed_until` se quedó en 15:33:25.86, `age_seconds = 237.4` y 9 alertas (15:33:56–15:33:59) aparecen después del horizonte.

```mermaid
sequenceDiagram
  participant SIM as sensor_simulador
  participant K as Kafka ecg_raw
  participant DET as anomaly_detector
  participant LAKE as raw_to_datalake
  participant DL as Data Lake
  participant BP as scheduler / batch
  participant PG as PostgreSQL
  participant API as query_api
  participant C as Cliente

  loop cada 60 s (mientras el scheduler corre)
    BP->>DL: load_day_records(hoy)
    BP->>PG: upsert vitals_daily_batch
    BP->>PG: INSERT batch_runs(run_at, processed_until)
  end
  Note over BP: scheduler detenido (15:34:13)
  SIM->>K: sigue publicando
  par Speed layer
    K-->>DET: muestra
    DET->>PG: INSERT cardiac_anomalies
  and Batch layer (solo ingesta)
    K-->>LAKE: muestra
    LAKE->>DL: append JSONL
  end
  C->>API: GET /unified/PACIENTE-100
  API->>PG: últimos 7 días de vitals_daily_batch
  API->>PG: anomalías de hoy (LIMIT 20)
  API->>PG: última fila de batch_runs
  API->>API: build_unified_response(now)
  API-->>C: clinical_view (sin cambios) + batch_horizon (age 237 s, 9 alertas posteriores)
```

**Descripción y evidencia por paso:** las ejecuciones batch quedaron registradas en `batch_runs` (3 filas: 15:31:25, 15:32:25 y 15:33:25). La lectura de `batch_runs` ocurre en `fetch_last_batch_run()`. Si la tabla no existe, se captura `psycopg2.errors.UndefinedTable` y se devuelve `never_run` (prueba 2.1). El cálculo de `age_seconds` y la separación de alertas ocurren en `build_batch_horizon()`.

### 4.4 Correspondencia y efecto de la mejora

| Elemento o relación modificada | Vista estática | Vista física | Vista dinámica | Evidencia en código/prueba |
|---|---|---|---|---|
| Tabla `batch_runs` | Nuevo almacén lógico | Mismo contenedor Postgres | Nuevo `INSERT` en cada ciclo batch | `batch_daily_processor.py`; consulta `SELECT * FROM batch_runs` (3 filas) |
| `batch_daily_processor → batch_runs` | Nueva relación de escritura | Misma conexión `localhost:5434` | Paso adicional en el ciclo, en la misma transacción | `test_batch_horizon.py`; prueba 2.2 |
| `batch_runs → query_api` | Nueva relación de lectura | Misma conexión | Tercera consulta en `/unified` | `fetch_last_batch_run()`; pruebas 2.1–2.3 |
| Respuesta `/unified` | Interfaz extendida (campo nuevo) | — | Respuesta con `batch_horizon` | `test_existing_contract_is_preserved`; comparación de los JSON `*_new` y `*_master` |

**Coherencia entre las vistas:** `batch_daily_processor.py` es un componente lógico de la batch layer que corre en el anfitrión, lanzado por `scheduler.py`, y escribe en el contenedor Postgres. `query_api.py` corre en el anfitrión y lee ese mismo contenedor. Los nombres coinciden en las tres vistas.
**Pendientes o inferencias:** comportamiento al cambiar de día y con varios pacientes (no probado; ver [PRUEBAS.md](PRUEBAS.md) §3).

## 5. Implementación y cuidado de la arquitectura

### 5.1 Cambios realizados

| Archivo | Cambio realizado | Razón | Efecto arquitectónico esperado |
|---|---|---|---|
| `batch/batch_daily_processor.py` | `load_day_records()` (extracción sin cambio de lógica), `compute_processed_until()` y registro en `batch_runs` | Criterio 1; poder probar sin Postgres | Nueva escritura de la batch layer a la serving layer |
| `serving/query_api.py` | `build_batch_horizon()`, `build_unified_response()` (funciones puras) y `fetch_last_batch_run()` | Criterios 2–4 | Interfaz `/unified` extendida |
| `tests/test_batch_horizon.py`, `tests/test_unified_response.py` | 8 pruebas | Verificación automatizada | Ninguno |
| `pytest.ini`, `requirements-dev.txt` | Configuración de pytest (`pythonpath = .`) y dependencia de desarrollo | Ejecutar pruebas desde la raíz | Ninguno |

- **Responsabilidad que se mantuvo o se reasignó:** se mantuvieron todas. El batch sigue siendo el único que lee el Data Lake; la API sigue leyendo solo Postgres.
- **Interfaces/formato/configuración que se conservaron:** `clinical_view` resultó idéntico entre la versión original y la nueva (comparación programática en los 3 escenarios). `scheduler.py` sigue lanzando el procesador como script, sin cambios.
- **Cambios descartados por quedar fuera de alcance:** corregir los 8 avisos previos de `ruff` (como `except` sin tipo); quitar el `LIMIT 20` de las alertas; corregir el mensaje engañoso de `init-kafka`.
- **Revisión del diff:** revisión crítica con el agente el 4 de diciembre de 2026. Encontró 1 defecto, corregido: los timestamps sin microsegundos se convertían en `NaT`; se corrigió en `3ca8445` con una prueba de regresión que falló antes de la corrección. Otros 3 casos se explicaron sin cambiar código: `ORDER BY run_at` ante una ejecución manual de una fecha anterior, el cambio de día y la diferencia de relojes. Detalle en el resumen de la revisión de [CONTEXTO.md](CONTEXTO.md).

### 5.2 Pruebas y comprobaciones

| Comando o paso reproducible | Entorno | Resultado esperado | Resultado observado | Evidencia/archivo | Estado |
|---|---|---|---|---|---|
| `venv/bin/python -m pytest -v` (raíz) | macOS 27.2, Python 3.12.13, sin Docker | 8 pruebas pasan | `8 passed in 0.40s` | [PRUEBAS.md](PRUEBAS.md) §1 | PASA |
| `curl localhost:8000/unified/PACIENTE-100` sin tabla `batch_runs` | Pila Docker completa | `never_run`, sin error | `never_run`; `clinical_view` idéntico al original | `evidencias/01_*` | PASA |
| Igual, con el pipeline activo 2 ciclos | Igual | `ok`, horizonte reciente | `age_seconds` 22.2; 3 filas en `batch_runs` | `evidencias/02_*` | PASA |
| Igual, con el scheduler detenido 190 s | Igual | `age_seconds > 180` | `age_seconds` 237.4; 9 alertas posteriores | `evidencias/03_*` | PASA |
| Windows / Linux | — | — | — | — | NO PROBADO |

### 5.3 Portabilidad y diferencias entre sistemas operativos

La mejora no es de portabilidad. Los ajustes de portabilidad previos (override de MLflow, `pandas<3`, `mlflow<3`) se conservaron y están documentados en [AVANCE_SABADO.md](AVANCE_SABADO.md) §1.

| Entorno probado | Versión | Comando/caso | Resultado | Evidencia |
|---|---|---|---|---|
| macOS arm64 | 27.2 (26B123) | pytest + pruebas de integración 2.1–2.3 | PASA | [PRUEBAS.md](PRUEBAS.md) |
| Windows / Linux | — | — | NO PROBADO | — |

**Incidente de entorno (no causado por el cambio):** al levantar la pila, Kafka terminó con `NodeExistsException` (Zookeeper conservaba el registro de la sesión anterior). Se resolvió reiniciando solo Kafka (`docker compose up -d kafka`).

## 6. Uso del agente de LLM

| Tarea solicitada | Qué contexto/instrucción le diste | Qué generó o modificó | Qué verificaste y qué corregiste |
|---|---|---|---|
| Unificar el kit y el proyecto en un repo | Ubicación del repo nuevo y preferencias (solo copiar archivos, rama `main` + rama de mejora) | Copió el kit a `docs/laboratorio_llm/`, creó `AGENTS.md` y `CONTEXTO.md`, hizo los commits y el push | Elegí el repo destino, la forma de unir (copiar archivos) y la estructura de ramas. Hice yo el push final de `main` |
| Pasar el avance al formato de la plantilla | Avance existente + `plantillas/AVANCE_SABADO.md` | Reescribió `AVANCE_SABADO.md` y comprobó cada componente en el código | El agente quitó una afirmación sin evidencia ("el 5432 estaba ocupado"). Después lo investigamos en el log de Postgres de Homebrew y quedó registrado como inferencia, no como hecho |
| Implementar la mejora | Plan aprobado antes de editar | TDD en dos ciclos; 3 commits de código | Aprobé el plan de archivos y pasos antes de cualquier edición, como pide `AGENTS.md` |
| Probar en la pila real | Docker encendido | Pruebas 2.1–2.3, comparando con la versión original en `:8001` | Pedí probar en la pila real y no solo con pytest |
| Revisión del diff | Revisión crítica del diff | Detectó y corrigió el defecto de los microsegundos | Decidí revisarlo yo antes de fusionar la rama a `main` |

- **Una sugerencia del agente que acepté:** commitear `docker-compose.override.yml`. Sin ese archivo, otra persona con macOS no podría entrenar el modelo, y es la evidencia del ajuste de portabilidad que hice en noviembre.
- **Una sugerencia que adapté o rechacé:** el agente recomendó fusionar los historiales (`git merge --allow-unrelated-histories`) para conservar en el mismo repo el commit del kit del 21 de noviembre. Elegí solo copiar los archivos. El commit original sigue en mi copia local `Kit_Lambda_LLM`.
- **Cómo comprobé que el agente trabajó sobre mi repositorio y versión:** reportó rama `master` @ `a2ca335`, rutas reales (`serving/query_api.py::get_unified_view()`) y salidas de comandos en mi equipo (`Python 3.12.13`, `Docker 29.5.3`).
- **Información que no se compartió con el agente:** el agente pudo ver `.env` (credenciales por defecto `admin/admin`, las mismas de `.env.example`); no se subió al repositorio. No se compartieron otros secretos.

## 7. Reflexión individual

1. **¿Qué entendiste sobre la arquitectura que no tenías claro antes?**
   La importancia de separar responsabilidades entre capas. Una alternativa para saber hasta dónde llega el batch era que la API leyera el Data Lake directamente, pero eso habría hecho que la serving layer dependiera de los archivos del batch. La solución correcta fue que el batch deje su propio horizonte en Postgres (`batch_runs`) y que la API solo lo lea. Así cada capa sigue haciendo una sola cosa y se comunican por el almacén que ya compartían.
   También aprendí a distinguir fallos de infraestructura de fallos de código. Al levantar el sistema, el sensor, la ingesta y el detector fallaron con `Invalid file object: None`, lo que parecía un error en los scripts. La causa real estaba en otra capa: Kafka no había arrancado porque Zookeeper conservaba el registro del broker de la sesión anterior (`NodeExistsException`). Bastó con reiniciar Kafka; el código no se tocó.

2. **¿Qué decisión de diseño tomaste o defendiste personalmente?**
   El cambio en la arquitectura: que el horizonte batch viva en una tabla nueva de Postgres, escrita por `batch_daily_processor.py` y leída por `query_api.py`. Lo preferí frente a calcularlo dentro de la API leyendo el Data Lake, porque así no cambia la vista física (ni contenedores ni procesos nuevos) y solo aparecen dos relaciones en la vista estática. Además, la respuesta existente de `/unified` se conserva intacta y solo se agrega `batch_horizon`.

3. **¿Qué evidencia te permite decir que la mejora funciona o qué te impide afirmarlo todavía?**
   Las 8 pruebas automatizadas pasan, y en la pila real comparé la API nueva con la original contra la misma base de datos. Con el scheduler detenido 190 s, la nueva reportó `age_seconds = 237.4` y 9 alertas posteriores al horizonte, mientras la original no indicaba nada. `clinical_view` fue idéntico en los tres escenarios. Lo que me impide generalizar: solo lo probé en macOS 27.2 arm64, con un paciente y sin pasar por la medianoche.

4. **¿Qué límite o riesgo arquitectónico revisarías en una siguiente iteración?**
   `speed_alerts_after_horizon` sale de la consulta original, que trae solo las 20 alertas más recientes del día. Si se acumulan más de 20 alertas después del horizonte, la respuesta no las muestra todas. También revisaría el horizonte por paciente (hoy es global) y el comportamiento al cambiar de día.

## 8. Reproducción y archivos de entrega

1. **Prerrequisitos:** macOS (probado en 27.2 arm64), Python 3.12, Docker Desktop. Entorno virtual con `pip install -r requirements.txt -r requirements-dev.txt "pandas<3" "mlflow<3"`.
2. **Configuración:** `cp .env.example .env` y poner `DB_PORT=5434` (coincide con `docker-compose.override.yml`). Modelo entrenado: `venv/bin/python batch/train_model.py`.
3. **Pruebas unitarias** (raíz del repo): `venv/bin/python -m pytest -v`. Señal: `8 passed`.
4. **Integración:** `docker compose up -d`; lanzar `serving/query_api.py`, `streaming/raw_to_datalake.py`, `streaming/anomaly_detector.py`, `data_sources/sensor_simulador.py` y `batch/scheduler.py`. Tras ~2 min, `curl localhost:8000/unified/PACIENTE-100`. Señal: `"batch_horizon": {"status": "ok", ...}`. Detener el scheduler 3 min y repetir: `age_seconds > 180`.
5. **Detener:** Ctrl+C en cada proceso y `docker compose stop`.
6. **Límites:** si Kafka termina con `NodeExistsException`, ejecutar `docker compose up -d kafka` y relanzar los scripts. No probado fuera de macOS.

### Lista de archivos enlazados

- [Código: batch](../../batch/batch_daily_processor.py) · [Código: serving](../../serving/query_api.py)
- [Propuesta/decisión](AVANCE_SABADO.md)
- [Pruebas y evidencias](PRUEBAS.md) · [Respuestas JSON](evidencias/)
- [Contexto](CONTEXTO.md) · [Acuerdos con el agente](../../AGENTS.md)
- Commit final de código: `3ca8445`

## 9. Lista de revisión antes de entregar

- [x] El reporte identifica el commit final y el entorno realmente usado.
- [x] La vista estática muestra responsabilidades y dependencias rastreables al código.
- [x] La vista física separa los nodos/entornos reales y no confunde componente con contenedor Docker.
- [x] La vista dinámica explica un escenario observable en tiempo de ejecución.
- [x] Las tres vistas describen la misma versión y usan nombres coherentes.
- [x] Cada caja y relación importante tiene evidencia o está marcada como pendiente/inferencia.
- [x] La mejora y sus exclusiones están delimitadas.
- [x] Los criterios de aceptación se relacionan con pruebas ejecutadas.
- [x] Los resultados no probados y las limitaciones se declaran claramente.
- [x] Los cambios previos del repositorio se conservaron y los cambios propios se identifican.
- [x] Revisé personalmente los diagramas, el diff, las pruebas y las conclusiones.
- [x] El reporte incluye mi análisis individual aunque la implementación sea compartida.
