# NYC Taxi & Weather Analytics Pipeline — Azure

![CI](https://github.com/AndriiKorotkov-ml/nyc-weather-taxi-pipeline-azure/actions/workflows/ci.yml/badge.svg)

An end-to-end batch data engineering project combining NYC yellow taxi trips with hourly weather data, running on Microsoft Azure.

The pipeline downloads and validates monthly source data, stores raw files in Azure Data Lake Storage Gen2, loads Bronze tables in Azure Databricks (Unity Catalog), and transforms data with dbt into Silver and Gold layers.

Apache Airflow runs on an Azure virtual machine and orchestrates the workflow. All infrastructure is managed with Terraform.

This repository is a migration of the original AWS version ([nyc-taxi-weather-pipeline](https://github.com/AndriiKorotkov-ml/nyc-taxi-weather-pipeline)). The pipeline logic, data model and dbt project are unchanged; only the cloud layer was replaced. See [Migration from AWS](#migration-from-aws).

## Architecture

```mermaid
flowchart TD
    TLC["NYC TLC<br/>Monthly taxi Parquet"]
    WEATHER["Open-Meteo Archive API<br/>Hourly NYC weather"]

    AIRFLOW["Apache Airflow on Azure VM<br/>Docker Compose / CeleryExecutor"]
    INGEST["Python ingestion<br/>Download and validation"]
    ADLS["ADLS Gen2<br/>Raw taxi and weather files"]

    BRONZE["Databricks Bronze<br/>SQL COPY INTO"]
    SILVER["dbt Silver<br/>Cleaning and standardization"]
    GOLD["dbt Gold<br/>Enriched OBT and star schema"]
    MARTS["Analytical marts"]

    AIRFLOW --> INGEST
    TLC --> INGEST
    WEATHER --> INGEST
    INGEST -- "managed identity" --> ADLS
    ADLS -- "Unity Catalog<br/>access connector" --> BRONZE
    BRONZE --> SILVER
    SILVER --> GOLD
    GOLD --> MARTS
    AIRFLOW -. "Triggers and monitors<br/>(Jobs API)" .-> BRONZE
```

No storage keys or cloud credentials are stored anywhere: the VM and Databricks each reach the data lake through their own managed identity with an Azure RBAC role.

## Project Goals

- Build a monthly cloud data pipeline with parameterized ingestion.
- Combine taxi trips with hourly weather observations.
- Separate raw ingestion, data cleaning, dimensional modeling, and reporting.
- Validate data before and after transformation.
- Support repeatable processing of an already loaded month.
- Manage the Azure infrastructure as code with keyless, least-privilege access.

## Technology Stack

| Component | Technology |
|---|---|
| Source ingestion | Python, Requests, pandas, PyArrow |
| Azure integration | `azure-storage-blob`, `azure-identity` (`DefaultAzureCredential`) |
| Raw storage | Azure Data Lake Storage Gen2 (hierarchical namespace) |
| Orchestration | Apache Airflow 3.3.2 |
| Airflow deployment | Docker Compose on an Azure Linux VM |
| Airflow execution | CeleryExecutor, Redis, PostgreSQL |
| Data platform | Azure Databricks (Premium), Unity Catalog, Delta Lake, serverless SQL warehouse |
| Transformations | dbt Core with the Databricks adapter |
| Infrastructure as Code | Terraform (`azurerm` provider), Azure Blob remote state |
| CI | GitHub Actions: ruff, pytest, `terraform fmt` / `validate` |
| Local dependency management | uv |

Transformations are implemented in SQL.

## Data Sources

### NYC Yellow Taxi Trips

Monthly Parquet files published by the NYC Taxi and Limousine Commission.

Source:

https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page

The ingestion process constructs a download URL from the requested year and month.

### Historical Weather

Hourly weather data retrieved from the Open-Meteo Historical Weather API.

Source:

https://open-meteo.com/en/docs/historical-weather-api

Configuration:

- Location: New York City
- Latitude: `40.7128`
- Longitude: `-74.0060`
- Time zone: `America/New_York`
- Variables:
  - `temperature_2m`
  - `precipitation`
  - `weather_code`

Weather observations represent the configured NYC location, not separate measurements for every taxi zone.

## Repository Structure

```text
.
├── airflow/
│   ├── .env.example
│   ├── Dockerfile
│   ├── docker-compose.yaml
│   ├── requirements.txt
│   └── dags/
│       └── nyc_taxi_weather_ingestion.py
├── ingestion/
│   ├── config.py
│   ├── adls.py
│   ├── run_ingestion.py
│   ├── ingest_yellow_NYC_to_adls.py
│   ├── ingest_hourly_weather_adls.py
│   ├── validate_fetched_data.py
│   └── databricks/
│       ├── bronze/
│       │   ├── 01_create_bronze_schema.sql
│       │   ├── 02_load_bronze_yellow_taxi.sql
│       │   └── 03_load_bronze_weather.sql
│       └── jobs/
│           └── nyc_taxi_weather_pipeline.json
├── nyc_taxi_weather_pipeline/
│   ├── dbt_project.yml
│   ├── packages.yml
│   ├── macros/
│   ├── models/
│   │   ├── source/
│   │   ├── silver/
│   │   └── gold/
│   │       └── marts/
│   ├── seeds/
│   └── tests/
├── terraform/
│   ├── backend.tf
│   ├── providers.tf
│   ├── variables.tf
│   ├── storage.tf
│   ├── network.tf
│   ├── vm.tf
│   ├── databricks.tf
│   └── outputs.tf
├── tests/
├── docs/
│   └── data_problems.txt
├── pyproject.toml
├── uv.lock
└── README.md
```

## Storage Layout

One storage account (`andriinyctaxilake`, ADLS Gen2) with one container, `lake`:

```text
abfss://lake@<account>.dfs.core.windows.net/
├── bronze/      raw files written by the Python ingestion
│   ├── taxi/yellow/year=YYYY/month=MM/yellow_tripdata_YYYY-MM.parquet
│   └── weather/location=nyc/start_date=YYYY-MM-DD/end_date=YYYY-MM-DD/response.json
└── managed/     Delta files of Unity Catalog managed tables (catalog managed location)
```

The paths under `bronze/` are identical to the original S3 layout, so the Bronze SQL only changed its root URL.

Terraform state lives in a separate storage account (see [Remote State](#remote-state)), never in the data lake.

## Data Layers

### Bronze

Databricks SQL scripts load raw ADLS files into Bronze tables using `COPY INTO`. `COPY INTO` tracks already loaded files, so re-running a month does not duplicate rows.

The scripts are stored in:

```text
ingestion/databricks/bronze/
```

Unity Catalog reads the lake through an external location backed by a storage credential (see [Databricks and Unity Catalog](#databricks-and-unity-catalog)).

### Silver

Silver models clean and standardize source records:

- `silver_yellow_taxi`
- `silver_weather_hourly`

The project includes handling and validation for issues such as:

- Missing taxi attributes.
- Pickup timestamps outside the intended source period.
- Negative and zero monetary values.
- Weather fields and weather-code validity.

The exact transformation rules are defined in the SQL models.

### Gold

The Gold layer contains an enriched taxi-weather OBT and a dimensional model.

| Model | Purpose |
|---|---|
| `gold_obt_taxi_weather` | Taxi records enriched with weather and derived attributes |
| `gold_fact_yellow_taxi_trips` | Trip-level fact table |
| `gold_dim_calendar` | Calendar attributes |
| `gold_dim_payment_type` | Payment-code reference data |
| `gold_dim_taxi_zone_lookup` | Taxi-zone reference data |
| `gold_dim_vendor` | Vendor reference data |
| `gold_dim_weather_code` | Weather-code reference data |

The fact table represents one row per modeled taxi trip.

### Analytical Marts

| Model | Analytical area |
|---|---|
| `mart_daily_revenue` | Daily trip and revenue metrics |
| `mart_hourly_demand` | Hourly trip activity |
| `mart_trips_by_weather` | Trip metrics grouped by weather |
| `mart_zone_conditions_revenue` | Zone, conditions, and revenue analysis |

## Airflow Orchestration

DAG ID:

```text
nyc_taxi_weather_ingestion_dag
```

Task dependencies:

```mermaid
flowchart LR
    PERIOD["prepare_period"]
    TAXI["ingest_taxi_to_adls"]
    WEATHER["ingest_weather_to_adls"]
    JOB["run_databricks_job"]

    PERIOD --> TAXI
    PERIOD --> WEATHER
    TAXI --> JOB
    WEATHER --> JOB
```

### Execution Behavior

- Taxi and weather ingestion run in parallel.
- Downloaded files are validated before upload.
- Uploads use `overwrite=True`, so re-running a month replaces the raw files instead of failing.
- Airflow ingestion uses temporary directories.
- Databricks starts only after both ingestion tasks succeed.
- Airflow passes `year` and `month` to the Databricks job and waits for it to finish.
- Only one DAG run is active at a time.

### Schedule and Data Lag

Schedule:

```text
0 6 5 * *
```

The DAG is scheduled for the fifth day of each month at `06:00 UTC`.

Automatic period selection applies a two-calendar-month lag. This is the project's ingestion policy to allow time for monthly taxi data availability.

Example:

```text
Scheduled execution: November 5, 2026
Target data month:   September 2026
```

### Manual Runs

Provide both parameters:

```json
{
  "year": 2026,
  "month": 8
}
```

Alternatively, leave both unset to use automatic period selection.

The DAG rejects:

- A year without a month, or a month without a year.
- Months newer than the allowed two-calendar-month lag.

## Databricks and Unity Catalog

### Workspace and Access

The workspace (`dbw-nyc-taxi-weather`, Premium SKU) and the Unity Catalog **access connector** (a system-assigned managed identity) are created by Terraform. Unity Catalog was enabled automatically for the new workspace.

The access connector has two roles on the data lake:

| Role | Scope | Why |
|---|---|---|
| `Storage Blob Data Contributor` | container `lake` | read and write data |
| `Storage Blob Delegator` | storage account | serverless compute reads through user-delegation SAS, and the delegation key can only be granted at account level |

The Unity Catalog objects are created once in the workspace:

```sql
-- Storage credential `nyc_lake_cred`: created in Catalog Explorer
-- (type Azure Managed Identity, access connector ID from `terraform output`).

CREATE EXTERNAL LOCATION IF NOT EXISTS nyc_lake
URL 'abfss://lake@<account>.dfs.core.windows.net/'
WITH (STORAGE CREDENTIAL nyc_lake_cred);

CREATE CATALOG IF NOT EXISTS nyc_taxi_weather_project
MANAGED LOCATION 'abfss://lake@<account>.dfs.core.windows.net/managed/';
```

### Job

The Databricks job definition is stored as a Databricks Asset Bundle resource:

```text
ingestion/databricks/jobs/nyc_taxi_weather_pipeline.json
```

```text
create_bronze_schema
    → create_bronze_weather + create_bronze_yellow_taxi   (SQL files from Git)
    → dbt_create_silver_layer                             (deps, seed, run, test)
    → dbt_create_gold_layer                               (deps, run, test)
```

- SQL and dbt tasks read their code from this GitHub repository (`git_source`, branch `main`), so changes must be pushed before a run.
- All tasks run on a **serverless SQL warehouse**, so Databricks compute does not consume the subscription's VM vCPU quota.
- Job parameters: `year`, `month`.

## Data Quality

### Ingestion Validation

The ingestion code validates taxi and weather files before uploading them to ADLS.

Taxi validation receives a required-column set including timestamps, locations, distances, payment information, and fare components.

Weather validation receives the requested date range and required hourly variables.

### dbt Tests

The project includes:

- Required-field checks.
- Unique-key checks.
- Accepted-value checks.
- Fact-to-dimension relationship checks.
- Non-negative-value checks.
- Calendar range checks.
- Custom monetary and trip-duration checks.
- A Silver-to-Gold OBT row-count reconciliation.

Custom tests include:

```text
gold_rows_count_validation.sql
total_amount_validation.sql
trip_duration_validation.sql
```

The row-count reconciliation verifies that enriching Silver taxi records does not change the total number of rows in the Gold OBT.

### Source Issues and Warnings

Source data can contain missing fields, out-of-period timestamps, and non-positive monetary values.

Payment code `5` is represented as `Unknown` in the project's payment-type handling.

`total_amount_validation` is configured as a warning. For January 2025 it flags 29,272 of 3,475,226 trips (about 0.8%) whose components do not add up to `total_amount`. Its business interpretation remains a documented follow-up.

## Dashboard

A Databricks AI/BI dashboard on revenue and trip activity was built in the original AWS workspace. It has not been recreated in the Azure workspace yet; the marts it reads from are available.

![Revenue and trips dashboard (AWS version)](docs/images/revenue-trips-dashboard.png)

## Local Setup

### Prerequisites

- Python 3.12 or later.
- uv.
- Azure CLI, logged in with `az login`.
- An Azure subscription with the infrastructure from `terraform/` deployed.
- Docker Engine and Docker Compose for the Airflow deployment.

### Install Dependencies

From the repository root:

```bash
uv sync
```

### Configure Local Ingestion

Create a root `.env` file using `.env.example`:

```dotenv
AZURE_STORAGE_ACCOUNT=your-storage-account
AZURE_STORAGE_CONTAINER=lake
DATA_DIR=data
```

There are no keys in this file. `DefaultAzureCredential` uses your `az login` session locally and the VM's managed identity in Airflow. Your user needs `Storage Blob Data Contributor` on the `lake` container (granted by Terraform to whoever runs it).

`AZURE_STORAGE_ACCOUNT` is required by the configuration module even when running a local download without upload.

### Download and Validate a Month

```bash
uv run python -m ingestion.run_ingestion --year 2026 --month 8
```

### Download, Validate, and Upload to ADLS

```bash
uv run python -m ingestion.run_ingestion --year 2026 --month 8 --upload
```

After a successful upload, local source files are removed unless `--keep-local` is provided.

## Airflow Setup

### Configuration

On the VM, from the repository root:

```bash
cd airflow
cp .env.example .env
chmod 600 .env
```

Set the required configuration before starting the containers:

- Airflow Fernet key and API JWT secret.
- Initial administrator credentials.
- `AZURE_STORAGE_ACCOUNT` and `AZURE_STORAGE_CONTAINER`.
- `DATABRICKS_JOB_ID`.
- `AIRFLOW_CONN_DATABRICKS_DEFAULT`, for example `{"conn_type": "databricks", "host": "https://<workspace>.azuredatabricks.net", "password": "<PAT>"}`. The personal access token needs the `jobs` scope.
- `AIRFLOW_UID` (output of `id -u`).

Azure Storage access uses the VM's system-assigned managed identity, so no Azure credentials are configured.

Environment values are read when containers are created. After editing `.env`, recreate them with `docker compose up -d --force-recreate`.

### Build and Start

```bash
docker compose build
docker compose up -d
docker compose ps
```

`airflow-init` runs the database migration and creates the admin user, then exits with code 0.

### Access the UI

The Airflow API server is bound to `127.0.0.1:8080` on the VM, and the network security group allows only SSH. Open an SSH tunnel from your machine:

```bash
ssh -i ~/.ssh/<key> -N -L 8080:localhost:8080 azureuser@<vm-public-ip>
```

Then browse to `http://localhost:8080`.

### Inspect Logs

```bash
docker compose logs --tail=100 airflow-scheduler airflow-worker
```

### Metadata Persistence

PostgreSQL stores Airflow metadata in a named Docker volume on the VM disk. It survives container restarts and VM deallocation, but it is not a backup strategy.

## Infrastructure as Code

All Azure resources for the pipeline are managed with Terraform (`azurerm ~> 4.0`) in `terraform/`. Region: `norwayeast`.

### Managed Resources

| File | Resources |
|---|---|
| `storage.tf` | Resource group, ADLS Gen2 storage account (HNS, LRS, TLS 1.2, no public blob access), container `lake` |
| `network.tf` | VNet, subnet, NSG allowing SSH only from `var.my_ip`, NSG-subnet association, static Standard public IP |
| `vm.tf` | NIC, Ubuntu 24.04 VM (`Standard_B2as_v2`, SSH key only) with system-assigned identity; role assignments for the VM and the Terraform user on the `lake` container |
| `databricks.tf` | Databricks workspace (Premium), Unity Catalog access connector, its roles on the lake |

Design notes:

- Every consumer of the data lake has its own identity and its own role assignment: the VM, the Databricks access connector, and the developer. There are no shared keys.
- Data access roles are scoped to the `lake` container. Azure RBAC cannot scope to a path prefix the way the original S3 policy did.
- The SSH public key path is a variable (`ssh_public_key_path`), so CI can run `terraform validate` without a local key.
- A `moved` block renames a role assignment without recreating it.

### Remote State

State is stored in a separate storage account (`andriinyctfstate`, resource group `rg-nyc-tfstate`), container `tfstate`, accessed with Entra ID (`use_azuread_auth = true`). Azure Blob leases provide state locking, and data is encrypted at rest by default.

The state storage is created outside this configuration with the Azure CLI, because Terraform needs it before it can store any state.

### Usage

Requirements: Terraform 1.10 or later, Azure CLI logged in, and `Storage Blob Data Contributor` on the state storage account.

Create `terraform/terraform.tfvars` (ignored by Git):

```hcl
my_ip = "203.0.113.10/32"
```

Then, from `terraform/`:

```bash
export ARM_SUBSCRIPTION_ID=$(az account show --query id -o tsv)
terraform init
terraform plan -out=tfplan
terraform apply tfplan
terraform output
```

The public IP is static, so the SSH command from `terraform output -raw ssh_command` stays valid after the VM is deallocated and started again.

## dbt Development

The dbt project is located in:

```text
nyc_taxi_weather_pipeline/
```

For local execution, configure a dbt profile named `nyc_taxi_weather_pipeline` in `~/.dbt/profiles.yml`. Do not commit it:

```yaml
nyc_taxi_weather_pipeline:
  outputs:
    azure:
      type: databricks
      host: <workspace>.azuredatabricks.net
      http_path: /sql/1.0/warehouses/<warehouse-id>
      token: <personal access token with the sql scope>
      catalog: nyc_taxi_weather_project
      schema: dbt_dev
      threads: 4
  target: azure
```

Example commands:

```bash
cd nyc_taxi_weather_pipeline

uv run dbt deps
uv run dbt debug
uv run dbt build
```

Project defaults materialize Silver and Gold models as tables in the `silver` and `gold` schemas.

## Verified Scenarios

Verified on Azure:

- Ingestion of January 2025 from a laptop into ADLS (`az login` credential).
- Bronze `COPY INTO`: 3,475,226 taxi rows for January 2025; re-running loads no duplicates.
- `dbt build` on the serverless warehouse: 89 nodes, 0 errors, 0 skipped, 1 expected warning.
- Manual Databricks job run: all five tasks succeeded.
- Full Airflow DAG run on the VM with automatic period selection (September 2026): ingestion through the VM's managed identity from inside Docker, then the Databricks job through the Jobs API.

Verified earlier on AWS (original version): VM reboot with automatic container restart, preserved Airflow history, dashboard refresh.

![Successful Airflow run (AWS version)](docs/images/airflow-dag-success.png)

![Successful Databricks job (AWS version)](docs/images/databricks-job-success.png)

## Migration from AWS

The migration kept the pipeline design and replaced only the cloud layer.

| Concern | AWS (original) | Azure (this repository) |
|---|---|---|
| Raw storage | S3 bucket | ADLS Gen2 container (HNS enabled) |
| Path scheme | `s3://bucket/...` | `abfss://lake@account.dfs.core.windows.net/...` |
| Python SDK | boto3 | `azure-storage-blob` + `azure-identity` |
| VM access to data | IAM role + instance profile, prefix-level policy | system-assigned managed identity + RBAC role on the container |
| Databricks access to data | IAM role for the UC storage credential | access connector (managed identity) + `Blob Data Contributor` and `Blob Delegator` |
| Compute host | EC2 | Azure Linux VM |
| Firewall | Security group | Network security group |
| Fixed public IP | none (changed on stop/start) | static Standard public IP |
| Terraform | `aws` provider, S3 state with lock file | `azurerm` provider, Azure Blob state with lease locking |

Issues found during the migration:

- **Subscription limits.** Azure for Students allows only five regions and 6 vCPUs per region. In `germanywestcentral` the VM sizes were `NotAvailableForSubscription`, so all resources moved to `norwayeast`, the only allowed region with both suitable VM sizes and Azure Databricks. The Databricks `trial` SKU is not allowed on this subscription type, so the workspace uses `premium`.
- **Eventual consistency.** Recreating a resource group with the same name in a new region produced about 15 minutes of 404 responses from Azure Resource Manager. The fix was `terraform import` for a resource that dropped out of state, and `terraform untaint` instead of destroying.
- **Replacement blind spot.** A subnet referencing its VNet by name was not planned for replacement when the VNet moved regions; `-replace` was required.
- **Unity Catalog on serverless** needs `Storage Blob Delegator` at account level in addition to the container-level data role.
- **Strict ANSI typing.** A dbt `accepted_values` test on a boolean column compared it to quoted strings (`'true'`, `'false'`), and the serverless SQL warehouse rejected the boolean-to-string comparison. The fix was `quote: false`, so the values are compared as booleans; the same fix went into the AWS version.
- **Token scopes.** Databricks personal access tokens are scoped: dbt needs `sql`, and Airflow needs `jobs`.
- **Silent tests.** Two dbt YAML entries named models that did not exist (`silver_yellow_trips`, `gold_weather_code`), so 15 column tests never ran, in the AWS version too. After renaming them to the real models, all tests pass.

## Security and Deployment Notes

- No cloud keys in code or configuration. The VM, Databricks and the developer each use their own Entra ID identity with RBAC.
- Data roles are scoped to the `lake` container. The account-level role for Databricks is `Storage Blob Delegator` only, which grants no data access by itself.
- The storage account blocks public blob access and requires TLS 1.2. Data is encrypted at rest by default.
- Airflow is reached only through an SSH tunnel; the NSG allows SSH from a single IP, and only key authentication is enabled.
- Databricks tokens are separate per consumer (local dbt, Airflow) and limited by scope and lifetime.
- Terraform state is stored remotely and never committed.
- The Docker Compose deployment is a single-host portfolio environment, not a highly available production platform.
- Private keys, tokens, `.env` files, `terraform.tfvars` and local datasets must remain outside version control.

## Limitations

- Weather data comes from one configured NYC location.
- Weather comparisons describe associations, not causal effects.
- The environment does not provide high availability.
- Terraform manages the infrastructure, but not the application deployment on the VM (Docker, Airflow configuration) or the Unity Catalog objects (storage credential, external location, catalog).
- The dashboard has not been recreated in the Azure workspace.
- The monetary validation warning requires further investigation.

## Future Improvements

- Manage Unity Catalog objects and the job with the Databricks Terraform provider or Databricks Asset Bundles.
- Automate application deployment on the VM (cloud-init or Ansible).
- Use a Databricks service principal with OAuth for Airflow instead of a personal access token.
- Store Airflow secrets in Azure Key Vault.
- Migrate the remaining dbt tests to the `arguments:` syntax (deprecation warnings).
- Recreate the dashboard and add alerting and a metadata backup strategy.

## Author

Andrii Korotkov
