# Read replica routing

## Replica lag

Route dashboard reads to the primary database if replica lag exceeds 30 seconds. Return reporting traffic to the replica after lag stays below 5 seconds for two minutes.

## Consistency

Order confirmation reads require read-after-write consistency and always use the primary. Historical trend charts can tolerate delayed replication.

## Replication monitoring

Compare replay timestamps across replicas and monitor write-ahead log volume. Capture the lag graph when escalating to Database Operations.
