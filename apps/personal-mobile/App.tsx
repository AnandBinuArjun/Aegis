/**
 * AEGIS Personal — Authenticated Mobile Application (Phase 12)
 *
 * SAFETY & HONESTY INVARIANTS:
 * - Physical iOS/Android validation is NOT_EXECUTED until run on real devices.
 * - No biometric challenge required immediately before an already configured SOS.
 * - Distinct delivery states: EVENT_PERSISTED / TRANSPORT_ACCEPTED != RESPONDER_ACKNOWLEDGED.
 * - Never displays "help is on the way" without confirmed responder acknowledgement.
 * - Direct native emergency calling (999 / 112) is always available independently.
 */

import React, { useEffect, useState } from "react";
import {
  Linking,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

import { mobileLogin, submitAuthenticatedSos } from "./src/api/aegisMobileClient";
import { defaultMobileConfig } from "./src/config";
import {
  enqueuePendingEvent,
  loadPendingEvents,
  removePendingEvent,
} from "./src/queue/pendingEventQueue";
import { clearSession, loadSession } from "./src/storage/secureSession";

export default function App() {
  const [apiBaseUrl, setApiBaseUrl] = useState(defaultMobileConfig.apiBaseUrl);
  const [email, setEmail] = useState("alice.member@synthetic.example.org");
  const [password, setPassword] = useState("AegisSandbox!Password2026");
  const [signedIn, setSignedIn] = useState(false);
  const [deliveryState, setDeliveryState] = useState("IDLE");
  const [statusMessage, setStatusMessage] = useState(
    "Sandbox mode. Sign in once to configure authenticated SOS. Direct 999/112 always available."
  );
  const [pendingCount, setPendingCount] = useState(0);

  useEffect(() => {
    loadSession().then((s) => setSignedIn(Boolean(s)));
    loadPendingEvents().then((q) => setPendingCount(q.length));
  }, []);

  const handleEmergencyCall = (number: "999" | "112") => {
    Linking.openURL(`tel:${number}`).catch(() => {
      setStatusMessage(`Could not open dialer. Dial ${number} manually.`);
    });
  };

  const handleLogin = async () => {
    try {
      await mobileLogin(apiBaseUrl, email.trim(), password);
      setSignedIn(true);
      setStatusMessage("Signed in securely (OS Keychain/Keystore). Ready for sandbox SOS.");
    } catch (err: any) {
      setStatusMessage(`Sign-in failed: ${err.message}`);
    }
  };

  const handleLogout = async () => {
    await clearSession();
    setSignedIn(false);
    setDeliveryState("IDLE");
    setStatusMessage("Signed out and secure tokens cleared.");
  };

  const handleSos = async () => {
    const event = {
      idempotencyKey: `mobile-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      eventType: "SOS_ACTIVATED" as const,
      occurredAt: new Date().toISOString(),
      communicationPreference: "silent" as const,
      attempts: 1,
    };

    setDeliveryState("LOCAL_PENDING");
    try {
      await enqueuePendingEvent(event);
      setPendingCount((await loadPendingEvents()).length);
      setStatusMessage("Event saved locally — transmitting authenticated SOS...");
    } catch (queueErr: any) {
      setDeliveryState("DELIVERY_FAILED");
      setStatusMessage(
        `CRITICAL: Could not persist SOS locally (${queueErr.message}). Attempting direct send; call 999 or 112 in immediate danger.`
      );
    }

    try {
      const receipt = await submitAuthenticatedSos(apiBaseUrl, event);
      await removePendingEvent(event.idempotencyKey);
      setPendingCount((await loadPendingEvents()).length);
      setDeliveryState(receipt.deliveryState);
      setStatusMessage(
        `${receipt.deliveryState}: ${receipt.notice} (Incident ${receipt.incidentId.slice(0, 8)})`
      );
    } catch (err: any) {
      setDeliveryState("DELIVERY_FAILED");
      setStatusMessage(
        `NOT delivered (${err.message}). Kept in retry queue. Call 999 or 112 in immediate danger.`
      );
    }
  };

  const handleRetryQueue = async () => {
    const queued = await loadPendingEvents();
    if (!queued.length) {
      setStatusMessage("No pending events in local retry queue.");
      return;
    }
    let delivered = 0;
    for (const ev of queued) {
      try {
        const r = await submitAuthenticatedSos(apiBaseUrl, ev);
        await removePendingEvent(ev.idempotencyKey);
        setDeliveryState(r.deliveryState);
        delivered += 1;
      } catch {
        break;
      }
    }
    const remaining = (await loadPendingEvents()).length;
    setPendingCount(remaining);
    setStatusMessage(`Retry finished: ${delivered} accepted by server, ${remaining} still queued.`);
  };

  return (
    <SafeAreaView style={styles.container}>
      <ScrollView contentContainerStyle={styles.scroll}>
        <View style={styles.banner}>
          <Text style={styles.bannerText}>
            SANDBOX BUILD — NO LIVE MONITORING OR 999/112 DISPATCH CONNECTED
          </Text>
        </View>

        <Text style={styles.title}>AEGIS Personal</Text>

        <View style={styles.statusCard} accessibilityLiveRegion="polite">
          <Text style={styles.statusLabel}>
            Delivery State: {deliveryState} | Queued Locally: {pendingCount}
          </Text>
          <Text style={styles.statusBody}>{statusMessage}</Text>
        </View>

        {!signedIn ? (
          <View style={styles.authCard}>
            <Text style={styles.label}>API Base URL</Text>
            <TextInput style={styles.input} value={apiBaseUrl} onChangeText={setApiBaseUrl} autoCapitalize="none" />
            <Text style={styles.label}>Email</Text>
            <TextInput style={styles.input} value={email} onChangeText={setEmail} autoCapitalize="none" keyboardType="email-address" />
            <Text style={styles.label}>Password</Text>
            <TextInput style={styles.input} value={password} onChangeText={setPassword} secureTextEntry />
            <TouchableOpacity style={styles.primaryBtn} onPress={handleLogin}>
              <Text style={styles.btnText}>Sign In (SecureStore)</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <View style={styles.actions}>
            <TouchableOpacity
              style={styles.sosButton}
              onPress={handleSos}
              accessibilityRole="button"
              accessibilityLabel="Activate authenticated simulated SOS alert"
            >
              <Text style={styles.sosText}>SOS (SANDBOX)</Text>
            </TouchableOpacity>
            {pendingCount > 0 ? (
              <TouchableOpacity style={styles.secondaryBtn} onPress={handleRetryQueue}>
                <Text style={styles.btnText}>Retry {pendingCount} Pending Event(s)</Text>
              </TouchableOpacity>
            ) : null}
            <TouchableOpacity style={styles.ghostBtn} onPress={handleLogout}>
              <Text style={styles.ghostText}>Sign Out</Text>
            </TouchableOpacity>
          </View>
        )}

        <View style={styles.callRow}>
          <TouchableOpacity style={styles.callButton} onPress={() => handleEmergencyCall("999")}>
            <Text style={styles.callText}>Call 999 (UK)</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.callButton} onPress={() => handleEmergencyCall("112")}>
            <Text style={styles.callText}>Call 112</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#FFFFFF" },
  scroll: { padding: 20, gap: 14 },
  banner: { backgroundColor: "#B42318", padding: 10, borderRadius: 8 },
  bannerText: { color: "#FFFFFF", fontSize: 12, fontWeight: "700", textAlign: "center" },
  title: { fontSize: 28, fontWeight: "800", color: "#0B1426" },
  statusCard: { backgroundColor: "#F8FAFC", borderWidth: 1, borderColor: "#CBD5E1", borderRadius: 10, padding: 14 },
  statusLabel: { fontSize: 14, fontWeight: "700", color: "#0F172A", marginBottom: 4 },
  statusBody: { fontSize: 13, color: "#475569" },
  authCard: { borderWidth: 1, borderColor: "#CBD5E1", borderRadius: 10, padding: 14, gap: 8 },
  label: { fontSize: 12, color: "#475569", fontWeight: "600" },
  input: { borderWidth: 1, borderColor: "#CBD5E1", borderRadius: 6, padding: 10, color: "#0F172A" },
  primaryBtn: { backgroundColor: "#2563EB", padding: 12, borderRadius: 8, alignItems: "center", marginTop: 6 },
  secondaryBtn: { backgroundColor: "#0D9488", padding: 12, borderRadius: 8, alignItems: "center" },
  ghostBtn: { borderWidth: 1, borderColor: "#CBD5E1", padding: 10, borderRadius: 8, alignItems: "center" },
  ghostText: { color: "#0F172A", fontWeight: "600" },
  btnText: { color: "#FFFFFF", fontWeight: "700" },
  actions: { gap: 12 },
  sosButton: { backgroundColor: "#B42318", minHeight: 96, borderRadius: 16, justifyContent: "center", alignItems: "center" },
  sosText: { color: "#FFFFFF", fontSize: 24, fontWeight: "800", letterSpacing: 1 },
  callRow: { flexDirection: "row", gap: 12, marginTop: 8 },
  callButton: { flex: 1, backgroundColor: "#0B1426", minHeight: 54, borderRadius: 10, justifyContent: "center", alignItems: "center" },
  callText: { color: "#FFFFFF", fontSize: 16, fontWeight: "700" },
});
