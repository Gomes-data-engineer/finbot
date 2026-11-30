# Airflow 3 image for running the FinBot DAG locally.
# The data platform gets its OWN virtualenv: Airflow and dbt pin different versions of
# shared libraries, and installing both into one environment is a classic source of breakage.
FROM apache/airflow:3.3.2-python3.12

COPY requirements.txt /tmp/finbot-requirements.txt
RUN python -m venv /home/airflow/finbot-venv \
 && /home/airflow/finbot-venv/bin/pip install --no-cache-dir -r /tmp/finbot-requirements.txt

ENV FINBOT_HOME=/opt/finbot/data-platform \
    FINBOT_PYTHON=/home/airflow/finbot-venv/bin/python \
    FINBOT_DBT=/home/airflow/finbot-venv/bin/dbt \
    AIRFLOW__CORE__DAGS_FOLDER=/opt/finbot/data-platform/airflow/dags \
    AIRFLOW__CORE__LOAD_EXAMPLES=false
