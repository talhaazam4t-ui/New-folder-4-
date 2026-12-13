"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function VoiceOsAdminHandoffRedirectPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/admin?tab=voice_os&section=handoff");
  }, [router]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 text-sm text-slate-300">
      Opening Voice OS Handoff Queue inside TeloxTech Admin...
    </div>
  );
}
