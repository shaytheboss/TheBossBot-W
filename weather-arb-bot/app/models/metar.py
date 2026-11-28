from sqlalchemy import BigInteger, Column, Index, Integer, Numeric, String, Text, TIMESTAMP, UniqueConstraint
from sqlalchemy import not_, or_
from app.database import Base


class MetarObservation(Base):
    __tablename__ = "metar_observations"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    icao = Column(String(4), nullable=False)
    observed_at = Column(TIMESTAMP(timezone=True), nullable=False)
    temperature_f = Column(Numeric(5, 1))
    dew_point_f = Column(Numeric(5, 1))
    humidity_pct = Column(Integer)
    wind_direction = Column(Integer)
    wind_speed_kt = Column(Integer)
    wind_gust_kt = Column(Integer)
    pressure_hg = Column(Numeric(6, 2))
    visibility_sm = Column(Numeric(5, 1))
    conditions = Column(Text)
    raw_metar = Column(Text)

    __table_args__ = (
        # The unique constraint already provides a btree index on
        # (icao, observed_at); the duplicate plain index was dropped in
        # migration 020.
        UniqueConstraint("icao", "observed_at", name="uq_metar_icao_time"),
    )


# The market rules settle on the highest temperature in ROUTINE METARs; a report
# whose line begins with SPECI "does not count" (checked on every November 2026
# market: routine-only 1142/1142, with SPECI 1135/1142 — RESEARCH.md
# R-2026-11-28d). Every query that computes a day's maximum for settlement
# purposes uses this filter. Rows without a raw report (older or test rows)
# count as routine. Raw SQL uses ROUTINE_ONLY_SQL, the same condition.
ROUTINE_ONLY_SQL = "(raw_metar IS NULL OR raw_metar NOT LIKE 'SPECI%')"


def routine_only():
    """SQL condition: routine METARs only (SPECI excluded)."""
    return or_(MetarObservation.raw_metar.is_(None), not_(MetarObservation.raw_metar.like("SPECI%")))
