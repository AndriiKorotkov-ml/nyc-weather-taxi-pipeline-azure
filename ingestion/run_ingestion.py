import argparse
from calendar import monthrange
from datetime import date
from pathlib import Path

from ingestion import config
from ingestion.adls import upload_to_adls
from ingestion.ingest_hourly_weather_adls import (
    build_local_path,
    build_weather_blob_path,
    build_weather_param,
    fetch_to_local_weather,
)
from ingestion.ingest_yellow_NYC_to_adls import (
    build_dest_url,
    build_taxi_blob_path,
    build_taxi_url,
    download_taxi_month,
)
from ingestion.validate_fetched_data import (
    validate_json_weather_file,
    validate_taxi_file,
)


def main(
    year: int,
    month: int,
    upload: bool = False,
    account: str | None = None,
    container: str | None = None,
    keep_local: bool = False,
) -> None:
    if not 1 <= month <= 12:
        raise ValueError("Month must be between 1 and 12")
    if upload and not (container and account):
        raise ValueError("Storage Account and Container are required when upload=True")

    last_day = monthrange(year, month)[1]
    start_date = date(year, month, 1).isoformat()
    end_date = date(year, month, last_day).isoformat()
    print(f"Starting ingestion: {year}-{month:02d} ({start_date} -> {end_date})")

    taxi_url = build_taxi_url(url=config.TAXI_URL_TEMPLATE, year=year, month=month)
    taxi_path = build_dest_url(path=config.YELLOW_TAXI_LOCAL_PATH_TEMPLATE, year=year, month=month)
    print(f"Downloading taxi: {taxi_url}")
    download_taxi_month(url=taxi_url, dest_path=taxi_path)
    rows = validate_taxi_file(Path(taxi_path), config.REQUIRED_TAXI_COLUMNS)
    print(f"Taxi OK: {rows} rows -> {taxi_path}")

    weather_params = build_weather_param(
        start_date=start_date,
        end_date=end_date,
        latitude=config.WEATHER_LATITUDE,
        longitude=config.WEATHER_LONGITUDE,
        timezone=config.WEATHER_TIMEZONE,
        hourly_variables=config.WEATHER_HOURLY_VARIABLES,
    )
    weather_path = build_local_path(
        local_path=config.WEATHER_LOCAL_PATH,
        start_date=start_date,
        end_date=end_date,
    )
    print("Downloading weather")
    fetch_to_local_weather(
        url=config.WEATHER_API_URL, params=weather_params, dest_path=weather_path
    )
    records = validate_json_weather_file(
        weather_path, config.WEATHER_HOURLY_VARIABLES, start_date, end_date
    )
    print(f"Weather OK: {records} hourly records -> {weather_path}")

    if upload:
        taxi_blob = build_taxi_blob_path(
            path=config.YELLOW_TAXI_BLOB_FILE_PATH_TEMPLATE, year=year, month=month
        )
        weather_blob = build_weather_blob_path(
            path=config.WEATHER_BLOB_FILE_PATH_TEMPLATE,
            start_date=start_date,
            end_date=end_date,
        )
        taxi_uri = upload_to_adls(
            account=account, container=container, filename=taxi_path, blob_path=taxi_blob
        )
        print(f"Taxi uploaded: {taxi_uri}")
        weather_uri = upload_to_adls(
            account=account, container=container, filename=weather_path, blob_path=weather_blob
        )
        print(f"Weather uploaded: {weather_uri}")
        if not keep_local:
            Path(taxi_path).unlink(missing_ok=True)
            Path(weather_path).unlink(missing_ok=True)
    print("Ingestion completed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Download NYC taxi + weather for a month")
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--month", type=int, required=True)
    parser.add_argument("--upload", action="store_true")
    parser.add_argument("--keep-local", action="store_true")
    args = parser.parse_args()
    main(
        year=args.year,
        month=args.month,
        upload=args.upload,
        account=config.AZURE_STORAGE_ACCOUNT,
        container=config.AZURE_STORAGE_CONTAINER,
        keep_local=args.keep_local,
    )
