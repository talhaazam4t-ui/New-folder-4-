export type RiTab =
  | "overview"
  | "discovery"
  | "competitors"
  | "diagnosis"
  | "pdf_proposals"
  | "demo_studio"
  | "approvals"
  | "agents_jobs"
  | "settings_cost";

export interface RiCrawlSummary {
  pages_crawled?: Array<{ url: string; section: string; title?: string }>;
  emails_found?: string[];
  email_mx_status?: string;
  email_mx_hosts?: string[];
  mx_checked_at?: string;
  phones_found?: string[];
  contact_page_url?: string | null;
  booking_link_url?: string | null;
  booking_systems?: string[];
  support_channels?: string[];
  social_profiles?: Record<string, string>;
  services_extracted?: string[];
  hours_extracted?: string[];
  pricing_mentions?: string[];
  hiring_signals?: string[];
  expansion_signals?: string[];
  has_contact_form?: boolean;
  has_whatsapp_link?: boolean;
  sitemap_urls_discovered?: number;
  broken_links_count?: number;
  robots_status?: string;
  crawled_at?: string;
  cached?: boolean;
}

export interface RiLead {
  id: string;
  business_name: string;
  owner_name?: string | null;
  owner_title?: string | null;
  country: string;
  city: string;
  category: string;
  address?: string | null;
  phone?: string | null;
  email?: string | null;
  website?: string | null;
  interest_score?: number;
  lead_source?: string;
  status?: string;
  pipeline_stage?: string;
  metadata?: {
    crawl_summary?: RiCrawlSummary;
    [key: string]: any;
  };
}

export interface RiSource {
  id?: string;
  key: string;
  name: string;
  region: string;
  vertical: string;
  base_url?: string;
  access_method: string;
  availability: string;
  terms_notes?: string;
  robots_status?: string;
  requires_credentials?: boolean;
  extraction_limitations?: string;
  last_checked_at?: string | null;
  last_success_at?: string | null;
}

export interface RiProposalItem {
  proposal_id: string;
  lead_id: string;
  status: string;
  generated_by?: string;
  email_subject: string;
  email_body: string;
  whatsapp_optin_draft: string;
  content?: Record<string, any>;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface RiMxResult {
  domain?: string | null;
  mx_status: string;
  mx_hosts: string[];
  verified: boolean;
  verification_note?: string;
}

export interface RiOutreachStats {
  sent_today: number;
  daily_limit: number;
  remaining_today: number;
  dry_run: boolean;
  email_provider: string;
  from_address: string;
  counts_by_status: Record<string, number>;
}

export interface RiDemoCapabilities {
  ffmpeg_available?: boolean;
  edge_tts_available?: boolean;
  piper_tts_available?: boolean;
  espeak_tts_available?: boolean;
  fallback_wav_synthesizer?: boolean;
  pillow_scene_renderer?: boolean;
  retell_telnyx_live_demo_configured?: boolean;
}

export function getMxBadgeMeta(status?: string): { label: string; cls: string } {
  const s = (status || "unchecked").toLowerCase();
  if (s === "mx_valid") {
    return {
      label: "MX Valid",
      cls: "bg-emerald-950/80 text-emerald-300 border border-emerald-700",
    };
  }
  if (s === "no_mx_record") {
    return {
      label: "No MX Record",
      cls: "bg-rose-950/80 text-rose-300 border border-rose-700",
    };
  }
  return {
    label: "MX Unchecked",
    cls: "bg-slate-800 text-slate-300 border border-slate-700",
  };
}

export function formatShortTimestamp(iso?: string | null): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
