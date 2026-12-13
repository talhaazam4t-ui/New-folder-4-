"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function VoiceOsAdminTenantsRedirectPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/admin?tab=voice_os&section=tenants");
  }, [router]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 text-sm text-slate-300">
      Opening Voice OS Tenants inside TeloxTech Admin...
    </div>
  );
}
