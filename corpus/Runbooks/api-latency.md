# API latency response

## When to page

Page the API on-call engineer if checkout p95 latency exceeds 800 ms for five consecutive minutes and at least 200 requests were observed. Compare error rates and traffic with the same period yesterday.

## First checks

For a checkout latency spike, compare recent deployments with the start of the spike. Break down trace duration by upstream service and database time. If the database span dominates, inspect connection pool saturation before adding workers.

## Recovery verification

Close a latency alert only after checkout p95 stays below 500 ms for 15 minutes. Record the affected endpoints and add a trace link to the incident timeline.
