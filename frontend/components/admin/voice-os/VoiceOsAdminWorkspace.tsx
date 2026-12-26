"use client";

import React, { useEffect, useState } from "react";
import { Activity, Building2, Headphones, MapPin, PhoneCall, Radio, Shield, SlidersHorizontal } from "lucide-react";
import { ToastProvider } from "@/components/voice-os/ui/ToastProvider";
import { VoiceOsOverviewSection, type VoiceOsSection } from "./VoiceOsOverviewSection";
import { VoiceOsTenantsSection } from "./VoiceOsTenantsSection";
import { VoiceOsPromptBoxesSection } from "./VoiceOsPromptBoxesSection";
import { VoiceOsNumbersSection } from "./VoiceOsNumbersSection";
import { VoiceOsHandoffSection } from "./VoiceOsHandoffSection";
import { VoiceOsLeadDataSection } from "./VoiceOsLeadDataSection";
import { VoiceOsDialerQaWorkspace } from "./VoiceOsDialerQaWorkspace";
import { VoiceOsAuditSection } from "./VoiceOsAuditSection";

export type { VoiceOsSection };

const SECTIONS: { id: VoiceOsSection; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: "overview", label: "Overview & Monitoring", icon: Activity },
  { id: "tenants", label: "Tenants & Prompts", icon: Building2 },
  { id: "prompt_boxes", label: "1-Click Prompt Boxes", icon: SlidersHorizontal },
  { id: "numbers", label: "SIP Number Pool", icon: Radio },
  { id: "handoff", label: "Live Handoff Queue", icon: Headphones },
  { id: "lead_data", label: "Lead Data (Google Maps)", icon: MapPin },
  { id: "dialer_qa", label: "Dialer & QA (4-Zone)", icon: PhoneCall },
  { id: "audit", label: "Audit Logs", icon: Shield },
];

export function VoiceOsAdminWorkspace({
  initialSection = "overview",
}: {
  initialSection?: VoiceOsSection;
}) {
  const [section, setSection] = useState<VoiceOsSection>(initialSection);

  useEffect(() => {
    setSection(initialSection);
  }, [initialSection]);

  return (
    <ToastProvider>
      <div className="space-y-6">
        <div className="rounded-xl border border-emerald-500/30 bg-slate-950 p-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <span className="rounded-full bg-emerald-500/20 px-2.5 py-0.5 text-[10px] font-bold uppercase text-emerald-300 border border-emerald-500/30">
                Open-Source Voice OS
              </span>
              <h2 className="text-base font-bold text-white">Unified Voice OS Control Center</h2>
            </div>
            <p className="text-xs text-slate-400 mt-0.5">
              SignalWire SIP, LiveKit WebRTC, Piper ONNX TTS, Tenants, Industry Prompts &amp; Handoffs — inside TeloxTech Admin.
            </p>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {SECTIONS.map((item) => {
              const Icon = item.icon;
              const active = section === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setSection(item.id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    active
                      ? "bg-emerald-600 text-white shadow-sm"
                      : "border border-slate-800 bg-slate-900 text-slate-300 hover:bg-slate-800 hover:text-white"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </div>
        </div>

        {section === "overview" && <VoiceOsOverviewSection onNavigateSection={setSection} />}
        {section === "tenants" && <VoiceOsTenantsSection />}
        {section === "prompt_boxes" && <VoiceOsPromptBoxesSection />}
        {section === "numbers" && <VoiceOsNumbersSection />}
        {section === "handoff" && <VoiceOsHandoffSection />}
        {section === "lead_data" && <VoiceOsLeadDataSection />}
        {section === "dialer_qa" && <VoiceOsDialerQaWorkspace />}
        {section === "audit" && <VoiceOsAuditSection />}
      </div>
    </ToastProvider>
  );
}
