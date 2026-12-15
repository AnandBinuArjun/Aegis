/**
 * AEGIS Personal — Mobile Application Source Scaffold (React Native / Expo)
 *
 * STATUS: Source scaffold ONLY. NOT validated on physical iOS/Android devices.
 * Safety requirements enforced in UI:
 * - No biometric challenge required before activating configured SOS.
 * - Distinct delivery state indicator (never claims "help is on the way" on server receipt).
 * - Direct native emergency call shortcut (tel:999 / tel:112) always accessible.
 */

import React, { useState } from "react";
import { Linking, SafeAreaView, StyleSheet, Text, TouchableOpacity, View } from "react-native";

type DeliveryStatus =
  | "IDLE"
  | "LOCAL_PENDING"
  | "SERVER_RECEIVED"
  | "RESPONDER_ACKNOWLEDGED"
  | "DELIVERY_FAILED";

const API_BASE_URL = "http://127.0.0.1:8000";

export default function App() {
  const [deliveryStatus, setDeliveryStatus] = useState<DeliveryStatus>("IDLE");
  const [statusMessage, setStatusMessage] = useState<string>(
    "Sandbox mode. Direct emergency calling (999/112) is always available below."
  );

  const handleEmergencyCall = (number: "999" | "112") => {
    Linking.openURL(`tel:${number}`).catch(() => {
      setStatusMessage(`Unable to open dialer automatically. Dial ${number} manually.`);
    });
  };

  const handleSimulatedSos = async () => {
    setDeliveryStatus("LOCAL_PENDING");
    setStatusMessage("Event queued locally — attempting authenticated transmission...");
    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/events`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Idempotency-Key": `mobile-${Date.now()}`,
        },
        body: JSON.stringify({
          event_type: "SOS_ACTIVATED",
          trigger_source: "MOBILE_APP_SCAFFOLD",
          occurred_at: new Date().toISOString(),
          location: null,
          communication_preference: "silent",
        }),
      });
      if (!response.ok) {
        setDeliveryStatus("DELIVERY_FAILED");
        setStatusMessage("Delivery failed or sign-in required. Use direct emergency calling (999/112).");
        return;
      }
      setDeliveryStatus("SERVER_RECEIVED");
      setStatusMessage(
        "Server received event. This does NOT confirm responder dispatch. Call 999/112 in immediate danger."
      );
    } catch {
      setDeliveryStatus("DELIVERY_FAILED");
      setStatusMessage("Network unavailable. Event NOT delivered. Call 999 or 112 directly.");
    }
  };

  return (
    <SafeAreaView style={styles.container}>
      <View style={styles.banner}>
        <Text style={styles.bannerText}>
          SANDBOX / PRE-PILOT SCAFFOLD — NO LIVE MONITORING CONNECTED
        </Text>
      </View>

      <Text style={styles.title} accessibilityRole="header">
        AEGIS Personal
      </Text>

      <View style={styles.statusCard} accessibilityLiveRegion="polite">
        <Text style={styles.statusLabel}>Delivery State: {deliveryStatus}</Text>
        <Text style={styles.statusBody}>{statusMessage}</Text>
      </View>

      <TouchableOpacity
        style={styles.sosButton}
        onPress={handleSimulatedSos}
        accessibilityRole="button"
        accessibilityLabel="Activate simulated SOS alert"
      >
        <Text style={styles.sosText}>SOS (SANDBOX)</Text>
      </TouchableOpacity>

      <View style={styles.callRow}>
        <TouchableOpacity
          style={styles.callButton}
          onPress={() => handleEmergencyCall("999")}
          accessibilityRole="button"
          accessibilityLabel="Call UK emergency services 999 directly"
        >
          <Text style={styles.callText}>Call 999 (UK)</Text>
        </TouchableOpacity>
        <TouchableOpacity
          style={styles.callButton}
          onPress={() => handleEmergencyCall("112")}
          accessibilityRole="button"
          accessibilityLabel="Call emergency services 112 directly"
        >
          <Text style={styles.callText}>Call 112</Text>
        </TouchableOpacity>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#FFFFFF", padding: 20 },
  banner: { backgroundColor: "#B42318", padding: 10, borderRadius: 8, marginBottom: 16 },
  bannerText: { color: "#FFFFFF", fontSize: 12, fontWeight: "700", textAlign: "center" },
  title: { fontSize: 28, fontWeight: "800", color: "#0B1426", marginBottom: 16 },
  statusCard: { backgroundColor: "#F8FAFC", borderWidth: 1, borderColor: "#CBD5E1", borderRadius: 10, padding: 14, marginBottom: 24 },
  statusLabel: { fontSize: 14, fontWeight: "700", color: "#0F172A", marginBottom: 4 },
  statusBody: { fontSize: 14, color: "#475569" },
  sosButton: { backgroundColor: "#B42318", minHeight: 96, borderRadius: 16, justifyContent: "center", alignItems: "center", marginBottom: 20 },
  sosText: { color: "#FFFFFF", fontSize: 24, fontWeight: "800", letterSpacing: 1 },
  callRow: { flexDirection: "row", gap: 12 },
  callButton: { flex: 1, backgroundColor: "#0B1426", minHeight: 56, borderRadius: 10, justifyContent: "center", alignItems: "center" },
  callText: { color: "#FFFFFF", fontSize: 16, fontWeight: "700" },
});
