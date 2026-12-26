"use client";

import React, { useEffect, useState } from "react";
import { Building2 } from "lucide-react";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosTenantConfig } from "@/lib/voice-os/types";
import { InboundPromptBoxBuilder } from "@/components/voice-os/InboundPromptBoxBuilder";
import { OutboundPlaybookBoxBuilder } from "./OutboundPlaybookBoxBuilder";

export function VoiceOsPromptBoxesSection() {
  const [tenants, setTenants] = useState<VosTenantConfig[]>([]);
  const [selectedTenantId, setSelectedTenantId] = useState<string>("");

  useEffect(() => {
    void (async () => {
      try {
        const res = await voiceOsApi.admin.listTenants();
        const list = res.items || [];
        setTenants(list);
        if (list.length > 0) setSelectedTenantId(list[0].tenant_id);
      } catch {
        setTenants([]);
      }
    })();
  }, []);

  return (
    <div className="space-y-6">
      <OutboundPlaybookBoxBuilder />

      <div className="space-y-3">
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs font-bold text-white">
            <Building2 className="h-4 w-4 text-emerald-400" />
            <span>Configure Any Client&apos;s Inbound Receptionist Boxes (Admin Override)</span>
          </div>
          <select
            value={selectedTenantId}
            onChange={(e) => setSelectedTenantId(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-white min-w-[220px]"
          >
            {tenants.length === 0 && <option value="">No Voice OS tenants found</option>}
            {tenants.map((t) => (
              <option key={t.tenant_id} value={t.tenant_id}>
                {t.business_name} ({t.tenant_id.slice(0, 8)})
              </option>
            ))}
          </select>
        </div>

        {selectedTenantId && <InboundPromptBoxBuilder mode="admin" tenantId={selectedTenantId} />}
      </div>
    </div>
  );
}
