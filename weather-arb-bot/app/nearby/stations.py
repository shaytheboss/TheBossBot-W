"""Nearby METAR stations around each settlement station — data, not logic.

Keyed by the SETTLEMENT station (City.primary_icao), so a city whose station
is changed simply has no neighbours until this table is regenerated: the
neighbours of the old station are never attached to the new one.

Generated 2026-11-16 from the Iowa Environmental Mesonet station registry:
active stations 3-80 km from the settlement station, nearest first, keeping
only those that published a METAR on aviationweather.gov in the previous six
hours, at most five per station. Each entry: (icao, distance_km, bearing_deg
from the settlement station, 0 = north). Cities with no such station (parts of
China, Cape Town, Jeddah, Ankara, Helsinki, ...) are simply absent.
"""

NEARBY: dict[str, tuple[tuple[str, float, int], ...]] = {
    "EHAM": (  # Amsterdam
        ("EHRD", 46.6, 210),
        ("EHQS", 49.5, 347),
        ("EHQW", 49.6, 347),
        ("EHQN", 50.2, 348),
        ("EHLE", 52.5, 72),
    ),
    "KATL": (  # Atlanta
        ("KFTY", 18.2, 337),
        ("KHMP", 28.6, 159),
        ("KPDK", 30.2, 25),
        ("KMGE", 32.5, 348),
        ("KFFC", 32.7, 201),
    ),
    "KAUS": (  # Austin
        ("KATT", 17.2, 333),
        ("KEDC", 25.9, 26),
        ("KHYI", 36.8, 209),
        ("KRYW", 44.4, 322),
        ("KGTU", 55.4, 0),
    ),
    "ZBAA": (  # Beijing
        ("ZBAD", 64.6, 193),
    ),
    "SAEZ": (  # Buenos Aires
        ("SADM", 18.9, 329),
        ("SADP", 24.6, 343),
        ("SABE", 31.2, 21),
        ("SADJ", 37.3, 322),
        ("SADF", 41.3, 353),
    ),
    "ZUUU": (  # Chengdu
        ("ZUTF", 56.4, 133),
    ),
    "KORD": (  # Chicago
        ("KPWK", 18.0, 7),
        ("KMDW", 24.4, 143),
        ("KDPA", 26.9, 257),
        ("KLOT", 41.5, 199),
        ("KARR", 50.1, 245),
    ),
    "KDAL": (  # Dallas
        ("KADS", 13.6, 6),
        ("KDFW", 18.2, 288),
        ("KRBD", 18.7, 185),
        ("KGPM", 24.6, 228),
        ("KGKY", 30.5, 228),
    ),
    "KDEN": (  # Denver — re-keyed 28.11.2026 (the rules settle on KDEN, not KBKF)
        ("KCFO", 11.4, 120),
        ("KBKF", 17.2, 210),
        ("KAPA", 35.9, 207),
        ("KEIK", 38.3, 299),
        ("KBJC", 38.7, 279),
    ),
    "KHOU": (  # Houston
        ("KEFD", 12.4, 106),
        ("KLVJ", 13.8, 163),
        ("KMCJ", 13.8, 308),
        ("KAXH", 23.8, 232),
        ("KSGR", 36.2, 267),
    ),
    "LTFM": (  # Istanbul
        ("LTBA", 32.4, 169),
        ("LTFJ", 62.5, 130),
        ("LTBU", 70.2, 259),
    ),
    "WMKK": (  # Kuala Lumpur
        ("WMSA", 48.0, 344),
        ("WMKM", 79.3, 129),
    ),
    "EGLC": (  # London — re-keyed 28.11.2026 (the rules settle on EGLC, not EGLL)
        ("EGKB", 19.5, 184),
        ("EGWU", 33.0, 279),
        ("EGLL", 35.9, 265),
        ("EGKK", 43.2, 203),
        ("EGSS", 43.4, 15),
    ),
    "KLAX": (  # Los Angeles
        ("KHHR", 5.0, 110),
        ("KSMO", 10.8, 329),
        ("KTOA", 15.6, 164),
        ("KLGB", 26.2, 122),
        ("KBUR", 29.3, 5),
    ),
    "LEMD": (  # Madrid
        ("LETO", 9.1, 78),
        ("LEVS", 22.1, 243),
        ("LEGT", 23.3, 217),
        ("LECV", 31.2, 326),
    ),
    "MMMX": (  # Mexico City
        ("MMSM", 35.9, 9),
        ("MMTO", 53.0, 258),
        ("MMCB", 62.8, 196),
    ),
    "KMIA": (  # Miami
        ("KOPF", 14.0, 14),
        ("KHWO", 24.7, 18),
        ("KHST", 34.0, 191),
        ("KFLL", 35.8, 26),
        ("KFXE", 48.1, 18),
    ),
    "LIMC": (  # Milan
        ("LIMN", 11.9, 201),
        ("LIML", 46.0, 114),
        ("LIME", 76.1, 87),
    ),
    "UUWW": (  # Moscow — added 28.11.2026
        ("UUEE", 43.4, 13),
        ("UUDD", 45.4, 116),
        ("UUBW", 56.1, 94),
    ),
    "EDDM": (  # Munich
        ("ETSI", 44.6, 333),
        ("EDMO", 49.7, 232),
        ("ETSN", 58.9, 312),
        ("EDMA", 64.4, 277),
        ("ETSL", 73.5, 255),
    ),
    "KLGA": (  # New York
        ("KNYC", 7.5, 270),
        ("KJRB", 13.9, 231),
        ("KJFK", 18.6, 148),
        ("KHPN", 35.1, 24),
        ("KFRG", 39.7, 98),
    ),
    "MPMG": (  # Panama City
        ("MPPA", 11.9, 230),
        ("MPTO", 18.1, 66),
    ),
    "LFPB": (  # Paris
        ("LFPG", 9.5, 56),
        ("LFPV", 27.1, 218),
        ("LFPO", 28.0, 187),
        ("LFPT", 31.6, 297),
        ("LFPN", 33.3, 224),
    ),
    "KSFO": (  # San Francisco
        ("KHAF", 16.1, 223),
        ("KSQL", 16.3, 137),
        ("KOAK", 16.6, 49),
        ("KHWD", 22.8, 79),
        ("KPAO", 28.9, 127),
    ),
    "KSEA": (  # Seattle
        ("KRNT", 9.2, 54),
        ("KBFI", 9.5, 7),
        ("KTIW", 27.9, 225),
        ("KPWT", 34.2, 278),
        ("KTCM", 36.3, 200),
    ),
    "RKSI": (  # Seoul
        ("RKSS", 31.7, 71),
        ("RKSM", 58.6, 92),
        ("RKSO", 66.2, 129),
        ("RKSG", 76.1, 138),
    ),
    "ZSPD": (  # Shanghai
        ("ZSSS", 41.9, 282),
    ),
    "WSSS": (  # Singapore
        ("WSAP", 8.2, 265),
        ("WSSL", 16.7, 290),
    ),
    "SBGR": (  # São Paulo
        ("SBMT", 19.2, 243),
        ("SBSP", 28.8, 221),
        ("SBST", 57.9, 161),
        ("SBSJ", 66.1, 70),
    ),
    "RCSS": (  # Taipei
        ("RCTP", 32.1, 272),
    ),
    "RJTT": (  # Tokyo
        ("RJTR", 35.3, 263),
        ("RJTY", 44.7, 299),
        ("RJAA", 59.5, 67),
    ),
    "CYYZ": (  # Toronto
        ("CXTO", 17.1, 96),
        ("CYTZ", 19.7, 106),
        ("CWWB", 43.9, 197),
        ("CXHM", 48.8, 207),
        ("CXVN", 58.0, 161),
    ),
    "EPWA": (  # Warsaw
        ("EPMO", 38.3, 327),
    ),
}


def neighbours(icao: str | None) -> tuple[str, ...]:
    return tuple(s for s, _, _ in NEARBY.get((icao or "").upper(), ()))


# How much each neighbour helped on Jul-Nov history (IEM METARs): after the
# city's usual peak, when this station was >=1°F below its own high, how many
# percentage points more often the settlement station was already at the
# day's high than at other times. (Jul-Sep, Oct-Nov); None = too few cases.
# Research context for the admin screen only — nothing reads it to trade.
# London (EGLC), Denver (KDEN) and Moscow (UUWW) were (re-)keyed on 28.11.2026
# and have no history here yet; their old EGLL / KBKF rows were dropped
# because they measured a different target station.
NEARBY_HISTORY: dict[tuple[str, str], tuple] = {
    ("CYYZ", "CWWB"): (4.0, 4.7),
    ("CYYZ", "CXHM"): (3.0, 4.3),
    ("CYYZ", "CXTO"): (7.1, 9.2),
    ("CYYZ", "CXVN"): (10.5, 4.6),
    ("CYYZ", "CYTZ"): (7.5, 5.9),
    ("EDDM", "EDMA"): (10.2, 3.3),
    ("EDDM", "EDMO"): (9.0, -0.7),
    ("EDDM", "ETSI"): (7.3, -3.5),
    ("EDDM", "ETSL"): (9.2, 1.3),
    ("EDDM", "ETSN"): (6.0, 3.3),
    ("EHAM", "EHLE"): (7.4, -1.5),
    ("EHAM", "EHQN"): (7.6, -1.1),
    ("EHAM", "EHQS"): (7.8, 4.9),
    ("EHAM", "EHQW"): (9.8, 0.8),
    ("EHAM", "EHRD"): (10.7, 7.2),
    ("EPWA", "EPMO"): (8.3, 7.1),
    ("KATL", "KFFC"): (15.7, 13.3),
    ("KATL", "KFTY"): (8.5, 11.5),
    ("KATL", "KHMP"): (9.9, 13.2),
    ("KATL", "KMGE"): (19.0, 13.6),
    ("KATL", "KPDK"): (10.6, 7.2),
    ("KAUS", "KATT"): (9.8, 5.3),
    ("KAUS", "KEDC"): (9.6, 13.3),
    ("KAUS", "KGTU"): (12.9, 4.9),
    ("KAUS", "KHYI"): (13.9, 4.3),
    ("KAUS", "KRYW"): (9.7, 9.0),
    ("KDAL", "KADS"): (4.3, 3.9),
    ("KDAL", "KDFW"): (1.6, 3.9),
    ("KDAL", "KGKY"): (8.8, 3.9),
    ("KDAL", "KGPM"): (6.2, 4.2),
    ("KDAL", "KRBD"): (4.5, 3.9),
    ("KHOU", "KEFD"): (10.2, 6.3),
    ("KHOU", "KMCJ"): (3.6, -3.9),
    ("KLAX", "KBUR"): (-1.2, 5.3),
    ("KLAX", "KHHR"): (13.3, 12.0),
    ("KLAX", "KLGB"): (8.1, 14.4),
    ("KLAX", "KSMO"): (9.5, 15.9),
    ("KLAX", "KTOA"): (8.5, 15.5),
    ("KLGA", "KFRG"): (7.6, 9.7),
    ("KLGA", "KHPN"): (9.2, 7.2),
    ("KLGA", "KJFK"): (6.0, 6.7),
    ("KLGA", "KJRB"): (13.8, 9.3),
    ("KLGA", "KNYC"): (8.9, 9.7),
    ("KMIA", "KFLL"): (2.2, 4.6),
    ("KMIA", "KFXE"): (4.3, 4.6),
    ("KMIA", "KHST"): (9.6, 1.2),
    ("KMIA", "KHWO"): (6.9, 1.1),
    ("KMIA", "KOPF"): (8.4, 2.6),
    ("KORD", "KARR"): (4.2, 14.0),
    ("KORD", "KDPA"): (3.3, 14.1),
    ("KORD", "KLOT"): (6.4, 8.1),
    ("KORD", "KMDW"): (4.0, 4.6),
    ("KORD", "KPWK"): (13.8, 3.7),
    ("KSEA", "KBFI"): (11.2, -14.7),
    ("KSEA", "KPWT"): (5.3, 1.4),
    ("KSEA", "KRNT"): (6.3, -10.6),
    ("KSEA", "KTCM"): (11.2, -7.9),
    ("KSEA", "KTIW"): (11.2, 1.4),
    ("KSFO", "KHAF"): (7.3, 1.6),
    ("KSFO", "KHWD"): (11.7, 8.4),
    ("KSFO", "KOAK"): (9.4, 7.5),
    ("KSFO", "KPAO"): (13.8, 0.0),
    ("KSFO", "KSQL"): (-3.1, 14.7),
    ("LEMD", "LECV"): (7.9, 15.4),
    ("LEMD", "LEGT"): (10.2, 9.6),
    ("LEMD", "LETO"): (4.7, 9.2),
    ("LEMD", "LEVS"): (5.8, 14.5),
    ("LFPB", "LFPG"): (8.1, 4.2),
    ("LFPB", "LFPN"): (12.3, 1.4),
    ("LFPB", "LFPO"): (8.8, 2.7),
    ("LFPB", "LFPT"): (14.4, -0.2),
    ("LFPB", "LFPV"): (3.6, 0.3),
    ("LIMC", "LIME"): (-2.3, 5.9),
    ("LIMC", "LIML"): (4.1, 5.0),
    ("LIMC", "LIMN"): (4.7, 4.1),
    ("LTFM", "LTBA"): (5.5, 8.2),
    ("LTFM", "LTBU"): (7.1, 11.2),
    ("LTFM", "LTFJ"): (10.0, 9.0),
    ("MMMX", "MMCB"): (4.2, 7.8),
    ("MMMX", "MMSM"): (8.9, 12.1),
    ("MMMX", "MMTO"): (4.5, 6.6),
    ("MPMG", "MPPA"): (9.2, 2.1),
    ("MPMG", "MPTO"): (8.1, 3.8),
    ("RCSS", "RCTP"): (12.0, 8.4),
    ("RJTT", "RJTR"): (10.2, 12.1),
    ("RKSI", "RKSM"): (2.6, 20.3),
    ("RKSI", "RKSS"): (12.2, 20.1),
    ("SAEZ", "SABE"): (7.5, -2.9),
    ("SAEZ", "SADF"): (4.1, -1.2),
    ("SAEZ", "SADJ"): (7.1, 4.4),
    ("SAEZ", "SADM"): (14.2, 3.3),
    ("SAEZ", "SADP"): (11.5, 2.0),
    ("SBGR", "SBMT"): (9.6, 10.0),
    ("SBGR", "SBSJ"): (11.6, 10.7),
    ("SBGR", "SBSP"): (9.5, 5.0),
    ("SBGR", "SBST"): (-0.2, 4.7),
    ("WMKK", "WMKM"): (6.7, 4.2),
    ("WMKK", "WMSA"): (8.3, 2.3),
    ("WSSS", "WSAP"): (13.9, 8.1),
    ("WSSS", "WSSL"): (8.1, 11.2),
    ("ZBAA", "ZBAD"): (6.5, 8.8),
    ("ZSPD", "ZSSS"): (8.4, 13.8),
    ("ZUUU", "ZUTF"): (9.4, 0.0),
}
