"""Tạo nhanh các client từ Settings."""

import httpx

from src.ket_noi.neo.auth import TokenManager
from src.ket_noi.neo.config import API_BASE_URL, AUTH_URL, Settings
from src.ket_noi.neo.rate_limit import RateLimiter
from src.ket_noi.neo.rest import NeoRestClient


def make_http() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0))


def make_clients(settings: Settings, http: httpx.AsyncClient,
                 auth_url: str = AUTH_URL, api_base_url: str = API_BASE_URL) -> tuple[TokenManager, NeoRestClient]:
    tokens = TokenManager(settings.username, settings.password, http, auth_url)
    rest = NeoRestClient(tokens, http, RateLimiter(settings.rps), settings.device_id, settings.device_type,
                         api_base_url)
    return tokens, rest
