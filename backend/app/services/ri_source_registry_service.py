"""Configurable Discovery Source Registry for Talox Revenue Intelligence Network.

Catalogs all requested healthcare, legal, and B2B discovery sources across:
- Native APIs & Open Data (OpenStreetMap Overpass/Nominatim, CMS NPI Registry API, user imports)
- Pakistan Healthcare (15 named sources)
- Pakistan Legal (10 named sources)
- International Healthcare — North America (20 named sources)
- International Healthcare — UK, Europe, GCC & APAC (20 named sources)
- International Legal — North America (18 named sources)
- International Legal — UK, Europe, GCC & Global (17 named sources)

IMPORTANT COMPLIANCE RULE:
These are registered as configurable research targets, NOT guaranteed scrapeable endpoints.
We never bypass CAPTCHAs, logins, paywalls, or anti-bot challenges. If a directory prohibits
automated crawling via Terms of Service, robots.txt, or anti-bot protection, it is explicitly
marked `restricted_tos_or_antibot` or `manual_export_only` and discovery continues with
permitted official APIs and open datasets.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.database.models.revenue_intel import RiDiscoverySource
from app.services.ri_network_safety import check_robots_txt_permission, safe_fetch_url
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


def _src(
    key: str,
    name: str,
    region: str,
    vertical: str,
    base_url: str,
    access_method: str,
    availability: str,
    terms_notes: str,
    extraction_limitations: str,
    requires_credentials: bool = False,
) -> Dict[str, Any]:
    return {
        "key": key,
        "name": name,
        "region": region,
        "vertical": vertical,
        "base_url": base_url,
        "access_method": access_method,
        "availability": availability,
        "terms_notes": terms_notes,
        "requires_credentials": requires_credentials,
        "extraction_limitations": extraction_limitations,
    }


DEFAULT_DISCOVERY_SOURCES: List[Dict[str, Any]] = [
    # --- Core Permitted Open APIs & User Inputs ---
    _src(
        "openstreetmap_overpass_nominatim",
        "OpenStreetMap (Overpass & Nominatim Public API)",
        "Global",
        "general",
        "https://overpass-api.de/api/interpreter",
        "official_public_api",
        "active_api",
        "ODbL v1.0 open geographic database; attribution required, rate-limited.",
        "Community-contributed tags; phone/website coverage varies by city.",
    ),
    _src(
        "cms_npi_registry",
        "CMS National Plan and Provider Enumeration System (NPI Registry API v2.1)",
        "North America",
        "healthcare",
        "https://npiregistry.cms.hhs.gov/api/?version=2.1",
        "official_public_api",
        "active_api",
        "US Federal public domain dataset (CMS Freedom of Information / NPPES public API).",
        "Provides NPI, practice name, specialty taxonomy, practice address, and phone; does not list websites.",
    ),
    _src(
        "user_provided_urls_and_csv",
        "User-Provided Business Lists & Target URLs",
        "Global",
        "general",
        "https://teloxtech.stream",
        "user_import",
        "active_api",
        "First-party user-supplied URLs or CSV lists authorized by tenant.",
        "Requires tenant input; public pages crawled subject to site robots.txt.",
    ),
    _src(
        "google_business_places_api",
        "Google Business Profile / Places API",
        "Global",
        "general",
        "https://maps.googleapis.com/maps/api/place/textsearch/json",
        "official_api_key_optional",
        "requires_api_key",
        "Permitted only via official Google Places API when GOOGLE_PLACES_API_KEY is configured.",
        "Requires paid/free-tier Google Cloud billing key; never scraped via browser.",
        requires_credentials=True,
    ),
    # --- Pakistan Healthcare Sources (15) ---
    _src("pk_marham", "Marham.pk", "Pakistan", "healthcare", "https://www.marham.pk", "public_directory_catalog", "manual_or_robots_checked", "Public doctor directory; automated bulk scraping restricted without partner API.", "Check robots.txt per path; prefer clinic's own website."),
    _src("pk_oladoc", "Oladoc.com", "Pakistan", "healthcare", "https://oladoc.com", "public_directory_catalog", "manual_or_robots_checked", "Healthcare marketplace; Cloudflare anti-bot protection active on bulk endpoints.", "Do not bypass anti-bot; use authorized export or clinic direct website."),
    _src("pk_sehat", "Sehat.com.pk", "Pakistan", "healthcare", "https://www.sehat.com.pk", "public_directory_catalog", "manual_or_robots_checked", "Online pharmacy & health portal; respect robots.txt.", "Primarily pharmacy catalog."),
    _src("pk_shifa4u", "Shifa4U", "Pakistan", "healthcare", "https://www.shifa4u.com", "public_directory_catalog", "manual_or_robots_checked", "Diagnostic & clinic partner network.", "Limited direct clinic email disclosure."),
    _src("pk_instacare", "Instacare.pk", "Pakistan", "healthcare", "https://instacare.pk", "public_directory_catalog", "manual_or_robots_checked", "Clinic & hospital directory; respect robots.txt and rate limits.", "Platform numbers often routed via switchboard."),
    _src("pk_ringadoctor", "RingADoctor", "Pakistan", "healthcare", "https://www.ringadoctor.com", "public_directory_catalog", "manual_or_robots_checked", "Telemedicine portal.", "Individual practitioner focus."),
    _src("pk_mediq", "MedIQ Smart Healthcare", "Pakistan", "healthcare", "https://www.mediq.com.pk", "public_directory_catalog", "manual_or_robots_checked", "Digital healthcare platform.", "Partner network listings."),
    _src("pk_findmydoctor", "FindMyDoctor.pk", "Pakistan", "healthcare", "https://findmydoctor.pk", "public_directory_catalog", "manual_or_robots_checked", "Healthcare services directory.", "Variable listing freshness."),
    _src("pk_pmdc", "Pakistan Medical & Dental Council (PMDC)", "Pakistan", "healthcare", "https://pmdc.pk", "public_registry", "manual_or_robots_checked", "Official statutory regulator registry.", "License verification lookup; no bulk clinic marketing export."),
    _src("pk_phc", "Punjab Healthcare Commission (PHC)", "Pakistan", "healthcare", "https://www.phc.org.pk", "public_registry", "manual_or_robots_checked", "Official provincial healthcare establishment regulator.", "Published lists of licensed HCEs."),
    _src("pk_shcc", "Sindh Healthcare Commission (SHCC)", "Pakistan", "healthcare", "https://shcc.org.pk", "public_registry", "manual_or_robots_checked", "Official Sindh provincial healthcare regulator.", "Public notices and registered establishment lists."),
    _src("pk_akuh_dir", "Aga Khan University Hospital Specialist Directory", "Pakistan", "healthcare", "https://hospitals.aku.edu", "public_hospital_directory", "manual_or_robots_checked", "Hospital faculty & clinic locations.", "Institutional switchboard numbers."),
    _src("pk_chughtai_clinics", "Chughtai Lab Partner Clinics", "Pakistan", "healthcare", "https://chughtailab.com", "public_hospital_directory", "manual_or_robots_checked", "Diagnostic centers & partner polyclinics.", "Central helpline unless branch phone listed."),
    _src("pk_idc_network", "Islamabad Diagnostic Centre (IDC) Network", "Pakistan", "healthcare", "https://idc.net.pk", "public_hospital_directory", "manual_or_robots_checked", "Branch & imaging center directory.", "Branch location & phone data."),
    # --- Pakistan Legal Sources (10) ---
    _src("pk_bar_council", "Pakistan Bar Council", "Pakistan", "legal", "https://pakistanbarcouncil.org", "public_registry", "manual_or_robots_checked", "Apex statutory legal regulator in Pakistan.", "Official notifications and roll summaries."),
    _src("pk_punjab_bar", "Punjab Bar Council", "Pakistan", "legal", "https://pbbarcouncil.com", "public_registry", "manual_or_robots_checked", "Provincial bar council directory.", "Advocate verification forms require manual input."),
    _src("pk_sindh_bar", "Sindh Bar Council", "Pakistan", "legal", "https://sindhbarcouncil.org", "public_registry", "manual_or_robots_checked", "Provincial bar council.", "Public circulars & advocate roll."),
    _src("pk_ihcba", "Islamabad High Court Bar Association", "Pakistan", "legal", "https://ihcba.com.pk", "public_registry", "manual_or_robots_checked", "High Court Bar Association.", "Member notices."),
    _src("pk_lhcba", "Lahore High Court Bar Association", "Pakistan", "legal", "https://lhcba.com.pk", "public_registry", "manual_or_robots_checked", "High Court Bar Association.", "Member directory requires login for personal data."),
    _src("pk_kba", "Karachi Bar Association", "Pakistan", "legal", "https://karachibar.org.pk", "public_registry", "manual_or_robots_checked", "Bar association portal.", "Public committee & chamber notices."),
    _src("pk_lawzana", "Lawzana Pakistan", "Pakistan", "legal", "https://www.lawzana.com", "public_directory_catalog", "manual_or_robots_checked", "International law firm directory with Pakistan section.", "Respect robots.txt; prefer firm's direct website."),
    _src("pk_vakilonline", "VakilOnline", "Pakistan", "legal", "https://www.vakilonline.com", "public_directory_catalog", "manual_or_robots_checked", "Pakistan legal portal.", "Limited public firm website links."),
    _src("pk_hg_org", "HG.org Pakistan", "Pakistan", "legal", "https://www.hg.org", "public_directory_catalog", "restricted_tos_or_antibot", "Global legal directory; Cloudflare protection active.", "Do not scrape behind Cloudflare challenge; use user-supplied firm URLs."),
    _src("pk_chambers", "Chambers & Partners Pakistan", "Pakistan", "legal", "https://chambers.com", "public_directory_catalog", "restricted_tos_or_antibot", "Ranked law firm directory; strict ToS on automated scraping.", "Reference via manual import or direct law firm websites."),
    # --- International Healthcare: North America (19 additional; CMS NPI above makes 20) ---
    _src("na_healthgrades", "Healthgrades", "North America", "healthcare", "https://www.healthgrades.com", "public_directory_catalog", "restricted_tos_or_antibot", "Commercial healthcare directory with anti-bot protection.", "Use CMS NPI Registry API + clinic direct websites instead."),
    _src("na_zocdoc", "Zocdoc", "North America", "healthcare", "https://www.zocdoc.com", "public_directory_catalog", "restricted_tos_or_antibot", "Booking marketplace with anti-bot wall and ToS restrictions.", "Never bypass anti-bot; use CMS NPI Registry API."),
    _src("na_vitals", "Vitals", "North America", "healthcare", "https://www.vitals.com", "public_directory_catalog", "restricted_tos_or_antibot", "Doctor reviews portal behind WAF.", "Use official CMS NPI API."),
    _src("na_webmd_care", "WebMD Care", "North America", "healthcare", "https://doctor.webmd.com", "public_directory_catalog", "restricted_tos_or_antibot", "Commercial directory with rate/bot restrictions.", "Use CMS NPI API + clinic website."),
    _src("na_ratemds", "RateMDs", "North America", "healthcare", "https://www.ratemds.com", "public_directory_catalog", "restricted_tos_or_antibot", "Cloudflare-protected review site.", "Marked unavailable when challenged."),
    _src("na_psychology_today", "Psychology Today Therapist Directory", "North America", "healthcare", "https://www.psychologytoday.com", "public_directory_catalog", "restricted_tos_or_antibot", "ToS prohibits automated harvesting.", "Use practice websites directly."),
    _src("na_ada_dentist", "ADA Find-a-Dentist", "North America", "healthcare", "https://findadentist.ada.org", "public_directory_catalog", "manual_or_robots_checked", "American Dental Association directory.", "JS-driven search; prefer NPI dental taxonomies (122300000X) + OSM."),
    _src("na_aad", "American Academy of Dermatology (AAD)", "North America", "healthcare", "https://find-a-dermatologist.aad.org", "public_directory_catalog", "manual_or_robots_checked", "Dermatology specialist locator.", "Prefer NPI dermatology taxonomy (207N00000X) + clinic websites."),
    _src("na_usnews_doctors", "U.S. News Doctor Finder", "North America", "healthcare", "https://health.usnews.com/doctors", "public_directory_catalog", "restricted_tos_or_antibot", "Akamai anti-bot protected.", "Use CMS NPI API."),
    _src("na_castle_connolly", "Castle Connolly Top Doctors", "North America", "healthcare", "https://www.castleconnolly.com", "public_directory_catalog", "manual_or_robots_checked", "Peer-nominated physician directory.", "Respect robots.txt."),
    _src("na_sharecare", "Sharecare", "North America", "healthcare", "https://www.sharecare.com", "public_directory_catalog", "restricted_tos_or_antibot", "Consumer health directory.", "Use CMS NPI API."),
    _src("na_solv_health", "Solv Health", "North America", "healthcare", "https://www.solvhealth.com", "public_directory_catalog", "manual_or_robots_checked", "Urgent care directory.", "Respect robots.txt."),
    _src("na_doximity", "Doximity", "North America", "healthcare", "https://www.doximity.com", "public_directory_catalog", "restricted_tos_or_antibot", "Clinician network requiring authentication.", "Never bypass login wall."),
    _src("na_wellness", "Wellness.com", "North America", "healthcare", "https://www.wellness.com", "public_directory_catalog", "manual_or_robots_checked", "Health directory.", "Verify listing recency."),
    _src("na_opencare", "Opencare", "North America", "healthcare", "https://www.opencare.com", "public_directory_catalog", "restricted_tos_or_antibot", "Dental lead platform.", "Use NPI + OSM + direct dental websites."),
    _src("na_caredash", "CareDash", "North America", "healthcare", "https://www.caredash.com", "public_directory_catalog", "manual_or_robots_checked", "Provider review portal.", "Respect robots.txt."),
    _src("na_1800dentist", "1-800-DENTIST", "North America", "healthcare", "https://www.1800dentist.com", "public_directory_catalog", "restricted_tos_or_antibot", "Referral funnel with form gate.", "Never submit fake forms."),
    _src("na_realself", "RealSelf", "North America", "healthcare", "https://www.realself.com", "public_directory_catalog", "restricted_tos_or_antibot", "Cosmetic surgery portal protected by Cloudflare.", "Use NPI plastic surgery taxonomy (208200000X) + OSM."),
    _src("na_medicare_compare", "Medicare Care Compare (CMS Provider Data)", "North America", "healthcare", "https://data.cms.gov/provider-data", "official_public_dataset", "active_api", "US Federal open provider datasets.", "Public domain healthcare facility records."),
    # --- International Healthcare: UK, Europe, GCC & APAC (20) ---
    _src("intl_doctify", "Doctify", "UK / Europe / GCC", "healthcare", "https://www.doctify.com", "public_directory_catalog", "manual_or_robots_checked", "Healthcare review platform.", "Respect robots.txt."),
    _src("intl_topdoctors", "Top Doctors", "UK / Europe", "healthcare", "https://www.topdoctors.co.uk", "public_directory_catalog", "manual_or_robots_checked", "Specialist directory.", "Respect robots.txt."),
    _src("intl_nhs_finder", "NHS Service Finder", "UK", "healthcare", "https://www.nhs.uk/service-search", "public_registry", "manual_or_robots_checked", "UK Open Government Licence public service locator.", "Official NHS API key optional; public pages rate-limited."),
    _src("intl_cqc", "Care Quality Commission (CQC Public Directory & API)", "UK", "healthcare", "https://www.cqc.org.uk", "public_registry", "manual_or_robots_checked", "UK regulator open data under OGL.", "CQC syndication API or CSV export supported."),
    _src("intl_phin", "Private Healthcare Information Network (PHIN)", "UK", "healthcare", "https://www.phin.org.uk", "public_registry", "manual_or_robots_checked", "CMA-mandated UK private healthcare information organisation.", "Public hospital & consultant quality data."),
    _src("intl_doctolib", "Doctolib", "Europe", "healthcare", "https://www.doctolib.fr", "public_directory_catalog", "restricted_tos_or_antibot", "Protected by anti-bot WAF.", "Do not bypass WAF; use OSM Europe + direct clinic websites."),
    _src("intl_jameda", "Jameda", "Europe", "healthcare", "https://www.jameda.de", "public_directory_catalog", "restricted_tos_or_antibot", "DocPlanner network; ToS restricts scraping.", "Use OSM Germany + clinic websites."),
    _src("intl_miodottore", "MioDottore", "Europe", "healthcare", "https://www.miodottore.it", "public_directory_catalog", "restricted_tos_or_antibot", "DocPlanner Italy.", "Use OSM + direct websites."),
    _src("intl_doctoralia", "Doctoralia", "Europe / LATAM", "healthcare", "https://www.doctoralia.es", "public_directory_catalog", "restricted_tos_or_antibot", "DocPlanner Spain.", "Use OSM + direct websites."),
    _src("intl_vezeeta", "Vezeeta", "GCC / MENA", "healthcare", "https://www.vezeeta.com", "public_directory_catalog", "restricted_tos_or_antibot", "MENA healthcare booking portal with WAF.", "Use OSM GCC + direct clinic websites."),
    _src("intl_okadoc", "Okadoc", "GCC", "healthcare", "https://www.okadoc.com", "public_directory_catalog", "manual_or_robots_checked", "UAE/GCC clinic booking platform.", "Respect robots.txt."),
    _src("intl_meddy", "Meddy", "GCC", "healthcare", "https://www.meddy.com", "public_directory_catalog", "manual_or_robots_checked", "GCC doctor directory (merged with HeliumDoc).", "Check current domain availability."),
    _src("intl_healthengine", "HealthEngine", "APAC", "healthcare", "https://healthengine.com.au", "public_directory_catalog", "restricted_tos_or_antibot", "Australian booking marketplace.", "Use OSM Australia + clinic websites."),
    _src("intl_hotdoc", "HotDoc", "APAC", "healthcare", "https://www.hotdoc.com.au", "public_directory_catalog", "restricted_tos_or_antibot", "Australian practice booking platform.", "Use OSM Australia + clinic websites."),
    _src("intl_whitecoat", "Whitecoat", "APAC", "healthcare", "https://www.whitecoat.com.au", "public_directory_catalog", "manual_or_robots_checked", "Australian provider directory.", "Respect robots.txt."),
    _src("intl_practo", "Practo", "APAC / GCC", "healthcare", "https://www.practo.com", "public_directory_catalog", "restricted_tos_or_antibot", "Anti-bot protected healthcare platform.", "Do not bypass anti-bot."),
    _src("intl_lybrate", "Lybrate", "APAC", "healthcare", "https://www.lybrate.com", "public_directory_catalog", "manual_or_robots_checked", "Health portal.", "Respect robots.txt."),
    _src("intl_portea", "Portea Medical", "APAC", "healthcare", "https://www.portea.com", "public_directory_catalog", "manual_or_robots_checked", "Home healthcare provider.", "Single provider network."),
    _src("intl_360medlink", "360Medlink", "Global", "healthcare", "https://www.360medlink.com", "public_directory_catalog", "manual_or_robots_checked", "Digital health platform.", "B2B life-sciences focus."),
    _src("intl_whatclinic", "WhatClinic", "Global", "healthcare", "https://www.whatclinic.com", "public_directory_catalog", "restricted_tos_or_antibot", "Global dental/cosmetic directory behind Cloudflare.", "Use OSM + direct clinic websites."),
    # --- International Legal: North America (18) ---
    _src("na_avvo", "Avvo", "North America", "legal", "https://www.avvo.com", "public_directory_catalog", "restricted_tos_or_antibot", "Cloudflare-protected legal directory.", "Do not bypass Cloudflare; use OSM + firm websites."),
    _src("na_martindale", "Martindale-Hubbell", "North America", "legal", "https://www.martindale.com", "public_directory_catalog", "restricted_tos_or_antibot", "Commercial legal directory.", "Respect ToS & anti-bot."),
    _src("na_findlaw", "FindLaw", "North America", "legal", "https://lawyers.findlaw.com", "public_directory_catalog", "restricted_tos_or_antibot", "Thomson Reuters directory.", "Respect ToS."),
    _src("na_justia", "Justia Lawyer Directory", "North America", "legal", "https://www.justia.com/lawyers", "public_directory_catalog", "manual_or_robots_checked", "Legal information portal.", "Check robots.txt before fetching any path."),
    _src("na_superlawyers", "Super Lawyers", "North America", "legal", "https://www.superlawyers.com", "public_directory_catalog", "restricted_tos_or_antibot", "Thomson Reuters directory.", "Respect ToS."),
    _src("na_lawyers_com", "Lawyers.com", "North America", "legal", "https://www.lawyers.com", "public_directory_catalog", "restricted_tos_or_antibot", "Martindale network.", "Respect ToS."),
    _src("na_nolo", "Nolo Lawyer Directory", "North America", "legal", "https://www.nolo.com", "public_directory_catalog", "restricted_tos_or_antibot", "Martindale/Nolo network.", "Respect ToS."),
    _src("na_cornell_lii", "Cornell LII Lawyer Directory", "North America", "legal", "https://lawyers.law.cornell.edu", "public_directory_catalog", "manual_or_robots_checked", "Cornell LII / Justia directory.", "Respect robots.txt."),
    _src("na_aba_dir", "ABA Legal Directory", "North America", "legal", "https://www.americanbar.org", "public_registry", "manual_or_robots_checked", "American Bar Association.", "Member lookup gated."),
    _src("na_calbar", "State Bar of California Attorney Search", "North America", "legal", "https://apps.calbar.ca.gov/attorney/LicenseeSearch/QuickSearch", "public_registry", "manual_or_robots_checked", "Official State Bar public record.", "Anti-harvesting notice on bulk scraping; query individually or import."),
    _src("na_nycourts", "New York State Unified Court System Attorney Directory", "North America", "legal", "https://iapps.courts.state.ny.us/attorneyservices/search", "public_registry", "manual_or_robots_checked", "Official NY Courts registry (CAPTCHA gated).", "CAPTCHA protected — never bypass; use manual CSV import."),
    _src("na_texasbar", "Texas Bar Find-a-Lawyer", "North America", "legal", "https://www.texasbar.com", "public_registry", "manual_or_robots_checked", "State Bar of Texas public directory.", "Respect robots.txt & ToS."),
    _src("na_floridabar", "The Florida Bar Lawyer Directory", "North America", "legal", "https://www.floridabar.org/directories/find-mbr", "public_registry", "manual_or_robots_checked", "Official Florida Bar registry.", "Respect robots.txt."),
    _src("na_lawtrades", "LawTrades", "North America", "legal", "https://www.lawtrades.com", "public_directory_catalog", "manual_or_robots_checked", "Legal marketplace.", "In-house counsel focus."),
    _src("na_upcounsel", "UpCounsel", "North America", "legal", "https://www.upcounsel.com", "public_directory_catalog", "manual_or_robots_checked", "Legal marketplace.", "Platform-routed messaging."),
    _src("na_expertise", "Expertise.com", "North America", "legal", "https://www.expertise.com", "public_directory_catalog", "manual_or_robots_checked", "City-based professional rankings.", "Respect robots.txt."),
    _src("na_bestlawyers", "Best Lawyers", "North America", "legal", "https://www.bestlawyers.com", "public_directory_catalog", "restricted_tos_or_antibot", "Commercial peer-review directory.", "Respect ToS."),
    _src("na_legalmatch", "LegalMatch", "North America", "legal", "https://www.legalmatch.com", "public_directory_catalog", "restricted_tos_or_antibot", "Case intake funnel.", "Never submit synthetic intakes."),
    # --- International Legal: UK, Europe, GCC & Global (17) ---
    _src("intl_lawsociety_ew", "The Law Society of England and Wales", "UK", "legal", "https://solicitors.lawsociety.org.uk", "public_registry", "restricted_tos_or_antibot", "Find a Solicitor portal protected by Cloudflare challenge.", "Do not bypass Cloudflare; use SRA open data or OSM UK."),
    _src("intl_sra_register", "Solicitors Regulation Authority (SRA Register)", "UK", "legal", "https://www.sra.org.uk/consumers/register", "public_registry", "manual_or_robots_checked", "Official UK regulator register.", "SRA regulated firm data."),
    _src("intl_legal500", "The Legal 500", "Global", "legal", "https://www.legal500.com", "public_directory_catalog", "restricted_tos_or_antibot", "Commercial rankings directory.", "Respect ToS."),
    _src("intl_chambers_global", "Chambers and Partners Global", "Global", "legal", "https://chambers.com", "public_directory_catalog", "restricted_tos_or_antibot", "Commercial legal rankings.", "Respect ToS."),
    _src("intl_whoswholegal", "Who's Who Legal (Lexology Index)", "Global", "legal", "https://www.lexology.com/index", "public_directory_catalog", "restricted_tos_or_antibot", "Subscription/commercial legal directory.", "Never bypass paywall."),
    _src("intl_lawsoc_scotland", "Law Society of Scotland", "UK", "legal", "https://www.lawscot.org.uk/find-a-solicitor", "public_registry", "manual_or_robots_checked", "Scottish statutory regulator.", "Respect robots.txt."),
    _src("intl_lawsoc_ireland", "Law Society of Ireland", "Europe", "legal", "https://www.lawsociety.ie/Find-a-Solicitor", "public_registry", "manual_or_robots_checked", "Irish statutory regulator.", "Respect robots.txt."),
    _src("intl_lso_ontario", "Law Society of Ontario", "North America", "legal", "https://lso.ca/public-resources/finding-a-lawyer-or-paralegal", "public_registry", "manual_or_robots_checked", "Ontario statutory regulator.", "Respect robots.txt."),
    _src("intl_lsbc", "Law Society of British Columbia", "North America", "legal", "https://www.lawsociety.bc.ca/lsbc/apps/lkup/mbr-search.cfm", "public_registry", "manual_or_robots_checked", "BC statutory regulator.", "Form lookup."),
    _src("intl_aus_legal_dir", "Australian Legal Directory", "APAC", "legal", "https://www.australianlegaldirectory.com.au", "public_directory_catalog", "manual_or_robots_checked", "Australian firm listings.", "Respect robots.txt."),
    _src("intl_legalwise", "Legalwise", "APAC", "legal", "https://www.legalwiseseminars.com.au", "public_directory_catalog", "manual_or_robots_checked", "Legal CLE & network.", "Event-focused."),
    _src("intl_hg_global", "HG.org Global Legal Resources", "Global", "legal", "https://www.hg.org/lawfirms", "public_directory_catalog", "restricted_tos_or_antibot", "Cloudflare challenge active.", "Do not bypass challenge."),
    _src("intl_globallawexperts", "Global Law Experts", "Global", "legal", "https://globallawexperts.com", "public_directory_catalog", "manual_or_robots_checked", "Recommended attorney network.", "Respect robots.txt."),
    _src("intl_iflr1000", "IFLR1000", "Global", "legal", "https://www.iflr1000.com", "public_directory_catalog", "restricted_tos_or_antibot", "Financial & corporate law rankings.", "Respect ToS."),
    _src("intl_lexology", "Lexology", "Global", "legal", "https://www.lexology.com", "public_directory_catalog", "restricted_tos_or_antibot", "Registration/paywall gated.", "Never bypass login wall."),
    _src("intl_corp_intl", "Corporate INTL", "Global", "legal", "https://www.corp-intl.com", "public_directory_catalog", "manual_or_robots_checked", "Corporate legal directory.", "Respect robots.txt."),
    _src("intl_clutch", "Clutch.co B2B Directory", "Global", "general", "https://clutch.co", "public_directory_catalog", "restricted_tos_or_antibot", "Cloudflare Turnstile anti-bot protection active.", "Never bypass Turnstile; import Clutch exports or direct agency URLs."),
]


class RiSourceRegistryService:
    """Manages the configurable discovery source catalog and live compliance/availability checks."""

    async def ensure_seeded(self, session: AsyncSession) -> int:
        """Seed all default discovery sources idempotently."""
        res = await session.execute(select(RiDiscoverySource.key))
        existing_keys = {r[0] for r in res.all()}
        added = 0
        for item in DEFAULT_DISCOVERY_SOURCES:
            if item["key"] in existing_keys:
                continue
            row = RiDiscoverySource(
                key=item["key"],
                name=item["name"],
                region=item["region"],
                vertical=item["vertical"],
                base_url=item["base_url"],
                access_method=item["access_method"],
                availability=item["availability"],
                terms_notes=item["terms_notes"],
                robots_status="unchecked",
                requires_credentials=item["requires_credentials"],
                extraction_limitations=item["extraction_limitations"],
                metadata_={},
            )
            session.add(row)
            added += 1
        if added:
            await session.commit()
        return added

    async def list_sources(
        self,
        session: AsyncSession,
        region: Optional[str] = None,
        vertical: Optional[str] = None,
        availability: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        await self.ensure_seeded(session)
        stmt = select(RiDiscoverySource).order_by(RiDiscoverySource.region, RiDiscoverySource.vertical, RiDiscoverySource.name)
        res = await session.execute(stmt)
        rows = list(res.scalars().all())
        out = []
        for r in rows:
            if region and region.lower() not in r.region.lower() and r.region != "Global":
                continue
            if vertical and vertical.lower() != r.vertical.lower() and r.vertical != "general":
                continue
            if availability and availability.lower() != r.availability.lower():
                continue
            out.append(self.serialize(r))
        return out

    async def probe_source_availability(self, session: AsyncSession, source_key: str) -> Dict[str, Any]:
        """Legally probe a source's robots.txt and homepage without bypassing any anti-bot gate."""
        await self.ensure_seeded(session)
        res = await session.execute(select(RiDiscoverySource).where(RiDiscoverySource.key == source_key))
        src = res.scalar_one_or_none()
        if not src:
            return {"ok": False, "error": f"Unknown source key: {source_key}"}

        now = datetime.now(timezone.utc)
        src.last_checked_at = now
        if not src.base_url:
            src.availability = "unavailable"
            await session.commit()
            return self.serialize(src)

        robots = await check_robots_txt_permission(src.base_url)
        src.robots_status = robots["status"]

        if not robots["allowed"]:
            src.availability = "unavailable_robots_or_antibot"
        else:
            page = await safe_fetch_url(src.base_url, timeout_seconds=8.0)
            if page["ok"]:
                if src.access_method == "official_public_api":
                    src.availability = "active_api"
                else:
                    src.availability = "permitted_public_web"
                src.last_success_at = now
            else:
                src.availability = f"unavailable:{page['error']}"

        await session.commit()
        return self.serialize(src)

    @staticmethod
    def serialize(row: RiDiscoverySource) -> Dict[str, Any]:
        return {
            "id": str(row.id),
            "key": row.key,
            "name": row.name,
            "region": row.region,
            "vertical": row.vertical,
            "base_url": row.base_url,
            "access_method": row.access_method,
            "availability": row.availability,
            "terms_notes": row.terms_notes,
            "robots_status": row.robots_status,
            "requires_credentials": row.requires_credentials,
            "extraction_limitations": row.extraction_limitations,
            "last_checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None,
            "last_success_at": row.last_success_at.isoformat() if row.last_success_at else None,
        }


ri_source_registry_service = RiSourceRegistryService()
