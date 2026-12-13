"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { clearSession } from "@/lib/auth";
import { resolveAccessToken, voiceOsApi, VosApiError } from "@/lib/voice-os/api";
import { getVoiceOsSupabaseClient } from "@/lib/voice-os/supabase";
import type { VosMeResponse, VosPhoneNumber, VosTenantConfig } from "@/lib/voice-os/types";

interface VoiceOsAuthState {
  user: VosMeResponse["user"] | null;
  tenantId: string | null;
  tenantConfig: VosTenantConfig | null;
  phoneNumbers: VosPhoneNumber[];
  loading: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  signOut: () => Promise<void>;
}

const VoiceOsAuthContext = createContext<VoiceOsAuthState>({
  user: null,
  tenantId: null,
  tenantConfig: null,
  phoneNumbers: [],
  loading: true,
  error: null,
  refresh: async () => {},
  signOut: async () => {},
});

export function VoiceOsAuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<VosMeResponse["user"] | null>(null);
  const [tenantId, setTenantId] = useState<string | null>(null);
  const [tenantConfig, setTenantConfig] = useState<VosTenantConfig | null>(null);
  const [phoneNumbers, setPhoneNumbers] = useState<VosPhoneNumber[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const token = await resolveAccessToken();
      if (!token) {
        setUser(null);
        setTenantId(null);
        setTenantConfig(null);
        setPhoneNumbers([]);
        if (typeof window !== "undefined" && !window.location.pathname.startsWith("/login")) {
          window.location.href = "/login";
        }
        return;
      }
      const me = await voiceOsApi.client.me();
      setUser(me.user);
      setTenantId(me.tenant_id || null);
      setTenantConfig(me.tenant_config || null);
      setPhoneNumbers(me.phone_numbers || []);
    } catch (err) {
      if (err instanceof VosApiError && err.status === 401) {
        return;
      }
      setError(err instanceof Error ? err.message : "Failed to load Voice OS session");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const signOut = useCallback(async () => {
    const supa = getVoiceOsSupabaseClient();
    if (supa) {
      await supa.auth.signOut().catch(() => undefined);
    }
    clearSession();
    if (typeof window !== "undefined") {
      window.location.href = "/login";
    }
  }, []);

  return (
    <VoiceOsAuthContext.Provider
      value={{ user, tenantId, tenantConfig, phoneNumbers, loading, error, refresh, signOut }}
    >
      {children}
    </VoiceOsAuthContext.Provider>
  );
}

export function useVoiceOsAuth(): VoiceOsAuthState {
  return useContext(VoiceOsAuthContext);
}
