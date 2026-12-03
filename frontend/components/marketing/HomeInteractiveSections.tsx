"use client";

import React, { useRef, useState } from "react";
import {
  ArrowRight,
  Calculator,
  ChevronDown,
  ChevronUp,
  FileText,
  MessageSquare,
  Pause,
  PhoneCall,
  Play,
  Volume2,
} from "lucide-react";
import { SUPPORT_WHATSAPP_LINK, SUPPORT_WHATSAPP_NUMBER } from "@/lib/auth";
import { FaqItem, HOMEPAGE_FAQS } from "@/lib/marketingFaqs";

export type { FaqItem };

interface AudioSample {
  id: string;
  title: string;
  flow: string;
  src: string;
  durationLabel: string;
  transcript: { speaker: string; line: string }[];
}

const CALL_SAMPLES: AudioSample[] = [
  {
    id: "clinic",
    title: "Medical Clinic Booking",
    flow: "After-hours patient call -> Cal.com booking -> WhatsApp confirmation",
    src: "/audio/clinic-demo.mp3",
    durationLabel: "0:42",
    transcript: [
      {
        speaker: "AI Receptionist",
        line: "Thank you for calling City Dental & Medical Clinic. How may I help you today?",
      },
      {
        speaker: "Patient",
        line: "Hi, I need a consultation for a toothache tomorrow morning if possible.",
      },
      {
        speaker: "AI Receptionist",
        line: "I see an open slot tomorrow at 10:30 AM. May I confirm your full name and phone number to lock it in?",
      },
      {
        speaker: "Outcome",
        line: "Booked in Cal.com + instant WhatsApp appointment confirmation sent.",
      },
    ],
  },
  {
    id: "realestate",
    title: "Real Estate Lead Qualification",
    flow: "Buyer inquiry -> budget & timeline check -> viewing booked",
    src: "/audio/realestate-demo.mp3",
    durationLabel: "0:48",
    transcript: [
      {
        speaker: "AI Receptionist",
        line: "Hello, thank you for calling Horizon Properties. Are you inquiring about buying or renting?",
      },
      {
        speaker: "Buyer",
        line: "Looking to buy a 2-bedroom apartment around $350k and move in within 60 days.",
      },
      {
        speaker: "AI Receptionist",
        line: "Great fit—I have qualified your criteria and can book a private viewing with our senior agent this Thursday at 4:00 PM.",
      },
      {
        speaker: "Outcome",
        line: "Qualified lead (Score 91/100) logged in CRM + viewing scheduled.",
      },
    ],
  },
  {
    id: "transfer",
    title: "Urgent Human Call Transfer",
    flow: "Emergency detected -> instant live transfer to on-duty staff",
    src: "/audio/transfer-demo.mp3",
    durationLabel: "0:35",
    transcript: [
      {
        speaker: "Caller",
        line: "This is an urgent post-procedure issue—I need to speak to the on-call doctor right away.",
      },
      {
        speaker: "AI Receptionist",
        line: "Understood. I am transferring you directly to our on-duty specialist right now. Please stay on the line.",
      },
      {
        speaker: "Outcome",
        line: "Live call bridged immediately to staff forwarding line + CRM alert logged.",
      },
    ],
  },
];

export function LiveDemoSection() {
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [audioFallbackId, setAudioFallbackId] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>("clinic");
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const handleTogglePlay = (sample: AudioSample) => {
    if (playingId === sample.id) {
      audioRef.current?.pause();
      setPlayingId(null);
      return;
    }

    if (audioRef.current) {
      audioRef.current.pause();
    }

    const audio = new Audio(sample.src);
    audioRef.current = audio;
    setAudioFallbackId(null);

    audio.onended = () => setPlayingId(null);
    audio.onerror = () => {
      setPlayingId(null);
      setAudioFallbackId(sample.id);
      setExpandedId(sample.id);
    };

    audio
      .play()
      .then(() => {
        setPlayingId(sample.id);
      })
      .catch(() => {
        setPlayingId(null);
        setAudioFallbackId(sample.id);
        setExpandedId(sample.id);
      });
  };

  return (
    <section id="live-demo" className="scroll-mt-20 space-y-5">
      <div className="text-center space-y-2">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/20 px-3 py-1 text-xs font-semibold text-emerald-400">
          <Volume2 className="h-3.5 w-3.5" />
          Hear &amp; Test It Live
        </span>
        <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
          Experience Teloxtech AI Reception in Action
        </h2>
        <p className="text-xs sm:text-sm text-slate-400 max-w-2xl mx-auto">
          Listen to sample call workflows and transcripts, or message our WhatsApp AI concierge
          directly in 10 seconds.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left Card: 3 Playable AI Call Sample Slots */}
        <div className="lg:col-span-7 rounded-2xl border border-slate-800 bg-slate-900/70 p-5 sm:p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-white flex items-center gap-2">
              <PhoneCall className="h-4 w-4 text-emerald-400" />
              <span>AI Call Sample Scenarios (3)</span>
            </h3>
            <span className="text-[11px] text-slate-400">Audio + Sample Transcript</span>
          </div>

          <div className="space-y-3">
            {CALL_SAMPLES.map((sample) => {
              const isPlaying = playingId === sample.id;
              const isExpanded = expandedId === sample.id;
              return (
                <div
                  key={sample.id}
                  className="rounded-xl border border-slate-800 bg-slate-950/80 p-4 space-y-3"
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <button
                        type="button"
                        onClick={() => handleTogglePlay(sample)}
                        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-emerald-600 hover:bg-emerald-500 text-white transition"
                        aria-label={`Play ${sample.title}`}
                      >
                        {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 ml-0.5" />}
                      </button>
                      <div className="min-w-0">
                        <p className="text-sm font-bold text-white truncate">{sample.title}</p>
                        <p className="text-[11px] text-slate-400 truncate">{sample.flow}</p>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <span className="text-[11px] font-mono text-slate-400">
                        {sample.durationLabel}
                      </span>
                      <button
                        type="button"
                        onClick={() => setExpandedId(isExpanded ? null : sample.id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-slate-300 hover:text-white"
                      >
                        <FileText className="h-3 w-3" />
                        <span>Transcript</span>
                      </button>
                    </div>
                  </div>

                  {audioFallbackId === sample.id && (
                    <p className="text-[11px] text-amber-300 bg-amber-500/10 border border-amber-500/20 rounded-lg px-3 py-1.5">
                      Audio sample file is not uploaded yet — inspect the interactive sample
                      transcript below or test live on WhatsApp.
                    </p>
                  )}

                  {isExpanded && (
                    <div className="space-y-1.5 border-t border-slate-800 pt-3 text-xs">
                      {sample.transcript.map((row, idx) => (
                        <div key={idx} className="leading-relaxed">
                          <span className="font-bold text-emerald-400">{row.speaker}: </span>
                          <span className="text-slate-300">{row.line}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Right Card: Test WhatsApp AI in 10 Seconds */}
        <div className="lg:col-span-5 rounded-2xl border border-emerald-500/40 bg-gradient-to-br from-emerald-950/40 via-slate-900 to-slate-950 p-6 flex flex-col justify-between space-y-6">
          <div className="space-y-3">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-500/20 border border-emerald-500/30 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-emerald-300">
              <MessageSquare className="h-3 w-3" /> Live Concierge Demo
            </span>
            <h3 className="text-xl font-extrabold text-white">
              Test WhatsApp AI in 10 Seconds
            </h3>
            <p className="text-xs sm:text-sm text-slate-300 leading-relaxed">
              Send a quick message to our official WhatsApp demo line to see how fast Teloxtech
              qualifies inquiries, shares pricing, and books a consultation slot.
            </p>
            <div className="rounded-xl border border-slate-800 bg-slate-950/80 p-4 space-y-1">
              <p className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">
                Official International WhatsApp
              </p>
              <p className="text-lg font-mono font-extrabold text-emerald-400">
                {SUPPORT_WHATSAPP_NUMBER}
              </p>
              <p className="text-[11px] text-slate-400">English &amp; Urdu supported 24/7</p>
            </div>
          </div>

          <div className="space-y-2.5">
            <a
              href={SUPPORT_WHATSAPP_LINK}
              target="_blank"
              rel="noopener noreferrer"
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 px-5 py-3 text-sm font-semibold text-white transition shadow-lg shadow-emerald-900/40"
            >
              <MessageSquare className="h-4 w-4" />
              <span>Chat on WhatsApp Now</span>
              <ArrowRight className="h-4 w-4" />
            </a>
            <a
              href="/register/"
              className="w-full inline-flex items-center justify-center gap-2 rounded-xl border border-slate-700 bg-slate-900 hover:bg-slate-800 px-5 py-2.5 text-xs font-semibold text-slate-200 transition"
            >
              <span>Start Free Workspace Setup</span>
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}

export function RoiCalculatorWidget() {
  const [missedPerWeek, setMissedPerWeek] = useState(10);
  const [avgClientValue, setAvgClientValue] = useState(200);

  const monthlyMissed = Math.round(missedPerWeek * 4.3);
  const estMonthlyLostRevenue = Math.round(monthlyMissed * 0.25 * avgClientValue);

  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/70 p-6 space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <Calculator className="h-5 w-5 text-emerald-400" />
          <div>
            <h3 className="text-base font-bold text-white">
              Missed-Call Opportunity Calculator
            </h3>
            <p className="text-xs text-slate-400">
              Illustrative estimate (assuming 25% inquiry-to-booking conversion) vs. Teloxtech from
              $99/mo.
            </p>
          </div>
        </div>
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/40 px-4 py-2 text-right">
          <p className="text-[10px] uppercase tracking-wider text-emerald-300 font-semibold">
            Est. Monthly Opportunity
          </p>
          <p className="text-xl font-extrabold text-white">
            ${estMonthlyLostRevenue.toLocaleString()}{" "}
            <span className="text-xs font-normal text-slate-400">/ mo</span>
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="space-y-2">
          <div className="flex justify-between text-xs">
            <span className="text-slate-300 font-medium">Missed Calls per Week</span>
            <span className="font-mono font-bold text-emerald-400">{missedPerWeek} calls</span>
          </div>
          <input
            type="range"
            min={2}
            max={60}
            value={missedPerWeek}
            onChange={(e) => setMissedPerWeek(Number(e.target.value))}
            className="w-full accent-emerald-500"
          />
        </div>

        <div className="space-y-2">
          <div className="flex justify-between text-xs">
            <span className="text-slate-300 font-medium">Average Client Value ($)</span>
            <span className="font-mono font-bold text-emerald-400">${avgClientValue}</span>
          </div>
          <input
            type="range"
            min={50}
            max={2500}
            step={25}
            value={avgClientValue}
            onChange={(e) => setAvgClientValue(Number(e.target.value))}
            className="w-full accent-emerald-500"
          />
        </div>
      </div>
    </div>
  );
}

export function FaqAccordion({ items = HOMEPAGE_FAQS }: { items?: FaqItem[] }) {
  const [openIndex, setOpenIndex] = useState<number | null>(0);

  return (
    <div className="space-y-2.5">
      {items.map((item, idx) => {
        const isOpen = openIndex === idx;
        return (
          <div
            key={idx}
            className="rounded-xl border border-slate-800 bg-slate-900/70 overflow-hidden"
          >
            <button
              type="button"
              onClick={() => setOpenIndex(isOpen ? null : idx)}
              className="w-full flex items-center justify-between gap-4 px-5 py-4 text-left text-sm font-bold text-white hover:bg-slate-900 transition"
            >
              <span>{item.question}</span>
              {isOpen ? (
                <ChevronUp className="h-4 w-4 text-emerald-400 shrink-0" />
              ) : (
                <ChevronDown className="h-4 w-4 text-slate-400 shrink-0" />
              )}
            </button>
            {isOpen && (
              <div className="px-5 pb-4 text-xs sm:text-sm text-slate-300 leading-relaxed border-t border-slate-800/70 pt-3">
                {item.answer}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
