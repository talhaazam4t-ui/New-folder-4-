"""Ethical lightweight website contact & summary enricher (httpx + robots.txt + BS4 + phonenumbers)."""

import re
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
import phonenumbers
from bs4 import BeautifulSoup

from app.voice_os.core.config import get_voice_os_settings
from app.voice_os.core.redis_client import voice_os_redis

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s\-\(\)\.]{7,18}\d)")
_IGNORED_EMAIL_DOMAINS_OR_EXT = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js", "sentry.io", "example.com")
_MAX_HTML_BYTES = 500_000


def normalize_phone_e164(raw_phone: Optional[str], default_region: str = "US") -> Optional[str]:
    """Validate and normalize a raw phone string into strict E.164 format."""
    text = (raw_phone or "").strip()
    if not text:
        return None
    try:
        parsed = phonenumbers.parse(text, default_region or "US")
        if not phonenumbers.is_valid_number(parsed):
            return None
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    except Exception:
        return None


async def is_url_allowed_by_robots(
    url: str,
    *,
    user_agent: str,
    http_client: Optional[httpx.AsyncClient] = None,
) -> bool:
    """Fetch and evaluate domain robots.txt cleanly (fails closed to False on explicit Disallow)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return False

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    cache_key = f"robots:{parsed.netloc}"
    robots_body: Optional[str] = None

    rds = await voice_os_redis._get_client()
    if rds is not None:
        try:
            robots_body = await rds.get(cache_key)
        except Exception:
            robots_body = None

    if robots_body is None:
        try:
            if http_client is not None:
                resp = await http_client.get(robots_url, headers={"User-Agent": user_agent})
            else:
                async with httpx.AsyncClient(timeout=5.0, follow_redirects=True) as client:
                    resp = await client.get(robots_url, headers={"User-Agent": user_agent})
            robots_body = resp.text if resp.status_code == 200 else ""
            if rds is not None:
                try:
                    await rds.setex(cache_key, 86400, robots_body)
                except Exception:
                    pass
        except Exception:
            robots_body = ""

    if not robots_body.strip():
        return True

    rp = RobotFileParser()
    rp.parse(robots_body.splitlines())
    return rp.can_fetch(user_agent, url)


def extract_contacts_and_summary(
    html_text: str,
    *,
    default_region: str = "US",
) -> Dict[str, Any]:
    """Extract normalized E.164 phone, public business email, and <=300 char summary from HTML."""
    soup = BeautifulSoup(html_text[:_MAX_HTML_BYTES], "html.parser")
    for noisy in soup(["script", "style", "noscript"]):
        noisy.decompose()

    phones: List[str] = []
    emails: List[str] = []

    for link in soup.find_all("a", href=True):
        href = str(link["href"]).strip()
        if href.lower().startswith("tel:"):
            norm = normalize_phone_e164(href[4:].split("?")[0], default_region)
            if norm and norm not in phones:
                phones.append(norm)
        elif href.lower().startswith("mailto:"):
            addr = href[7:].split("?")[0].strip().lower()
            if "@" in addr and not any(addr.endswith(ext) or ext in addr for ext in _IGNORED_EMAIL_DOMAINS_OR_EXT):
                if addr not in emails:
                    emails.append(addr)

    visible_text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()
    if not phones:
        for match in _PHONE_RE.findall(visible_text):
            norm = normalize_phone_e164(match, default_region)
            if norm and norm not in phones:
                phones.append(norm)
                break

    if not emails:
        for match in _EMAIL_RE.findall(visible_text):
            cand = match.strip().lower()
            if not any(cand.endswith(ext) or ext in cand for ext in _IGNORED_EMAIL_DOMAINS_OR_EXT):
                emails.append(cand)
                break

    title_text = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    summary_raw = f"{title_text} — {visible_text}" if title_text else visible_text
    summary = summary_raw[:300].strip() or None

    return {
        "phone_e164": phones[0] if phones else None,
        "email": emails[0] if emails else None,
        "website_summary": summary,
    }


async def enrich_business_website(
    website_url: str,
    *,
    default_region: str = "US",
    http_client: Optional[httpx.AsyncClient] = None,
) -> Dict[str, Any]:
    """Fetch homepage (and /contact fallback if needed) strictly honoring robots.txt and size caps."""
    url = (website_url or "").strip()
    if not url:
        return {"phone_e164": None, "email": None, "website_summary": None}
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    cfg = get_voice_os_settings()
    if not await is_url_allowed_by_robots(url, user_agent=cfg.osm_user_agent, http_client=http_client):
        return {"phone_e164": None, "email": None, "website_summary": None, "robots_blocked": True}

    async def _fetch(target: str) -> str:
        if http_client is not None:
            resp = await http_client.get(target, headers={"User-Agent": cfg.osm_user_agent})
        else:
            async with httpx.AsyncClient(timeout=float(cfg.scraper_timeout_seconds), follow_redirects=True) as client:
                resp = await client.get(target, headers={"User-Agent": cfg.osm_user_agent})
        if resp.status_code >= 400:
            return ""
        return resp.text[:_MAX_HTML_BYTES]

    try:
        home_html = await _fetch(url)
    except Exception:
        return {"phone_e164": None, "email": None, "website_summary": None}

    result = extract_contacts_and_summary(home_html, default_region=default_region)
    if not result["phone_e164"] or not result["email"]:
        for sub_path in ("/contact", "/contact-us", "/about"):
            sub_url = urljoin(url, sub_path)
            if not await is_url_allowed_by_robots(sub_url, user_agent=cfg.osm_user_agent, http_client=http_client):
                continue
            try:
                sub_html = await _fetch(sub_url)
                if sub_html:
                    sub_data = extract_contacts_and_summary(sub_html, default_region=default_region)
                    result["phone_e164"] = result["phone_e164"] or sub_data["phone_e164"]
                    result["email"] = result["email"] or sub_data["email"]
                    result["website_summary"] = result["website_summary"] or sub_data["website_summary"]
                    if result["phone_e164"] and result["email"]:
                        break
            except Exception:
                continue

    return result
