"""Airport facts the comparison needs: country, city group, time zone, and default hub cities.

Unknown airports are treated as international (the stricter connection rule), never as
domestic, and get no UTC times. Add rows here as new routes come up.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

# code: (country, city group, IANA time zone)
_A: dict[str, tuple[str, str, str]] = {
    # United States
    "LAX": ("US", "LA", "America/Los_Angeles"), "BUR": ("US", "LA", "America/Los_Angeles"),
    "SNA": ("US", "LA", "America/Los_Angeles"), "LGB": ("US", "LA", "America/Los_Angeles"),
    "ONT": ("US", "LA", "America/Los_Angeles"), "SFO": ("US", "SF", "America/Los_Angeles"),
    "OAK": ("US", "SF", "America/Los_Angeles"), "SJC": ("US", "SF", "America/Los_Angeles"),
    "SAN": ("US", "SAN", "America/Los_Angeles"), "LAS": ("US", "LAS", "America/Los_Angeles"),
    "SEA": ("US", "SEA", "America/Los_Angeles"), "PDX": ("US", "PDX", "America/Los_Angeles"),
    "PHX": ("US", "PHX", "America/Phoenix"), "DEN": ("US", "DEN", "America/Denver"),
    "SLC": ("US", "SLC", "America/Denver"), "DFW": ("US", "DFW", "America/Chicago"),
    "DAL": ("US", "DFW", "America/Chicago"), "IAH": ("US", "HOU", "America/Chicago"),
    "HOU": ("US", "HOU", "America/Chicago"), "AUS": ("US", "AUS", "America/Chicago"),
    "MSP": ("US", "MSP", "America/Chicago"), "ORD": ("US", "CHI", "America/Chicago"),
    "MDW": ("US", "CHI", "America/Chicago"), "ATL": ("US", "ATL", "America/New_York"),
    "MIA": ("US", "MIA", "America/New_York"), "FLL": ("US", "MIA", "America/New_York"),
    "MCO": ("US", "ORL", "America/New_York"), "DTW": ("US", "DTT", "America/Detroit"),
    "JFK": ("US", "NYC", "America/New_York"), "EWR": ("US", "NYC", "America/New_York"),
    "LGA": ("US", "NYC", "America/New_York"), "BOS": ("US", "BOS", "America/New_York"),
    "IAD": ("US", "WAS", "America/New_York"), "DCA": ("US", "WAS", "America/New_York"),
    "BWI": ("US", "WAS", "America/New_York"), "PHL": ("US", "PHL", "America/New_York"),
    "CLT": ("US", "CLT", "America/New_York"), "HNL": ("US", "HNL", "Pacific/Honolulu"),
    # Canada, Mexico
    "YYZ": ("CA", "YTO", "America/Toronto"), "YUL": ("CA", "YMQ", "America/Toronto"),
    "YVR": ("CA", "YVR", "America/Vancouver"), "YYC": ("CA", "YYC", "America/Edmonton"),
    "MEX": ("MX", "MEX", "America/Mexico_City"), "CUN": ("MX", "CUN", "America/Cancun"),
    # Europe
    "MAD": ("ES", "MAD", "Europe/Madrid"), "BCN": ("ES", "BCN", "Europe/Madrid"),
    "AGP": ("ES", "AGP", "Europe/Madrid"), "PMI": ("ES", "PMI", "Europe/Madrid"),
    "SVQ": ("ES", "SVQ", "Europe/Madrid"), "VLC": ("ES", "VLC", "Europe/Madrid"),
    "BIO": ("ES", "BIO", "Europe/Madrid"), "ALC": ("ES", "ALC", "Europe/Madrid"),
    "LHR": ("GB", "LON", "Europe/London"), "LGW": ("GB", "LON", "Europe/London"),
    "STN": ("GB", "LON", "Europe/London"), "LTN": ("GB", "LON", "Europe/London"),
    "LCY": ("GB", "LON", "Europe/London"), "MAN": ("GB", "MAN", "Europe/London"),
    "EDI": ("GB", "EDI", "Europe/London"), "DUB": ("IE", "DUB", "Europe/Dublin"),
    "CDG": ("FR", "PAR", "Europe/Paris"), "ORY": ("FR", "PAR", "Europe/Paris"),
    "BVA": ("FR", "PAR", "Europe/Paris"), "NCE": ("FR", "NCE", "Europe/Paris"),
    "LIS": ("PT", "LIS", "Europe/Lisbon"), "OPO": ("PT", "OPO", "Europe/Lisbon"),
    "AMS": ("NL", "AMS", "Europe/Amsterdam"), "FRA": ("DE", "FRA", "Europe/Berlin"),
    "MUC": ("DE", "MUC", "Europe/Berlin"), "BER": ("DE", "BER", "Europe/Berlin"),
    "ZRH": ("CH", "ZRH", "Europe/Zurich"), "FCO": ("IT", "ROM", "Europe/Rome"),
    "MXP": ("IT", "MIL", "Europe/Rome"), "KEF": ("IS", "REK", "Atlantic/Reykjavik"),
    "CPH": ("DK", "CPH", "Europe/Copenhagen"), "OSL": ("NO", "OSL", "Europe/Oslo"),
    "ARN": ("SE", "STO", "Europe/Stockholm"), "HEL": ("FI", "HEL", "Europe/Helsinki"),
    "BRU": ("BE", "BRU", "Europe/Brussels"), "VIE": ("AT", "VIE", "Europe/Vienna"),
    "IST": ("TR", "IST", "Europe/Istanbul"), "ATH": ("GR", "ATH", "Europe/Athens"),
    # Asia and Middle East (enough for common gateway routes)
    "NRT": ("JP", "TYO", "Asia/Tokyo"), "HND": ("JP", "TYO", "Asia/Tokyo"), "KIX": ("JP", "OSA", "Asia/Tokyo"),
    "ICN": ("KR", "SEL", "Asia/Seoul"), "TPE": ("TW", "TPE", "Asia/Taipei"), "HKG": ("HK", "HKG", "Asia/Hong_Kong"),
    "SIN": ("SG", "SIN", "Asia/Singapore"), "BKK": ("TH", "BKK", "Asia/Bangkok"),
    "PEK": ("CN", "BJS", "Asia/Shanghai"), "PVG": ("CN", "SHA", "Asia/Shanghai"),
    "DXB": ("AE", "DXB", "Asia/Dubai"), "DOH": ("QA", "DOH", "Asia/Qatar"),
}

REGION = {"US": "NA", "CA": "NA", "MX": "NA",
          "ES": "EU", "GB": "EU", "IE": "EU", "FR": "EU", "PT": "EU", "NL": "EU", "DE": "EU", "CH": "EU",
          "IT": "EU", "IS": "EU", "DK": "EU", "NO": "EU", "SE": "EU", "FI": "EU", "BE": "EU", "AT": "EU",
          "TR": "EU", "GR": "EU",
          "JP": "AS", "KR": "AS", "TW": "AS", "HK": "AS", "SG": "AS", "TH": "AS", "CN": "AS",
          "AE": "ME", "QA": "ME"}

# Gateways where cheap separate tickets often start or end, most useful first (design 7.2).
GATEWAYS = {
    "NA": ["JFK", "EWR", "BOS", "IAD", "ORD", "MIA", "ATL", "YYZ"],
    "EU": ["LHR", "DUB", "LIS", "CDG", "AMS", "KEF", "BCN", "FRA"],
    "AS": ["NRT", "ICN", "TPE", "HKG", "SIN"],
    "ME": ["DXB", "DOH", "IST"],
}


def known(code: str) -> bool:
    return code in _A


def country(code: str) -> Optional[str]:
    return _A[code][0] if code in _A else None


def city(code: str) -> str:
    return _A[code][1] if code in _A else code


def region(code: str) -> Optional[str]:
    return REGION.get(country(code) or "")


def same_country(a: str, b: str) -> bool:
    ca, cb = country(a), country(b)
    return ca is not None and ca == cb


def tz(code: str) -> Optional[ZoneInfo]:
    return ZoneInfo(_A[code][2]) if code in _A else None


def to_utc(local: str, code: str) -> Optional[str]:
    """'2027-02-10 08:30' at LAX -> '2027-02-10T16:30Z'. None if the airport or time is unknown."""
    zone = tz(code)
    if not zone or len(local) < 16:
        return None
    try:
        t = datetime.strptime(local[:16], "%Y-%m-%d %H:%M").replace(tzinfo=zone)
    except ValueError:
        return None
    return t.astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%MZ")


def default_hubs(origins: list[str], destinations: list[str], per_side: int = 4) -> list[list[str]]:
    """Up to two hub groups for a route: gateways on the origin side, then on the destination side.

    Hubs in the same city as the origin or destination are left out. Returns [] when the route's
    regions are unknown (the caller should then pass hubs itself)."""
    o_reg = {region(c) for c in origins} - {None}
    d_reg = {region(c) for c in destinations} - {None}
    if not o_reg or not d_reg:
        return []
    skip = {city(c) for c in origins + destinations}
    groups: list[list[str]] = []
    for reg in [sorted(o_reg)[0]] + ([sorted(d_reg)[0]] if sorted(d_reg)[0] != sorted(o_reg)[0] else []):
        g = [h for h in GATEWAYS.get(reg, []) if city(h) not in skip][:per_side]
        if g:
            groups.append(g)
    return groups
