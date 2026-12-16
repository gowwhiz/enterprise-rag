# Operational telemetry retention

## Logs

Application logs remain searchable for 30 days. Redacted archives are retained for 180 days. Exclude customer identifiers from log messages.

## Traces

Distributed traces are stored for 14 days. Capture all error traces and sample 5% of successful requests.

## Metrics

Retain high-resolution service metrics for 90 days. Hourly summaries remain available for 13 months.
