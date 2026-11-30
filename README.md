Harshada Hansraj Deshmukh
hdeshmukh237@gmail.com
Video: [VIDEO](https://drive.google.com/file/d/1umDHRJgCxnnMKagrNTckyDVpWY-BP_qu/view?usp=sharing)
Run: python checker.py "D:\Aeron-AI-Research-Engineer-Intern-Assignment\audit_temp_20261130\data_pack"

# Ridgeline Weather Data Quality Checker

## What the checker does

`checker.py` audits a weather data-pack folder and writes a reusable `flags.csv` in the current run directory. It does not modify the input data pack. The output uses exactly seven columns:

`station_id,channel,start_utc,end_utc,issue,action,note`

## How to run

From the repository directory, run:

```powershell
python checker.py "D:\Aeron-AI-Research-Engineer-Intern-Assignment\audit_temp_20261130\data_pack"
```

The data-pack path is a command-line argument, so another pack with the same structure can be checked. The generated `flags.csv` is written to the current directory.

## Major checks

- Required files, expected headers, numeric values, timestamps, and station identities.
- Ten-minute timestamp spacing, missing records, duplicate timestamps, rewinds, and shortened coverage.
- Impossible temperature and relative-humidity values.
- Long flatlines and exact duplicate blocks that appear after later observations.
- GPS coordinates and elevation compared with `stations.csv`.
- Shifts associated with dated maintenance events, when maintenance information is available.
- Clear cross-station spikes or shifts in rain, pressure, and wind channels.

## Uncertainty and limits

The checker identifies reproducible data-quality patterns; it does not establish the physical cause of every anomaly. Maintenance notes, station identity, GPS interpretation, borderline weather events, and decisions requiring field inspection remain partly manual. The output should therefore be reviewed alongside the source data, GPS logs, and maintenance notes before operational use.

The supplied pack retains the approved 14-row result. Duplicate and missing timestamp periods are handled by deterministic row-order or interval rules where the evidence supports that treatment; uncertain metadata issues are recorded without removing otherwise valid weather data.

## Repository and data-pack separation

The data pack is intentionally excluded from this repository. Keep the supplied or replacement pack outside the repository and pass its folder path to the checker. The `ai_logs` folder is reserved for genuine AI-assistance logs or exports; no fabricated chat exports are included.

## Before submission

Replace `[FULL NAME]`, `[EMAIL]`, and `[VIDEO LINK]` with the submitter's personal details and recorded video URL. Add only authentic chat or AI-assistance exports to `ai_logs` if the submission instructions require them. Do not publish or commit until those details and any required logs have been reviewed.
