# Troubleshooting

## `usb_open error -12` or `LIBUSB_ERROR_NOT_SUPPORTED`

Python cannot access the RTL-SDR when Windows has assigned an incompatible driver.

1. Close SDR# and any other SDR application.
2. Open [Zadig](https://zadig.akeo.ie/).
3. Enable **Options → List All Devices**.
4. Select `Bulk-In, Interface (Interface 0)` for the RTL-SDR.
5. Replace its driver with **WinUSB**.
6. Disconnect and reconnect the receiver, then run the scanner again.

Do not replace drivers for unrelated USB devices. Confirm the device identifier before installing.

Some SDR# distributions reinstall a different RTL-SDR driver through `install-rtlsdr.bat`. Switching between that setup and `pyrtlsdr` may require restoring WinUSB.

## `[R82XX] PLL not locked!`

- Keep the SDR open for the entire sweep.
- Allow the initial 98 MHz pre-tune to complete.
- Do not reduce the per-step settling delay until a stable baseline has been established.
- Disconnect and reconnect the receiver if every tuning step fails.

One isolated warning near a tuning boundary can be a tuner quirk. Continuous warnings indicate a driver, USB or initialization problem.

## Every channel is detected

A fixed absolute threshold is inappropriate for uncalibrated relative FFT power. Use the global median-based threshold and check that gain is not saturating the receiver.

## Expected signals are missing

- Confirm the antenna connection and orientation.
- Move the antenna away from the laptop and large metal objects.
- Try a different gain; more gain is not always better.
- Increase the FFT averages or settling time.
- Use a narrower sweep around the frequency of interest.

## Output plot does not open

On a headless system, run:

```powershell
python fm_scanner.py --no-show
```

The PNG is still written to `results/runs/`.
