"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useVoiceOsAuth } from "@/context/VoiceOsAuthContext";

export default function VoiceOsIndexPage() {
  const router = useRouter();
  const { user, loading } = useVoiceOsAuth();

  useEffect(() => {
    if (loading || !user) return;
    if (user.is_super_admin) {
      router.replace("/voice-os/admin");
    } else if (user.role === "human_rep") {
      router.replace("/voice-os/admin/handoff");
    } else {
      router.replace("/voice-os/client");
    }
  }, [loading, router, user]);

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-600">
      Routing to your Voice OS console...
    </div>
  );
}
