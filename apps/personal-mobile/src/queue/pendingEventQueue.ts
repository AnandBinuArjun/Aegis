/**
 * Encrypted local pending event queue for offline / retry safety.
 * Retries MUST reuse the original idempotencyKey so the server deduplicates safely.
 */

import * as SecureStore from "expo-secure-store";

const QUEUE_KEY = "aegis_pending_events_v1";

export interface PendingSafetyEvent {
  idempotencyKey: string;
  eventType: "SOS_ACTIVATED" | "DURESS_ALERT";
  occurredAt: string;
  communicationPreference: "silent" | "callback" | "text_only";
  attempts: number;
}

export async function enqueuePendingEvent(event: PendingSafetyEvent): Promise<void> {
  const current = await loadPendingEvents();
  if (!current.some((e) => e.idempotencyKey === event.idempotencyKey)) {
    current.push(event);
    await SecureStore.setItemAsync(QUEUE_KEY, JSON.stringify(current));
  }
}

export async function loadPendingEvents(): Promise<PendingSafetyEvent[]> {
  const raw = await SecureStore.getItemAsync(QUEUE_KEY);
  if (!raw) return [];
  try {
    return JSON.parse(raw) as PendingSafetyEvent[];
  } catch {
    return [];
  }
}

export async function removePendingEvent(idempotencyKey: string): Promise<void> {
  const filtered = (await loadPendingEvents()).filter(
    (e) => e.idempotencyKey !== idempotencyKey
  );
  await SecureStore.setItemAsync(QUEUE_KEY, JSON.stringify(filtered));
}
