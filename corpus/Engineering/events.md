# Event delivery guarantees

## Idempotent consumers

Consumers prevent duplicate events by storing the event ID in the same transaction as the business change. A repeated event ID is acknowledged without applying the change again.

## Delivery contract

The order event stream provides at-least-once delivery. Producers include a stable event ID, schema version, event timestamp and payload.

## Ordering

The broker preserves event order within an order ID partition. The service does not guarantee global ordering across partitions.
