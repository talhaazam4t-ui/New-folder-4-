"""Network Safety, SSRF Guardrails, Redirect Hop Validation, Robots.txt Parser & E.164 Phone Utilities.

Strictly enforces:
- Private, loopback, link-local, carrier-grade NAT, reserved, and cloud metadata IP blocking.
- Hop-by-hop redirect validation (never follows a redirect to a private or internal IP).
- Robots.txt fetching and compliance checking (never bypasses robots disallow, CAPTCHAs, paywalls, or anti-bot walls).
- E.164 phone normalization with explicit separation between format validity and line verification.
"""

import hashlib
import ipaddress
import re
import socket
import urllib.parse
import urllib.robotparser
from typing import Any, Dict, List, Optional, Tuple

import httpx

try:
    import phonenumbers
    HAS_PHONENUMBERS = True
except ImportError:
    HAS_PHONENUMBERS = False


USER_AGENT = "TaloxRevenueIntelBot/1.0 (+https://teloxtech.stream/bot-policy)"

BLOCKED_HOST_SUFFIXES = (
    ".local",
    ".internal",
    ".localhost",
    ".intranet",
    ".corp",
    ".home",
    ".lan",
)

BLOCKED_EXACT_HOSTS = {
    "localhost",
    "ip6-localhost",
    "ip6-loopback",
    "metadata.google.internal",
    "metadata",
    "169.254.169.254",
    "100.100.100.200",
}

COUNTRY_ISO_MAP: Dict[str, str] = {
    "USA": "US",
    "UNITED STATES": "US",
    "US": "US",
    "UK": "GB",
    "UNITED KINGDOM": "GB",
    "GB": "GB",
    "CANADA": "CA",
    "CA": "CA",
    "AUSTRALIA": "AU",
    "AU": "AU",
    "UAE": "AE",
    "UNITED ARAB EMIRATES": "AE",
    "AE": "AE",
    "SINGAPORE": "SG",
    "SG": "SG",
    "PAKISTAN": "PK",
    "PK": "PK",
    "SAUDI ARABIA": "SA",
    "SA": "SA",
    "GERMANY": "DE",
    "FRANCE": "FR",
    "IRELAND": "IE",
}


def is_ip_forbidden(ip_str: str) -> bool:
    """Return True if IP address is private, loopback, link-local, multicast, or reserved."""
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    if (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    ):
        return True
    # Carrier-grade NAT 100.64.0.0/10
    if isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in ipaddress.IPv4Network("100.64.0.0/10"):
        return True
    return False


def validate_safe_public_url(raw_url: Optional[str], resolve_dns: bool = True) -> Tuple[Optional[str], Optional[str]]:
    """Normalize and validate a public HTTP/HTTPS URL against SSRF.

    Returns (normalized_url, error_reason). If safe, error_reason is None.
    """
    candidate = (raw_url or "").strip()
    if not candidate:
        return None, "empty_url"
    if not candidate.lower().startswith(("http://", "https://")):
        candidate = f"https://{candidate}"

    try:
        parsed = urllib.parse.urlsplit(candidate)
    except Exception:
        return None, "malformed_url"

    if parsed.scheme not in ("http", "https"):
        return None, "unsupported_scheme"
    if parsed.username or parsed.password:
        return None, "credentials_in_url_forbidden"

    host = (parsed.hostname or "").strip().lower()
    if not host:
        return None, "missing_host"
    if host in BLOCKED_EXACT_HOSTS or host.endswith(BLOCKED_HOST_SUFFIXES):
        return None, f"blocked_host:{host}"

    # Direct IP literal check
    try:
        ipaddress.ip_address(host)
        if is_ip_forbidden(host):
            return None, f"forbidden_ip_literal:{host}"
    except ValueError:
        if "." not in host:
            return None, f"unqualified_hostname:{host}"
        if ".example." in host or host.endswith((".example.com", ".example.org", ".example.net", ".example.pk", ".invalid")):
            return None, "rfc2606_example_domain_not_routable"
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(host, None)
                for info in infos:
                    resolved_ip = info[4][0]
                    if is_ip_forbidden(resolved_ip):
                        return None, f"dns_resolved_to_private_ip:{resolved_ip}"
            except socket.gaierror:
                # DNS failure is reported at fetch time, not as SSRF
                pass
            except Exception:
                return None, "dns_validation_error"

    clean_path = parsed.path or "/"
    normalized = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc.lower(), clean_path, parsed.query, ""))
    return normalized, None


async def safe_fetch_url(
    url: str,
    timeout_seconds: float = 12.0,
    max_redirects: int = 4,
    max_bytes: int = 1_500_000,
    resolve_dns: bool = True,
) -> Dict[str, Any]:
    """Fetch a public URL with hop-by-hop redirect SSRF validation and anti-bot detection."""
    current_url, err = validate_safe_public_url(url, resolve_dns=resolve_dns)
    if err or not current_url:
        return {"ok": False, "error": err or "invalid_url", "url": url, "status_code": 0, "html": ""}

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    hops = 0
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False) as client:
            while hops <= max_redirects:
                resp = await client.get(current_url, headers=headers)
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if not loc:
                        return {"ok": False, "error": "redirect_missing_location", "url": current_url, "status_code": resp.status_code, "html": ""}
                    next_candidate = urllib.parse.urljoin(current_url, loc)
                    safe_next, hop_err = validate_safe_public_url(next_candidate, resolve_dns=resolve_dns)
                    if hop_err or not safe_next:
                        return {
                            "ok": False,
                            "error": f"unsafe_redirect_blocked:{hop_err}",
                            "url": current_url,
                            "status_code": resp.status_code,
                            "html": "",
                        }
                    current_url = safe_next
                    hops += 1
                    continue

                raw_bytes = resp.content[:max_bytes]
                text = raw_bytes.decode(resp.encoding or "utf-8", errors="replace")
                if resp.status_code in (401, 402, 403, 429) or is_antibot_or_paywall_html(text):
                    return {
                        "ok": False,
                        "error": f"restricted_or_antibot_http_{resp.status_code}",
                        "url": current_url,
                        "status_code": resp.status_code,
                        "html": "",
                    }
                if resp.status_code >= 400:
                    return {
                        "ok": False,
                        "error": f"http_{resp.status_code}",
                        "url": current_url,
                        "status_code": resp.status_code,
                        "html": "",
                    }
                return {
                    "ok": True,
                    "error": None,
                    "url": current_url,
                    "status_code": resp.status_code,
                    "html": text,
                    "content_type": resp.headers.get("content-type", ""),
                }
        return {"ok": False, "error": "max_redirects_exceeded", "url": current_url, "status_code": 310, "html": ""}
    except httpx.TimeoutException:
        return {"ok": False, "error": "timeout", "url": current_url, "status_code": 408, "html": ""}
    except Exception as exc:
        return {"ok": False, "error": f"network_error:{type(exc).__name__}", "url": current_url, "status_code": 0, "html": ""}


def is_antibot_or_paywall_html(html: str) -> bool:
    """Detect CAPTCHA, Cloudflare challenge, login wall, or paywall markers. Never bypass them."""
    lower = (html or "")[:15000].lower()
    markers = (
        "cf-chl-bypass",
        "challenge-platform",
        "just a moment...",
        "checking your browser",
        "verify you are human",
        "g-recaptcha",
        "hcaptcha",
        "cf-turnstile",
        "access denied",
        "pardon our interruption",
        "datadome",
        "perimeterx",
    )
    return any(m in lower for m in markers)


async def check_robots_txt_permission(target_url: str, timeout_seconds: float = 6.0) -> Dict[str, Any]:
    """Fetch and evaluate robots.txt for target_url. Respects Disallow rules strictly."""
    safe_url, err = validate_safe_public_url(target_url, resolve_dns=True)
    if err or not safe_url:
        return {"allowed": False, "status": f"blocked_ssrf:{err}", "robots_url": None}

    parsed = urllib.parse.urlsplit(safe_url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=True) as client:
            resp = await client.get(robots_url, headers={"User-Agent": USER_AGENT})
            if resp.status_code == 200 and "text" in resp.headers.get("content-type", "text/plain"):
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(resp.text.splitlines())
                can_fetch = rp.can_fetch(USER_AGENT, safe_url) and rp.can_fetch("*", safe_url)
                return {
                    "allowed": bool(can_fetch),
                    "status": "permitted_by_robots" if can_fetch else "disallowed_by_robots",
                    "robots_url": robots_url,
                }
            if resp.status_code in (401, 403):
                return {"allowed": False, "status": f"robots_restricted_http_{resp.status_code}", "robots_url": robots_url}
            # 404 robots.txt means no robots exclusions published
            return {"allowed": True, "status": "no_robots_txt_published", "robots_url": robots_url}
    except Exception as exc:
        return {"allowed": False, "status": f"robots_unreachable:{type(exc).__name__}", "robots_url": robots_url}


def normalize_phone_e164(raw_phone: Optional[str], country: str = "USA") -> Dict[str, Any]:
    """Normalize a phone string to E.164 format.

    IMPORTANT: Format validity does NOT imply live line verification.
    `verified` is always False unless an independent carrier/call verification occurred.
    """
    cleaned = (raw_phone or "").strip()
    if not cleaned:
        return {
            "raw": raw_phone,
            "e164": None,
            "format_valid": False,
            "verified": False,
            "line_type_hint": "unknown",
            "verification_note": "No phone number present",
        }

    iso_region = COUNTRY_ISO_MAP.get((country or "USA").strip().upper(), "US")

    if HAS_PHONENUMBERS:
        try:
            parsed = phonenumbers.parse(cleaned, iso_region)
            is_valid = phonenumbers.is_valid_number(parsed)
            is_possible = phonenumbers.is_possible_number(parsed)
            if is_valid or is_possible:
                e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
                num_type = phonenumbers.number_type(parsed)
                type_map = {
                    phonenumbers.PhoneNumberType.MOBILE: "mobile",
                    phonenumbers.PhoneNumberType.FIXED_LINE: "landline",
                    phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE: "fixed_or_mobile",
                    phonenumbers.PhoneNumberType.TOLL_FREE: "toll_free",
                    phonenumbers.PhoneNumberType.VOIP: "voip",
                }
                return {
                    "raw": cleaned,
                    "e164": e164,
                    "format_valid": bool(is_valid),
                    "verified": False,
                    "line_type_hint": type_map.get(num_type, "unknown"),
                    "verification_note": "E.164 formatted only — not independently carrier- or call-verified",
                }
        except Exception:
            pass

    # Fallback deterministic E.164 cleaner
    digits = re.sub(r"[^\d+]", "", cleaned)
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    if not digits.startswith("+"):
        prefix_map = {"US": "+1", "CA": "+1", "GB": "+44", "AU": "+61", "AE": "+971", "SG": "+65", "PK": "+92"}
        pref = prefix_map.get(iso_region, "+1")
        stripped = digits.lstrip("0")
        digits = f"{pref}{stripped}" if stripped else ""

    only_nums = re.sub(r"\D", "", digits)
    format_ok = 8 <= len(only_nums) <= 15
    return {
        "raw": cleaned,
        "e164": f"+{only_nums}" if format_ok else None,
        "format_valid": format_ok,
        "verified": False,
        "line_type_hint": "unknown",
        "verification_note": "E.164 heuristic formatting only — not independently verified",
    }


def hash_evidence_value(value: str) -> str:
    return hashlib.sha256((value or "").strip().lower().encode("utf-8")).hexdigest()


_MX_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_MX_CACHE_TTL_SECONDS = 6 * 3600


async def check_domain_mx_records(email_or_domain: Optional[str], timeout_seconds: float = 4.0) -> Dict[str, Any]:
    """Perform a free DNS-over-HTTPS MX lookup to check whether an email domain accepts mail.

    Never performs SMTP probing or claims an individual mailbox is deliverable (`verified` is always False).
    """
    import time

    raw = (email_or_domain or "").strip().lower()
    if "@" in raw:
        domain = raw.split("@", 1)[1].strip()
    else:
        domain = raw

    if not domain or "." not in domain or any(ch.isspace() for ch in domain):
        return {
            "domain": domain or None,
            "mx_status": "unchecked",
            "mx_hosts": [],
            "verified": False,
            "verification_note": "Missing or invalid email domain",
        }

    now = time.monotonic()
    cached = _MX_CACHE.get(domain)
    if cached and (now - cached[0]) < _MX_CACHE_TTL_SECONDS:
        return dict(cached[1])

    doh_endpoints = (
        ("https://cloudflare-dns.com/dns-query", {"Accept": "application/dns-json"}),
        ("https://dns.google/resolve", {"Accept": "application/json"}),
    )

    mx_hosts: List[str] = []
    lookup_succeeded = False

    async with httpx.AsyncClient(timeout=timeout_seconds) as client:
        for url, headers in doh_endpoints:
            try:
                resp = await client.get(url, params={"name": domain, "type": "MX"}, headers=headers)
                if resp.status_code != 200:
                    continue
                payload = resp.json()
                status_code = payload.get("Status")
                answers = payload.get("Answer") or []
                for ans in answers:
                    if ans.get("type") == 15 and ans.get("data"):
                        parts = str(ans["data"]).split()
                        host = parts[-1].rstrip(".").lower()
                        if host and host not in mx_hosts:
                            mx_hosts.append(host)
                if status_code in (0, 3) or mx_hosts:
                    lookup_succeeded = True
                    break
            except Exception:
                continue

    if not lookup_succeeded:
        result = {
            "domain": domain,
            "mx_status": "unchecked",
            "mx_hosts": [],
            "verified": False,
            "verification_note": "DNS MX lookup unavailable — not SMTP mailbox-verified",
        }
    elif mx_hosts:
        result = {
            "domain": domain,
            "mx_status": "mx_valid",
            "mx_hosts": mx_hosts[:3],
            "verified": False,
            "verification_note": "Domain has active DNS MX records — not SMTP mailbox-verified",
        }
    else:
        result = {
            "domain": domain,
            "mx_status": "no_mx_record",
            "mx_hosts": [],
            "verified": False,
            "verification_note": "Domain has no DNS MX records",
        }

    if len(_MX_CACHE) > 1000:
        _MX_CACHE.clear()
    _MX_CACHE[domain] = (now, result)
    return dict(result)
