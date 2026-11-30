# Decisions

## 1. The visit

I would send the technician to S07 first. After the anemometer was replaced on 26 March, S07 wind speed dropped from a median of about 9.25 km/h to 2.70 km/h. Its matched ratio against nearby stations also fell from about 1.06 to 0.35, while wind direction did not show the same clear change. This makes a sensor or compatibility problem more likely than a weather event.

During the one-hour visit, I would check that the anemometer cups rotate freely, inspect the mounting and cable connection, confirm the replacement model and calibration factor, and compare a short live reading with a handheld or nearby reference. I would also check whether the logger is applying the correct sensor scaling.

S05 is the second-best visit because its humidity sensor reports values above 100%, but the fault is already clearly identifiable in the data and can be investigated after the wind sensor. S07 has a hardware change that may affect an important channel and can be checked or repaired directly in one visit.

## 2. My least-certain call

My least-certain call is the S02 pressure decision. The pressure difference relative to S03 and S07 changes from roughly -10 hPa before the board replacement to roughly -4 hPa afterward. This is consistent with a board offset, but the change is gradual rather than a sharp jump at the reported replacement time. Elevation and local weather may also explain part of the difference.

The single most useful additional information would be an independently calibrated pressure reading at S02 immediately after the replacement, or the calibration result for the replacement board. That would show whether the post-replacement values need correction or exclusion.

## 3. Where the AI was wrong

An early AI-generated checker review treated the first implementation as reusable because it accepted a folder argument and produced the correct 14 flags. A clean test pack showed that many rules were actually hard-coded to the supplied station IDs, dates, and values. I caught this by asking for a different same-format pack and reviewing the implementation rather than relying on the successful output.

Another early suggestion treated the S05 GPS latitude mismatch as a reason to exclude the station data. I changed this to a `keep` metadata flag because the mismatch proves that the station identity or metadata needs verification, but it does not by itself invalidate the weather measurements.

## 4. Next year

For 500 stations, I would keep generic checks for schema errors, timestamp gaps, duplicates, impossible values, flatlines, GPS/metadata mismatches, and strong cross-station outliers. I would assign severity and confidence so that a person only reviews the most important cases.

I would not automatically correct sensor values, clock resets, station identity mismatches, or calibration changes without independent evidence. The system should flag these for review and preserve the original data. It should also deduplicate deterministically and keep an audit trail showing which rows were affected and why.

## 5. By hand

Station S04 has longitude 105.146° W.

Approximate UTC solar noon using longitude:

- 105.146 / 15 = 7.0097 hours west of Greenwich.
- 12:00 UTC + 7 hours 0.58 minutes = about 19:00:35 UTC.
- Around 20 March, the equation of time is approximately -7 minutes.
- Solar noon is therefore about 19:07–19:08 UTC.

So the Sun should be highest at S04 at approximately **19:08 UTC** on 20 March 2025. This is useful because it gives a simple independent check on the timing and shape of the station’s irradiance data. A large timing shift around the expected solar maximum could indicate a clock or timestamp problem rather than a weather effect.
