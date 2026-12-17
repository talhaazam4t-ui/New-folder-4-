"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Room, RoomEvent, Track } from "livekit-client";
import {
  Ban,
  BookOpen,
  CheckCircle2,
  Clock,
  Copy,
  Download,
  Globe,
  Layers,
  Loader2,
  MapPin,
  MessageCircle,
  Mic,
  MicOff,
  PhoneCall,
  PhoneForwarded,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { voiceOsApi } from "@/lib/voice-os/api";
import type { VosLead } from "@/lib/voice-os/types";

type SubView = "leads" | "playbooks" | "niches";
type LeadFilter = "all" | "ready_us" | "has_email" | "new" | "called";

interface NicheItem {
  niche_name: string;
  slug: string;
  category: string;
  file_path: string;
  source_repo?: string;
}

interface SalesStage {
  stage_number: string;
  title: string;
  guidance: string;
}

interface ObjectionCard {
  id: string;
  label: string;
  triggers: string[];
  framework: string;
  rebuttal: string;
}

interface NicheHook {
  niche: string;
  opening_hook: string;
  roi_anchor: string;
  diagnostic_question: string;
}

const NICHE_PRESETS = [
  "Dental Clinics",
  "HVAC Repair",
  "Roofing & Solar",
  "Law Firms",
  "Real Estate Agencies",
  "MedSpa & Aesthetics",
  "Auto Repair Shops",
  "Plumbing Services",
  "Chiropractors",
  "Veterinary Clinics",
  "Dermatology Clinics",
  "Electrical Contractors",
  "Garage Door Repair",
  "Pest Control",
  "Locksmiths",
  "Towing Services",
  "Landscaping & Lawn Care",
  "Cleaning Services",
  "Moving Companies",
  "Insurance Agencies",
  "Accounting & CPA Firms",
  "Mortgage Brokers",
  "Restaurants & Catering",
  "Salons & Barbers",
  "Fitness Studios & Gyms",
];

// Strictly USA & Canada high-converting service cities (+1)
const USA_CANADA_HOT_CITIES: { label: string; region: "US" | "CA" }[] = [
  { label: "Austin, TX", region: "US" },
  { label: "Miami, FL", region: "US" },
  { label: "Dallas, TX", region: "US" },
  { label: "Toronto, ON", region: "CA" },
  { label: "Chicago, IL", region: "US" },
  { label: "Phoenix, AZ", region: "US" },
  { label: "Houston, TX", region: "US" },
  { label: "Atlanta, GA", region: "US" },
  { label: "Los Angeles, CA", region: "US" },
  { label: "New York, NY", region: "US" },
  { label: "Seattle, WA", region: "US" },
  { label: "Denver, CO", region: "US" },
  { label: "San Diego, CA", region: "US" },
  { label: "Tampa, FL", region: "US" },
  { label: "Orlando, FL", region: "US" },
  { label: "Charlotte, NC", region: "US" },
  { label: "Las Vegas, NV", region: "US" },
  { label: "Nashville, TN", region: "US" },
  { label: "Boston, MA", region: "US" },
  { label: "Vancouver, BC", region: "CA" },
  { label: "Calgary, AB", region: "CA" },
  { label: "Montreal, QC", region: "CA" },
];

const NICHE_CATEGORIES = [
  { id: "", label: "All Categories" },
  { id: "healthcare", label: "Healthcare & Dental" },
  { id: "local_services", label: "Local & Home Services" },
  { id: "real_estate", label: "Real Estate & Mortgage" },
  { id: "legal", label: "Legal & Compliance" },
  { id: "sales_marketing", label: "Sales & Marketing" },
  { id: "reception_support", label: "Reception & Support" },
  { id: "finance_accounting", label: "Finance & Insurance" },
  { id: "travel_hospitality", label: "Restaurants & Travel" },
];

export function VoiceOsLeadDataSection() {
  const [subView, setSubView] = useState<SubView>("leads");

  // Discovery form state
  const [niche, setNiche] = useState("Dental Clinics");
  const [city, setCity] = useState("Austin, TX");
  const [countryCode, setCountryCode] = useState("US");
  const [maxResults, setMaxResults] = useState(15);
  const [extractEmails, setExtractEmails] = useState(true);
  const [showAllNiches, setShowAllNiches] = useState(false);
  const [showAllCities, setShowAllCities] = useState(false);

  // Queue & bulk selection state
  const [scraperOnline, setScraperOnline] = useState<boolean | null>(null);
  const [loading, setLoading] = useState(false);
  const [searching, setSearching] = useState(false);
  const [ringingLinphone, setRingingLinphone] = useState(false);
  const [testingCloserPhone, setTestingCloserPhone] = useState(false);
  const [browserCallState, setBrowserCallState] = useState<"idle" | "connecting" | "live">("idle");
  const [browserCallMode, setBrowserCallMode] = useState<"closer" | "receptionist" | null>(null);
  const [usClock, setUsClock] = useState<{ label: string; isPrime: boolean }>({ label: "", isPrime: false });
  const livekitRoomRef = useRef<Room | null>(null);
  const audioHostRef = useRef<HTMLDivElement | null>(null);
  const [callingId, setCallingId] = useState<string | null>(null);
  const [leads, setLeads] = useState<VosLead[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [leadFilter, setLeadFilter] = useState<LeadFilter>("all");
  const [leadSearch, setLeadSearch] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Review Pitch & Call Modal state
  const [reviewLead, setReviewLead] = useState<VosLead | null>(null);
  const [editedPitch, setEditedPitch] = useState("");
  const [whatsappLine, setWhatsappLine] = useState("03238300330 (+92 323 8300330)");
  const [confirmTcpa, setConfirmTcpa] = useState(false);

  // Outbound Playbooks state
  const [playbooksLoading, setPlaybooksLoading] = useState(false);
  const [salesStages, setSalesStages] = useState<SalesStage[]>([]);
  const [gatekeeperScript, setGatekeeperScript] = useState("");
  const [battlecards, setBattlecards] = useState<ObjectionCard[]>([]);
  const [nicheHooks, setNicheHooks] = useState<NicheHook[]>([]);

  // 655 Niche Prompts state
  const [nichesLoading, setNichesLoading] = useState(false);
  const [nicheQuery, setNicheQuery] = useState("");
  const [nicheCategory, setNicheCategory] = useState("");
  const [nicheItems, setNicheItems] = useState<NicheItem[]>([]);
  const [nicheTotal, setNicheTotal] = useState(0);

  const loadLeadsData = useCallback(async () => {
    setLoading(true);
    try {
      const [healthRes, leadsRes] = await Promise.all([
        voiceOsApi.leads.gmapsHealth().catch(() => ({ reachable: false })),
        voiceOsApi.leads.list().catch(() => ({ items: [], count: 0 })),
      ]);
      setScraperOnline(Boolean(healthRes.reachable));
      setLeads(leadsRes.items || []);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadPlaybooks = useCallback(async () => {
    setPlaybooksLoading(true);
    try {
      const [closerDoc, cardsDoc, hooksDoc] = await Promise.all([
        voiceOsApi.promptTemplates.getOutboundPlaybooks("salesgpt_7stage_closer"),
        voiceOsApi.promptTemplates.getOutboundPlaybooks("objection_battlecards"),
        voiceOsApi.promptTemplates.getOutboundPlaybooks("niche_pitch_hooks"),
      ]);
      setSalesStages((closerDoc.stages as SalesStage[]) || []);
      setGatekeeperScript(String(closerDoc.gatekeeper_protocol || ""));
      setBattlecards((cardsDoc.battlecards as ObjectionCard[]) || []);
      setNicheHooks((hooksDoc.niches as NicheHook[]) || []);
    } catch {
      // ignore silently
    } finally {
      setPlaybooksLoading(false);
    }
  }, []);

  const loadNiches = useCallback(async (q: string, cat: string) => {
    setNichesLoading(true);
    try {
      const res = await voiceOsApi.promptTemplates.listNiches({
        q: q.trim() || undefined,
        category: cat || undefined,
        limit: 120,
      });
      setNicheItems(res.items || []);
      setNicheTotal(res.total_available || res.count || 0);
    } catch {
      setNicheItems([]);
    } finally {
      setNichesLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadLeadsData();
  }, [loadLeadsData]);

  useEffect(() => {
    const updateUsClock = () => {
      try {
        const now = new Date();
        const timeStr = new Intl.DateTimeFormat("en-US", {
          timeZone: "America/New_York",
          hour: "2-digit",
          minute: "2-digit",
          hour12: true,
        }).format(now);
        const parts = new Intl.DateTimeFormat("en-US", {
          timeZone: "America/New_York",
          weekday: "short",
          hour: "2-digit",
          hour12: false,
        }).formatToParts(now);
        const weekday = parts.find((p) => p.type === "weekday")?.value || "";
        const hourNum = Number(parts.find((p) => p.type === "hour")?.value || "0");
        const isWeekday = !["Sat", "Sun"].includes(weekday);
        const isPrime = isWeekday && hourNum >= 9 && hourNum < 17;
        setUsClock({
          label: `US EST: ${timeStr} • ${isPrime ? "Prime Calling Window" : "Outside 9-5 US Hours"}`,
          isPrime,
        });
      } catch {
        setUsClock({ label: "US EST: 9 AM - 5 PM Calling Window", isPrime: false });
      }
    };
    updateUsClock();
    const timer = window.setInterval(updateUsClock, 30000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (subView === "playbooks" && battlecards.length === 0) {
      void loadPlaybooks();
    }
    if (subView === "niches" && nicheItems.length === 0) {
      void loadNiches(nicheQuery, nicheCategory);
    }
  }, [subView, battlecards.length, nicheItems.length, loadPlaybooks, loadNiches, nicheQuery, nicheCategory]);

  const filteredLeads = useMemo(() => {
    const q = leadSearch.trim().toLowerCase();
    return leads.filter((lead) => {
      if (leadFilter === "ready_us" && (!lead.phone_e164?.startsWith("+1") || lead.dnc_flag)) return false;
      if (leadFilter === "has_email" && !lead.email) return false;
      if (leadFilter === "new" && lead.status !== "new") return false;
      if (leadFilter === "called" && lead.status === "new") return false;
      if (q) {
        const hay = `${lead.business_name} ${lead.phone_e164} ${lead.email || ""} ${lead.category || ""} ${lead.city || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [leads, leadFilter, leadSearch]);

  const handleDiscover = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!niche.trim() || !city.trim()) return;
    setSearching(true);
    setErrorMsg(null);
    setStatusMsg("Running gosom/google-maps-scraper (Google Maps + website emails)... takes ~25-55s.");
    try {
      const res = await voiceOsApi.leads.discoverGmaps({
        niche: niche.trim(),
        city: city.trim(),
        country_code: countryCode,
        depth: 1,
        extract_emails: extractEmails,
        max_results: maxResults,
      });
      setStatusMsg(
        `Saved ${res.saved_count} verified leads (${res.skipped_duplicates} duplicates, ${res.skipped_dnc} DNC skipped). Review & click 'Review & Call' below.`
      );
      await loadLeadsData();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Google Maps discovery failed");
      setStatusMsg(null);
    } finally {
      setSearching(false);
    }
  };

  const handleTestRingLinphone = async () => {
    setRingingLinphone(true);
    setErrorMsg(null);
    try {
      const res = await voiceOsApi.admin.testRingLinphone();
      setStatusMsg(`Ringing your Linphone Mobile App (Extension ${res.linphone_ext}) in room ${res.room_name}!`);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to ring Linphone extension 1001");
    } finally {
      setRingingLinphone(false);
    }
  };

  const handleTestCloserOnLinphone = async () => {
    setTestingCloserPhone(true);
    setErrorMsg(null);
    try {
      const res = await voiceOsApi.admin.testOutboundCloserLinphone({
        lead_business_name: `Mock ${niche || "Dental"} Clinic`,
        lead_category: niche || "Dental Clinics",
        lead_city: city || "Austin, TX",
      });
      setStatusMsg(
        `Outbound Closer AI is ringing your Linphone (${res.linphone_ext}) for ${res.lead_business_name}! Answer on mobile and test objections ($0 cost).`
      );
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to start Linphone Outbound Closer test");
    } finally {
      setTestingCloserPhone(false);
    }
  };

  const stopBrowserCloserTest = useCallback(() => {
    if (livekitRoomRef.current) {
      void livekitRoomRef.current.disconnect();
      livekitRoomRef.current = null;
    }
    if (audioHostRef.current) {
      audioHostRef.current.innerHTML = "";
    }
    setBrowserCallState("idle");
    setBrowserCallMode(null);
  }, []);

  useEffect(() => {
    return () => {
      stopBrowserCloserTest();
    };
  }, [stopBrowserCloserTest]);

  const startBrowserSandboxCall = async (mode: "closer" | "receptionist") => {
    if (browserCallState !== "idle") {
      stopBrowserCloserTest();
      setStatusMsg("Browser sandbox test call ended.");
      return;
    }
    setBrowserCallState("connecting");
    setBrowserCallMode(mode);
    setErrorMsg(null);
    try {
      let livekitUrl = "";
      let token = "";
      let bannerText = "";

      if (mode === "closer") {
        const res = await voiceOsApi.admin.testOutboundCloserWeb({
          lead_business_name: `Mock ${niche || "Dental"} Business`,
          lead_category: niche || "Dental Clinics",
          lead_city: city || "Austin, TX",
        });
        livekitUrl = res.livekit_url;
        token = res.token;
        bannerText = `Live Browser Outbound Closer connected (${res.lead_category} in ${city})! Speak into your mic and test any objection ($0 cost).`;
      } else {
        const res = await voiceOsApi.client.startWebTestSession();
        livekitUrl = res.livekit_url;
        token = res.token;
        bannerText = `Live Browser Client AI Receptionist connected (room ${res.room_name})! Speak as a caller to test greeting & booking ($0 cost).`;
      }

      const room = new Room({ adaptiveStream: true, dynacast: true });
      livekitRoomRef.current = room;
      room.on(RoomEvent.TrackSubscribed, (track) => {
        if (track.kind === Track.Kind.Audio && audioHostRef.current) {
          const el = track.attach();
          el.autoplay = true;
          audioHostRef.current.appendChild(el);
        }
      });
      room.on(RoomEvent.Disconnected, () => {
        setBrowserCallState("idle");
        setBrowserCallMode(null);
      });
      await room.connect(livekitUrl, token);
      await room.localParticipant.setMicrophoneEnabled(true);
      setBrowserCallState("live");
      setStatusMsg(bannerText);
    } catch (err: unknown) {
      stopBrowserCloserTest();
      setErrorMsg(err instanceof Error ? err.message : "Browser mic test failed — allow microphone permission.");
    }
  };

  const openReviewModal = (lead: VosLead) => {
    setReviewLead(lead);
    setEditedPitch(
      lead.website_summary ||
        `Calling ${lead.business_name} (${lead.category || "local business"}) to offer 24/7 AI Receptionist backup so zero after-hours calls hit voicemail.`
    );
    setConfirmTcpa(false);
    setErrorMsg(null);
  };

  const handleConfirmAndDial = async () => {
    if (!reviewLead || !confirmTcpa) return;
    setCallingId(reviewLead.id);
    setErrorMsg(null);
    try {
      const res = await voiceOsApi.leads.approveAndCall(reviewLead.id, {
        confirm_compliance: true,
        edited_script_summary: editedPitch.trim() || undefined,
        whatsapp_contact_number: whatsappLine.trim() || "03238300330 (+92 323 8300330)",
      });
      setStatusMsg(
        `Live AI Closer call dispatched to ${reviewLead.business_name} (${res.phone_e164}). Warm transfer to Linphone Ext 1001 armed!`
      );
      setReviewLead(null);
      await loadLeadsData();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to dispatch call");
    } finally {
      setCallingId(null);
    }
  };

  const handleQuickDnc = async (lead: VosLead) => {
    try {
      await voiceOsApi.leads.addDnc({
        phone_e164: lead.phone_e164,
        reason: "Marked Do-Not-Call from Admin Lead Queue",
        source: "manual_admin",
      });
      setStatusMsg(`${lead.phone_e164} added to Do-Not-Call registry.`);
      await loadLeadsData();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to add DNC");
    }
  };

  const handleBulkDnc = async () => {
    const targets = leads.filter((l) => selectedIds.includes(l.id) && !l.dnc_flag);
    if (targets.length === 0) return;
    setErrorMsg(null);
    for (const l of targets) {
      await voiceOsApi.leads.addDnc({
        phone_e164: l.phone_e164,
        reason: "Bulk DNC from Admin Lead Queue",
        source: "manual_admin",
      });
    }
    setSelectedIds([]);
    setStatusMsg(`${targets.length} numbers added to Do-Not-Call registry.`);
    await loadLeadsData();
  };

  const handleCopy = (val: string, label: string) => {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      void navigator.clipboard.writeText(val);
      setStatusMsg(`Copied ${label}: ${val}`);
    }
  };

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const toggleSelectAllVisible = () => {
    const visibleIds = filteredLeads.slice(0, 60).map((l) => l.id);
    const allSelected = visibleIds.length > 0 && visibleIds.every((id) => selectedIds.includes(id));
    setSelectedIds(allSelected ? [] : visibleIds);
  };

  const handleExportCsv = (onlySelected = false) => {
    const source = onlySelected ? leads.filter((l) => selectedIds.includes(l.id)) : filteredLeads;
    if (source.length === 0) return;
    const headers = ["business_name", "phone_e164", "email", "website_url", "category", "city", "status"];
    const rows = source.map((l) =>
      [l.business_name, l.phone_e164, l.email || "", l.website_url || "", l.category || "", l.city || "", l.status]
        .map((val) => `"${String(val).replace(/"/g, '""')}"`)
        .join(",")
    );
    const blob = new Blob([[headers.join(","), ...rows].join("\n")], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `teloxtech-voice-leads-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const visibleNiches = showAllNiches ? NICHE_PRESETS : NICHE_PRESETS.slice(0, 8);
  const visibleCities = showAllCities ? USA_CANADA_HOT_CITIES : USA_CANADA_HOT_CITIES.slice(0, 8);

  return (
    <div className="space-y-5">
      {/* Top Sub-View Switcher + Linphone Human Fallback Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-950 p-3">
        <div className="flex flex-wrap gap-1.5">
          <button
            type="button"
            onClick={() => setSubView("leads")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              subView === "leads"
                ? "bg-emerald-600 text-white"
                : "border border-slate-800 bg-slate-900 text-slate-300 hover:text-white"
            }`}
          >
            <MapPin className="h-3.5 w-3.5" />
            1. Find &amp; Call Leads ({leads.length})
          </button>
          <button
            type="button"
            onClick={() => setSubView("playbooks")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              subView === "playbooks"
                ? "bg-emerald-600 text-white"
                : "border border-slate-800 bg-slate-900 text-slate-300 hover:text-white"
            }`}
          >
            <BookOpen className="h-3.5 w-3.5" />
            2. Outbound Playbooks (12 Battlecards)
          </button>
          <button
            type="button"
            onClick={() => setSubView("niches")}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
              subView === "niches"
                ? "bg-emerald-600 text-white"
                : "border border-slate-800 bg-slate-900 text-slate-300 hover:text-white"
            }`}
          >
            <Layers className="h-3.5 w-3.5" />
            3. 655 Niche Voice Prompts
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {usClock.label && (
            <span
              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[10px] font-bold border ${
                usClock.isPrime
                  ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                  : "bg-amber-500/15 text-amber-300 border-amber-500/30"
              }`}
            >
              <Clock className="h-3 w-3" />
              {usClock.label}
            </span>
          )}
          <button
            type="button"
            onClick={() => void handleTestRingLinphone()}
            disabled={ringingLinphone}
            title="Test ring your Linphone Mobile App (Extension 1001)"
            className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-2.5 py-1 text-[11px] font-semibold text-sky-300 hover:bg-sky-500/20 disabled:opacity-50"
          >
            {ringingLinphone ? <Loader2 className="h-3 w-3 animate-spin" /> : <PhoneForwarded className="h-3 w-3" />}
            Test Ring Linphone (1001)
          </button>
          <span
            className={`rounded-full px-2.5 py-1 text-[10px] font-bold uppercase border ${
              scraperOnline === true
                ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
                : scraperOnline === false
                ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
                : "bg-slate-800 text-slate-400 border-slate-700"
            }`}
          >
            {scraperOnline === true ? "gosom Engine Online" : scraperOnline === false ? "Engine Offline" : "Checking..."}
          </span>
        </div>
      </div>

      {/* SUB-VIEW 1: FIND & CALL LEADS */}
      {subView === "leads" && (
        <>
          {/* $0-Cost Live Agent Testing Sandbox (Client Receptionist + Outbound Closer) */}
          <div className="rounded-xl border border-sky-500/30 bg-slate-950 p-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <span className="rounded-full bg-sky-500/20 px-2 py-0.5 text-[10px] font-bold uppercase text-sky-300 border border-sky-500/30">
                  $0-Cost Live Testing Sandbox
                </span>
                <span className="text-xs font-bold text-white">Test Both AI Agents From Pakistan Before Live US Calls</span>
              </div>
              <p className="text-[11px] text-slate-400 mt-1">
                <strong>Client AI Receptionist:</strong> Dial <code className="text-emerald-300 font-bold">1002</code> from your Linphone mobile app ($0).{" "}
                <strong>Outbound Closer ({niche}):</strong> Click a button to roleplay as a US owner &amp; test all 12 objection battlecards!
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void handleTestCloserOnLinphone()}
                disabled={testingCloserPhone}
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-600/20 border border-sky-500/40 px-3 py-1.5 text-xs font-semibold text-sky-200 hover:bg-sky-600 hover:text-white disabled:opacity-50"
              >
                {testingCloserPhone ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <PhoneCall className="h-3.5 w-3.5" />}
                Ring Linphone (Mock US Lead)
              </button>
              <button
                type="button"
                onClick={() => void startBrowserSandboxCall("receptionist")}
                disabled={browserCallState !== "idle" && browserCallMode !== "receptionist"}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition disabled:opacity-40 ${
                  browserCallState === "live" && browserCallMode === "receptionist"
                    ? "bg-red-600 text-white hover:bg-red-500"
                    : "bg-indigo-600/20 border border-indigo-500/40 text-indigo-200 hover:bg-indigo-600 hover:text-white"
                }`}
              >
                {browserCallState === "connecting" && browserCallMode === "receptionist" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : browserCallState === "live" && browserCallMode === "receptionist" ? (
                  <MicOff className="h-3.5 w-3.5" />
                ) : (
                  <Mic className="h-3.5 w-3.5" />
                )}
                {browserCallState === "live" && browserCallMode === "receptionist"
                  ? "End Receptionist Call"
                  : browserCallState === "connecting" && browserCallMode === "receptionist"
                  ? "Connecting Mic..."
                  : "Test Receptionist (Browser Mic)"}
              </button>
              <button
                type="button"
                onClick={() => void startBrowserSandboxCall("closer")}
                disabled={browserCallState !== "idle" && browserCallMode !== "closer"}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition disabled:opacity-40 ${
                  browserCallState === "live" && browserCallMode === "closer"
                    ? "bg-red-600 text-white hover:bg-red-500"
                    : "bg-emerald-600/20 border border-emerald-500/40 text-emerald-200 hover:bg-emerald-600 hover:text-white"
                }`}
              >
                {browserCallState === "connecting" && browserCallMode === "closer" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : browserCallState === "live" && browserCallMode === "closer" ? (
                  <MicOff className="h-3.5 w-3.5" />
                ) : (
                  <Mic className="h-3.5 w-3.5" />
                )}
                {browserCallState === "live" && browserCallMode === "closer"
                  ? "End Closer Call"
                  : browserCallState === "connecting" && browserCallMode === "closer"
                  ? "Connecting Mic..."
                  : "Test Closer (Browser Mic)"}
              </button>
            </div>
            <div ref={audioHostRef} className="hidden" />
          </div>

          <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-sm font-bold text-white flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-emerald-400" />
                  1-Click USA &amp; Canada Google Maps Lead Finder
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  25 High-ROI Niches &amp; 22 Hot USA/Canada Cities (+1) — pulls verified phones, websites &amp; emails ($0 API cost). Hot leads warm-transfer live to your Linphone Ext 1001.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void loadLeadsData()}
                disabled={loading}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:text-white"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
                Refresh
              </button>
            </div>

            {/* 1-Click Niche & USA/Canada City Chips */}
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[10px] font-bold uppercase text-slate-500 mr-1">
                  Niches ({NICHE_PRESETS.length}):
                </span>
                {visibleNiches.map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => setNiche(preset)}
                    className={`rounded-full px-2.5 py-1 text-[11px] font-medium transition ${
                      niche === preset
                        ? "bg-emerald-600/25 text-emerald-300 border border-emerald-500/40"
                        : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-white"
                    }`}
                  >
                    {preset}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setShowAllNiches((v) => !v)}
                  className="rounded-full px-2.5 py-1 text-[11px] font-semibold text-emerald-400 hover:underline"
                >
                  {showAllNiches ? "Show Less" : `+${NICHE_PRESETS.length - 8} More`}
                </button>
              </div>

              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[10px] font-bold uppercase text-slate-500 mr-1">
                  USA &amp; Canada Hot Cities ({USA_CANADA_HOT_CITIES.length}):
                </span>
                {visibleCities.map((c) => (
                  <button
                    key={c.label}
                    type="button"
                    onClick={() => {
                      setCity(c.label);
                      setCountryCode(c.region);
                    }}
                    className={`rounded-full px-2.5 py-1 text-[11px] font-medium transition ${
                      city === c.label
                        ? "bg-sky-600/25 text-sky-300 border border-sky-500/40"
                        : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-white"
                    }`}
                  >
                    {c.label}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setShowAllCities((v) => !v)}
                  className="rounded-full px-2.5 py-1 text-[11px] font-semibold text-sky-400 hover:underline"
                >
                  {showAllCities ? "Show Less" : `+${USA_CANADA_HOT_CITIES.length - 8} More`}
                </button>
              </div>
            </div>

            <form onSubmit={handleDiscover} className="grid grid-cols-1 md:grid-cols-12 gap-3 pt-1">
              <div className="md:col-span-4">
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">Business Niche</label>
                <input
                  value={niche}
                  onChange={(e) => setNiche(e.target.value)}
                  placeholder="e.g. Dental Clinics, HVAC Repair"
                  className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
                  required
                />
              </div>
              <div className="md:col-span-4">
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">USA / Canada City &amp; State</label>
                <input
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  placeholder="e.g. Austin, TX or Toronto, ON"
                  className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
                  required
                />
              </div>
              <div className="md:col-span-2">
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">Country (+1)</label>
                <select
                  value={countryCode}
                  onChange={(e) => setCountryCode(e.target.value)}
                  className="w-full rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-2 text-xs text-white"
                >
                  <option value="US">USA (+1)</option>
                  <option value="CA">Canada (+1)</option>
                </select>
              </div>
              <div className="md:col-span-2">
                <label className="block text-[11px] font-semibold text-slate-400 mb-1">Max Leads</label>
                <input
                  type="number"
                  min={1}
                  max={50}
                  value={maxResults}
                  onChange={(e) => setMaxResults(Number(e.target.value) || 15)}
                  className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white"
                />
              </div>
              <div className="md:col-span-12 flex flex-wrap items-center justify-between gap-3 pt-1">
                <label className="inline-flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={extractEmails}
                    onChange={(e) => setExtractEmails(e.target.checked)}
                    className="rounded border-slate-700 bg-slate-900 text-emerald-500"
                  />
                  Extract website emails &amp; attach ROI Niche Pitch Hook
                </label>
                <button
                  type="submit"
                  disabled={searching}
                  className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  {searching ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
                  {searching ? "Scraping Google Maps..." : "Find Verified Leads"}
                </button>
              </div>
            </form>

            {statusMsg && (
              <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300 flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                <span>{statusMsg}</span>
              </div>
            )}
            {errorMsg && (
              <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-300">
                {errorMsg}
              </div>
            )}
          </div>

          {/* Lead Queue with Bulk Actions, Smart Filters & Copy/WhatsApp Utilities */}
          <div className="rounded-xl border border-slate-800 bg-slate-950 overflow-hidden">
            <div className="p-4 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                <h4 className="text-xs font-bold text-white uppercase tracking-wider">
                  Approval Queue ({filteredLeads.length} / {leads.length})
                </h4>
                <div className="flex flex-wrap gap-1 ml-2">
                  {(
                    [
                      ["all", "All"],
                      ["ready_us", "Ready (+1)"],
                      ["has_email", "Has Email"],
                      ["new", "New"],
                      ["called", "Called"],
                    ] as [LeadFilter, string][]
                  ).map(([id, label]) => (
                    <button
                      key={id}
                      type="button"
                      onClick={() => setLeadFilter(id)}
                      className={`rounded-md px-2 py-1 text-[11px] font-semibold ${
                        leadFilter === id
                          ? "bg-emerald-600/25 text-emerald-300 border border-emerald-500/40"
                          : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-white"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {selectedIds.length > 0 && (
                  <>
                    <button
                      type="button"
                      onClick={() => void handleBulkDnc()}
                      className="inline-flex items-center gap-1 rounded-lg border border-red-500/40 bg-red-500/10 px-2.5 py-1.5 text-[11px] font-semibold text-red-300 hover:bg-red-500/20"
                    >
                      <Ban className="h-3 w-3" />
                      Bulk DNC ({selectedIds.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => handleExportCsv(true)}
                      className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1.5 text-[11px] font-semibold text-emerald-300 hover:bg-emerald-500/20"
                    >
                      <Download className="h-3 w-3" />
                      Export Selected ({selectedIds.length})
                    </button>
                  </>
                )}
                <input
                  value={leadSearch}
                  onChange={(e) => setLeadSearch(e.target.value)}
                  placeholder="Search business or phone..."
                  className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-white focus:border-emerald-500 focus:outline-none w-48"
                />
                <button
                  type="button"
                  onClick={() => handleExportCsv(false)}
                  disabled={filteredLeads.length === 0}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:text-white disabled:opacity-40"
                >
                  <Download className="h-3.5 w-3.5" />
                  CSV
                </button>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-900/80 text-[11px] uppercase text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="px-3 py-2.5 w-8">
                      <input
                        type="checkbox"
                        checked={
                          filteredLeads.slice(0, 60).length > 0 &&
                          filteredLeads.slice(0, 60).every((l) => selectedIds.includes(l.id))
                        }
                        onChange={toggleSelectAllVisible}
                        className="rounded border-slate-700 bg-slate-900 text-emerald-500"
                      />
                    </th>
                    <th className="px-4 py-2.5">Business</th>
                    <th className="px-4 py-2.5">Phone &amp; Email</th>
                    <th className="px-4 py-2.5">Category &amp; City</th>
                    <th className="px-4 py-2.5">Status</th>
                    <th className="px-4 py-2.5 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {filteredLeads.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                        No matching leads. Click a Niche + USA/Canada City chip above and hit &quot;Find Verified Leads&quot;.
                      </td>
                    </tr>
                  ) : (
                    filteredLeads.slice(0, 60).map((lead) => {
                      const cleanWaDigits = (lead.phone_e164 || "").replace(/\D+/g, "");
                      return (
                        <tr key={lead.id} className="hover:bg-slate-900/40">
                          <td className="px-3 py-3">
                            <input
                              type="checkbox"
                              checked={selectedIds.includes(lead.id)}
                              onChange={() => toggleSelect(lead.id)}
                              className="rounded border-slate-700 bg-slate-900 text-emerald-500"
                            />
                          </td>
                          <td className="px-4 py-3">
                            <div className="font-semibold text-white">{lead.business_name}</div>
                            {lead.website_url && (
                              <a
                                href={lead.website_url.startsWith("http") ? lead.website_url : `https://${lead.website_url}`}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 text-[11px] text-emerald-400 hover:underline mt-0.5"
                              >
                                <Globe className="h-3 w-3" />
                                {lead.website_url.replace(/^https?:\/\//, "").slice(0, 32)}
                              </a>
                            )}
                          </td>
                          <td className="px-4 py-3 font-mono text-[11px] text-slate-200 space-y-0.5">
                            <div className="flex items-center gap-1.5">
                              <span>{lead.phone_e164}</span>
                              <button
                                type="button"
                                title="Copy phone"
                                onClick={() => handleCopy(lead.phone_e164, "phone")}
                                className="text-slate-500 hover:text-emerald-300"
                              >
                                <Copy className="h-3 w-3" />
                              </button>
                            </div>
                            {lead.email && (
                              <div className="flex items-center gap-1.5 text-slate-400 font-sans">
                                <span>{lead.email}</span>
                                <button
                                  type="button"
                                  title="Copy email"
                                  onClick={() => handleCopy(lead.email || "", "email")}
                                  className="text-slate-500 hover:text-emerald-300"
                                >
                                  <Copy className="h-3 w-3" />
                                </button>
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-slate-300">
                            <div>{lead.category || "Local Business"}</div>
                            <div className="text-[11px] text-slate-500">{lead.city || "—"}</div>
                          </td>
                          <td className="px-4 py-3">
                            <span
                              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase ${
                                lead.dnc_flag
                                  ? "bg-red-500/15 text-red-300"
                                  : lead.status === "new"
                                  ? "bg-sky-500/15 text-sky-300"
                                  : "bg-emerald-500/15 text-emerald-300"
                              }`}
                            >
                              {lead.dnc_flag ? "DNC" : lead.status}
                            </span>
                            {lead.call_outcome && (
                              <div className="text-[10px] text-slate-500 mt-0.5">{lead.call_outcome}</div>
                            )}
                            {lead.notes && (
                              <div
                                className="text-[10px] text-emerald-300/90 mt-0.5 max-w-[190px] truncate"
                                title={lead.notes}
                              >
                                {lead.notes}
                              </div>
                            )}
                          </td>
                          <td className="px-4 py-3 text-right">
                            <div className="inline-flex items-center gap-1.5">
                              <button
                                type="button"
                                disabled={callingId === lead.id || lead.dnc_flag || !lead.phone_e164?.startsWith("+1")}
                                onClick={() => openReviewModal(lead)}
                                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600/20 border border-emerald-500/40 px-3 py-1.5 text-[11px] font-semibold text-emerald-300 hover:bg-emerald-600 hover:text-white disabled:opacity-40"
                              >
                                {callingId === lead.id ? (
                                  <Loader2 className="h-3 w-3 animate-spin" />
                                ) : (
                                  <PhoneCall className="h-3 w-3" />
                                )}
                                Review &amp; Call
                              </button>
                              {cleanWaDigits && (
                                <a
                                  href={`https://wa.me/${cleanWaDigits}`}
                                  target="_blank"
                                  rel="noreferrer"
                                  title="Open WhatsApp chat"
                                  className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-400 hover:border-emerald-500/40 hover:text-emerald-300"
                                >
                                  <MessageCircle className="h-3.5 w-3.5" />
                                </a>
                              )}
                              {!lead.dnc_flag && (
                                <button
                                  type="button"
                                  title="Add to Do-Not-Call Registry"
                                  onClick={() => void handleQuickDnc(lead)}
                                  className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-400 hover:border-red-500/40 hover:text-red-300"
                                >
                                  <Ban className="h-3.5 w-3.5" />
                                </button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}

      {/* SUB-VIEW 2: OUTBOUND PLAYBOOKS & 12 OBJECTION BATTLECARDS */}
      {subView === "playbooks" && (
        <div className="space-y-4">
          {playbooksLoading ? (
            <div className="rounded-xl border border-slate-800 bg-slate-950 p-8 text-center text-xs text-slate-400">
              Loading SalesGPT stages &amp; 12 objection battlecards...
            </div>
          ) : (
            <>
              <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-3">
                <h3 className="text-sm font-bold text-white">SalesGPT 7-Stage Outbound Closer &amp; Gatekeeper Script</h3>
                {gatekeeperScript && (
                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                    <span className="font-bold uppercase text-[10px] block mb-1">Gatekeeper Navigation:</span>
                    {gatekeeperScript}
                  </div>
                )}
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-2.5">
                  {salesStages.map((st) => (
                    <div key={st.stage_number} className="rounded-lg border border-slate-800 bg-slate-900/70 p-3">
                      <div className="text-[11px] font-bold text-emerald-400">
                        Stage {st.stage_number}: {st.title}
                      </div>
                      <p className="text-[11px] text-slate-300 mt-1 leading-relaxed">{st.guidance}</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-3">
                <h3 className="text-sm font-bold text-white">
                  12 Live Objection Battlecards (Auto-Triggered in 0ms During Calls)
                </h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {battlecards.map((card) => (
                    <div key={card.id} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3.5 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-white">{card.label}</span>
                        <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                          {card.framework}
                        </span>
                      </div>
                      <p className="text-xs text-slate-300 leading-relaxed">&ldquo;{card.rebuttal}&rdquo;</p>
                      <div className="text-[10px] text-slate-500">
                        Triggers: {card.triggers.slice(0, 4).join(", ")}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-3">
                <h3 className="text-sm font-bold text-white">10 US/Canada Niche ROI Hooks ({nicheHooks.length})</h3>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {nicheHooks.map((h) => (
                    <div key={h.niche} className="rounded-lg border border-slate-800 bg-slate-900/60 p-3 space-y-1">
                      <div className="text-xs font-bold uppercase text-sky-300">{h.niche.replace(/_/g, " ")}</div>
                      <p className="text-[11px] text-slate-200">{h.opening_hook}</p>
                      <p className="text-[11px] text-emerald-300 font-medium">ROI: {h.roi_anchor}</p>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* SUB-VIEW 3: 655 NICHE VOICE PROMPTS LIBRARY */}
      {subView === "niches" && (
        <div className="rounded-xl border border-slate-800 bg-slate-950 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-bold text-white">
                655 Voice-Ready Niche Prompt Library ({nicheTotal} matched)
              </h3>
              <p className="text-xs text-slate-400">
                Includes field-tested phone scripts from jbrazy480, AmplifyAutomation, VapiAI &amp; awesome-chatgpt-prompts — auto-matched by Onboarding Agent.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                value={nicheQuery}
                onChange={(e) => setNicheQuery(e.target.value)}
                placeholder="Search e.g. dental, hvac, medspa..."
                className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-white focus:border-emerald-500 focus:outline-none w-52"
              />
              <select
                value={nicheCategory}
                onChange={(e) => {
                  setNicheCategory(e.target.value);
                  void loadNiches(nicheQuery, e.target.value);
                }}
                className="rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1.5 text-xs text-white"
              >
                {NICHE_CATEGORIES.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => void loadNiches(nicheQuery, nicheCategory)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                <Search className="h-3.5 w-3.5" />
                Search
              </button>
            </div>
          </div>

          {nichesLoading ? (
            <div className="py-8 text-center text-xs text-slate-400">Searching niche prompts...</div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5 max-h-[520px] overflow-y-auto pr-1">
              {nicheItems.map((item) => (
                <div
                  key={item.slug}
                  className="rounded-lg border border-slate-800 bg-slate-900/60 p-3 flex flex-col justify-between gap-1.5"
                >
                  <div className="text-xs font-semibold text-white">{item.niche_name}</div>
                  <div className="flex flex-wrap items-center justify-between gap-1 text-[10px]">
                    <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-300 uppercase">
                      {item.category.replace(/_/g, " ")}
                    </span>
                    <span className="font-mono text-slate-500">{item.slug}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* REVIEW PITCH & APPROVE CALL MODAL */}
      {reviewLead && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-xl rounded-2xl border border-emerald-500/30 bg-slate-950 p-5 shadow-2xl space-y-4">
            <div className="flex items-start justify-between gap-3 border-b border-slate-800 pb-3">
              <div>
                <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[10px] font-bold uppercase text-emerald-300">
                  Human Approval Gate • Live Closer + Linphone Transfer Armed
                </span>
                <h3 className="text-base font-bold text-white mt-1">{reviewLead.business_name}</h3>
                <p className="text-xs text-slate-400 font-mono">
                  {reviewLead.phone_e164} • {reviewLead.category || "Local Business"} • {reviewLead.city || "USA/Canada"}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setReviewLead(null)}
                className="rounded-lg border border-slate-800 bg-slate-900 p-1.5 text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="rounded-lg border border-slate-800 bg-slate-900/60 p-3 text-[11px] text-slate-300 flex items-center gap-2">
              <ShieldAlert className="h-4 w-4 text-emerald-400 shrink-0" />
              <span>
                Armed: <strong>SalesGPT 7-Stage Closer</strong> + <strong>12 Battlecards</strong> +{" "}
                <strong>Linphone Ext 1001 Warm Transfer</strong>.
              </span>
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                Custom Call Pitch / Opening Brief (Editable Before Dialing)
              </label>
              <textarea
                rows={4}
                value={editedPitch}
                onChange={(e) => setEditedPitch(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-900 p-2.5 text-xs text-white focus:border-emerald-500 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                WhatsApp Finalization Number (Read aloud when prospect is ready)
              </label>
              <input
                value={whatsappLine}
                onChange={(e) => setWhatsappLine(e.target.value)}
                className="w-full rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
              />
            </div>

            {!usClock.isPrime && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
                <strong>Off-Hours Warning ({usClock.label}):</strong> Abhi USA mein business hours nahi hain.
                Behtar answer rate ke liye <strong>9:00 AM EST (~7:00 PM PKT)</strong> par dial karein (ya sirf 24/7 emergency line ke liye neeche confirm karein).
              </div>
            )}

            <label className="flex items-start gap-2.5 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200 cursor-pointer">
              <input
                type="checkbox"
                checked={confirmTcpa}
                onChange={(e) => setConfirmTcpa(e.target.checked)}
                className="mt-0.5 rounded border-amber-500/40 bg-slate-900 text-emerald-500"
              />
              <span>
                I confirm TCPA/B2B compliance, calling-window eligibility, and authorize Voice OS to dial{" "}
                <strong>{reviewLead.phone_e164}</strong> now.
              </span>
            </label>

            <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-800">
              <button
                type="button"
                onClick={() => setReviewLead(null)}
                className="rounded-lg border border-slate-800 bg-slate-900 px-4 py-2 text-xs font-semibold text-slate-300 hover:text-white"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!confirmTcpa || callingId === reviewLead.id}
                onClick={() => void handleConfirmAndDial()}
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-bold text-white hover:bg-emerald-500 disabled:opacity-40"
              >
                {callingId === reviewLead.id ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <PhoneCall className="h-3.5 w-3.5" />
                )}
                Confirm &amp; Dial Now
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
