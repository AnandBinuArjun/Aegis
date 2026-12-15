# Device Compatibility Matrix

**Version:** 0.1 | **Status:** Honest baseline — NO physical hardware devices have been verified yet.

| Device / Endpoint | Integration Tier | Adapter Location | Physical Test Status | Constraints / Notes |
|---|---|---|---|---|
| Synthetic CLI Device (Ed25519) | `SIMULATED` | `integrations/simulators/device_simulator.py` | Tested against backend API | Software simulator only; does not prove mobile/hardware reliability |
| iOS Smartphone (React Native / Expo) | `EXPERIMENTAL` (Scaffold) | `apps/personal-mobile/App.tsx` | NOT TESTED | Requires physical iPhone lab for background location, permissions, APNs |
| Android Smartphone (React Native / Expo) | `EXPERIMENTAL` (Scaffold) | `apps/personal-mobile/App.tsx` | NOT TESTED | Requires physical Android lab for Doze mode, foreground service, FCM |
| Apple Watch (watchOS) | `PLANNED` | Not implemented | NOT TESTED | Requires Swift/watchOS native module & physical Watch testing |
| Wear OS | `PLANNED` | Not implemented | NOT TESTED | Requires Kotlin/Wear OS native module & physical Watch testing |
| BLE Panic Button | `PLANNED` | Not implemented | NOT TESTED | Requires vendor SDK & physical pairing/range/battery testing |
| Smart Rings / Earbuds / Automotive | `DEFERRED` | Not implemented | NOT TESTED | Vendor-approved APIs required |
| Offline BLE Mesh Relay | `DEFERRED` (Flag OFF) | Disabled (`BLE_RELAY_EXPERIMENTAL_ENABLED=false`) | NOT TESTED | Research only; cannot guarantee offline rescue |

> **Important:** The backend deliberately downgrades client-submitted `integration_tier: "VERIFIED"` to `"EXPERIMENTAL"` so unverified hardware cannot self-attest as certified.
