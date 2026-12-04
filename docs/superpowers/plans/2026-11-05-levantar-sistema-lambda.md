# Plan: levantar el sistema Lambda y documentarlo

**Enunciado:** "Usando el repositorio compartido, deberás levantar el sistema de manera individual y entregar un reporte de hasta dónde llegaste con impresiones de pantalla de todos los pasos realizados."

**Objetivo:** levantar el sistema de forma individual en macOS y entregar un reporte con capturas de todos los pasos, indicando hasta dónde se llegó.

**Enfoque:** seguir el orden del README con comandos adaptados a Mac. Los pasos los ejecuta el estudiante. No se modifica código del repositorio. Los fallos no se evitan por adelantado: primero se ejecuta lo que indica el README, se captura el error y después se aplica la solución.

**Avance:** se registra en `2026-11-05-levantar-sistema-lambda.md.tasks.json`.

**Si un paso falla:** capturar el error, marcar la tarea como `failed` y anotar el mensaje. El error también es evidencia para el reporte.

**Capturas:** el estudiante las guarda en una ubicación propia, fuera del proyecto, y las pega en el reporte de Google Docs. `Cmd+Shift+3` toma toda la pantalla y `Cmd+Shift+4` un área.

**Terminales nuevas:** en cada una, ejecutar primero:

```bash
cd ~/Developer/Arquitectura/lambda-architecture && source venv/bin/activate
```

---

## Fase 1: preparación

### Tarea 1: Comprobar herramientas y proyecto

```bash
cd ~/Developer/Arquitectura/lambda-architecture
docker --version && uv --version && git log -1 --oneline && ls
```

- **Criterio:** se muestran las versiones de Docker y uv, el último commit y los archivos del proyecto.
- **Captura:** `01-herramientas.png`

### Tarea 2: Configurar variables de entorno

Corresponde al paso 1 de instalación del README.

```bash
cp .env.example .env
sed -i '' -e 's/^DB_USER=.*/DB_USER=admin/' -e 's/^DB_PASSWORD=.*/DB_PASSWORD=admin/' .env
cat .env
```

- **Criterio:** `.env` muestra `DB_USER=admin` y `DB_PASSWORD=admin`.
- **Captura:** `02-env.png`

### Tarea 3: Crear el entorno e instalar dependencias

Corresponde al paso 2 de instalación del README.

```bash
uv venv --python 3.12 venv
source venv/bin/activate
uv pip install -r requirements.txt
python --version
```

- **Criterio:** la instalación termina sin errores y se muestra Python 3.12.x.
- **Captura:** `03-dependencias.png`

### Tarea 4: Preparar MLflow y datos médicos

Corresponde al paso 3 de instalación del README. Los datos ya vienen en el repositorio, así que no hay que descargarlos.

```bash
touch batch/mlflow.db
ls -la batch/mlflow.db data/raw/
```

- **Criterio:** `batch/mlflow.db` es un archivo y existen `100.dat` y `100.hea`.
- **Captura:** `04-mlflow-y-datos.png`

---

## Fase 2: infraestructura y modelo

### Tarea 5: Levantar la infraestructura

Corresponde al paso 1 de ejecución del README. Esperar unos 30 s antes de revisar.

```bash
docker compose up -d
docker compose ps -a
docker compose logs init-kafka
docker compose exec kafka kafka-topics --list --bootstrap-server kafka:29092
```

Si `kafka` no está `Up`, ejecutar `docker compose start kafka`, como sugiere el README, y anotarlo.

- **Criterio:** `zookeeper`, `kafka`, `postgres`, `grafana` y `mlflow` están `Up`; `init-kafka` está `Exited (0)`; la lista incluye `ecg_raw`. El mensaje `Topics creados exitosamente!` no basta como prueba, porque se imprime aunque la creación falle.
- **Captura:** `05-docker.png`

### Tarea 6: Entrenar el modelo

Corresponde al paso 2 de ejecución del README. Se esperan tres errores seguidos, ya reproducidos en una prueba previa. Si el resultado es distinto, capturarlo y anotarlo antes de continuar.

**Intento 1: comando del README.**

```bash
python batch/train_model.py
```

Se espera `TypeError` al importar `wfdb`, porque se instaló pandas 3. Captura: `06a-error-pandas.png`.

**Intento 2: con pandas 2.**

```bash
uv pip install "pandas<3"
python batch/train_model.py
```

Se espera `MlflowException` con `untrusted types`, porque MLflow 3.18 rechaza el modelo al guardarlo. Captura: `06b-error-mlflow.png`.

**Intento 3: con el cliente MLflow 2.**

```bash
uv pip install "mlflow<3"
python batch/train_model.py
```

Se espera `OSError: [Errno 30] Read-only file system: '/mlruns'`, porque el servidor le indica al cliente una ruta del contenedor. Captura: `06c-error-mlruns.png`.

**Intento 4: con los artefactos servidos por HTTP.** Crear `docker-compose.override.yml` en la raíz. Docker Compose lo lee automáticamente, así que no se modifica ningún archivo del repositorio:

```yaml
services:
  mlflow:
    command: mlflow server --backend-store-uri sqlite:///mlflow.db --artifacts-destination /mlruns --host 0.0.0.0
```

Vaciar `mlflow.db` es obligatorio: los intentos anteriores dejaron guardado el experimento con la ruta `/mlruns` y, sin este paso, el error se repite.

```bash
docker compose stop mlflow
: > batch/mlflow.db
docker compose up -d mlflow
```

Esperar unos 15 s y ejecutar:

```bash
python batch/train_model.py
```

Después abrir `http://localhost:5001` y entrar a Models.

- **Criterio:** la terminal muestra `Modelo entrenado y registrado` y MLflow lista `model_ecg`.
- **Capturas:** `06a-error-pandas.png`, `06b-error-mlflow.png`, `06c-error-mlruns.png`, `06d-entrenamiento.png`, `06e-mlflow.png`

---

## Fase 3: flujo de datos

Cada tarea usa su propia terminal y el proceso se deja corriendo.

### Tarea 7: Levantar la Serving Layer

```bash
python serving/query_api.py
```

- **Criterio:** Uvicorn indica que corre en el puerto 8000.
- **Captura:** `07-api.png`

### Tarea 8: Iniciar el sensor

```bash
python data_sources/sensor_simulador.py
```

- **Criterio:** aparecen líneas `Enviando segundo #N` de forma continua.
- **Captura:** `08-sensor.png`

### Tarea 9: Iniciar la ingesta al Data Lake

```bash
python streaming/raw_to_datalake.py
```

- **Criterio:** aparece `Guardando datos en el Master Dataset`.
- **Captura:** `09-datalake.png`

### Tarea 10: Iniciar la Speed Layer

```bash
python streaming/anomaly_detector.py
```

- **Criterio:** aparece `Modelo 'model_ecg' cargado` y luego `Escuchando stream`. Procurar que la captura muestre una línea `ANOMALÍA DETECTADA`.
- **Captura:** `10-detector.png`

### Tarea 11: Iniciar el orquestador batch

```bash
python batch/scheduler.py
```

- **Criterio:** aparece `Capa Batch finalizada con éxito`. Si el primer ciclo dice `No hay datos en el Data Lake`, esperar 60 s al siguiente.
- **Captura:** `11-scheduler.png`

---

## Fase 4: verificación

### Tarea 12: Comprobar los datos guardados

Dejar correr el sistema unos minutos. Este paso es adicional al README.

```bash
wc -l data/datalake/*/raw_ecg.jsonl
docker compose exec postgres psql -U admin -d medical_iot -c "SELECT COUNT(*) AS muestras, COUNT(*) FILTER (WHERE is_anomaly) AS anomalias FROM cardiac_anomalies;"
docker compose exec postgres psql -U admin -d medical_iot -c "SELECT * FROM vitals_daily_batch;"
```

- **Criterio:** el JSONL tiene líneas, `muestras` es mayor que 0 y `vitals_daily_batch` tiene una fila para `PACIENTE-100`.
- **Captura:** `12-datos.png`

### Tarea 13: Consultar la API en el navegador

Abrir:

- `http://localhost:8000/docs`
- `http://localhost:8000/summary`
- `http://localhost:8000/unified/PACIENTE-100`

- **Criterio:** Swagger carga, `/summary` responde `"status": "healthy"` y `/unified` trae `historical_trend_batch` con datos.
- **Capturas:** `13a-swagger.png`, `13b-summary.png`, `13c-unified.png`

---

## Fase 5: Grafana

Seguir la sección "Grafana" del README. Entrar a `http://localhost:3000` con `admin`/`admin`.

### Tarea 14: Conectar PostgreSQL

Usar Host `postgres:5432`, Database `medical_iot`, User `admin`, Password `admin` y TLS `disable`. La opción `localhost:5432` del README no sirve aquí, porque Grafana corre dentro de Docker.

- **Criterio:** `Save & Test` se muestra en verde.
- **Captura:** `14-grafana-conexion.png`

### Tarea 15: Crear el panel de la Speed Layer

Crear un panel Time series con las queries A y B del README y el ajuste de estilo para `ANOMALÍA`. Si el editor abre en modo Builder, cambiar a `Code` para pegar el SQL. Poner el rango en "Last 5 minutes" y activar el auto-refresh.

- **Criterio:** se ve la línea de la señal con puntos rojos en las anomalías.
- **Captura:** `15-grafana-speed.png`

### Tarea 16: Crear el panel de la Batch Layer

Crear un panel Table con la query de `vitals_daily_batch` del README.

- **Criterio:** la tabla muestra la fecha, `PACIENTE-100` y sus métricas.
- **Captura:** `16-grafana-batch.png`

---

## Fase 6: cierre

### Tarea 17: Probar el launcher (opcional)

```bash
python main_launcher.py
```

Pulsar "Iniciar" en cualquier módulo. Se espera un fallo en Mac, porque `subprocess.STARTUPINFO` solo existe en Windows.

- **Criterio:** queda documentado el resultado, sea cual sea.
- **Captura:** `17-launcher.png`

### Tarea 18: Apagar el sistema

Detener cada proceso con `Ctrl+C` y ejecutar:

```bash
docker compose down
docker compose ps -a
```

- **Criterio:** este proyecto ya no muestra contenedores. No afecta a `peptidesmx`.
- **Captura:** `18-apagado.png`

### Tarea 19: Redactar el reporte

Armar el reporte con las capturas en orden, indicando para cada paso qué se hizo y qué pasó. Debe indicar hasta qué tarea se llegó, los errores encontrados y cómo se resolvieron. Presentar las causas como análisis propio: no se sabe si algún fallo fue intencional.

- **Criterio:** cada tarea del JSON tiene estado final y el reporte incluye sus capturas.

---

## Diferencias con el README

| README | Este plan | Motivo |
|---|---|---|
| `py -3.12 -m venv venv` | `uv venv --python 3.12 venv` | El comando `py` es de Windows y Python 3.12 está disponible con uv |
| `.\venv\Scripts\Activate.ps1` | `source venv/bin/activate` | Activación en Mac |
| `pip install -r requirements.txt` | `uv pip install -r requirements.txt` | Los entornos de uv no incluyen pip |
| `docker-compose up -d` | `docker compose up -d` | Sintaxis actual de Docker |
| Ajustar credenciales "si es necesario" | Cambiarlas siempre a `admin` | La plantilla no coincide con `docker-compose.yml` |
| Descargar `100.dat` y `100.hea` | Omitido | Ya vienen en `data/raw/` |
| Host `postgres:5432` o `localhost:5432` | Solo `postgres:5432` | Grafana corre dentro de Docker |
| `pip install -r requirements.txt` sin más | Después, `pandas<3` y `mlflow<3` | `requirements.txt` no fija esas versiones y las actuales fallan (Tarea 6) |
| MLflow con `--default-artifact-root ./mlruns` | `docker-compose.override.yml` y `mlflow.db` vacío | El cliente en Mac no puede crear `/mlruns` (Tarea 6) |
| Sin estos pasos | Tareas 1, 12, 18 y 19, y la consulta a `/summary` | Evidencia adicional para el reporte |
| GUI como alternativa a los pasos 3 y 4 | Tarea 17, solo como prueba | Se espera que falle en Mac |
