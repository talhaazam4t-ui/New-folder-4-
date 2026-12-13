"use client";

import React from "react";
import { VoiceOsAuthProvider } from "@/context/VoiceOsAuthContext";
import { ToastProvider } from "@/components/voice-os/ui/ToastProvider";
import { VoiceOsShell } from "@/components/voice-os/layout/VoiceOsShell";

export default function VoiceOsLayout({ children }: { children: React.ReactNode }) {
  return (
    <ToastProvider>
      <VoiceOsAuthProvider>
        <VoiceOsShell>{children}</VoiceOsShell>
      </VoiceOsAuthProvider>
    </ToastProvider>
  );
}
