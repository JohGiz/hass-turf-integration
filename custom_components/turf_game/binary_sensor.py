"""Binary sensor platform for Turf Game watched zones (live map support)."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Turf Game binary sensors for watched zones."""
    turfname = config_entry.data.get("turfname")
    entry_data = hass.data[DOMAIN][config_entry.entry_id]
    zone_owner_coordinator = entry_data.get("zone_owner_coordinator")
    watched_zones = entry_data.get("watched_zones", [])

    if not turfname or not zone_owner_coordinator or not watched_zones:
        return

    entities = [
        TurfZoneOwnedBinarySensor(zone_owner_coordinator, zone_name, turfname)
        for zone_name in watched_zones
    ]
    async_add_entities(entities)


class TurfZoneOwnedBinarySensor(CoordinatorEntity, BinarySensorEntity):
    """Binary sensor indicating whether the player owns a watched zone."""

    def __init__(self, coordinator, zone_name: str, player_name: str) -> None:
        """Initialize the watched zone binary sensor."""
        super().__init__(coordinator)
        self.zone_name = zone_name
        self.player_name = player_name
        self._attr_name = f"Turf Zone {zone_name} Owned"
        safe_name = zone_name.lower().replace(" ", "_")
        self._attr_unique_id = f"turf_zone_owned_{player_name.lower()}_{safe_name}"

    @property
    def is_on(self) -> bool | None:
        """Return True if the configured player owns the zone."""
        data = self.coordinator.data
        if not data or self.zone_name not in data:
            return None
        owner = data[self.zone_name].get("currentOwner")
        owner_name = owner.get("name") if owner else None
        return owner_name == self.player_name

    @property
    def icon(self) -> str:
        """Return icon reflecting ownership state."""
        return "mdi:map-marker-check" if self.is_on else "mdi:map-marker-alert"

    @property
    def extra_state_attributes(self):
        """Return coordinates and zone metadata for Home Assistant Map card."""
        data = self.coordinator.data
        if not data or self.zone_name not in data:
            return {}
        zone = data[self.zone_name]
        owner = zone.get("currentOwner")
        return {
            "latitude": zone.get("latitude"),
            "longitude": zone.get("longitude"),
            "zone_name": zone.get("name"),
            "current_owner": owner.get("name") if owner else "Ingen ägare",
            "points_per_hour": zone.get("pointsPerHour"),
            "takeover_points": zone.get("takeoverPoints"),
            "date_last_taken": zone.get("dateLastTaken"),
        }
