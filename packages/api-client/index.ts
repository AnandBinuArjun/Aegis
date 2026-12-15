/**
 * AEGIS HUMAN — Typed TypeScript API Client for /api/v1
 * Aligned with docs/openapi.json (v0.1.0 sandbox baseline).
 */

import type { EventReceipt, SafetyEventEnvelope } from "../device-sdk/index";

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: "bearer";
  expires_at: string;
  user: {
    id: string;
    email: string;
    full_name: string;
    tenant_id: string;
    organisation_name: string;
    organisation_slug: string;
    role: string;
    mfa_enabled: boolean;
  };
}

export interface IncidentSummary {
  id: string;
  incident_type: string;
  severity: "P0" | "P1" | "P2" | "P3" | "P4";
  state: string;
  delivery_state: string;
  communication_preference: string;
  assigned_operator_id: string | null;
  is_simulated: boolean;
  cancellation_requested: boolean;
  stale_device_clock: boolean;
  version: number;
  opened_at: string;
  acknowledged_at: string | null;
}

export class AegisApiClient {
  private readonly baseUrl: string;
  private accessToken: string | null = null;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl.replace(/\/$/, "");
  }

  setAccessToken(token: string | null): void {
    this.accessToken = token;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(init.headers as Record<string, string> | undefined),
    };
    if (this.accessToken) {
      headers.Authorization = `Bearer ${this.accessToken}`;
    }
    const res = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `AEGIS API error HTTP ${res.status}`);
    }
    return data as T;
  }

  async login(email: string, password: string, totpCode?: string): Promise<LoginResponse> {
    const data = await this.request<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password, totp_code: totpCode }),
    });
    this.accessToken = data.access_token;
    return data;
  }

  async submitSafetyEvent(event: SafetyEventEnvelope): Promise<EventReceipt> {
    return this.request<EventReceipt>("/api/v1/events", {
      method: "POST",
      headers: { "Idempotency-Key": event.idempotency_key },
      body: JSON.stringify(event),
    });
  }

  async listIncidents(): Promise<{ tenant_id: string; count: number; items: IncidentSummary[] }> {
    return this.request("/api/v1/incidents");
  }

  async acknowledgeIncident(incidentId: string, expectedVersion: number) {
    return this.request(
      `/api/v1/incidents/${encodeURIComponent(incidentId)}/acknowledgements?expected_version=${expectedVersion}`,
      { method: "POST" }
    );
  }
}
