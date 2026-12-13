"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

export default function VoiceOsAdminAliasPage() {
  const router = useRouter();

  useEffect(() => {
    router.replace("/voice-os/admin");
  }, [router]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 text-sm text-slate-600">
      Redirecting to Voice OS Admin Dashboard...
    </div>
  );
}
