"""Async API client for Turf Game v5 API."""
from __future__ import annotations

import asyncio
import time
from typing import Any

import aiohttp

from .const import (
    API_BASE_URL,
    DEFAULT_TIMEOUT,
    MIN_REQUEST_INTERVAL,
    USER_AGENT,
)


class TurfApiError(Exception):
    """Raised when a Turf API request fails."""


class TurfApiClient:
    """Rate-limited client for the Turf Game v5 API."""

    def __init__(self, session: aiohttp.ClientSession, lock: asyncio.Lock | None = None) -> None:
        """Initialize the API client."""
        self._session = session
        self._lock = lock or asyncio.Lock()
        self._last_request_time: float = 0.0

    async def _request(
        self,
        method: str,
        path: str,
        json_payload: Any = None,
        params: dict[str, str] | None = None,
    ) -> Any:
        """Perform a rate-limited HTTP request against the Turf API."""
        url = f"{API_BASE_URL}{path}"
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        timeout = aiohttp.ClientTimeout(total=DEFAULT_TIMEOUT)

        async with self._lock:
            elapsed = time.monotonic() - self._last_request_time
            if self._last_request_time > 0 and elapsed < MIN_REQUEST_INTERVAL:
                await asyncio.sleep(MIN_REQUEST_INTERVAL - elapsed)

            try:
                async with self._session.request(
                    method,
                    url,
                    json=json_payload,
                    params=params,
                    headers=headers,
                    timeout=timeout,
                ) as response:
                    self._last_request_time = time.monotonic()
                    if response.status != 200:
                        error_text = await response.text()
                        raise TurfApiError(f"HTTP {response.status}: {error_text}")
                    return await response.json()
            except TurfApiError:
                raise
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                self._last_request_time = time.monotonic()
                raise TurfApiError(f"Nätverksfel vid anrop till {path}: {err}") from err

    async def async_get_user(self, turfname: str) -> dict[str, Any] | None:
        """Fetch user profile and current round stats."""
        data = await self._request("POST", "/users", json_payload=[{"name": turfname}])
        if data and isinstance(data, list) and len(data) > 0:
            return data[0]
        return None

    async def async_get_zones(self, zone_names: list[str]) -> dict[str, dict[str, Any]]:
        """Fetch zone details for a list of zone names."""
        if not zone_names:
            return {}
        payload = [{"name": name} for name in zone_names]
        data = await self._request("POST", "/zones", json_payload=payload)
        if not isinstance(data, list):
            return {}
        return {zone["name"]: zone for zone in data if isinstance(zone, dict) and "name" in zone}

    async def async_get_zone_feed(self) -> list[dict[str, Any]]:
        """Fetch newly created zones feed."""
        data = await self._request("GET", "/feeds/zone")
        return data if isinstance(data, list) else []

    async def async_get_takeover_feed(self, after_date: str | None = None) -> list[dict[str, Any]]:
        """Fetch recent zone takeovers feed."""
        params = {"afterDate": after_date} if after_date else None
        data = await self._request("GET", "/feeds/takeover", params=params)
        return data if isinstance(data, list) else []

    async def async_get_chat_feed(self) -> list[dict[str, Any]]:
        """Fetch recent chat messages feed."""
        data = await self._request("GET", "/feeds/chat")
        return data if isinstance(data, list) else []

    async def async_get_rounds(self) -> list[dict[str, Any]]:
        """Fetch current/upcoming round metadata."""
        data = await self._request("GET", "/rounds")
        return data if isinstance(data, list) else []

    async def async_get_top_users(
        self,
        region_name: str,
        from_pos: int = 1,
        to_pos: int = 20,
    ) -> list[dict[str, Any]]:
        """Fetch regional leaderboard top users."""
        payload = {"region": region_name, "from": from_pos, "to": to_pos}
        data = await self._request("POST", "/users/top", json_payload=payload)
        return data if isinstance(data, list) else []
