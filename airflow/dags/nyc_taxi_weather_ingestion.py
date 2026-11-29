import logging
import os
from calendar import monthrange
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from airflow.providers.databricks.operators.databricks import (
    DatabricksRunNowOperator,
)
from airflow.sdk import Param, dag, get_current_context, task
from airflow.timetables.trigger import CronTriggerTimetable

logger = logging.getLogger(__name__)


@dag(
    dag_id="nyc_taxi_weather_ingestion_dag",
    description="Ingest monthly NYC taxi and weather data into ADLS",
    start_date=datetime(2024, 1, 1, tzinfo=UTC),
    schedule=CronTriggerTimetable(
        "0 6 5 * *",
        timezone="UTC",
    ),
    catchup=False,
    is_paused_upon_creation=True,
    max_active_runs=1,
    default_args={
        "retries": 2,
        "retry_delay": timedelta(minutes=2),
    },
    params={
        "year": Param(
            default=None,
            type=["null", "integer"],
            minimum=2009,
            description="Optional year override; provide together with month",
        ),
        "month": Param(
            default=None,
            type=["null", "integer"],
            minimum=1,
            maximum=12,
            description="Optional month override; provide together with year",
        ),
    },
    tags=["nyc", "taxi", "weather", "adls"],
)
def nyc_taxi_weather_ingestion_dag():
    @task
    def prepare_period() -> dict:
        context = get_current_context()
        params = context["params"]
        dag_run = context["dag_run"]
        year = params.get("year")
        month = params.get("month")
        if (year is None) != (month is None):
            raise ValueError("Provide both year and month, or leave both empty")
        run_start = dag_run.start_date
        if run_start is None:
            raise ValueError("DAG run has no start_date")
        run_start = run_start.astimezone(UTC)

        if dag_run.run_type == "scheduled":
            reference_date = context.get("data_interval_end")
            if reference_date is None:
                raise ValueError("Scheduled DAG has no data_interval_end")
            reference_date = reference_date.astimezone(UTC)
        else:
            reference_date = run_start
        target_month_index = reference_date.year * 12 + reference_date.month - 2 - 1
        auto_year, auto_month_zero_based = divmod(target_month_index, 12)
        auto_month = auto_month_zero_based + 1
        if year is None:
            year = auto_year
            month = auto_month
            selection = "automatic"
        else:
            selection = "manual override"
        latest_month_index = run_start.year * 12 + run_start.month - 2 - 1
        latest_year, latest_month_zero_based = divmod(latest_month_index, 12)
        latest_month = latest_month_zero_based + 1
        if (year, month) > (latest_year, latest_month):
            raise ValueError(
                "A two-calendar-month lag is required. "
                f"Latest allowed data month: {latest_year}-{latest_month:02d}. "
                f"Requested: {year}-{month:02d}"
            )
        last_day = monthrange(year, month)[1]
        period = {
            "year": year,
            "month": month,
            "start_date": date(year, month, 1).isoformat(),
            "end_date": date(year, month, last_day).isoformat(),
        }
        logger.info(
            "Ingestion period: %s; selection: %s; "
            "reference date: %s; latest allowed month: %s-%02d",
            period,
            selection,
            reference_date.isoformat(),
            latest_year,
            latest_month,
        )
        return period

    @task
    def ingest_taxi_to_adls(period: dict) -> dict:
        from ingestion import config
        from ingestion.adls import upload_to_adls
        from ingestion.ingest_yellow_NYC_to_adls import (
            build_taxi_blob_path,
            build_taxi_url,
            download_taxi_month,
        )
        from ingestion.validate_fetched_data import validate_taxi_file

        year = period["year"]
        month = period["month"]
        account = config.AZURE_STORAGE_ACCOUNT
        container = config.AZURE_STORAGE_CONTAINER

        url = build_taxi_url(
            url=config.TAXI_URL_TEMPLATE,
            year=year,
            month=month,
        )
        blob_path = build_taxi_blob_path(
            path=config.YELLOW_TAXI_BLOB_FILE_PATH_TEMPLATE,
            year=year,
            month=month,
        )
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(
            prefix=f"taxi-{year}-{month:02d}-", dir=str(config.DATA_DIR)
        ) as temp_dir:
            local_path = Path(temp_dir) / f"yellow_tripdata_{year}-{month:02d}.parquet"
            logger.info("Downloading taxi data: %s", url)
            download_taxi_month(url=url, dest_path=str(local_path))
            row_number = validate_taxi_file(
                file_path=local_path,
                required_columns=config.REQUIRED_TAXI_COLUMNS,
            )
            logger.info("Taxi validation passed: %s rows", row_number)
            taxi_uri = upload_to_adls(
                account=account, container=container, filename=local_path, blob_path=blob_path
            )
            logger.info("Taxi uploaded %s", taxi_uri)
        return {"blob_uri": taxi_uri, "rows": row_number}

    @task
    def ingest_weather_to_adls(period: dict) -> dict:
        from ingestion import config
        from ingestion.adls import upload_to_adls
        from ingestion.ingest_hourly_weather_adls import (
            build_local_path,
            build_weather_blob_path,
            build_weather_param,
            fetch_to_local_weather,
        )
        from ingestion.validate_fetched_data import (
            validate_json_weather_file,
        )

        start_date = period["start_date"]
        end_date = period["end_date"]
        account = config.AZURE_STORAGE_ACCOUNT
        container = config.AZURE_STORAGE_CONTAINER

        params = build_weather_param(
            start_date=start_date,
            end_date=end_date,
            latitude=config.WEATHER_LATITUDE,
            longitude=config.WEATHER_LONGITUDE,
            timezone=config.WEATHER_TIMEZONE,
            hourly_variables=config.WEATHER_HOURLY_VARIABLES,
        )
        blob_path = build_weather_blob_path(
            path=config.WEATHER_BLOB_FILE_PATH_TEMPLATE,
            start_date=start_date,
            end_date=end_date,
        )
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)

        with TemporaryDirectory(prefix="weather-", dir=str(config.DATA_DIR)) as temp_dir:
            local_path = build_local_path(
                local_path=Path(temp_dir),
                start_date=start_date,
                end_date=end_date,
            )
            logger.info("Downloading weather: %s to %s", start_date, end_date)

            fetch_to_local_weather(
                url=config.WEATHER_API_URL,
                params=params,
                dest_path=local_path,
            )
            records = validate_json_weather_file(
                file_path=local_path,
                required_variables=config.WEATHER_HOURLY_VARIABLES,
                start_date=start_date,
                end_date=end_date,
            )
            logger.info("Weather vaildation passed: %s hourly records", records)

            weather_uri = upload_to_adls(
                account=account, container=container, filename=local_path, blob_path=blob_path
            )
            logger.info("Weather uploaded: %s", weather_uri)
        return {"blob_uri": weather_uri, "records": records}

    period = prepare_period()

    taxi_result = ingest_taxi_to_adls(period)
    weather_result = ingest_weather_to_adls(period)

    run_databricks_job = DatabricksRunNowOperator(
        task_id="run_databricks_job",
        databricks_conn_id="databricks_default",
        job_id=int(os.environ["DATABRICKS_JOB_ID"]),
        job_parameters={
            "year": ("{{ ti.xcom_pull(task_ids='prepare_period')['year'] | string }}"),
            "month": ("{{ '%02d' | format(ti.xcom_pull(task_ids='prepare_period')['month']) }}"),
        },
        wait_for_termination=True,
        polling_period_seconds=30,
        retries=0,
    )

    [taxi_result, weather_result] >> run_databricks_job


nyc_taxi_weather_ingestion_dag()
