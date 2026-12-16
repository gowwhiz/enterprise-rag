# Airflow workflow conventions

## Retries

Standard ingestion tasks retry three times with an initial delay of two minutes and exponential backoff. Schema validation failures stop immediately and require review.

## Backfills

Backfill historical data with a bounded date range and a concurrency limit of two runs. Verify partition counts and checksums before marking the backfill complete.

## Scheduling

Use timezone-aware schedules and specify the business date explicitly. Daily processing uses the logical interval start to select the correct partition.
