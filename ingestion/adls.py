from pathlib import Path

from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient


def upload_to_adls(account: str, container: str, filename: str | Path, blob_path: str) -> str:
    service = BlobServiceClient(
        account_url=f"https://{account}.blob.core.windows.net",
        credential=DefaultAzureCredential(),
    )
    blob = service.get_blob_client(container=container, blob=blob_path)
    with open(filename, "rb") as f:
        blob.upload_blob(f, overwrite=True)
    return f"abfss://{container}@{account}.dfs.core.windows.net/{blob_path}"
