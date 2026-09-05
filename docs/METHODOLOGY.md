# Measurement methodology

## Sweep configuration

The reference experiment swept 88–108 MHz in 0.2 MHz increments. At every centre frequency, the RTL-SDR sampled complex IQ data at 2.4 MS/s with 40 dB tuner gain.

The device was opened once and retained for the entire scan. Before the first measurement it was tuned to 98 MHz and allowed to settle. After each subsequent retune, 8,192 samples were discarded before measurement to reduce contamination from the previous tuning state.

## Spectrum estimation

Each measurement used sixteen blocks of 4,096 complex samples:

1. Apply a Hanning window to each block.
2. Calculate the FFT and shift zero frequency to the centre.
3. Convert squared magnitude to relative logarithmic power.
4. Average the sixteen power spectra.
5. Search for the maximum only within ±100 kHz of the tuned centre.

Restricting the search to the centre channel avoids selecting unrelated peaks near the edges of the receiver's 2.4 MHz instantaneous bandwidth, where window attenuation and neighbouring signals can distort a single-channel measurement.

## Candidate detection

After collecting all centre-channel peaks, the scanner calculates:

```text
noise_floor = median(all centre-channel peaks)
threshold   = noise_floor + 1.5 × standard_deviation(all peaks)
snr         = peak - noise_floor
```

A point above the threshold is marked as a candidate. The field is named `is_station` for compatibility with the original data, but it does not prove station identity.

## Glitch handling

The R820T-family tuner produced occasional extreme dropouts around some tuning boundaries. A reading below −55 dB is marked as glitch-filtered and replaced with the preceding valid measurement. If the first reading is invalid, the configured glitch floor is used.

This method keeps a full 101-point sweep but can flatten a genuinely weak channel. Future measurement work should retry the same tuning point several times and preserve both raw and corrected values.

## Interpretation

The values are normalized, relative FFT power. The receiver and antenna were not calibrated against a traceable RF source, so the measurements are not dBm and should not be compared directly with a calibrated spectrum analyzer.

The experiment is suitable for:

- Repeatable relative spectrum observation
- Signal-candidate detection
- Comparing scans made with the same hardware configuration
- Demonstrating an IQ-to-spectrum DSP pipeline

It is not suitable for regulatory field-strength measurement, transmitter certification or automatic attribution of a signal to an operator.
