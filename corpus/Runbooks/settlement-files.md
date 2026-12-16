# Missing settlement files

## Daily intake

The settlement workflow expects four files in the S3 landing prefix by 11:00 a.m. Eastern every business day. The manifest lists accounts, transfers, adjustments and balances. An absent object triggers SET-104 after a ten-minute grace period.

## Missing file recovery

When a settlement file is missing, compare the S3 prefix against the dated manifest and check the vendor delivery log. Ask Data Exchange to resend only the missing object. Once all four checksums match, clear the failed Airflow sensor and resume the original run.

## Duplicate protection

Never start a second settlement run for the same business date. The loader uses business date and object checksum as its idempotency key. Quarantine mismatched duplicates and notify the data platform lead.
