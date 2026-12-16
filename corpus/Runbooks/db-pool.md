# PostgreSQL connection pool saturation

## Pool exhaustion

When a PostgreSQL connection pool is exhausted, compare active sessions to the configured pool limit. Inspect long transactions and waiting queries. Pause nonessential batch jobs before raising connection limits.

## Pool sizing

The orders service allocates 12 database connections per replica and reserves 20 connections for maintenance. Confirm available server capacity before increasing the replica count.

## Validation

After recovery, verify that connection wait time remains under 50 ms for ten minutes. Include the oldest open transaction age in the handoff.
