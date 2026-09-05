"""Receive-only FM-band spectrum scanner for RTL-SDR receivers.

The scanner sweeps a configurable frequency range, measures relative FFT power
near each tuned centre frequency, estimates one global noise floor and exports
both a CSV file and a spectrum plot.

The output is relative power, not calibrated dBm.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class ScanConfig:
    """Runtime configuration for one frequency sweep."""

    start_mhz: float = 88.0
    end_mhz: float = 108.0
    step_mhz: float = 0.2
    sample_rate_hz: float = 2.4e6
    gain_db: float = 40.0
    fft_size: int = 4096
    averages: int = 16
    settle_ms: int = 250
    detect_sigma: float = 1.5
    glitch_floor_db: float = -55.0
    channel_half_width_hz: float = 100e3

    def validate(self) -> None:
        if self.start_mhz >= self.end_mhz:
            raise ValueError("start frequency must be lower than end frequency")
        if self.step_mhz <= 0:
            raise ValueError("frequency step must be greater than zero")
        if self.sample_rate_hz <= 0:
            raise ValueError("sample rate must be greater than zero")
        if self.fft_size < 256 or self.fft_size & (self.fft_size - 1):
            raise ValueError("FFT size must be a power of two and at least 256")
        if self.averages < 1:
            raise ValueError("averages must be at least one")
        if self.settle_ms < 0:
            raise ValueError("settling time cannot be negative")
        if self.detect_sigma <= 0:
            raise ValueError("detection sigma must be greater than zero")
        if not 0 < self.channel_half_width_hz <= self.sample_rate_hz / 2:
            raise ValueError("channel half-width must fit inside the sample rate")


@dataclass(frozen=True)
class ScanStats:
    """Detection statistics shared by all points in a sweep."""

    noise_floor_db: float
    standard_deviation_db: float
    threshold_db: float


def initialise_sdr(config: ScanConfig) -> Any:
    """Open the receiver and perform the proven 98 MHz PLL pre-tune."""

    try:
        from rtlsdr import RtlSdr
    except ImportError as exc:
        raise RuntimeError(
            "pyrtlsdr is not installed; run: python -m pip install -r requirements.txt"
        ) from exc

    sdr = RtlSdr()
    sdr.sample_rate = config.sample_rate_hz
    sdr.gain = config.gain_db

    print("Initialising SDR: pre-tuning to 98 MHz for PLL lock...")
    sdr.center_freq = 98.0e6
    time.sleep(0.8)
    sdr.read_samples(32768)

    sdr.center_freq = 98.0e6
    time.sleep(0.3)
    sdr.read_samples(16384)
    print("PLL initialisation complete.\n")
    return sdr


def measure_centre_peak(sdr: Any, config: ScanConfig) -> float:
    """Return relative peak power within the tuned centre channel."""

    sample_count = config.fft_size * config.averages
    samples = np.asarray(sdr.read_samples(sample_count), dtype=np.complex64)

    if samples.size != sample_count:
        raise RuntimeError(
            f"expected {sample_count} IQ samples but received {samples.size}"
        )

    blocks = samples.reshape(config.averages, config.fft_size)
    window = np.hanning(config.fft_size)
    power_sum = np.zeros(config.fft_size, dtype=np.float64)

    for block in blocks:
        spectrum = np.fft.fftshift(np.fft.fft(block * window))
        power_sum += np.abs(spectrum) ** 2

    average_power = power_sum / config.averages
    relative_power_db = 10 * np.log10(
        average_power / (config.fft_size**2) + 1e-12
    )

    hz_per_bin = config.sample_rate_hz / config.fft_size
    channel_bins = max(1, int(config.channel_half_width_hz / hz_per_bin))
    centre = config.fft_size // 2
    low = max(centre - channel_bins, 0)
    high = min(centre + channel_bins + 1, config.fft_size)

    return float(np.max(relative_power_db[low:high]))


def calculate_statistics(peaks_db: list[float], sigma: float) -> ScanStats:
    """Calculate the global median-based detection threshold."""

    if not peaks_db:
        raise ValueError("cannot calculate statistics for an empty scan")

    noise_floor = float(np.median(peaks_db))
    standard_deviation = float(np.std(peaks_db))
    return ScanStats(
        noise_floor_db=noise_floor,
        standard_deviation_db=standard_deviation,
        threshold_db=noise_floor + sigma * standard_deviation,
    )


def scan_fm_band(config: ScanConfig) -> tuple[list[dict[str, object]], ScanStats]:
    """Run one sweep and return classified measurements and statistics."""

    config.validate()
    frequencies = np.arange(
        config.start_mhz,
        config.end_mhz + config.step_mhz / 2,
        config.step_mhz,
    )
    timestamp = datetime.now().astimezone().isoformat()
    peaks_db: list[float] = []
    glitch_flags: list[bool] = []

    print("=" * 72)
    print("RTL-SDR FM Spectrum Scanner")
    print(
        f"{config.start_mhz:.1f}-{config.end_mhz:.1f} MHz | "
        f"step {config.step_mhz * 1000:.0f} kHz | "
        f"gain {config.gain_db:g} dB | {len(frequencies)} points"
    )
    print("=" * 72)

    sdr = initialise_sdr(config)
    try:
        previous_valid_peak: float | None = None

        for index, frequency_mhz in enumerate(frequencies, start=1):
            sdr.center_freq = float(frequency_mhz) * 1e6
            time.sleep(config.settle_ms / 1000)
            sdr.read_samples(8192)

            raw_peak = measure_centre_peak(sdr, config)
            glitch_filtered = raw_peak < config.glitch_floor_db

            if glitch_filtered:
                peak = (
                    previous_valid_peak
                    if previous_valid_peak is not None
                    else config.glitch_floor_db
                )
            else:
                peak = raw_peak
                previous_valid_peak = peak

            peaks_db.append(float(peak))
            glitch_flags.append(glitch_filtered)

            progress = index / len(frequencies) * 100
            note = " [glitch filtered]" if glitch_filtered else ""
            print(
                f"{progress:6.1f}%  {frequency_mhz:6.1f} MHz  "
                f"peak {peak:7.2f} dB{note}"
            )
    finally:
        sdr.close()
        print("\nSDR closed cleanly.")

    stats = calculate_statistics(peaks_db, config.detect_sigma)
    print(f"\nMedian relative noise floor : {stats.noise_floor_db:7.2f} dB")
    print(f"Standard deviation          : {stats.standard_deviation_db:7.2f} dB")
    print(f"Detection threshold         : {stats.threshold_db:7.2f} dB")

    results: list[dict[str, object]] = []
    for frequency_mhz, peak_db, glitch_filtered in zip(
        frequencies, peaks_db, glitch_flags
    ):
        results.append(
            {
                "frequency_mhz": round(float(frequency_mhz), 3),
                "peak_db": round(peak_db, 2),
                "noise_floor_db": round(stats.noise_floor_db, 2),
                "snr_db": round(peak_db - stats.noise_floor_db, 2),
                "is_station": peak_db > stats.threshold_db,
                "glitch_filtered": glitch_filtered,
                "timestamp": timestamp,
            }
        )

    return results, stats


def print_summary(results: list[dict[str, object]]) -> None:
    """Print detected signal candidates in descending relative SNR."""

    detected = [row for row in results if bool(row["is_station"])]
    detected.sort(key=lambda row: float(row["snr_db"]), reverse=True)

    print("\n" + "=" * 72)
    print("SIGNAL CANDIDATES")
    print("=" * 72)

    if not detected:
        print("No candidates crossed the statistical threshold.")
    else:
        print(f"{'Frequency':>12}  {'Peak':>10}  {'Above floor':>14}  Strength")
        print(f"{'-' * 12}  {'-' * 10}  {'-' * 14}  {'-' * 8}")
        for row in detected:
            snr_db = float(row["snr_db"])
            strength = "strong" if snr_db > 15 else "good" if snr_db > 8 else "weak"
            print(
                f"{float(row['frequency_mhz']):>9.1f} MHz  "
                f"{float(row['peak_db']):>7.2f} dB  "
                f"+{snr_db:>9.2f} dB  {strength}"
            )

    print(f"\nTotal candidates: {len(detected)}")
    print("=" * 72)


def save_csv(
    results: list[dict[str, object]], output_dir: Path, run_id: str
) -> Path:
    """Write one scan to a timestamped CSV file."""

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"fm_scan_{run_id}.csv"
    fieldnames = [
        "frequency_mhz",
        "peak_db",
        "noise_floor_db",
        "snr_db",
        "is_station",
        "glitch_filtered",
        "timestamp",
    ]

    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(results)

    print(f"CSV saved: {output_path}")
    return output_path


def save_plot(
    results: list[dict[str, object]],
    stats: ScanStats,
    config: ScanConfig,
    output_dir: Path,
    run_id: str,
    show: bool,
) -> Path:
    """Create the two-panel relative-power and SNR plot."""

    import matplotlib

    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker as mticker

    frequencies = [float(row["frequency_mhz"]) for row in results]
    peaks = [float(row["peak_db"]) for row in results]
    snrs = [float(row["snr_db"]) for row in results]
    candidate_frequencies = [
        float(row["frequency_mhz"]) for row in results if bool(row["is_station"])
    ]
    candidate_peaks = [
        float(row["peak_db"]) for row in results if bool(row["is_station"])
    ]
    candidate_snrs = [
        float(row["snr_db"]) for row in results if bool(row["is_station"])
    ]

    background = "#0d1117"
    panel = "#161b22"
    grid = "#21262d"
    border = "#30363d"
    text = "#c9d1d9"
    title = "#e6edf3"
    signal = "#388bfd"
    noise_colour = "#f0883e"
    threshold_colour = "#3fb950"
    candidate_colour = "#f85149"

    figure, (power_axis, snr_axis) = plt.subplots(
        2,
        1,
        figsize=(16, 9),
        sharex=True,
        gridspec_kw={"height_ratios": [2, 1]},
    )
    figure.patch.set_facecolor(background)
    figure.suptitle(
        f"FM Band Scan {config.start_mhz:.1f}-{config.end_mhz:.1f} MHz | "
        f"Gain {config.gain_db:g} dB | Step {config.step_mhz * 1000:.0f} kHz",
        color=title,
        fontsize=11,
        y=0.98,
    )

    for axis in (power_axis, snr_axis):
        axis.set_facecolor(panel)
        axis.tick_params(colors=text, labelsize=9)
        axis.yaxis.label.set_color(text)
        axis.xaxis.label.set_color(text)
        axis.title.set_color(title)
        for spine in axis.spines.values():
            spine.set_edgecolor(border)
        axis.grid(True, color=grid, linewidth=0.6, zorder=0)

    power_axis.plot(frequencies, peaks, color=signal, linewidth=1.4, zorder=2)
    power_axis.fill_between(
        frequencies, peaks, min(peaks) - 2, alpha=0.08, color=signal, zorder=1
    )
    power_axis.axhline(
        stats.noise_floor_db,
        color=noise_colour,
        linestyle="--",
        linewidth=1.1,
        label=f"Median floor {stats.noise_floor_db:.1f} dB",
    )
    power_axis.axhline(
        stats.threshold_db,
        color=threshold_colour,
        linestyle="--",
        linewidth=1.1,
        label=f"Threshold {stats.threshold_db:.1f} dB",
    )
    power_axis.scatter(
        candidate_frequencies,
        candidate_peaks,
        color=candidate_colour,
        s=50,
        zorder=5,
        edgecolors="white",
        linewidths=0.5,
        label=f"Candidates ({len(candidate_frequencies)})",
    )
    power_axis.set_ylabel("Relative FFT power (dB)")
    power_axis.set_title("Centre-channel peak per frequency step")
    power_axis.legend(
        facecolor=panel, edgecolor=border, labelcolor=text, fontsize=8
    )

    snr_threshold = stats.threshold_db - stats.noise_floor_db
    snr_axis.fill_between(frequencies, snrs, 0, alpha=0.2, color=signal, zorder=1)
    snr_axis.plot(frequencies, snrs, color=signal, linewidth=1.4, zorder=2)
    snr_axis.axhline(
        snr_threshold,
        color=threshold_colour,
        linestyle="--",
        linewidth=1.1,
        label=f"Threshold +{snr_threshold:.1f} dB",
    )
    snr_axis.axhline(0, color=noise_colour, linewidth=0.7, alpha=0.4)
    snr_axis.scatter(
        candidate_frequencies,
        candidate_snrs,
        color=candidate_colour,
        s=50,
        zorder=5,
        edgecolors="white",
        linewidths=0.5,
    )

    for frequency_mhz, snr_db in zip(candidate_frequencies, candidate_snrs):
        snr_axis.annotate(
            f"{frequency_mhz:.1f}",
            xy=(frequency_mhz, snr_db),
            xytext=(0, 7),
            textcoords="offset points",
            ha="center",
            fontsize=7,
            color=title,
            rotation=90,
        )

    snr_axis.set_xlabel("Frequency (MHz)")
    snr_axis.set_ylabel("Above median floor (dB)")
    snr_axis.legend(facecolor=panel, edgecolor=border, labelcolor=text, fontsize=8)
    span = config.end_mhz - config.start_mhz
    snr_axis.xaxis.set_major_locator(mticker.MultipleLocator(2 if span > 10 else 1))
    snr_axis.xaxis.set_minor_locator(mticker.MultipleLocator(0.5 if span > 10 else 0.2))

    figure.tight_layout(rect=[0, 0, 1, 0.96])
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"fm_spectrum_{run_id}.png"
    figure.savefig(output_path, dpi=150, facecolor=background, bbox_inches="tight")
    print(f"Plot saved: {output_path}")

    if show:
        plt.show()
    else:
        plt.close(figure)

    return output_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Sweep an FM band with an RTL-SDR and export relative measurements.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--start", type=float, default=88.0, help="start frequency in MHz")
    parser.add_argument("--end", type=float, default=108.0, help="end frequency in MHz")
    parser.add_argument("--step", type=float, default=0.2, help="frequency step in MHz")
    parser.add_argument("--gain", type=float, default=40.0, help="RTL-SDR tuner gain in dB")
    parser.add_argument("--fft-size", type=int, default=4096, help="FFT block size")
    parser.add_argument("--averages", type=int, default=16, help="FFT blocks per point")
    parser.add_argument("--settle-ms", type=int, default=250, help="retune delay in milliseconds")
    parser.add_argument(
        "--detect-sigma",
        type=float,
        default=1.5,
        help="standard deviations above the median detection floor",
    )
    parser.add_argument(
        "--glitch-floor",
        type=float,
        default=-55.0,
        help="readings below this relative level are marked invalid",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("results/runs"),
        help="directory for generated CSV and PNG files",
    )
    parser.add_argument(
        "--no-show",
        action="store_true",
        help="save the plot without opening a GUI window",
    )
    return parser


def main() -> int:
    args = build_parser().parse_args()
    config = ScanConfig(
        start_mhz=args.start,
        end_mhz=args.end,
        step_mhz=args.step,
        gain_db=args.gain,
        fft_size=args.fft_size,
        averages=args.averages,
        settle_ms=args.settle_ms,
        detect_sigma=args.detect_sigma,
        glitch_floor_db=args.glitch_floor,
    )

    try:
        config.validate()
        results, stats = scan_fm_band(config)
        run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        save_csv(results, args.output_dir, run_id)
        print_summary(results)
        save_plot(
            results,
            stats,
            config,
            args.output_dir,
            run_id,
            show=not args.no_show,
        )
    except KeyboardInterrupt:
        print("\nScan cancelled by user.", file=sys.stderr)
        return 130
    except Exception as exc:
        print(f"\nScan failed: {exc}", file=sys.stderr)
        print(
            "See docs/TROUBLESHOOTING.md for WinUSB, device-access and PLL checks.",
            file=sys.stderr,
        )
        return 1

    print("\nScan complete.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
