<div align="center">

# RTL-SDR FM Spectrum Scanner

**A receive-only Python instrument for repeatable FM-band measurement with an RTL-SDR V3**

[![CI](https://github.com/projectswnimee/telecom-anomaly-detector/actions/workflows/ci.yml/badge.svg)](https://github.com/projectswnimee/telecom-anomaly-detector/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Hardware](https://img.shields.io/badge/Hardware-RTL--SDR_V3-2563EB)
[![License: MIT](https://img.shields.io/badge/License-MIT-16A34A.svg)](LICENSE)

</div>

![Validated FM spectrum scan](docs/images/fm_spectrum_20260606_023630.png)

## Overview

This project turns an RTL-SDR V3 USB receiver into an automated FM spectrum scanner. It sweeps the 88–108 MHz broadcast band, calculates relative FFT power at each 200 kHz channel step, estimates a shared noise floor and marks signal candidates above a statistical threshold.

The repository contains the working scanner, a validated 101-point reference scan and its generated spectrum plot. The emphasis is RF measurement, DSP implementation and reproducible engineering—not automatic station identification or calibrated laboratory measurements.

```text
RTL-SDR IQ samples
        ↓
Hanning window + FFT averaging
        ↓
Centre-channel peak extraction
        ↓
Global noise-floor estimation
        ↓
Candidate detection + CSV + spectrum plot
```

## Reference result

The included reference scan was captured in Colombo, Sri Lanka, on 6 June 2026.

| Parameter | Value |
|---|---:|
| Frequency range | 88–108 MHz |
| Frequency step | 200 kHz |
| Sample rate | 2.4 MS/s |
| Tuner gain | 40 dB |
| FFT size | 4,096 bins |
| FFT averages per step | 16 |
| Measured points | 101 |
| Median relative noise floor | −36.59 dB |
| Detection threshold | −23.49 dB |
| Signal candidates | 8 |

Detected candidate frequencies:

```text
91.4, 91.8, 94.4, 98.4, 101.2, 101.4, 102.8, 107.8 MHz
```

The complete measurements are in [`results/reference/fm_scan_20260606_023629.csv`](results/reference/fm_scan_20260606_023629.csv). These values are relative FFT power, not calibrated dBm. Adjacent-channel energy can therefore appear as a separate candidate.

## Key engineering decisions

- The SDR is opened once for the entire sweep; repeatedly reopening it caused tuner PLL failures.
- The receiver is pre-tuned to 98 MHz before scanning to improve initial PLL lock.
- Samples are discarded after each retune so stale IQ data does not contaminate the next measurement.
- Sixteen Hanning-windowed FFTs are averaged at every frequency step.
- Peak search is limited to ±100 kHz around the tuned centre frequency.
- Candidate detection uses the global median plus `1.5 × standard deviation`.
- Measurements below the configured glitch floor are replaced conservatively and recorded in the new CSV output.

See [Methodology](docs/METHODOLOGY.md) for the processing details and [Troubleshooting](docs/TROUBLESHOOTING.md) for the Windows driver and PLL notes.

## Hardware and software

- RTL-SDR V3 with R820T/R820T2-class tuner
- Receive antenna suitable for the FM broadcast band
- Windows 11 test environment
- Python 3.10 or newer
- `pyrtlsdr`, NumPy and Matplotlib

## Quick start

### 1. Configure the Windows driver

Use [Zadig](https://zadig.akeo.ie/) to assign **WinUSB** to `Bulk-In, Interface (Interface 0)`. Close SDR#, GQRX and any other application that may be using the receiver.

### 2. Install the project

```powershell
git clone https://github.com/projectswnimee/telecom-anomaly-detector.git
cd telecom-anomaly-detector
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 3. Run a scan

```powershell
python fm_scanner.py
```

Results are written to `results/runs/`. To run headlessly without opening the Matplotlib window:

```powershell
python fm_scanner.py --no-show
```

Example custom sweep:

```powershell
python fm_scanner.py --start 94 --end 96 --step 0.1 --gain 35 --no-show
```

View all supported options:

```powershell
python fm_scanner.py --help
```

## CSV schema

| Column | Meaning |
|---|---|
| `frequency_mhz` | Tuned centre frequency |
| `peak_db` | Relative centre-channel FFT peak |
| `noise_floor_db` | Median peak across the complete sweep |
| `snr_db` | Difference between peak and global median |
| `is_station` | Whether the point exceeds the statistical threshold |
| `glitch_filtered` | Whether the raw reading crossed the hardware-glitch floor |
| `timestamp` | ISO 8601 scan-start time |

`is_station` is retained for compatibility with the original experiment. It means **signal candidate**, not confirmed station identity.

## Repository structure

```text
.
├── fm_scanner.py
├── requirements.txt
├── results/
│   └── reference/
│       └── fm_scan_20260606_023629.csv
├── docs/
│   ├── METHODOLOGY.md
│   ├── TROUBLESHOOTING.md
│   └── images/
│       └── fm_spectrum_20260606_023630.png
├── tests/
│   └── test_reference_scan.py
└── .github/workflows/ci.yml
```

## Limitations

- The receiver has not been amplitude-calibrated, so results must not be reported as dBm.
- The statistical detector identifies energy, not programme content or station identity.
- A 200 kHz sweep can mark adjacent-channel spillover as another candidate.
- Strong local signals, antenna placement and tuner gain affect the measured spectrum.
- R820T-family PLL behaviour can produce isolated invalid readings near internal tuning boundaries.
- This project is receive-only and does not transmit, jam or decode private communications.

## Project status

The FM scanner is a completed and validated baseline. Machine learning and a live dashboard are intentionally outside the current scope because the portfolio already demonstrates ML elsewhere; keeping this repository focused provides clearer evidence of RF and DSP skills.

## Author

**Nimesha Nanayakkara**<br>
Electrical and Electronic Engineering undergraduate, University of Sri Jayewardenepura

## License

Released under the [MIT License](LICENSE).
