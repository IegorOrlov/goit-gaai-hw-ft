"""Інструменти для точних числових розрахунків агента."""

from __future__ import annotations

import math

from langchain_core.tools import tool


@tool
def geodesic_distance_km_tool(
    latitude_from: float,
    longitude_from: float,
    latitude_to: float,
    longitude_to: float,
) -> int:
    """Рахує географічну відстань між двома координатами по поверхні Землі у км."""
    radius_km = 6371.0088
    lat1 = math.radians(latitude_from)
    lon1 = math.radians(longitude_from)
    lat2 = math.radians(latitude_to)
    lon2 = math.radians(longitude_to)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    haversine_value = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    distance = 2 * radius_km * math.asin(math.sqrt(haversine_value))
    return int(round(distance))
