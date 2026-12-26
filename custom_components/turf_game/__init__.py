"""Initiering för Turf Game-integrationen."""
from __future__ import annotations

import asyncio
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import TurfApiClient, TurfApiError
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

# Lista över vilka plattformar denna integration stöder
PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR]

SCAN_INTERVAL = timedelta(minutes=5)
REGION_TOP_INTERVAL = timedelta(minutes=15)
ROUNDS_INTERVAL = timedelta(hours=1)


def _parse_csv(value: str) -> list[str]:
    """Parse a comma-separated string into a deduplicated list of stripped items."""
    return list(dict.fromkeys(item.strip() for item in value.split(",") if item.strip()))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Sätt upp Turf Game från konfigurationen."""
    turfname = entry.data.get("turfname")
    if not turfname:
        _LOGGER.error("Kunde inte hitta 'turfname' i konfigurationen")
        return False

    domain_data = hass.data.setdefault(DOMAIN, {})
    domain_data.setdefault("entries", set()).add(entry.entry_id)

    if "api_lock" not in domain_data:
        domain_data["api_lock"] = asyncio.Lock()

    if "api_client" not in domain_data:
        session = async_get_clientsession(hass)
        domain_data["api_client"] = TurfApiClient(session, domain_data["api_lock"])
    api: TurfApiClient = domain_data["api_client"]

    async def async_update_user_data():
        try:
            return await api.async_get_user(turfname)
        except TurfApiError as err:
            raise UpdateFailed(f"Kunde inte uppdatera från Turf API: {err}") from err

    user_coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name=f"turf_user_{turfname}",
        update_method=async_update_user_data,
        update_interval=SCAN_INTERVAL,
    )
    # Hämta data direkt första gången; ConfigEntryNotReady kastas här (i __init__) om det misslyckas
    await user_coordinator.async_config_entry_first_refresh()

    entry_data: dict = {"user_coordinator": user_coordinator}

    if "zone_feed_coordinator" not in domain_data:
        async def async_update_zone_feed():
            try:
                return await api.async_get_zone_feed()
            except TurfApiError as err:
                raise UpdateFailed(f"Kunde inte uppdatera Turf zone feed: {err}") from err

        zone_feed_coordinator = DataUpdateCoordinator(
            hass,
            _LOGGER,
            name="turf_zone_feed",
            update_method=async_update_zone_feed,
            update_interval=SCAN_INTERVAL,
        )
        await zone_feed_coordinator.async_config_entry_first_refresh()
        domain_data["zone_feed_coordinator"] = zone_feed_coordinator

    entry_data["zone_feed_coordinator"] = domain_data["zone_feed_coordinator"]

    if "takeover_feed_coordinator" not in domain_data:
        async def async_update_takeover_feed():
            try:
                return await api.async_get_takeover_feed()
            except TurfApiError as err:
                raise UpdateFailed(f"Kunde inte uppdatera Turf takeover feed: {err}") from err

        takeover_feed_coordinator = DataUpdateCoordinator(
            hass,
            _LOGGER,
            name="turf_takeover_feed",
            update_method=async_update_takeover_feed,
            update_interval=SCAN_INTERVAL,
        )
        await takeover_feed_coordinator.async_refresh()
        domain_data["takeover_feed_coordinator"] = takeover_feed_coordinator

    entry_data["takeover_feed_coordinator"] = domain_data["takeover_feed_coordinator"]

    if "chat_feed_coordinator" not in domain_data:
        async def async_update_chat_feed():
            try:
                return await api.async_get_chat_feed()
            except TurfApiError as err:
                raise UpdateFailed(f"Kunde inte uppdatera Turf chat feed: {err}") from err

        chat_feed_coordinator = DataUpdateCoordinator(
            hass,
            _LOGGER,
            name="turf_chat_feed",
            update_method=async_update_chat_feed,
            update_interval=SCAN_INTERVAL,
        )
        await chat_feed_coordinator.async_refresh()
        domain_data["chat_feed_coordinator"] = chat_feed_coordinator

    entry_data["chat_feed_coordinator"] = domain_data["chat_feed_coordinator"]

    if "rounds_coordinator" not in domain_data:
        async def async_update_rounds():
            try:
                return await api.async_get_rounds()
            except TurfApiError as err:
                raise UpdateFailed(f"Kunde inte uppdatera Turf rounds: {err}") from err

        rounds_coordinator = DataUpdateCoordinator(
            hass,
            _LOGGER,
            name="turf_rounds",
            update_method=async_update_rounds,
            update_interval=ROUNDS_INTERVAL,
        )
        await rounds_coordinator.async_refresh()
        domain_data["rounds_coordinator"] = rounds_coordinator

    entry_data["rounds_coordinator"] = domain_data["rounds_coordinator"]

    user_region = None
    user_country = None
    if isinstance(user_coordinator.data, dict):
        user_region = user_coordinator.data.get("region", {}).get("name")
        user_country = user_coordinator.data.get("country")

    if user_region:
        async def async_update_region_top():
            try:
                return await api.async_get_top_users(user_region)
            except TurfApiError as err:
                _LOGGER.warning("Kunde inte hämta topplista för %s: %s", user_region, err)
                return []

        region_top_coordinator = DataUpdateCoordinator(
            hass,
            _LOGGER,
            name=f"turf_region_top_{user_region}",
            update_method=async_update_region_top,
            update_interval=REGION_TOP_INTERVAL,
        )
        await region_top_coordinator.async_refresh()
        entry_data["region_top_coordinator"] = region_top_coordinator
        entry_data["user_region"] = user_region
    if user_country:
        entry_data["user_country"] = user_country

    watched_zones = _parse_csv(
        entry.options.get("watched_zones", entry.data.get("watched_zones", ""))
    )
    watched_regions = _parse_csv(
        entry.options.get(
            "watched_new_zones_in_regions",
            entry.data.get("watched_new_zones_in_regions", ""),
        )
    )
    watched_areas = _parse_csv(
        entry.options.get(
            "watched_new_zones_in_areas",
            entry.data.get("watched_new_zones_in_areas", ""),
        )
    )

    entry_data["watched_regions"] = watched_regions
    entry_data["watched_areas"] = watched_areas

    if watched_zones:
        async def async_update_zone_owners():
            try:
                return await api.async_get_zones(watched_zones)
            except TurfApiError as err:
                raise UpdateFailed(f"Kunde inte uppdatera zonägare: {err}") from err

        zone_owner_coordinator = DataUpdateCoordinator(
            hass,
            _LOGGER,
            name="turf_zone_owners",
            update_method=async_update_zone_owners,
            update_interval=SCAN_INTERVAL,
        )
        await zone_owner_coordinator.async_config_entry_first_refresh()
        entry_data["zone_owner_coordinator"] = zone_owner_coordinator
        entry_data["watched_zones"] = watched_zones

    domain_data[entry.entry_id] = entry_data

    # Säg till Home Assistant att skicka vidare uppsättningen till sensor.py
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Hantera vad som händer när användaren tar bort integrationen i Home Assistant."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        domain_data = hass.data.get(DOMAIN, {})
        domain_data.pop(entry.entry_id, None)
        entries: set = domain_data.get("entries", set())
        entries.discard(entry.entry_id)
        if not entries:
            domain_data.pop("zone_feed_coordinator", None)
            domain_data.pop("takeover_feed_coordinator", None)
            domain_data.pop("chat_feed_coordinator", None)
            domain_data.pop("rounds_coordinator", None)
            domain_data.pop("api_client", None)
            domain_data.pop("round_sensor_added", None)
            domain_data.pop("latest_zones_sensor_added", None)
    return unload_ok


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Ladda om integrationen när options ändras (t.ex. bevakade zoner)."""
    await hass.config_entries.async_reload(entry.entry_id)
