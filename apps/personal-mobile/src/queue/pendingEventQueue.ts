/**
 * Bounded, encrypted, crash-safe persistent event queue (v2 schema with v1 migration).
 *
 * Phase 14 P0 Reliability Fixes:
 * - NEVER silently overwrites an unacknowledged SOS event when queue is full;
 *   throws explicit `QueueCapacityError` so the UI warns the user & offers 999/112.
 * - Detects corrupt queue JSON and quarantines raw bytes under a separate key instead
 *   of silently discarding potentially recoverable alerts (`QueueCorruptionError`).
 * - Uses CSPRNG (`crypto.getRandomValues`) for eventId when available.
 * - Serialised write mutex prevents concurrent enqueue clobbering.
 * - Pluggable storage adapter allows deterministic automated unit testing without RN runtime.
 */

export const LEGACY_QUEUE_KEY = "aegis_pending_events_v1";
export const QUEUE_KEY_V2 = "aegis_pending_events_v2";
export const QUARANTINE_KEY = "aegis_pending_events_corrupt_quarantine";
export const MAX_QUEUE_SIZE = 50;

export class QueueCapacityError extends Error {
  constructor(maxSize: number) {
    super(
      `Local emergency queue is full (${maxSize} unsent events). Existing alerts were NOT overwritten. Call 999 or 112 directly.`
    );
    this.name = "QueueCapacityError";
  }
}

export class QueueCorruptionError extends Error {
  constructor() {
    super(
      "Local emergency queue data was unreadable and has been quarantined. Call 999 or 112 directly if in danger."
    );
    this.name = "QueueCorruptionError";
  }
}

export interface SecureStorageLike {
  getItemAsync(key: string): Promise<string | null>;
  setItemAsync(key: string, value: string): Promise<void>;
  deleteItemAsync(key: string): Promise<void>;
}

export interface PendingSafetyEvent {
  schemaVersion?: 2;
  eventId?: string;
  idempotencyKey: string;
  eventType: "SOS_ACTIVATED" | "DURESS_ALERT";
  occurredAt: string;
  communicationPreference: "silent" | "callback" | "text_only";
  attempts: number;
  lastAttemptAt?: string;
  lastError?: string;
}

let defaultStoragePromise: Promise<SecureStorageLike> | null = null;
async function getDefaultStorage(): Promise<SecureStorageLike> {
  if (!defaultStoragePromise) {
    defaultStoragePromise = import("expo-secure-store").then((m) => ({
      getItemAsync: m.getItemAsync,
      setItemAsync: m.setItemAsync,
      deleteItemAsync: m.deleteItemAsync,
    }));
  }
  return defaultStoragePromise;
}

function generateSecureId(): string {
  const bytes = new Uint8Array(12);
  if (globalThis.crypto && typeof globalThis.crypto.getRandomValues === "function") {
    globalThis.crypto.getRandomValues(bytes);
    return (
      "evt-" +
      Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")
    );
  }
  return `evt-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

let writeChain: Promise<unknown> = Promise.resolve();
function withQueueLock<T>(fn: () => Promise<T>): Promise<T> {
  const next = writeChain.then(fn, fn);
  writeChain = next.catch(() => undefined);
  return next;
}

export function createPendingEventQueue(
  storage: SecureStorageLike,
  maxSize: number = MAX_QUEUE_SIZE
) {
  async function loadAll(): Promise<PendingSafetyEvent[]> {
    const raw = await storage.getItemAsync(QUEUE_KEY_V2);
    if (!raw) {
      const legacyRaw = await storage.getItemAsync(LEGACY_QUEUE_KEY);
      if (!legacyRaw) return [];
      try {
        const legacy = JSON.parse(legacyRaw);
        if (!Array.isArray(legacy)) throw new Error("Not an array");
        const migrated: PendingSafetyEvent[] = legacy.map((item) => ({
          ...item,
          schemaVersion: 2,
          eventId: item.eventId || generateSecureId(),
          attempts: item.attempts || 0,
        }));
        await storage.setItemAsync(QUEUE_KEY_V2, JSON.stringify(migrated));
        await storage.deleteItemAsync(LEGACY_QUEUE_KEY);
        return migrated;
      } catch {
        await storage.setItemAsync(QUARANTINE_KEY, legacyRaw);
        throw new QueueCorruptionError();
      }
    }

    try {
      const parsed = JSON.parse(raw);
      if (!Array.isArray(parsed)) throw new Error("Not an array");
      return parsed as PendingSafetyEvent[];
    } catch {
      await storage.setItemAsync(QUARANTINE_KEY, raw);
      throw new QueueCorruptionError();
    }
  }

  async function enqueue(event: PendingSafetyEvent): Promise<PendingSafetyEvent> {
    return withQueueLock(async () => {
      const current = await loadAll();
      const existing = current.find((e) => e.idempotencyKey === event.idempotencyKey);
      if (existing) return existing;

      if (current.length >= maxSize) {
        // Phase 14 P0 fix: NEVER silently overwrite an unacknowledged SOS.
        throw new QueueCapacityError(maxSize);
      }

      const normalised: PendingSafetyEvent = {
        ...event,
        schemaVersion: 2,
        eventId: event.eventId || generateSecureId(),
        attempts: event.attempts || 0,
      };
      current.push(normalised);
      await storage.setItemAsync(QUEUE_KEY_V2, JSON.stringify(current));
      return normalised;
    });
  }

  async function recordFailure(idempotencyKey: string, error: string): Promise<void> {
    return withQueueLock(async () => {
      const current = await loadAll();
      const updated = current.map((e) =>
        e.idempotencyKey === idempotencyKey
          ? {
              ...e,
              attempts: e.attempts + 1,
              lastAttemptAt: new Date().toISOString(),
              lastError: error.slice(0, 200),
            }
          : e
      );
      await storage.setItemAsync(QUEUE_KEY_V2, JSON.stringify(updated));
    });
  }

  async function remove(idempotencyKey: string): Promise<void> {
    return withQueueLock(async () => {
      const filtered = (await loadAll()).filter((e) => e.idempotencyKey !== idempotencyKey);
      await storage.setItemAsync(QUEUE_KEY_V2, JSON.stringify(filtered));
    });
  }

  return { loadAll, enqueue, recordFailure, remove };
}

export async function loadPendingEvents(): Promise<PendingSafetyEvent[]> {
  return createPendingEventQueue(await getDefaultStorage()).loadAll();
}

export async function enqueuePendingEvent(event: PendingSafetyEvent): Promise<PendingSafetyEvent> {
  return createPendingEventQueue(await getDefaultStorage()).enqueue(event);
}

export async function recordRetryFailure(idempotencyKey: string, error: string): Promise<void> {
  return createPendingEventQueue(await getDefaultStorage()).recordFailure(idempotencyKey, error);
}

export async function removePendingEvent(idempotencyKey: string): Promise<void> {
  return createPendingEventQueue(await getDefaultStorage()).remove(idempotencyKey);
}
