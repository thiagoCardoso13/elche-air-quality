FROM apache/airflow:3.4.0-python3.12

COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /tmp/requirements.txt

# Owned by the airflow user, so the named volume mounted here is writable.
RUN mkdir -p /opt/airflow/data

# dbt lives in its own virtual environment so its dependencies cannot clash with Airflow's.
COPY requirements-dbt.txt /tmp/requirements-dbt.txt
RUN python -m venv /opt/airflow/dbt-venv \
    && /opt/airflow/dbt-venv/bin/pip install --no-cache-dir -r /tmp/requirements-dbt.txt
