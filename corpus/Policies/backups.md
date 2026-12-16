# Backup and restore policy

## Recovery objectives

The orders database has a recovery point objective of 5 minutes and a recovery time objective of 45 minutes. Restore exercises run quarterly in an isolated environment.

## Backup retention

Keep daily PostgreSQL backups for 35 days and monthly snapshots for 12 months. The database team verifies backup checksums every morning.

## Point in time recovery

To request point in time recovery, provide the database name, target UTC timestamp and incident ID. The database owner approves the restore into a separate environment before any traffic switch.
