# MetroFlow

An English-language Shanghai metro ridership dashboard backed by Aliyun RDS PostgreSQL. It includes Overview, Station Rankings, OD Analysis, Network, Releases, and Import & Maintenance.

## Start the application

Open PowerShell in the directory containing `app.py`.

```powershell
python -m pip install -r requirements.txt
$env:METROFLOW_DB_HOST = '<team-rds-host>'
$env:METROFLOW_DB_PORT = '5432'
$env:METROFLOW_DB_NAME = 'metroflow'
$env:METROFLOW_DB_USER = '<assigned-database-account>'
$env:METROFLOW_DB_PASSWORD = [System.Net.NetworkCredential]::new('', (Read-Host 'RDS password' -AsSecureString)).Password
python app.py serve --port 8765
```

Open [MetroFlow](http://127.0.0.1:8765/). The RDS allowlist must include the public egress IP of the machine running Python. Set `METROFLOW_DB_SSLMODE` to the mode supplied by the data owner if it differs from the target default. Application startup checks read access to the existing schema. The team already manages the deployed schema and published data.

`METROFLOW_STATE` is the directory for uploaded source files and defaults to `instance/`. Existing Cloudflare deployment and origin settings can be reused.

## Published and processed versions

The version selector first chooses the newest production release with a label beginning with `[processed] `. The interface removes that prefix from the displayed name and marks the version as containing estimates. An explicit selection is preserved on catalog refresh, and the list's first release is the fallback. The API still accepts `exclude=1` from existing clients.

## Verify

```powershell
python tools/check_rds.py
node tests/test_frontend.mjs
node cloudflare/test.mjs
python -B -m unittest discover -s tests -v
```

`check_rds.py` uses a read-only transaction. The Python integration suite applies the existing PostgreSQL schema and writes fixtures only to an empty local database named `metroflow_test`. Use the team's authorized test environment for interactive write-path acceptance.

See the [API reference](docs/API.md), [PostgreSQL data dictionary](postgres/A/DATA_DICTIONARY.md), and [integration report](docs/INTEGRATION_REPORT.md).

Deployment troubleshooting handoff (2026-12-04, Chinese): [Hangzhou ECS to Hong Kong RDS connection issue](docs/ECS_RDS_CONNECTION_HANDOFF.md). This records the unresolved TCP connection failure, verified evidence, and next checks.
