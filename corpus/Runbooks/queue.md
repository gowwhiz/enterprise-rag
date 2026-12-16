# Message backlog recovery

## Backlog diagnosis

For growing queue depth, compare the producer rate to the consumer rate and check the age of the oldest message. Identify the affected partition before adding consumer workers.

## Dead letter queue

To replay a message from the dead letter queue, first fix the failing consumer and verify the message ID against the processed events table. Replay a single item, confirm its downstream effect, then release batches of 25.

## Poison messages

A message that fails delivery five times enters quarantine. Attach the event ID and failure signature to a ticket for Messaging Operations.
