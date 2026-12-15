/**
 * AEGIS Connect — Device Adapter SDK Contract (TypeScript)
 * Clearly distinguishes SIMULATED, EXPERIMENTAL, and VERIFIED integrations.
 */

export type IntegrationTier = "SIMULATED" | "EXPERIMENTAL" | "VERIFIED";

export interface DeviceCapabilities {
  sosButton: boolean;
  silentSos: boolean;
  locationOptional: boolean;
  backgroundGuaranteed: boolean;
  hardwareSignatureEd25519: boolean;
}

export interface SafetyEventEnvelope {
  schema_version: "1.0";
  device_id?: string;
  event_type:
    | "SOS_ACTIVATED"
    | "DURESS_ALERT"
    | "SAFETY_CHECK_MISSED"
    | "SAFETY_SESSION_STARTED"
    | "SAFETY_SESSION_COMPLETED"
    | "LOCATION_UPDATED"
    | "DEVICE_DISCONNECTED"
    | "DIGITAL_THREAT_REPORTED"
    | "EVIDENCE_SUBMITTED";
  trigger_source: string;
  occurred_at: string;
  location: {
    latitude: number;
    longitude: number;
    accuracy_m?: number;
    captured_at?: string;
  } | null;
  communication_preference: "silent" | "callback" | "text_only" | "no_preference";
  nonce?: string;
  sequence_number?: number;
  idempotency_key: string;
  signature_b64?: string;
}

export interface EventReceipt {
  event_id: string;
  incident_id: string;
  severity: "P0" | "P1" | "P2" | "P3" | "P4";
  incident_state: string;
  delivery_state:
    | "LOCAL_PENDING"
    | "SERVER_RECEIVED"
    | "RESPONDER_NOTIFIED"
    | "RESPONDER_ACKNOWLEDGED"
    | "DELIVERY_FAILED"
    | "DELIVERY_UNKNOWN";
  received_at: string;
  notice: string;
}

export interface AegisDeviceAdapter {
  readonly integrationTier: IntegrationTier;
  capabilities(): DeviceCapabilities;
  enroll(deviceName: string, publicKeyB64?: string): Promise<{ deviceId: string }>;
  submitEvent(event: SafetyEventEnvelope): Promise<EventReceipt>;
  receiptStatus(eventId: string): Promise<EventReceipt>;
  revoke(deviceId: string): Promise<void>;
}
