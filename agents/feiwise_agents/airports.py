"""Small airport table for connection rules: country and city group. Unknown airports are treated
as international (the stricter rule), never as domestic."""
from __future__ import annotations

_A = {
    # US
    "LAX": ("US", "LA"), "BUR": ("US", "LA"), "SNA": ("US", "LA"), "LGB": ("US", "LA"), "ONT": ("US", "LA"),
    "SFO": ("US", "SF"), "OAK": ("US", "SF"), "SJC": ("US", "SF"), "SAN": ("US", "SAN"), "LAS": ("US", "LAS"),
    "SEA": ("US", "SEA"), "PHX": ("US", "PHX"), "DEN": ("US", "DEN"), "DFW": ("US", "DFW"), "IAH": ("US", "HOU"),
    "ORD": ("US", "CHI"), "MDW": ("US", "CHI"), "ATL": ("US", "ATL"), "MIA": ("US", "MIA"), "FLL": ("US", "MIA"),
    "JFK": ("US", "NYC"), "EWR": ("US", "NYC"), "LGA": ("US", "NYC"), "BOS": ("US", "BOS"),
    "IAD": ("US", "WAS"), "DCA": ("US", "WAS"), "BWI": ("US", "WAS"), "PHL": ("US", "PHL"), "CLT": ("US", "CLT"),
    # Canada, Mexico
    "YYZ": ("CA", "YTO"), "YUL": ("CA", "YMQ"), "YVR": ("CA", "YVR"), "MEX": ("MX", "MEX"), "CUN": ("MX", "CUN"),
    # Europe
    "MAD": ("ES", "MAD"), "BCN": ("ES", "BCN"), "AGP": ("ES", "AGP"), "PMI": ("ES", "PMI"), "SVQ": ("ES", "SVQ"),
    "VLC": ("ES", "VLC"), "BIO": ("ES", "BIO"),
    "LHR": ("GB", "LON"), "LGW": ("GB", "LON"), "STN": ("GB", "LON"), "LTN": ("GB", "LON"), "LCY": ("GB", "LON"),
    "MAN": ("GB", "MAN"), "EDI": ("GB", "EDI"), "DUB": ("IE", "DUB"),
    "CDG": ("FR", "PAR"), "ORY": ("FR", "PAR"), "BVA": ("FR", "PAR"), "NCE": ("FR", "NCE"),
    "LIS": ("PT", "LIS"), "OPO": ("PT", "OPO"), "AMS": ("NL", "AMS"), "FRA": ("DE", "FRA"), "MUC": ("DE", "MUC"),
    "ZRH": ("CH", "ZRH"), "FCO": ("IT", "ROM"), "MXP": ("IT", "MIL"), "KEF": ("IS", "REK"), "CPH": ("DK", "CPH"),
    "BRU": ("BE", "BRU"), "VIE": ("AT", "VIE"), "IST": ("TR", "IST"),
}


def country(code: str) -> str | None:
    return _A.get(code, (None, None))[0]


def city(code: str) -> str:
    return _A.get(code, (None, code))[1]


def same_country(a: str, b: str) -> bool:
    ca, cb = country(a), country(b)
    return ca is not None and ca == cb
