/**
 * Authenticated AEGIS Personal mobile API client with token refresh & idempotent SOS retry.
 */

import type { PendingSafetyEvent } from "../queue/pendingEventQueue";
import { clearSession, loadSession, saveSession } from "../storage/secureSession";

export interface SosSubmitResult {
  eventId: string;
  incidentId: string;
  deliveryState: string;
  incidentState: string;
  notice: string;
}

export async function mobileLogin(
  baseUrl: string,
  email: string,
  password: string
): Promise<{ accessToken: string; refreshToken: string }> {
  const res = await fetch(`${baseUrl.replace(/\/$/, "")}/api/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Login failed (HTTP ${res.status})`);
  await saveSession({
    accessToken: data.access_token,
    refreshToken: data.refresh_token,
    email,
  });
  return { accessToken: data.access_token, refreshToken: data.refresh_token };
}

export async function mobileRefresh(baseUrl: string): Promise<string | null> {
  const sess = await loadSession();
  if (!sess) return null;
  const res = await fetch(`${baseUrl.replace(/\/$/, "")}/api/v1/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: sess.refreshToken }),
  });
  if (!res.ok) {
    await clearSession();
    return null;
  }
  const data = await res.json();
  await saveSession({
    accessToken: data.access_token,
    refreshToken: data.refresh_token,
    email: sess.email,
  });
  return data.access_token as string;
}

export async function submitAuthenticatedSos(
  baseUrl: string,
  event: PendingSafetyEvent
): Promise<SosSubmitResult> {
  let sess = await loadSession();
  if (!sess) throw new Error("Sign in required before submitting authenticated SOS.");

  const doPost = async (token: string) =>
    fetch(`${baseUrl.replace(/\/$/, "")}/api/v1/events`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
        "Idempotency-Key": event.idempotencyKey,
      },
      body: JSON.stringify({
        schema_version: "1.0",
        event_type: event.eventType,
        trigger_source: "MOBILE_APP",
        occurred_at: event.occurredAt,
        location: null,
        communication_preference: event.communicationPreference,
        idempotency_key: event.idempotencyKey,
      }),
    });

  let res = await doPost(sess.accessToken);
  if (res.status === 401) {
    const freshToken = await mobileRefresh(baseUrl);
    if (!freshToken) throw new Error("Session expired. Please sign in again or dial 999/112.");
    res = await doPost(freshToken);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `SOS delivery failed (HTTP ${res.status})`);
  }
  return {
    eventId: data.event_id,
    incidentId: data.incident_id,
    deliveryState: data.delivery_state,
    incidentState: data.incident_state,
    notice: data.notice,
  };
}
