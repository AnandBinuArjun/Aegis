# Mobile Queue Reliability Report (Phase 14 P0)

- **Root defect fixed:** Phase 13 overwrote `current[current.length - 1]` when `MAX_QUEUE_SIZE` was reached.
- **Replacement:** Throws `QueueCapacityError` (preserving all existing unacknowledged SOS alerts), quarantines corrupt payloads under `aegis_pending_events_corrupt_quarantine` (`QueueCorruptionError`), uses CSPRNG IDs, and serialises writes with a mutex.
- **Test command:** `node --test apps/personal-mobile/src/queue/pendingEventQueue.test.mjs`
- **Result:** **6 passed, 0 failed** (`277ms`).
