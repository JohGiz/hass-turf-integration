"""Platform for sensor integration."""
from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any
from zoneinfo import ZoneInfo

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

TURF_RANKS = {
    0: "Newbie",
    1: "Novice Scout",
    2: "Experienced Scout",
    3: "Advanced Scout",
    4: "Master Scout",
    5: "Scout Elder",
    6: "Novice Traveller",
    7: "Experienced Traveller",
    8: "Advanced Traveller",
    9: "Master Traveller",
    10: "World Traveller",
    11: "Novice Explorer",
    12: "Experienced Explorer",
    13: "Advanced Explorer",
    14: "Master Explorer",
    15: "Great Explorer",
    16: "Novice Adventurer",
    17: "Experienced Adventurer",
    18: "Advanced Adventurer",
    19: "Master Adventurer",
    20: "Super Adventurer",
    21: "Novice Seeker",
    22: "Experienced Seeker",
    23: "Advanced Seeker",
    24: "Master Seeker",
    25: "The Seeker",
    26: "Novice Conquistador",
    27: "Experienced Conquistador",
    28: "Advanced Conquistador",
    29: "Master Conquistador",
    30: "Grand Conquistador",
    31: "Novice Zoner",
    32: "Experienced Zoner",
    33: "Advanced Zoner",
    34: "Master Zoner",
    35: "Delicate Zoner",
    36: "Light Turfer",
    37: "Novice Turfer",
    38: "Experienced Turfer",
    39: "Advanced Turfer",
    40: "Turf Master",
    41: "Turf Grandmaster",
    42: "Turf Guardian",
    43: "Turf Knight",
    44: "Turf Hero",
    45: "Turf Elder",
    46: "Turf Preacher",
    47: "Turf Lord",
    48: "Turf Overlord",
    49: "Turf Count",
    50: "Turf King",
    51: "Turf Tsar",
    52: "Turf Caesar",
    53: "Amazing Turfer",
    54: "Incredible Turfer",
    55: "Holy Turfer",
    56: "Turf Angel",
    57: "Turf Archangel",
    58: "Turf God",
    59: "Turf Titan",
    60: "Turfalicious",
}


def _compute_round_end(start_dt: datetime) -> datetime:
    """Compute Turf round end (first Sunday of the next month at 12:00 Europe/Stockholm)."""
    stockholm = ZoneInfo("Europe/Stockholm")
    local_start = start_dt.astimezone(stockholm)
    if local_start.month == 12:
        year, month = local_start.year + 1, 1
    else:
        year, month = local_start.year, local_start.month + 1
    first_of_next = datetime(year, month, 1, 12, 0, tzinfo=stockholm)
    days_until_sunday = (6 - first_of_next.weekday()) % 7
    return first_of_next + timedelta(days=days_until_sunday)


def _parse_turf_datetime(value: str | None) -> datetime | None:
    """Parse ISO-8601 timestamps from Turf API (handles '+0000' and 'Z')."""
    if not value or not isinstance(value, str):
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"
    elif len(normalized) >= 5 and normalized[-5] in ("+", "-") and normalized[-4:].isdigit():
        normalized = f"{normalized[:-2]}:{normalized[-2:]}"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Sätt upp Turf-sensorer utifrån koordinatorer som initierats i __init__."""
    turfname = config_entry.data.get("turfname")
    domain_data = hass.data[DOMAIN]
    entry_data = domain_data[config_entry.entry_id]

    user_coordinator = entry_data["user_coordinator"]
    zone_feed_coordinator = entry_data["zone_feed_coordinator"]

    sensors: list[SensorEntity] = [
        TurfZonesSensor(user_coordinator, turfname),
        TurfPphSensor(user_coordinator, turfname),
        TurfRankSensor(user_coordinator, turfname),
        TurfPlaceSensor(user_coordinator, turfname),
        TurfRoundPointsSensor(user_coordinator, turfname),
        TurfTotalPointsSensor(user_coordinator, turfname),
        TurfUniqueZonesSensor(user_coordinator, turfname),
        TurfTotalTakesSensor(user_coordinator, turfname),
        TurfBlockTimeSensor(user_coordinator, turfname),
        TurfMedalsSensor(user_coordinator, turfname),
    ]

    if not domain_data.get("latest_zones_sensor_added"):
        domain_data["latest_zones_sensor_added"] = True
        sensors.append(TurfLatestZonesSensor(zone_feed_coordinator))

    takeover_feed_coordinator = entry_data.get("takeover_feed_coordinator")
    if takeover_feed_coordinator:
        sensors.append(TurfPlayerTakeoverSensor(takeover_feed_coordinator, turfname))

    chat_feed_coordinator = entry_data.get("chat_feed_coordinator")
    user_region = entry_data.get("user_region")
    user_country = entry_data.get("user_country")
    if chat_feed_coordinator:
        sensors.append(
            TurfRegionChatSensor(chat_feed_coordinator, turfname, user_region, user_country)
        )
        sensors.append(TurfChatMentionSensor(chat_feed_coordinator, turfname))

    rounds_coordinator = entry_data.get("rounds_coordinator")
    if rounds_coordinator and not domain_data.get("round_sensor_added"):
        domain_data["round_sensor_added"] = True
        sensors.append(TurfRoundEndSensor(rounds_coordinator))

    region_top_coordinator = entry_data.get("region_top_coordinator")
    if region_top_coordinator and user_region:
        sensors.append(
            TurfRegionLeaderSensor(region_top_coordinator, user_coordinator, turfname, user_region)
        )

    zone_owner_coordinator = entry_data.get("zone_owner_coordinator")
    watched_zones = entry_data.get("watched_zones", [])
    if zone_owner_coordinator and watched_zones:
        for zone_name in watched_zones:
            sensors.append(TurfZoneOwnerSensor(zone_owner_coordinator, zone_name, turfname))

    watched_regions = entry_data.get("watched_regions", [])
    watched_areas = entry_data.get("watched_areas", [])
    sensors.append(TurfWatchedRegionsZonesSensor(zone_feed_coordinator, turfname, watched_regions))
    sensors.append(TurfWatchedAreasZonesSensor(zone_feed_coordinator, turfname, watched_areas))

    async_add_entities(sensors)


class _TurfUserFieldSensor(CoordinatorEntity, SensorEntity):
    """Base sensor for a single numeric field from the user coordinator."""

    _field: str
    _default_value: Any = None

    def __init__(
        self,
        coordinator,
        turfname: str,
        name_suffix: str,
        unique_prefix: str,
        unit: str | None,
        icon: str,
        state_class: str | None = SensorStateClass.MEASUREMENT,
        device_class: str | None = None,
    ) -> None:
        super().__init__(coordinator)
        self.turfname = turfname
        self._attr_name = f"Turf {name_suffix} {turfname}"
        self._attr_unique_id = f"{unique_prefix}_{turfname.lower()}"
        if unit is not None:
            self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        if state_class is not None:
            self._attr_state_class = state_class
        if device_class is not None:
            self._attr_device_class = device_class

    @property
    def native_value(self):
        """Hämta värdet från koordinatorn."""
        if self.coordinator.data:
            return self.coordinator.data.get(self._field, self._default_value)
        return None


class TurfZonesSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar hur många zoner en Turf-spelare äger just nu."""

    def __init__(self, coordinator, turfname: str) -> None:
        """Initiera sensorn."""
        super().__init__(coordinator)
        self.turfname = turfname
        self._attr_name = f"Turf Zones {turfname}"
        self._attr_unique_id = f"turf_zones_{turfname.lower()}"
        self._attr_native_unit_of_measurement = "zones"
        self._attr_icon = "mdi:map-marker-multiple"
        self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        """Hämta värdet från koordinatorn."""
        if self.coordinator.data:
            return len(self.coordinator.data.get("zones", []))
        return None


class TurfPphSensor(_TurfUserFieldSensor):
    """Sensor som visar hur många poäng per timme en Turf-spelare får just nu."""

    _field = "pointsPerHour"
    _default_value = 0

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(
            coordinator,
            turfname,
            name_suffix="Points Per Hour",
            unique_prefix="turf_pph",
            unit="pph",
            icon="mdi:speedometer",
        )


class TurfRoundPointsSensor(_TurfUserFieldSensor):
    """Sensor som visar spelarens poäng i pågående omgång."""

    _field = "points"
    _default_value = 0

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(
            coordinator,
            turfname,
            name_suffix="Round Points",
            unique_prefix="turf_points",
            unit="pts",
            icon="mdi:counter",
            state_class=SensorStateClass.TOTAL_INCREASING,
        )


class TurfTotalPointsSensor(_TurfUserFieldSensor):
    """Sensor som visar spelarens totala livstidspoäng."""

    _field = "totalPoints"
    _default_value = 0

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(
            coordinator,
            turfname,
            name_suffix="Total Points",
            unique_prefix="turf_total_points",
            unit="pts",
            icon="mdi:star-circle",
            state_class=SensorStateClass.TOTAL_INCREASING,
        )


class TurfUniqueZonesSensor(_TurfUserFieldSensor):
    """Sensor som visar antal unika zoner spelaren har tagit."""

    _field = "uniqueZonesTaken"
    _default_value = 0

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(
            coordinator,
            turfname,
            name_suffix="Unique Zones",
            unique_prefix="turf_unique_zones",
            unit="zones",
            icon="mdi:map-check",
            state_class=SensorStateClass.TOTAL_INCREASING,
        )


class TurfTotalTakesSensor(_TurfUserFieldSensor):
    """Sensor som visar totalt antal zontagningar."""

    _field = "taken"
    _default_value = 0

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(
            coordinator,
            turfname,
            name_suffix="Total Takes",
            unique_prefix="turf_total_takes",
            unit="takes",
            icon="mdi:flag-checkered",
            state_class=SensorStateClass.TOTAL_INCREASING,
        )


class TurfBlockTimeSensor(_TurfUserFieldSensor):
    """Sensor som visar spelarens aktuella blocktid i minuter."""

    _field = "blocktime"
    _default_value = None

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(
            coordinator,
            turfname,
            name_suffix="Block Time",
            unique_prefix="turf_blocktime",
            unit="min",
            icon="mdi:timer-sand",
            state_class=SensorStateClass.MEASUREMENT,
            device_class=SensorDeviceClass.DURATION,
        )


class TurfMedalsSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar hur många medaljer spelaren har låst upp."""

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(coordinator)
        self.turfname = turfname
        self._attr_name = f"Turf Medals {turfname}"
        self._attr_unique_id = f"turf_medals_{turfname.lower()}"
        self._attr_native_unit_of_measurement = "medals"
        self._attr_icon = "mdi:medal"
        self._attr_state_class = SensorStateClass.TOTAL_INCREASING

    @property
    def native_value(self):
        if self.coordinator.data:
            return len(self.coordinator.data.get("medals", []))
        return None

    @property
    def extra_state_attributes(self):
        if self.coordinator.data:
            return {"medal_ids": self.coordinator.data.get("medals", [])}
        return {}


class TurfLatestZonesSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar de senast skapade zonerna."""

    def __init__(self, coordinator) -> None:
        """Initiera sensorn."""
        super().__init__(coordinator)
        self._attr_name = "Turf Latest Created Zones"
        self._attr_unique_id = "turf_latest_created_zones"
        self._attr_icon = "mdi:map-marker-star"

    @property
    def native_value(self):
        """Hämta värdet från koordinatorn."""
        data = self.coordinator.data
        if not data or not isinstance(data, list) or len(data) == 0:
            return "Inga nya zoner"
        newest = data[0]
        zone_name = newest.get("name")
        if not zone_name and "zone" in newest:
            zone_name = newest["zone"].get("name")
        return zone_name if zone_name else "Okänd zon"

    @property
    def extra_state_attributes(self):
        """Returnera extra attribut för sensorn (t.ex. listan med zoner)."""
        data = self.coordinator.data
        if not data or not isinstance(data, list) or len(data) == 0:
            return {"new_zones": [], "count": 0}
        new_zones_list = []
        for item in data:
            z = item.get("zone", item)
            new_zones_list.append({
                "name": z.get("name", "Okänd"),
                "dateCreated": z.get("dateCreated", ""),
                "region": z.get("region", {}).get("name", "Okänd region"),
                "area": z.get("region", {}).get("area", {}).get("name", ""),
            })
        return {"new_zones": new_zones_list, "count": len(new_zones_list)}


class TurfWatchedRegionsZonesSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar senast skapade zoner i en spelares bevakade regioner."""

    def __init__(self, coordinator, turfname: str, watched_regions: list) -> None:
        super().__init__(coordinator)
        self._watched = set(watched_regions)
        self._attr_name = f"Turf Latest Zones In Watched Regions {turfname}"
        self._attr_unique_id = f"turf_latest_zones_in_watched_regions_{turfname.lower()}"
        self._attr_icon = "mdi:map-marker-radius"
        self._first_update_done: bool = False
        self._seen_zone_names: set[str] = set()
        self._new_zones: list = []
        self._last_new_zone_name: str = "Inga nya zoner"

    def _filtered_zones(self):
        watched = {r.lower() for r in self._watched}
        data = self.coordinator.data
        if not data or not isinstance(data, list) or not watched:
            return []
        result = []
        for item in data:
            z = item.get("zone", item)
            region = z.get("region", {}).get("name", "")
            if region.lower() in watched:
                result.append({
                    "name": z.get("name", "Okänd"),
                    "dateCreated": z.get("dateCreated", ""),
                    "region": region,
                    "area": z.get("region", {}).get("area", {}).get("name", ""),
                })
        return result

    def _handle_coordinator_update(self) -> None:
        all_zones = self._filtered_zones()
        all_names = {z["name"] for z in all_zones}
        if not self._first_update_done:
            self._first_update_done = True
            self._seen_zone_names = all_names
            self._new_zones = []
        else:
            self._new_zones = [z for z in all_zones if z["name"] not in self._seen_zone_names]
            self._seen_zone_names.update(all_names)
            if self._new_zones:
                self._last_new_zone_name = self._new_zones[0]["name"]
        super()._handle_coordinator_update()

    @property
    def native_value(self):
        if not self._watched:
            return "Inga bevakade regioner"
        return self._last_new_zone_name

    @property
    def extra_state_attributes(self):
        return {
            "new_zones": self._new_zones,
            "count": len(self._new_zones),
            "watched_regions": sorted(self._watched),
        }


class TurfWatchedAreasZonesSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar senast skapade zoner i en spelares bevakade areor."""

    def __init__(self, coordinator, turfname: str, watched_areas: list) -> None:
        super().__init__(coordinator)
        self._watched = set(watched_areas)
        self._attr_name = f"Turf Latest Zones In Watched Areas {turfname}"
        self._attr_unique_id = f"turf_latest_zones_in_watched_areas_{turfname.lower()}"
        self._attr_icon = "mdi:map-marker-radius"
        self._first_update_done: bool = False
        self._seen_zone_names: set[str] = set()
        self._new_zones: list = []
        self._last_new_zone_name: str = "Inga nya zoner"

    def _filtered_zones(self):
        watched = {a.lower() for a in self._watched}
        data = self.coordinator.data
        if not data or not isinstance(data, list) or not watched:
            return []
        result = []
        for item in data:
            z = item.get("zone", item)
            region = z.get("region", {})
            area = region.get("area", {}).get("name", "")
            if area.lower() in watched:
                result.append({
                    "name": z.get("name", "Okänd"),
                    "dateCreated": z.get("dateCreated", ""),
                    "region": region.get("name", ""),
                    "area": area,
                })
        return result

    def _handle_coordinator_update(self) -> None:
        all_zones = self._filtered_zones()
        all_names = {z["name"] for z in all_zones}
        if not self._first_update_done:
            self._first_update_done = True
            self._seen_zone_names = all_names
            self._new_zones = []
        else:
            self._new_zones = [z for z in all_zones if z["name"] not in self._seen_zone_names]
            self._seen_zone_names.update(all_names)
            if self._new_zones:
                self._last_new_zone_name = self._new_zones[0]["name"]
        super()._handle_coordinator_update()

    @property
    def native_value(self):
        if not self._watched:
            return "Inga bevakade areor"
        return self._last_new_zone_name

    @property
    def extra_state_attributes(self):
        return {
            "new_zones": self._new_zones,
            "count": len(self._new_zones),
            "watched_areas": sorted(self._watched),
        }


class TurfPlayerTakeoverSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar senaste zontagningen som berör spelaren (tagen eller förlorad)."""

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(coordinator)
        self.turfname = turfname
        self._attr_name = f"Turf Last Takeover {turfname}"
        self._attr_unique_id = f"turf_last_takeover_{turfname.lower()}"
        self._attr_icon = "mdi:swap-horizontal-bold"
        self._last_event: dict[str, Any] | None = None
        self._recent_events: list[dict[str, Any]] = []

    def _matching_events(self) -> list[dict[str, Any]]:
        data = self.coordinator.data
        if not data or not isinstance(data, list):
            return []
        player_lower = self.turfname.lower()
        events: list[dict[str, Any]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            current = item.get("currentOwner") or {}
            previous = item.get("previousOwner") or {}
            current_name = current.get("name", "")
            previous_name = previous.get("name", "")

            if current_name.lower() == player_lower:
                event_type = "taken"
            elif previous_name.lower() == player_lower:
                event_type = "lost"
            else:
                continue

            zone = item.get("zone") or {}
            events.append({
                "event_type": event_type,
                "zone_name": zone.get("name", "Okänd zon"),
                "current_owner": current_name,
                "previous_owner": previous_name,
                "time": item.get("time", ""),
                "latitude": item.get("latitude"),
                "longitude": item.get("longitude"),
            })
        return events

    def _handle_coordinator_update(self) -> None:
        matches = self._matching_events()
        if matches:
            self._last_event = matches[0]
            self._recent_events = matches[:10]
        super()._handle_coordinator_update()

    @property
    def native_value(self):
        if not self._last_event:
            return "Ingen aktivitet"
        return self._last_event["zone_name"]

    @property
    def extra_state_attributes(self):
        if not self._last_event:
            return {"recent_events": []}
        return {
            **self._last_event,
            "recent_events": self._recent_events,
        }


class TurfRegionChatSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar senaste chattmeddelandet i spelarens region (med land/global fallback)."""

    def __init__(
        self,
        coordinator,
        turfname: str,
        region_name: str | None,
        country_code: str | None = None,
    ) -> None:
        super().__init__(coordinator)
        self.turfname = turfname
        self.region_name = region_name
        self.country_code = country_code
        self._attr_name = f"Turf Region Chat {turfname}"
        self._attr_unique_id = f"turf_region_chat_{turfname.lower()}"
        self._attr_icon = "mdi:chat"

    @staticmethod
    def _format_message(item: dict[str, Any]) -> dict[str, Any]:
        sender_obj = item.get("sender") or {}
        return {
            "sender": sender_obj.get("name", "Okänd"),
            "message": item.get("message", ""),
            "time": item.get("time", ""),
            "region": (item.get("region") or {}).get("name", ""),
            "country": sender_obj.get("country", ""),
        }

    def _filtered_messages(self) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
        data = self.coordinator.data
        if not data or not isinstance(data, list):
            return ("region", [], [])

        all_messages = [self._format_message(item) for item in data if isinstance(item, dict)]
        if self.region_name:
            region_lower = self.region_name.lower()
            region_msgs = [m for m in all_messages if m["region"].lower() == region_lower]
            if region_msgs:
                return ("region", region_msgs, all_messages)

        if self.country_code:
            country_lower = self.country_code.lower()
            country_msgs = [m for m in all_messages if m["country"].lower() == country_lower]
            if country_msgs:
                return ("country", country_msgs, all_messages)

        return ("global", all_messages, all_messages)

    @property
    def native_value(self):
        _, messages, _ = self._filtered_messages()
        if not messages:
            return "Inga meddelanden"
        latest = messages[0]
        return f"{latest['sender']}: {latest['message']}"[:255]

    @property
    def extra_state_attributes(self):
        scope, messages, all_messages = self._filtered_messages()
        if not messages:
            return {"region": self.region_name, "scope": scope, "messages": [], "global_messages": []}
        latest = messages[0]
        return {
            "region": latest["region"] or self.region_name,
            "scope": scope,
            "sender": latest["sender"],
            "message": latest["message"],
            "time": latest["time"],
            "messages": messages[:10],
            "global_messages": all_messages[:10],
        }


class TurfChatMentionSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar när någon nämner spelaren i Turf-chatten."""

    def __init__(self, coordinator, turfname: str) -> None:
        super().__init__(coordinator)
        self.turfname = turfname
        self._attr_name = f"Turf Chat Mentions {turfname}"
        self._attr_unique_id = f"turf_chat_mentions_{turfname.lower()}"
        self._attr_icon = "mdi:at"
        self._first_update_done: bool = False
        self._seen_keys: set[tuple[str, str, str]] = set()
        self._new_mentions: list[dict[str, Any]] = []
        self._last_mention: dict[str, Any] | None = None

    def _matching_mentions(self) -> list[dict[str, Any]]:
        data = self.coordinator.data
        if not data or not isinstance(data, list):
            return []
        player_lower = self.turfname.lower()
        mentions: list[dict[str, Any]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            sender = (item.get("sender") or {}).get("name", "")
            message = item.get("message", "")
            if sender.lower() == player_lower:
                continue
            if player_lower not in message.lower():
                continue
            mentions.append({
                "sender": sender or "Okänd",
                "message": message,
                "time": item.get("time", ""),
                "region": (item.get("region") or {}).get("name", ""),
            })
        return mentions

    def _handle_coordinator_update(self) -> None:
        all_mentions = self._matching_mentions()
        keys = {(m["time"], m["sender"], m["message"]) for m in all_mentions}
        if not self._first_update_done:
            self._first_update_done = True
            self._seen_keys = keys
            self._new_mentions = []
        else:
            self._new_mentions = [
                m for m in all_mentions
                if (m["time"], m["sender"], m["message"]) not in self._seen_keys
            ]
            self._seen_keys.update(keys)
            if self._new_mentions:
                self._last_mention = self._new_mentions[0]
        super()._handle_coordinator_update()

    @property
    def native_value(self):
        if not self._last_mention:
            return "Inga omnämnanden"
        return f"{self._last_mention['sender']}: {self._last_mention['message']}"[:255]

    @property
    def extra_state_attributes(self):
        base = {
            "new_mentions": self._new_mentions,
            "new_mentions_count": len(self._new_mentions),
        }
        if self._last_mention:
            base.update(self._last_mention)
        return base


class TurfRoundEndSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar när pågående Turf-omgång slutar."""

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_name = "Turf Current Round Ends"
        self._attr_unique_id = "turf_round_end"
        self._attr_icon = "mdi:calendar-clock"
        self._attr_device_class = SensorDeviceClass.TIMESTAMP

    def _current_round(self) -> dict[str, Any] | None:
        data = self.coordinator.data
        if not data or not isinstance(data, list) or len(data) == 0:
            return None
        return data[0] if isinstance(data[0], dict) else None

    def _round_end_dt(self) -> datetime | None:
        rnd = self._current_round()
        if not rnd:
            return None
        end_dt = _parse_turf_datetime(rnd.get("end"))
        if end_dt is not None:
            return end_dt
        start_dt = _parse_turf_datetime(rnd.get("start"))
        if start_dt is not None:
            return _compute_round_end(start_dt)
        return None

    @property
    def native_value(self):
        return self._round_end_dt()

    @property
    def extra_state_attributes(self):
        rnd = self._current_round()
        if not rnd:
            return {}
        end_dt = self._round_end_dt()
        attrs: dict[str, Any] = {
            "round_name": rnd.get("name"),
            "round_start": rnd.get("start"),
            "round_end": rnd.get("end") or (end_dt.isoformat() if end_dt else None),
        }
        if rnd.get("number") is not None:
            attrs["round_number"] = rnd.get("number")
        return attrs


class TurfRegionLeaderSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar ledaren i spelarens region och poänggapet dit."""

    def __init__(
        self,
        coordinator,
        user_coordinator,
        turfname: str,
        region_name: str,
    ) -> None:
        super().__init__(coordinator)
        self._user_coordinator = user_coordinator
        self.turfname = turfname
        self.region_name = region_name
        self._attr_name = f"Turf Region Leader {turfname}"
        self._attr_unique_id = f"turf_region_leader_{turfname.lower()}"
        self._attr_icon = "mdi:crown"

    @property
    def native_value(self):
        data = self.coordinator.data
        if not data or not isinstance(data, list) or len(data) == 0:
            return None
        leader = data[0]
        return leader.get("name") if isinstance(leader, dict) else None

    @property
    def extra_state_attributes(self):
        data = self.coordinator.data
        if not data or not isinstance(data, list) or len(data) == 0:
            return {"region": self.region_name}

        leader = data[0] if isinstance(data[0], dict) else {}
        leader_points = leader.get("points", 0)
        player_points = (
            self._user_coordinator.data.get("points", 0)
            if isinstance(self._user_coordinator.data, dict)
            else 0
        )

        player_region_place = None
        player_lower = self.turfname.lower()
        top_players = []
        for idx, user in enumerate(data[:10], start=1):
            if not isinstance(user, dict):
                continue
            name = user.get("name", "")
            if name.lower() == player_lower:
                player_region_place = idx
            top_players.append({
                "place": idx,
                "name": name,
                "points": user.get("points", 0),
                "pph": user.get("pointsPerHour", 0),
            })

        return {
            "region": self.region_name,
            "leader_points": leader_points,
            "leader_pph": leader.get("pointsPerHour", 0),
            "player_points": player_points,
            "points_to_leader": max(0, leader_points - player_points),
            "player_region_place": player_region_place,
            "top_players": top_players,
        }


class TurfZoneOwnerSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar vem som äger en specifik Turf-zon."""

    def __init__(self, coordinator, zone_name: str, player_name: str) -> None:
        """Initiera sensorn."""
        super().__init__(coordinator)
        self.zone_name = zone_name
        self.player_name = player_name
        self._attr_name = f"Turf Zone {zone_name}"
        safe_name = zone_name.lower().replace(" ", "_")
        self._attr_unique_id = f"turf_zone_owner_{safe_name}"
        self._attr_icon = "mdi:map-marker-account"

    @property
    def native_value(self):
        """Hämta värdet från koordinatorn."""
        data = self.coordinator.data
        if not data or self.zone_name not in data:
            return "Zon ej hittad"
        owner = data[self.zone_name].get("currentOwner")
        return owner.get("name") if owner else "Ingen ägare"

    @property
    def extra_state_attributes(self):
        """Returnera extra attribut för sensorn."""
        data = self.coordinator.data
        if not data or self.zone_name not in data:
            return {}
        zone = data[self.zone_name]
        owner = zone.get("currentOwner")
        owner_name = owner.get("name") if owner else None
        return {
            "latitude": zone.get("latitude"),
            "longitude": zone.get("longitude"),
            "zone_name": zone.get("name"),
            "owned_by_player": owner_name == self.player_name,
            "points_per_hour": zone.get("pointsPerHour"),
            "takeover_points": zone.get("takeoverPoints"),
            "date_last_taken": zone.get("dateLastTaken"),
            "total_takeovers": zone.get("totalTakeovers"),
        }


class TurfRankSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar spelarens aktuella rank (titel) i Turf."""

    def __init__(self, coordinator, turfname: str) -> None:
        """Initiera sensorn."""
        super().__init__(coordinator)
        self.turfname = turfname
        self._attr_name = f"Turf Rank {turfname}"
        self._attr_unique_id = f"turf_rank_{turfname.lower()}"
        self._attr_icon = "mdi:shield-star"

    @property
    def native_value(self):
        """Hämta värdet (ranknamn) från koordinatorn."""
        if self.coordinator.data:
            rank_num = self.coordinator.data.get("rank")
            if rank_num is not None:
                return TURF_RANKS.get(rank_num, f"Rank {rank_num}")
        return None

    @property
    def extra_state_attributes(self):
        """Returnera extra attribut för sensorn."""
        if self.coordinator.data:
            return {
                "rank_level": self.coordinator.data.get("rank"),
                "total_points": self.coordinator.data.get("totalPoints"),
            }
        return {}


class TurfPlaceSensor(CoordinatorEntity, SensorEntity):
    """Sensor som visar spelarens aktuella placering i pågående omgång."""

    def __init__(self, coordinator, turfname: str) -> None:
        """Initiera sensorn."""
        super().__init__(coordinator)
        self.turfname = turfname
        self._attr_name = f"Turf Place {turfname}"
        self._attr_unique_id = f"turf_place_{turfname.lower()}"
        self._attr_icon = "mdi:trophy"
        self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        """Hämta värdet (global placering) från koordinatorn."""
        if self.coordinator.data:
            return self.coordinator.data.get("place")
        return None
