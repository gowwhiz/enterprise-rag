# Stale cache after an import

## Targeted purge

If a dashboard shows stale data after a successful import, compare the origin timestamp with the cached response. Purge only the changed dashboard URLs and their county index pages. Recheck the response age after the purge.

## Cache lifetime

Public pages have an edge cache lifetime of 300 seconds. Signed-in requests bypass the shared cache. A successful import publishes a list of changed URLs for invalidation.

## Origin troubleshooting

If the origin itself is stale, verify that the import transaction committed and refresh the materialized summary view. A second edge purge cannot refresh a stale origin.
