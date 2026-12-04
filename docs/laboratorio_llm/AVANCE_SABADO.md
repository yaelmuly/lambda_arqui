# Avance del sábado · propuesta de mejora y arquitectura inicial

> **Objetivo:** dejar listo un cambio pequeño y verificable para implementar la próxima semana. Este documento describe el sistema **antes** del cambio. Lo que no se pudo confirmar se marca como `PENDIENTE`.

## 1. Identificación y estado de partida

| Dato | Información |
|---|---|
| Nombre | Yael Muñoz Leanos |
| Equipo | Trabajo individual |
| Repositorio/ruta de trabajo | Local: `~/Developer/Arquitectura/lambda-architecture` (clon de `github.com/jrruiz68/lambda-architecture`). Entrega: `github.com/yaelmuly/lambda_arqui` |
| Rama y commit inicial | `master` · `a2ca3352d23c54177fd803e36bf2fa8d7bb72abf` ("Correcion en Readme") |
| Sistema operativo y versión | macOS 27.2 (build 26B123), CPU arm64 (Apple Silicon) |
| Agente y forma de acceso | Claude Code (modelo Claude Opus 5.5) sobre la copia local. Capacidades comprobadas: **lectura** (abrió `serving/query_api.py` y localizó `get_unified_view()`), **terminal** (ejecutó `git`, el Python del venv 3.12.13 y `docker compose config`) y **escritura** (creó este archivo). Los comandos corren en el equipo, no en un contenedor ni en la nube. |
| Cambios locales previos a conservar | Ver tabla siguiente |

**Cambios previos que no se deben sobrescribir** (salida de `git status --short` sobre `a2ca335`):

| Archivo o elemento | Estado en git | Propósito |
|---|---|---|
| `docker-compose.override.yml` | sin seguimiento | (1) Hace que MLflow sirva los artefactos por HTTP (`--artifacts-destination /mlruns`). Sin esto, `train_model.py` falla con `OSError: [Errno 30] Read-only file system: '/mlruns'`, porque el servidor le indica al cliente una ruta del contenedor (documentado en `docs/superpowers/plans/2026-11-05-levantar-sistema-lambda.md`, intento 4). (2) Publica Postgres en el puerto `5434`. Motivo (inferencia, no registrado en las notas): en el Mac hay un Postgres 16 de Homebrew configurado en `5433` (`postgresql.conf`), que movieron ahí en junio porque `5432` ya estaba ocupado (`Address already in use` en su log). Ese servicio estuvo activo del 28 oct al 9 nov, así que el 5 nov `5432` y `5433` probablemente estaban ocupados y `5434` era el primero libre. No se confirmó qué ocupaba `5432` ese día; hoy está libre (`lsof -iTCP:5432` sin resultados). |
| `.env` | ignorado (`.gitignore`) | `DB_PORT=5434`, en coherencia con el override. No se sube. |
| `venv/` | ignorado | `pandas 2.3.3` y `mlflow 2.22.5` instalados a mano (`pandas<3`, `mlflow<3`): con pandas 3 falla el import de `wfdb` (`TypeError`) y MLflow 3.18 rechaza el modelo (`untrusted types`). `requirements.txt` no fija esas versiones. |
| `data/datalake/`, `data/postgres/`, `batch/mlruns` | ignorados | Datos generados: Data Lake, base de Postgres y modelo `model_ecg` registrado en MLflow. |
| `docs/superpowers/` | sin seguimiento | Plan y notas de la puesta en marcha del 5 de noviembre. |

## 2. Arquitectura actual antes del cambio

El sistema simula un monitor cardíaco (ECG) con arquitectura Lambda. Los datos entran por Kafka y siguen dos caminos en paralelo: la **speed layer** detecta anomalías al instante y la **batch layer** guarda todo en un Data Lake inmutable y calcula resúmenes periódicos. La **serving layer** (FastAPI) junta ambos resultados en una sola consulta.

### Vista estática · módulos, responsabilidades e interfaces

```mermaid
flowchart LR
  subgraph FUENTE["Fuente de datos"]
    RAW[("data/raw/100<br/>registro MIT-BIH")]
    SIM["sensor_simulador.py"]
  end

  KAFKA{{"Kafka<br/>tópico ecg_raw"}}

  subgraph SPEED["Speed layer"]
    DET["anomaly_detector.py"]
  end

  subgraph BATCH["Batch layer"]
    LAKE["raw_to_datalake.py"]
    DL[("Data Lake<br/>data/datalake/AAAA-MM-DD/raw_ecg.jsonl")]
    SCH["scheduler.py"]
    BP["batch_daily_processor.py"]
    TR["train_model.py"]
    MLF["MLflow<br/>modelo model_ecg"]
  end

  subgraph SERVING["Serving layer"]
    PG[("PostgreSQL<br/>cardiac_anomalies<br/>vitals_daily_batch")]
    API["query_api.py<br/>FastAPI"]
    GRAF["Grafana"]
  end

  GUI["main_launcher.py"]

  RAW -->|"lee la señal"| SIM
  RAW -->|"lee la señal"| TR
  SIM -->|"publica muestras JSON"| KAFKA
  KAFKA -->|"consume lo más reciente"| DET
  KAFKA -->|"consume todo desde el inicio"| LAKE
  LAKE -->|"agrega líneas"| DL
  SCH -->|"ejecuta cada 60 s"| BP
  DL -->|"lee el día completo"| BP
  BP -->|"escribe resumen diario"| PG
  TR -->|"registra modelo"| MLF
  MLF -->|"carga modelo"| DET
  DET -->|"escribe predicciones"| PG
  PG -->|"consulta"| API
  PG -->|"consulta"| GRAF
  GUI -.->|"lanza procesos"| FUENTE
  GUI -.->|"lanza procesos"| SPEED
  GUI -.->|"lanza procesos"| BATCH
  GUI -.->|"lanza procesos"| SERVING
```

**Evidencia en archivos/funciones:**

| Componente | Archivo y función | Responsabilidad confirmada en el código |
|---|---|---|
| Simulador | `data_sources/sensor_simulador.py` · `run_sensor()` | Lee `data/raw/100` y publica en `ecg_raw` (`KAFKA_TOPIC_RAW`) una muestra cada 10 ms (`time.sleep(0.01)`) con `patient_id`, `ecg_value` y `timestamp`. |
| Speed layer | `streaming/anomaly_detector.py` · `run_anomaly_detector()`, `load_latest_model()` | Consumidor con `auto_offset_reset='latest'`. Ventana `deque(maxlen=WINDOW_SIZE)` de 100 muestras por paciente; modelo `IsolationForest` cargado desde `models:/model_ecg/...`. Cada predicción se guarda en `cardiac_anomalies` (`save_anomaly()`). |
| Ingesta al Data Lake | `streaming/raw_to_datalake.py` · `run_datalake_ingestion()` | Consumidor con `auto_offset_reset='earliest'` y `group_id='datalake-group'`. Escribe cada mensaje, sin modificarlo, en `data/datalake/<fecha>/raw_ecg.jsonl` (solo agrega líneas). |
| Batch | `batch/scheduler.py` (`INTERVALO_SEGUNDOS = 60`) · `batch/batch_daily_processor.py` · `run_batch_processor()` | Lee el JSONL completo del día, agrupa por `patient_id` (conteo, promedio, máximo y mínimo de `ecg_value`) y hace un *upsert* en `vitals_daily_batch` (PK `fecha, patient_id`). |
| Entrenamiento | `batch/train_model.py` · `train()` | Divide la señal en ventanas de 100 (`window_size = 100`) y registra el modelo en MLflow. |
| Serving | `serving/query_api.py` | Rutas `/realtime`, `/batch`, `/summary` y `/unified/{patient_id}` (`get_unified_view()`). |
| Lanzador | `main_launcher.py` | Interfaz gráfica que arranca los módulos y revisa si los puertos de los servicios responden. |

**Pendientes:** la conexión de Grafana con Postgres se tomó de la configuración del contenedor; no se revisó el contenido de los dashboards.

### Vista física · entornos y despliegue

```mermaid
flowchart TB
  subgraph HOST["Mi equipo · macOS 27.2 arm64 · Python 3.12.13 (venv)"]
    direction LR
    PY["Scripts Python<br/>sensor · ingesta · detector<br/>scheduler / batch · entrenamiento<br/>query_api :8000"]
    GUI["main_launcher.py"]
    FS[("Archivos locales<br/>data/raw · data/datalake")]
  end

  subgraph DOCKER["Docker 29.5.3 · Compose v5.1.4"]
    ZK["zookeeper<br/>:2181"]
    K["kafka<br/>:9092 hacia el equipo<br/>:29092 interno"]
    INIT["init-kafka<br/>crea los tópicos y termina"]
    PG["postgres 15<br/>:5434 hacia el equipo"]
    ML["mlflow<br/>:5001 hacia el equipo"]
    GF["grafana<br/>:3000"]
  end

  VOL[("Carpetas montadas<br/>data/postgres · batch/mlruns")]

  GUI -->|"lanza"| PY
  PY -->|"lee / escribe"| FS
  PY -->|"localhost:9092"| K
  PY -->|"localhost:5434"| PG
  PY -->|"localhost:5001"| ML
  K --> ZK
  INIT --> K
  GF -->|"postgres:5432, red de Docker"| PG
  PG --- VOL
  ML --- VOL
```

**Dónde se ejecuta cada elemento y evidencia:**

- **Anfitrión (macOS):** todos los scripts Python y el lanzador se ejecutan con el intérprete de `venv/` (Python 3.12.13). El Data Lake es una carpeta local.
- **Contenedores (`docker-compose.yml` + `docker-compose.override.yml`):** Zookeeper, Kafka, `init-kafka`, Postgres 15, MLflow y Grafana. Los scripts los alcanzan por los puertos publicados en `localhost`. El puerto `5434` de Postgres viene del override y de `DB_PORT` en `.env`.
- **Grafana** vive dentro de la red de Docker y por eso usa el nombre de servicio `postgres:5432`.
- **Persistencia:** los datos de Postgres y MLflow se guardan en carpetas del proyecto montadas como volúmenes.

**Pendientes:** las versiones de Docker y Compose se tomaron del entorno del 5 de noviembre; se volverán a registrar al hacer las pruebas de integración.

### Vista dinámica · recorrido de un escenario existente

**Escenario:** una muestra de `PACIENTE-100` sale del simulador y termina en la respuesta de `GET /unified/PACIENTE-100`.
**Resultado esperado:** la respuesta contiene el historial batch de los últimos 7 días (`historical_trend_batch`) y las anomalías del día (`critical_alerts_today_speed`).

```mermaid
sequenceDiagram
  participant SIM as sensor_simulador
  participant K as Kafka ecg_raw
  participant DET as anomaly_detector
  participant MLF as MLflow
  participant LAKE as raw_to_datalake
  participant DL as Data Lake
  participant BP as scheduler / batch
  participant PG as PostgreSQL
  participant API as query_api
  participant C as Cliente

  DET->>MLF: carga model_ecg al iniciar
  SIM->>K: publica muestra
  par Speed layer
    K-->>DET: entrega muestra
    DET->>DET: ventana de 100 y predicción
    DET->>PG: INSERT cardiac_anomalies
  and Batch layer
    K-->>LAKE: entrega muestra
    LAKE->>DL: agrega línea al JSONL del día
  end
  loop cada 60 s
    BP->>DL: lee el día completo
    BP->>PG: upsert vitals_daily_batch
  end
  C->>API: GET /unified/PACIENTE-100
  API->>PG: resúmenes batch de los últimos 7 días
  API->>PG: anomalías con DATE(timestamp) = hoy
  API-->>C: JSON con ambas vistas
```

Una misma muestra viaja por los dos caminos a la vez. La speed layer la evalúa en milisegundos. La batch layer solo la guarda, y como mucho 60 s después la incluye en el resumen del día. Al consultar, la API lee ambas tablas y las devuelve juntas.

**Evidencia y resultado observado:** recorrido ejecutado el 5 de noviembre de 2026 con la pila completa. `GET /unified/PACIENTE-100` devolvió el historial batch (81 475 muestras en el día) y 20 alertas de la speed layer (el `LIMIT 20` de la consulta).
**Pendientes:** no se midió la latencia real de la speed layer; "milisegundos" es una inferencia a partir del código, no una medición.

## 3. Problema o oportunidad

- **Necesidad concreta:** la vista `/unified` coloca las dos capas una junto a otra, pero no indica **hasta qué momento llega la información batch**.
- **Evidencia observada:**
  - En `serving/query_api.py`, `get_unified_view()` no consulta cuándo se ejecutó el batch por última vez. Si `scheduler.py` se detiene, la API sigue respondiendo igual y nada avisa que el resumen está desactualizado.
  - Las alertas de la speed layer se filtran con un criterio fijo (`DATE(timestamp) = hoy`) y no toman como referencia lo que el batch ya procesó.
  - `batch_daily_processor.py` no guarda ningún registro de sus ejecuciones; solo hace el *upsert* del resumen.
- **A quién o qué beneficia:** a quien consulta la API (observabilidad y corrección de la vista unificada) y a quien opera el sistema, que puede detectar un batch detenido.
- **Por qué importa para este proyecto:** es la idea central de Lambda. La consulta combina la vista batch, precisa pero atrasada, con la vista speed, que cubre lo que el batch todavía no alcanza. Para combinarlas bien, la serving layer necesita conocer el límite entre ambas.
- **Tipo:** observabilidad / funcionalidad.

## 4. Propuesta de mejora pequeña

- **Qué sí se cambiará:**
  1. `batch_daily_processor.py` registra en una tabla nueva, `batch_runs`, la hora de ejecución y el `timestamp` más reciente que procesó (`processed_until`).
  2. `/unified/{patient_id}` agrega a su respuesta un bloque `batch_horizon` con `processed_until`, `age_seconds` (antigüedad del resumen) y las alertas de la speed layer **posteriores** a ese horizonte. Si el batch nunca se ha ejecutado, la API lo indica explícitamente.
  3. La construcción de la respuesta se extrae a una función pura para probarla sin base de datos.
- **Qué queda fuera:** cambiar el intervalo del scheduler, modificar el modelo o la speed layer, cambiar Kafka, el formato del Data Lake o el esquema de las tablas existentes, agregar autenticación, y tocar Grafana o el lanzador.
- **Archivos o componentes que podrían cambiar:** `batch/batch_daily_processor.py`, `serving/query_api.py`, `tests/` (nuevo) y dependencias de desarrollo (`pytest`).
- **Interfaces, formatos o responsabilidades que se deben conservar:**
  - Los campos actuales de `/unified` (`patient_id`, `architecture_principle`, `clinical_view.historical_trend_batch`, `clinical_view.critical_alerts_today_speed`) siguen iguales; solo se **agregan** campos.
  - Las rutas `/realtime`, `/batch` y `/summary` no cambian.
  - Las tablas `cardiac_anomalies` y `vitals_daily_batch` conservan su esquema.
  - Kafka, el tópico `ecg_raw` y el formato JSONL del Data Lake no cambian.
  - Cada capa conserva su responsabilidad: el batch sigue leyendo solo el Data Lake y la speed layer no se entera del batch.
- **Efecto previsto en la vista estática:** se agrega la tabla `batch_runs` y una relación nueva: `batch_daily_processor → batch_runs → query_api`. No aparecen módulos nuevos.
- **Efecto previsto en la vista física:** sin cambios. La tabla nueva vive en el mismo Postgres; no hay contenedores ni puertos nuevos.
- **Efecto previsto en la vista dinámica:** en el ciclo batch se añade un `INSERT batch_runs`, y en la consulta `/unified`, una lectura del último registro de `batch_runs` antes de filtrar las alertas.
- **Riesgo principal y cómo reducirlo:** romper a los clientes actuales de `/unified` (por ejemplo, Grafana o el lanzador). Para evitarlo, solo se agregan campos, y una prueba compara las claves de la respuesta antes y después. Riesgo secundario: comparar fechas con zona horaria contra fechas sin ella; se probará con un caso de antigüedad conocida.

### Criterios de aceptación y comprobación

| Criterio observable | Cómo se comprobará | Entorno requerido | Resultado esperado |
|---|---|---|---|
| El batch calcula su horizonte | `pytest`: JSONL de prueba con timestamps conocidos en una carpeta temporal | macOS 27.2, Python 3.12 (venv), sin Docker | `processed_until` es igual al timestamp más reciente del archivo |
| La respuesta separa las alertas por horizonte | `pytest` con datos fijos: horizonte presente, ausente y antiguo | Igual, sin Docker | `age_seconds` correcto; alertas antes y después del horizonte separadas; aviso explícito cuando no hay batch |
| El horizonte aparece en el sistema real | Levantar la pila, ejecutar el scheduler y consultar `/unified/PACIENTE-100` | Docker Desktop + pila completa | `batch_horizon` muestra la última ejecución |
| Se detecta un batch detenido | Detener el scheduler 3 minutos y volver a consultar | Igual | `age_seconds > 180`; las alertas nuevas aparecen después del horizonte |
| Sin regresión del contrato | Comparar las claves de la respuesta antes y después; `git diff --stat` | Igual | Los campos anteriores siguen iguales; solo cambian `batch_daily_processor.py`, `query_api.py` y `tests/` |

## 5. Decisión y pendientes

- **Propuesta que acuerda implementar el estudiante:** horizonte batch (`batch_horizon`) en la vista unificada.
- **Motivo de la elección frente a alternativas:** el Reto C del manual (endpoint de estado) solo diría si la API está viva. Esta mejora resuelve un problema propio de Lambda: saber dónde termina la vista batch y dónde empieza la speed. Además se puede probar sin infraestructura (función pura) y con ella (pila real).
- **Pregunta que se resolverá antes de editar código:** si `processed_until` se toma del timestamp de los datos (`timestamp` de las muestras) o de la hora de ejecución. Decisión tentativa: del timestamp de los datos, porque es lo que define qué información cubre el batch.
- **Siguiente acción concreta para la semana 2:** pedir al agente el plan de archivos y pasos, revisarlo y luego implementar en la rama `feat/batch-horizon` empezando por las pruebas de la función pura.
- **Estimación personal de tiempo disponible:** 6 horas por semana.

## 6. Revisión de este avance

- [x] Confirmé rama, commit y cambios que no debo sobrescribir.
- [x] Las vistas describen el sistema actual y tienen evidencia, o señalan claramente lo pendiente.
- [x] El problema está sustentado y no es solamente una idea del agente.
- [x] La propuesta cabe en el tiempo disponible y tiene exclusiones explícitas.
- [x] Sé qué pruebas o comprobaciones usaré.
- [x] Sé qué responsabilidades, interfaces o flujos deben preservarse.
