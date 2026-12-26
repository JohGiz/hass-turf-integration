"""Tests for the new Batch 1-3 Turf Game sensors."""
from __future__ import annotations

from datetime import datetime, timezone

from custom_components.turf_game.binary_sensor import TurfZoneOwnedBinarySensor
from custom_components.turf_game.sensor import (
    TurfBlockTimeSensor,
    TurfChatMentionSensor,
    TurfMedalsSensor,
    TurfPlayerTakeoverSensor,
    TurfRegionChatSensor,
    TurfRegionLeaderSensor,
    TurfRoundEndSensor,
    TurfRoundPointsSensor,
    TurfTotalPointsSensor,
    TurfTotalTakesSensor,
    TurfUniqueZonesSensor,
    TurfZoneOwnerSensor,
)


class FakeCoordinator:
    """Stand-in for DataUpdateCoordinator."""

    def __init__(self, data=None) -> None:
        self.data = data


def test_user_stat_sensors_read_expected_fields():
    user_data = {
        "points": 12345,
        "totalPoints": 987654,
        "uniqueZonesTaken": 210,
        "taken": 1500,
        "blocktime": 25,
        "medals": [1, 5, 9, 17],
    }
    coord = FakeCoordinator(data=user_data)

    assert TurfRoundPointsSensor(coord, "Alice").native_value == 12345
    assert TurfTotalPointsSensor(coord, "Alice").native_value == 987654
    assert TurfUniqueZonesSensor(coord, "Alice").native_value == 210
    assert TurfTotalTakesSensor(coord, "Alice").native_value == 1500
    assert TurfBlockTimeSensor(coord, "Alice").native_value == 25

    medals = TurfMedalsSensor(coord, "Alice")
    assert medals.native_value == 4
    assert medals.extra_state_attributes == {"medal_ids": [1, 5, 9, 17]}


def test_watched_zone_exposes_extra_zone_metrics():
    zone_data = {
        "Plattan": {
            "name": "Plattan",
            "latitude": 59.33,
            "longitude": 18.06,
            "currentOwner": {"name": "Alice"},
            "pointsPerHour": 9,
            "takeoverPoints": 185,
            "dateLastTaken": "2026-12-26T18:00:00+0000",
            "totalTakeovers": 4321,
        }
    }
    coord = FakeCoordinator(data=zone_data)
    sensor = TurfZoneOwnerSensor(coord, "Plattan", "Alice")

    assert sensor.native_value == "Alice"
    attrs = sensor.extra_state_attributes
    assert attrs["owned_by_player"] is True
    assert attrs["points_per_hour"] == 9
    assert attrs["takeover_points"] == 185
    assert attrs["date_last_taken"] == "2026-12-26T18:00:00+0000"
    assert attrs["total_takeovers"] == 4321


def test_player_takeover_sensor_tracks_taken_and_lost_events():
    feed = [
        {
            "type": "takeover",
            "time": "2026-12-26T19:00:00+0000",
            "zone": {"name": "ZoneB"},
            "currentOwner": {"name": "Rival"},
            "previousOwner": {"name": "SomeoneElse"},
            "latitude": 59.1,
            "longitude": 18.1,
        },
        {
            "type": "takeover",
            "time": "2026-12-26T18:55:00+0000",
            "zone": {"name": "ZoneA"},
            "currentOwner": {"name": "Rival"},
            "previousOwner": {"name": "alice"},
            "latitude": 59.2,
            "longitude": 18.2,
        },
    ]
    coord = FakeCoordinator(data=feed)
    sensor = TurfPlayerTakeoverSensor(coord, "Alice")
    sensor._handle_coordinator_update()

    assert sensor.native_value == "ZoneA"
    attrs = sensor.extra_state_attributes
    assert attrs["event_type"] == "lost"
    assert attrs["current_owner"] == "Rival"
    assert attrs["previous_owner"] == "alice"
    assert len(attrs["recent_events"]) == 1


def test_round_end_sensor_parses_iso_timestamp():
    rounds = [
        {
            "number": 199,
            "name": "December",
            "start": "2026-12-06T11:00:00+0000",
            "end": "2027-01-03T11:00:00+0000",
        }
    ]
    coord = FakeCoordinator(data=rounds)
    sensor = TurfRoundEndSensor(coord)

    assert sensor.native_value == datetime(2027, 1, 3, 11, 0, tzinfo=timezone.utc)
    assert sensor.extra_state_attributes["round_number"] == 199
    assert sensor.extra_state_attributes["round_name"] == "December"


def test_round_end_sensor_computes_end_when_v5_omits_it():
    rounds = [{"name": "December", "start": "2026-12-06T11:00:00+0000"}]
    coord = FakeCoordinator(data=rounds)
    sensor = TurfRoundEndSensor(coord)

    assert sensor.native_value.astimezone(timezone.utc) == datetime(
        2027, 1, 3, 11, 0, tzinfo=timezone.utc
    )
    attrs = sensor.extra_state_attributes
    assert attrs["round_name"] == "December"
    assert attrs["round_end"] == "2027-01-03T12:00:00+01:00"
    assert "round_number" not in attrs


def test_region_leader_sensor_computes_gap_and_place():
    top_users = [
        {"name": "KingTurf", "points": 50000, "pointsPerHour": 120},
        {"name": "Alice", "points": 32000, "pointsPerHour": 85},
    ]
    top_coord = FakeCoordinator(data=top_users)
    user_coord = FakeCoordinator(data={"points": 32000})
    sensor = TurfRegionLeaderSensor(top_coord, user_coord, "Alice", "Stockholm")

    assert sensor.native_value == "KingTurf"
    attrs = sensor.extra_state_attributes
    assert attrs["region"] == "Stockholm"
    assert attrs["leader_points"] == 50000
    assert attrs["points_to_leader"] == 18000
    assert attrs["player_region_place"] == 2
    assert len(attrs["top_players"]) == 2


def test_zone_owned_binary_sensor_exposes_map_coordinates():
    zone_data = {
        "Plattan": {
            "name": "Plattan",
            "latitude": 59.33,
            "longitude": 18.06,
            "currentOwner": {"name": "Alice"},
            "pointsPerHour": 9,
            "takeoverPoints": 185,
            "dateLastTaken": "2026-12-26T18:00:00+0000",
        },
        "Centralen": {
            "name": "Centralen",
            "latitude": 59.331,
            "longitude": 18.059,
            "currentOwner": {"name": "Rival"},
        },
    }
    coord = FakeCoordinator(data=zone_data)

    owned = TurfZoneOwnedBinarySensor(coord, "Plattan", "Alice")
    not_owned = TurfZoneOwnedBinarySensor(coord, "Centralen", "Alice")

    assert owned.is_on is True
    assert owned.icon == "mdi:map-marker-check"
    assert owned.extra_state_attributes["latitude"] == 59.33
    assert owned.extra_state_attributes["longitude"] == 18.06

    assert not_owned.is_on is False
    assert not_owned.icon == "mdi:map-marker-alert"
    assert not_owned.extra_state_attributes["current_owner"] == "Rival"


def test_region_chat_and_mention_sensors():
    feed = [
        {
            "type": "chat",
            "time": "2026-12-26T20:00:00+0000",
            "message": "Hej alla i Stockholm!",
            "region": {"name": "Stockholm"},
            "sender": {"name": "TurfBuddy"},
        },
        {
            "type": "chat",
            "time": "2026-12-26T19:50:00+0000",
            "message": "Skåne här!",
            "region": {"name": "Skåne"},
            "sender": {"name": "SouthTurfer"},
        },
    ]
    coord = FakeCoordinator(data=feed)

    chat_sensor = TurfRegionChatSensor(coord, "Alice", "Stockholm", "se")
    assert chat_sensor.native_value == "TurfBuddy: Hej alla i Stockholm!"
    assert chat_sensor.extra_state_attributes["scope"] == "region"
    assert len(chat_sensor.extra_state_attributes["messages"]) == 1

    # Fallback to country / global when player's region has no messages
    feed_no_region = [
        {
            "type": "chat",
            "time": "2026-12-26T19:50:00+0000",
            "message": "Skåne här!",
            "region": {"name": "Skåne"},
            "sender": {"name": "SouthTurfer", "country": "se"},
        },
    ]
    country_chat = TurfRegionChatSensor(FakeCoordinator(data=feed_no_region), "Alice", "Gotland", "se")
    assert country_chat.native_value == "SouthTurfer: Skåne här!"
    assert country_chat.extra_state_attributes["scope"] == "country"

    mention_sensor = TurfChatMentionSensor(coord, "Alice")
    mention_sensor._handle_coordinator_update()  # baseline
    assert mention_sensor.native_value == "Inga omnämnanden"
    assert mention_sensor.extra_state_attributes["new_mentions_count"] == 0

    coord.data = [
        {
            "type": "chat",
            "time": "2026-12-26T20:05:00+0000",
            "message": "Bra jobbat Alice!",
            "region": {"name": "Stockholm"},
            "sender": {"name": "TurfBuddy"},
        },
        *feed,
    ]
    mention_sensor._handle_coordinator_update()
    assert mention_sensor.native_value == "TurfBuddy: Bra jobbat Alice!"
    assert mention_sensor.extra_state_attributes["new_mentions_count"] == 1
    assert mention_sensor.extra_state_attributes["sender"] == "TurfBuddy"
