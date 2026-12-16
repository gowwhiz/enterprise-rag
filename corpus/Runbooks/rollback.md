# Rolling back a release

## Rollback criteria

Roll back a release if the new version doubles the baseline error rate for five minutes and the previous image remains schema-compatible. The incident commander authorizes a production rollback.

## Rollback procedure

Select the last healthy image digest in the deployment history. Shift 10% of traffic to that image, verify checkout success, then complete the rollback. Preserve the failed release logs for analysis.

## Database compatibility

A destructive database migration blocks an application-only rollback. Ask the database owner to approve a forward fix and record the compatibility decision.
