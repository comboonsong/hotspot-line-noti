# Changelog

## v2.1.0 (2027-01-01)

- Sources: removed Suomi NPP (GISTDA feeds end 2 Nov 2026), added NOAA-20 from GISTDA.
  Now reading NOAA-20 (GISTDA), NOAA-20 (NASA) and NOAA-21 (NASA)
- Fixed: hotspots missed when the previous day's saved time was reused
- Fixed: "no hotspots" sent when GISTDA was completely unreachable
- Fixed: failed LINE sends shown as successful runs on GitHub
- Fixed: `test_bot.py` crash

Also first tagged here (added 2026-03-29, after v2.0.0):

- 06:00 and 07:00 notification rounds, with short summary messages after the 05:25 round
- Daily message log and web page (`docs/`)
- Lower bound of 3 hours on the time window for the 11:00–17:00 rounds

## v2.0.0 (2026-03-29)

- Switched to the GISTDA directory API with a dynamic time window

## v1.0.0 (2026-03-28)

- First stable release, based on NASA FIRMS
