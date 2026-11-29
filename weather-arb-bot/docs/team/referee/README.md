# The Referee (השופט) — rules and settlement

Agent definition: [`.claude/agents/referee.md`](../../../../.claude/agents/referee.md).
What decides each market, and whether the bot reads exactly that.

## Files

| File | What |
|---|---|
| `check_rules.py` | Reads every open temperature market's rules (Gamma), compares with the snapshot, writes `reports/<date>-rules.md`. Exit 1 = changed. `--update` accepts the new state. ~20 s, public data |
| `rules-snapshot.json` | The last accepted state, per city: source, station, unit, SPECI excluded, T-group tenths, half-up rounding, and a hash of the rule's wording (city, station, dates and numbers replaced by placeholders) |
| `reports/` | One report per run |

## The rules as of 29.11.2026 (baseline)

51 cities with open markets, 5 wordings:

- **37 cities, °C** and **11 cities, °F** — the highest temperature in the T-group
  of any *routine* METAR on aviationweather.gov on the station's local date;
  SPECI does not count; whole °C from the body when there is no T-group; °F =
  °C × 9/5 + 32; rounded half up. Verified on every settled November bucket:
  1142/1142 (R-2026-11-28d).
- **Hong Kong** — the Hong Kong Observatory's "Absolute Daily Max" (Daily
  Extract). The bot reads VHHH instead (15% match) — known, not fixed.
- **Jinan (ZSJN) and Zhengzhou (ZHCC)** — **new cities, settled on
  Wunderground** — the bot has no row for either.

## Checklist for a rules question

1. Which market (slug)? Quote the sentence that decides.
2. Station: the rules vs `app/utils/seed.py` vs the live row (admin → station
   audit) vs `app/nearby/stations.py`.
3. Reading: routine only? tenths or whole degrees? rounding? local day?
4. Can it be checked against settled buckets (`research/scripts/16_`)? Do it.
5. Data source: does the bot's collector store what the rules use (all routine
   reports, not only the newest)?

## History of rule changes (what this role exists for)

- Until Oct 2026: Wunderground history pages. #129 (Oct): weather.gov time
  series. By 2 Nov: routine METARs on aviationweather.gov, SPECI excluded.
- 28.11: the start-up seed had kept four cities on non-rules stations for weeks
  (R-2026-11-28e).
