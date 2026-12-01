"""Russian interiors: the profile that rides on BuildingProfile.interior.

Tables are filled by later tasks; every role named here must be a key of
catalog.FURNITURE, and validate() drops the ones that are not.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field, replace

from . import catalog

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class InteriorProfile:
    # room kind -> floor entry from catalog.FLOOR_*
    floors: dict[str, int] = field(default_factory=dict)
    # building kind -> room kind -> {"add": [(role, chance)], "drop": [role],
    # "swap": {old: new}}, the shape knoxbuild/personas.py uses
    wishlists: dict[str, dict[str, dict]] = field(default_factory=dict)
    plan_rules: dict = field(default_factory=dict)
    placement: dict = field(default_factory=dict)


def ru_interior(has_mod: bool) -> InteriorProfile:
    """The Russian interior profile; roles of the Project Russia mod (rus_*)
    are named only when has_mod."""
    return InteriorProfile(floors=dict(RU_FLOORS))


# Lino in the working rooms, parquet in the rooms, small tile in the bathroom.
RU_FLOORS = {
    "kitchen": catalog.FLOOR_LINO,
    "hall": catalog.FLOOR_LINO,
    "livingroom": catalog.FLOOR_WOOD,
    "bedroom": catalog.FLOOR_WOOD,
    "kidsbedroom": catalog.FLOOR_WOOD,
    "bathroom": catalog.FLOOR_TILE_PALE,
}


def floor_for(profile: object | None, kind: str, default: int) -> int:
    """The profile's floor for a room kind, or `default`. The values are
    catalog.FLOOR_* constants, which are tile-table indexes in every .tbx."""
    return default if profile is None else profile.floors.get(kind, default)


def attach_interior(profile, region: str | None, has_mod: bool):
    """The profile as build.py uses it: a Russian building gets the interior
    profile, any other region keeps its own profile untouched."""
    if region != "ru":
        return profile
    return replace(profile, interior=validate(ru_interior(has_mod)))


def validate(profile: InteriorProfile) -> InteriorProfile:
    """A copy without any role that is not in catalog.FURNITURE; each removal
    is logged."""
    def ok(role: str, where: str) -> bool:
        if role in catalog.FURNITURE:
            return True
        log.info("ru interior: dropping unknown role %r (%s)", role, where)
        return False

    wishlists = {}
    for kind, rooms in profile.wishlists.items():
        wishlists[kind] = {}
        for room, wish in rooms.items():
            where = f"{kind}/{room}"
            wishlists[kind][room] = {
                "add": [(r, c) for r, c in wish.get("add", ()) if ok(r, where)],
                "drop": [r for r in wish.get("drop", ()) if ok(r, where)],
                "swap": {o: n for o, n in wish.get("swap", {}).items()
                         if ok(o, where) and ok(n, where)},
            }
    placement = {r: v for r, v in profile.placement.items() if ok(r, "placement")}
    return replace(profile, wishlists=wishlists, placement=placement)
