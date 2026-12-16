# Deployment and canary guide

## Canary rollout

A standard production canary starts with 5% of traffic for 10 minutes. If latency and errors remain within the release budget, progress to 25%, then 100%.

## Change record

Each release record contains a commit SHA, immutable image digest, migration summary, owner and rollback plan. The release captain signs off before production traffic moves.

## Release checks

The delivery pipeline runs unit tests, integration tests and a migration compatibility check before publishing the container image.
