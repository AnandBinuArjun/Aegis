/**
 * Environment-configurable API endpoint for AEGIS Personal.
 * Android emulator reaches host localhost via 10.0.2.2; physical devices must use
 * the developer machine LAN IP or staging HTTPS URL.
 */

export interface MobileEnvConfig {
  apiBaseUrl: string;
  environment: "sandbox" | "staging" | "pilot";
  sandboxMode: boolean;
}

export const defaultMobileConfig: MobileEnvConfig = {
  apiBaseUrl: process.env.EXPO_PUBLIC_AEGIS_API_URL || "http://10.0.2.2:8000",
  environment: "sandbox",
  sandboxMode: true,
};
