/**
 * Platform-appropriate secure token storage using OS Keychain / Android Keystore.
 * NEVER persist access or refresh tokens in unencrypted AsyncStorage.
 */

import * as SecureStore from "expo-secure-store";

const ACCESS_TOKEN_KEY = "aegis_access_token";
const REFRESH_TOKEN_KEY = "aegis_refresh_token";
const USER_EMAIL_KEY = "aegis_user_email";

export interface StoredSession {
  accessToken: string;
  refreshToken: string;
  email: string;
}

export async function saveSession(session: StoredSession): Promise<void> {
  await SecureStore.setItemAsync(ACCESS_TOKEN_KEY, session.accessToken);
  await SecureStore.setItemAsync(REFRESH_TOKEN_KEY, session.refreshToken);
  await SecureStore.setItemAsync(USER_EMAIL_KEY, session.email);
}

export async function loadSession(): Promise<StoredSession | null> {
  const accessToken = await SecureStore.getItemAsync(ACCESS_TOKEN_KEY);
  const refreshToken = await SecureStore.getItemAsync(REFRESH_TOKEN_KEY);
  const email = await SecureStore.getItemAsync(USER_EMAIL_KEY);
  if (!accessToken || !refreshToken) return null;
  return { accessToken, refreshToken, email: email || "" };
}

export async function clearSession(): Promise<void> {
  await SecureStore.deleteItemAsync(ACCESS_TOKEN_KEY);
  await SecureStore.deleteItemAsync(REFRESH_TOKEN_KEY);
  await SecureStore.deleteItemAsync(USER_EMAIL_KEY);
}
