"""The map renderings of each collection: one overview COG and one style each.

Every collection has two renderings:

* ``landfire``: every class in LANDFIRE's own colour, from the R, G, B
  columns of the attribute CSV that ships in each zip. It is the default
  unless the grouping sets ``"default": True``, as CBH and CBD do, because
  LANDFIRE colours their non-forested code 0 black;
* a grouping that reads the same codes another way, defined here with its
  source: the fuel model family for FBFM40 and FBFM13, the life form for EVT,
  EVC and EVH, and value bands for CBH, CBD and CC.

A group is ``(low, high, label, colour)``: codes ``low`` to ``high``
inclusive, or ``(field, value, label, colour)`` for a grouping on a CSV
column. ``tools/make_overview.py`` paints the overviews from these, and
``tools/build_catalog.py`` writes the legends, styles and docs from them.
"""
from __future__ import annotations

import hashlib
import json

SCOTT_BURGAN = "https://doi.org/10.2737/RMRS-GTR-153"
ANDERSON = "https://doi.org/10.2737/INT-GTR-122"

GROUPINGS = {
    "fbfm40": {
        "name": "fuel-type",
        "title": "Fuel type (fuel model family)",
        "about": ("The fuel model's family, the letters of its code: Scott and Burgan "
                  f"([2005]({SCOTT_BURGAN})) group the 40 models by the fuel type that "
                  "carries the fire, and number each family in its own hundred."),
        "ranges": [
            (91, 99, "NB: nonburnable", "#9E9E9E"),
            (101, 109, "GR: grass", "#F2E05C"),
            (121, 124, "GS: grass-shrub", "#E3A948"),
            (141, 149, "SH: shrub", "#B5652B"),
            (161, 165, "TU: timber-understory", "#7FA34A"),
            (181, 189, "TL: timber litter", "#2F6B3A"),
            (201, 204, "SB: slash-blowdown", "#7B4B94"),
        ],
    },
    "fbfm13": {
        "name": "fuel-group",
        "title": "Fuel group (Anderson's four groups)",
        "about": (f"Anderson's ([1982]({ANDERSON})) four fuel groups: models 1 to 3 are "
                  "grass, 4 to 7 shrub (chaparral and shrub fields), 8 to 10 timber "
                  "litter and 11 to 13 logging slash. LANDFIRE codes 91 to 99 are not "
                  "Anderson models: they mark nonburnable land."),
        "ranges": [
            (1, 3, "Grass (1-3)", "#F2E05C"),
            (4, 7, "Shrub (4-7)", "#B5652B"),
            (8, 10, "Timber litter (8-10)", "#2F6B3A"),
            (11, 13, "Slash (11-13)", "#7B4B94"),
            (91, 99, "Nonburnable (91-99)", "#9E9E9E"),
        ],
    },
    "evt": {
        "name": "lifeform",
        "title": "Life form (EVT_LF)",
        "about": "The `EVT_LF` column of LANDFIRE's attribute CSV: the life form of each type.",
        "field": "EVT_LF",
        "values": [
            ("Tree", "#2F6B3A"),
            ("Shrub", "#B5652B"),
            ("Herb", "#E8D36A"),
            ("Sparse", "#D9C9A8"),
            ("Barren", "#8C8C8C"),
            ("Agriculture", "#F0A8D0"),
            ("Developed", "#D7301F"),
            ("Water", "#3A7BD5"),
            ("Snow-Ice", "#D6F0FF"),
        ],
    },
    "evc": {
        "name": "lifeform",
        "title": "Life form of the cover class",
        "about": ("The life form that the cover code measures. The FGDC metadata defines "
                  "the codes: \"Tree cover 10 to 100%. Shrub cover 10 to 100%. Herb cover "
                  "10 to 100%.\" in the 101-199, 201-299 and 301-399 ranges. Codes 11 to "
                  "100 are land cover with no cover value (water, snow and ice, developed, "
                  "barren, agriculture and sparse vegetation); see the CSV for each."),
        "ranges": [
            (11, 100, "Other land cover (codes 11-100)", "#9E9E9E"),
            (101, 199, "Tree cover (101-199)", "#2F6B3A"),
            (201, 299, "Shrub cover (201-299)", "#B5652B"),
            (301, 399, "Herb cover (301-399)", "#E8D36A"),
        ],
    },
    "evh": {
        "name": "lifeform",
        "title": "Life form of the height class",
        "about": ("The life form that the height code measures. The FGDC metadata defines "
                  "the codes: \"101 to 199 - Tree heights 1 meter to 99 meters or greater. "
                  "201 to 230 - Shrub heights - 1 meter to 3 meters or greater. 301 to 310 - "
                  "Herb heights - 0.1 meter to 1 meter or greater.\" Codes 11 to 100 are land "
                  "cover with no height value; see the CSV for each."),
        "ranges": [
            (11, 100, "Other land cover (codes 11-100)", "#9E9E9E"),
            (101, 199, "Tree height (101-199)", "#2F6B3A"),
            (201, 299, "Shrub height (201-299)", "#B5652B"),
            (301, 399, "Herb height (301-399)", "#E8D36A"),
        ],
    },
    "cbh": {
        "name": "bands",
        "default": True,
        "title": "Canopy base height in four bands",
        "about": ("Canopy base height in four bands, from the stored value (metres x 10): "
                  "0 is non-forested, 1 to 10 is up to 1 m, 11 to 20 up to 2 m, 21 to 40 up "
                  "to 4 m, 41 to 100 above 4 m (100 is LANDFIRE's \"CBH >= 10 meters\"). The bands are this mirror's, chosen to "
                  "split the value range; LANDFIRE publishes no bands."),
        "ranges": [
            (0, 0, "Non-forested", "#BDBDBD"),
            (1, 10, "0.1 to 1 m", "#3F007D"),
            (11, 20, "1.1 to 2 m", "#6A51A3"),
            (21, 40, "2.1 to 4 m", "#9E9AC8"),
            (41, 100, "4.1 m and above", "#DADAEB"),
        ],
    },
    "cbd": {
        "name": "bands",
        "default": True,
        "title": "Canopy bulk density in four bands",
        "about": ("Canopy bulk density in four bands, from the stored value (kg/m^3 x 100): "
                  "0 is non-forested, 1 to 5 is up to 0.05 kg/m^3, 6 to 10 up to 0.10, 11 to "
                  "20 up to 0.20, 21 to 45 above 0.20 (45 is LANDFIRE's \"CBD >= 0.45 "
                  "kg/m^3\"). The bands are this mirror's, chosen to "
                  "split the value range; LANDFIRE publishes no bands."),
        "ranges": [
            (0, 0, "Non-forested", "#BDBDBD"),
            (1, 5, "0.01 to 0.05 kg/m^3", "#FFF3B0"),
            (6, 10, "0.06 to 0.10 kg/m^3", "#FEB24C"),
            (11, 20, "0.11 to 0.20 kg/m^3", "#FC4E2A"),
            (21, 45, "0.21 kg/m^3 and above", "#800026"),
        ],
    },
    "cc": {
        "name": "bands",
        "title": "Canopy cover: open and closed",
        "about": ("Canopy cover in two bands of LANDFIRE's classes: 15 to 45 (cover from 10 "
                  "to under 50%) and 55 to 95 (50 to 100%), with 0 non-forested. The split at "
                  "50% is this mirror's; LANDFIRE publishes ten-point classes."),
        "ranges": [
            (0, 0, "Non-forested", "#BDBDBD"),
            (15, 45, "10 to under 50% cover", "#A1D99B"),
            (55, 95, "50 to 100% cover", "#238B45"),
        ],
    },
}

# Thumbnail frames: (lon, lat, width in degrees, place). Each collection
# frames a different part of CONUS, so sibling cards differ.
FRAMES = {
    "fbfm40": (-120.0, 38.0, 9.0, "the Sierra Nevada and the Central Valley, California"),
    "fbfm13": (-111.5, 34.5, 9.0, "Arizona and New Mexico"),
    "cbh": (-114.5, 46.5, 9.0, "the Northern Rockies, Idaho and Montana"),
    "cbd": (-122.0, 45.5, 8.0, "the Cascades, Oregon and Washington"),
    "cc": (-81.5, 37.0, 9.0, "the Appalachians"),
    "evt": (-109.5, 39.0, 10.0, "the Colorado Plateau and the Southern Rockies"),
    "evc": (-88.0, 45.0, 9.0, "the Upper Great Lakes"),
    "evh": (-84.0, 32.0, 9.0, "Georgia and the Southeast coastal plain"),
}


def hex_colour(r, g, b) -> str:
    return f"{int(r):02X}{int(g):02X}{int(b):02X}"


def renderings(layer_id: str) -> list[dict]:
    """The overviews of one collection, the default first. LANDFIRE's own colours
    are the default unless the grouping sets ``default`` (CBH and CBD, whose
    LANDFIRE colour for non-forested is black)."""
    g = GROUPINGS[layer_id]
    grouped_default = bool(g.get("default"))
    out = [
        {"name": "landfire", "title": "LANDFIRE classes and colours",
         "default": not grouped_default},
        {"name": g["name"], "title": g["title"], "default": grouped_default},
    ]
    return sorted(out, key=lambda r: not r["default"])


def default_rendering(layer_id: str) -> str:
    """The name of the default rendering, which the thumbnail shows."""
    return renderings(layer_id)[0]["name"]


def group_of(layer_id: str, value: int, row: dict) -> tuple[str, str] | None:
    """(label, colour) of the group a class belongs to, or None."""
    g = GROUPINGS[layer_id]
    if "ranges" in g:
        for low, high, label, colour in g["ranges"]:
            if low <= value <= high:
                return label, colour
        return None
    for v, colour in g["values"]:
        if row.get(g["field"]) == v:
            return v, colour
    return None


def colour_of(layer_id: str, rendering: str, value: int, row: dict) -> str | None:
    """The hex colour (#RRGGBB) one class gets in one rendering."""
    if rendering == "landfire":
        return "#" + hex_colour(row["R"], row["G"], row["B"])
    found = group_of(layer_id, value, row)
    return found[1] if found else None


def definition_digest(layer_id: str) -> str:
    """Changes when a grouping or frame changes, so overviews are rebuilt."""
    blob = json.dumps([GROUPINGS[layer_id], FRAMES[layer_id], 2], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]
