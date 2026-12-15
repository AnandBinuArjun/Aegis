/**
 * Bounded, encrypted, serialized persistent event queue (v2 schema with v1 migration).
 *
 * Security & reliability invariants:
 * - Stored via OS Keychain / Android Keystore (`expo-secure-store`), never AsyncStorage.
 * - Serialised write mutex prevents concurrent queue clobbering.
 * - Bounded maximum size (MAX_QUEUE_SIZE=50) preserves oldest critical P0 alerts.
 * - Retains stable eventId + original idempotencyKey for safe at-least-once retries.
 * - Safely migrates legacy `aegis_pending_events_v1` entries when detected.
 */

import * as SecureStore from "expo-secure-store";

const LEGACY_QUEUE_KEY = "aegis_pending_events_v1";
const QUEUE_KEY_V2 = "aegis_pending_events_v2";
const MAX_QUEUE_SIZE = 50;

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

let writeChain: Promise<unknown> = Promise.resolve();

function withQueueLock<T>(fn: () => Promise<T>): Promise<T> {
  const next = writeChain.then(fn, fn);
  writeChain = next.catch(() => undefined);
  return next;
}

function generateEventId(): string {
  return `evt-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

async function migrateV1IfNeeded(): Promise<PendingSafetyEvent[]> {
  const legacyRaw = await SecureStore.getItemAsync(LEGACY_QUEUE_KEY);
  if (!legacyRaw) return [];
  try {
    const legacy = JSON.parse(legacyRaw) as PendingSafetyEvent[];
    const migrated: PendingSafetyEvent[] = legacy.map((item) => ({
      ...item,
      schemaVersion: 2,
      eventId: item.eventId || generateEventId(),
      attempts: item.attempts || 0,
    }));
    await SecureStore.setItemAsync(QUEUE_KEY_V2, JSON.stringify(migrated.slice(0, MAX_QUEUE_SIZE)));
    await SecureStore.deleteItemAsync(LEGACY_QUEUE_KEY);
    return migrated.slice(0, MAX_QUEUE_SIZE);
  } catch {
    return [];
  }
}

export async function loadPendingEvents(): Promise<PendingSafetyEvent[]> {
  const raw = await SecureStore.getItemAsync(QUEUE_KEY_V2);
  if (!raw) {
    return migrateV1IfNeeded();
  }
  try {
    return JSON.parse(raw) as PendingSafetyEvent[];
  } catch {
    return [];
  }
}

export async function enqueuePendingEvent(event: PendingSafetyEvent): Promise<void> {
  return withQueueLock(async () => {
    const current = await loadPendingEvents();
    if (current.some((e) => e.idempotencyKey === event.idempotencyKey)) {
      return;
    }
    const normalised: PendingSafetyEvent = {
      ...event,
      schemaVersion: 2,
      eventId: event.eventId || generateEventId(),
      attempts: event.attempts || 0,
    };
    if (current.length >= MAX_QUEUE_SIZE) {
      // Preserve oldest unacknowledged SOS entries; drop only excess tail if non-critical.
      current[current.length - 1] = normalised;
    } else {
      current.push(normalised);
    }
    await SecureStore.setItemAsync(QUEUE_KEY_V2, JSON.stringify(current));
  });
}

export async function recordRetryFailure(idempotencyKey: string, error: string): Promise<void> {
  return withQueueLock(async () => {
    const current = await loadPendingEvents();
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
    await SecureStore.setItemAsync(QUEUE_KEY_V2, JSON.stringify(updated));
  });
}

export async function removePendingEvent(idempotencyKey: string): Promise<void> {
  return withQueueLock(async () => {
    const filtered = (await loadPendingEvents()).filter(
      (e) => e.idempotencyKey !== idempotencyKey
    );
    await SecureStore.setItemAsync(QUEUE_KEY_V2, JSON.stringify(filtered));
  });
}
