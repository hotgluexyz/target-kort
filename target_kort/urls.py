"""URL helpers for Payfirma live/sandbox host switching."""

from __future__ import annotations

from urllib.parse import urlparse, urlunparse


def to_sandbox_url(url: str) -> str:
    """Convert https://*.payfirma.com URLs to sandbox hosts."""
    parsed = urlparse(url)
    host = parsed.netloc
    if not host:
        return url
    if host.startswith("sandbox-"):
        return url
    if host.endswith(".payfirma.com"):
        parsed = parsed._replace(netloc=f"sandbox-{host}")
        return urlunparse(parsed)
    return url


def resolve_env_url(url: str, is_sandbox: bool) -> str:
    """Return the environment-aware URL based on isSandbox."""
    return to_sandbox_url(url) if is_sandbox else url

