# PhenoCoater MySQL/MariaDB persistence

This application remains a Python/PySide6 program. The database is optional:
with no valid connection configured, the existing camera, Arduino, NIR,
classification, and grading workflows continue to operate in memory. Database
failures are logged and do not stop sample processing.

## 1. Create the database

1. Start **Apache** and **MySQL** in the XAMPP Control Panel.
2. Open `http://localhost/phpmyadmin`.
3. Select **Import**, choose `database/schema.sql`, then select **Import**.
   The script creates the `phenocoater` database and its tables if they do not
   already exist. It also renames the legacy per-batch `total_value` column to
   `total_price` without erasing its saved prices.

## 2. Configure the application

1. Copy `.env.example` in the project root to `.env`.
2. Set `PHENOCOATER_DB_USER` and `PHENOCOATER_DB_PASSWORD` to a MariaDB account
   that can use the `phenocoater` database. A standard XAMPP installation
   often uses `root` with an empty password; use the values configured on this
   machine. Prefer a dedicated database user for regular use.
3. Keep `.env` private and do not commit it.
4. Install dependencies with `pip install -r requirements.txt`, then launch
   the application normally.

The application reads configuration from its process environment first, then
from `.env` beside `main.py`. Supported values are:

| Variable | Default |
|---|---|
| `PHENOCOATER_DB_HOST` | `127.0.0.1` |
| `PHENOCOATER_DB_PORT` | `3306` |
| `PHENOCOATER_DB_NAME` | Required; `phenocoater` |
| `PHENOCOATER_DB_USER` | Required |
| `PHENOCOATER_DB_PASSWORD` | Empty |

If XAMPP is configured on another port, set `PHENOCOATER_DB_PORT` accordingly.

## Stored records

- `batches`: batch number, state, total/good weight, counts, moisture summary,
  and the final `total_price` for each batch. The Dashboard's TOTAL VALUE is
  the sum of those batch prices for the selected date range.
- `beans`: one unique external bean identifier per batch.
- `camera_classifications`, `nir_results`, and `moisture_results`: the saved
  classification or prediction and the model path used.
- `nir_scans`: each of the three 18-channel AS7265X scans per bean, by
  wavelength.
- `sorting_results`: the decision and whether the command was sent to Arduino.
- `weight_readings`: sampled load-cell readings. Repeated near-identical live
  readings are rate-limited to avoid excessive writes.
- `batch_grades`: final PNS grade, score, measured weight, and ratio.
- `pricing_snapshots`: the price and grade-scoring inputs used for a batch.
- `system_events`: application/system log entries emitted while a database
  connection is available.

Batch numbers are sequential in database creation order. Legacy duplicate or
gapped numbers are normalized when batch history is loaded, and the interface
displays the stored number with four digits.

Camera frames and temporary partial NIR scans are not stored. Sorting status
`SENT` means the command was written to the serial connection; the current
Arduino protocol does not report an independent physical-sort confirmation.

The schema deliberately restricts deletion of batch/sample history through
foreign keys. No existing records are deleted during setup or application use.
Application writes use parameterized SQL, unique keys, and upserts to avoid
duplicate bean/result rows. Batch finalization and associated PNS grade writes
share a transaction. Historical batch deletion is intentionally not exposed.

## Relationships

```mermaid
erDiagram
  batches ||--o{ beans : contains
  batches ||--o{ weight_readings : measures
  batches ||--o| batch_grades : receives
  batches ||--o| pricing_snapshots : uses
  batches ||--o{ system_events : records
  beans ||--o| camera_classifications : classified_by_camera
  beans ||--o{ nir_scans : scanned_in
  beans ||--o| nir_results : classified_by_nir
  beans ||--o| moisture_results : estimates
  beans ||--o| sorting_results : sorted_as
```