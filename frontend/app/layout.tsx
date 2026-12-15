import type { Metadata } from "next";
import "./globals.css";
import { AnalyticsTracker } from "@/components/shared/AnalyticsTracker";
import { ClientChatbotMount } from "@/components/shared/ClientChatbotMount";

export const metadata: Metadata = {
  metadataBase: new URL("https://teloxtech.stream"),
  title: {
    default: "Teloxtech | 24/7 AI Receptionist, WhatsApp & Lead Automation",
    template: "%s | Teloxtech",
  },
  description:
    "Automate phone calls, WhatsApp support, appointment booking, lead qualification, and financial tracking 24/7 with Teloxtech's managed AI suite. Plans from $99/mo.",
  keywords: [
    "Teloxtech",
    "AI Receptionist",
    "24/7 AI Phone Receptionist",
    "WhatsApp Business AI Concierge",
    "Cal.com Booking Automation",
    "AI Lead Qualification",
    "Clinic AI Receptionist",
    "Real Estate AI Lead Automation",
  ],
  alternates: {
    canonical: "/",
  },
  icons: {
    icon: [
      { url: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { url: "/teloxtech-logo.png", sizes: "512x512", type: "image/png" },
      { url: "/favicon.ico", sizes: "48x48" },
    ],
    shortcut: "/favicon.ico",
    apple: "/apple-icon.png",
  },
  openGraph: {
    title: "Teloxtech | 24/7 AI Receptionist, WhatsApp & Lead Automation",
    description:
      "Never miss a call or WhatsApp lead again. Teloxtech answers calls, books Cal.com appointments, and qualifies leads 24/7 with human-in-the-loop approval controls.",
    url: "https://teloxtech.stream/",
    siteName: "Teloxtech",
    type: "website",
    images: [
      {
        url: "https://teloxtech.stream/teloxtech-logo.png",
        width: 512,
        height: 512,
        alt: "Teloxtech AI Receptionist Logo",
      },
    ],
  },
  twitter: {
    card: "summary_large_image",
    title: "Teloxtech | 24/7 AI Receptionist, WhatsApp & Lead Automation",
    description:
      "Automate phone calls, WhatsApp support, appointment booking, and lead qualification 24/7 with Teloxtech. Plans from $99/mo.",
    images: ["https://teloxtech.stream/teloxtech-logo.png"],
  },
  robots: {
    index: true,
    follow: true,
  },
};

const organizationJsonLd = {
  "@context": "https://schema.org",
  "@type": "Organization",
  name: "Teloxtech",
  url: "https://teloxtech.stream",
  logo: "https://teloxtech.stream/teloxtech-logo.png",
  description:
    "Managed 24/7 AI Phone Receptionist, WhatsApp Business Concierge, and automated appointment booking.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="antialiased min-h-screen bg-slate-50 text-slate-900">
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(organizationJsonLd) }}
        />
        {children}
        <AnalyticsTracker />
        <ClientChatbotMount />
      </body>
    </html>
  );
}
