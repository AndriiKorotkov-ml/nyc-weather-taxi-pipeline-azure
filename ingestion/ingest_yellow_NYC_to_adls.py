from pathlib import Path

import requests


def build_dest_url(path: Path, year: int, month: int) -> str:
    dest_path = Path(str(path).format(year=year, month=month))
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    return str(dest_path)


def build_taxi_url(url: str, year: int, month: int) -> str:
    return url.format(year=year, month=month)


def build_taxi_blob_path(path: str, year: int, month: int) -> str:
    return path.format(year=year, month=month)


def download_taxi_month(url: str, dest_path: str) -> None:
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        with open(dest_path, "wb") as f:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                f.write(chunk)
