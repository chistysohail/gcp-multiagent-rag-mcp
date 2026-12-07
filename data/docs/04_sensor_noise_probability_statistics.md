# Probability & Statistics for Industrial Sensor Noise Modeling

## 1. Additive White Gaussian Noise (AWGN)
Thermal sensor noise, ADC quantization residuals, and cabling interference are commonly modeled as zero-mean Gaussian noise $n(t) \sim \mathcal{N}(0, \sigma^2)$ added to the true process signal $x(t)$:

$$y(t) = x(t) + n(t)$$

For a Gaussian noise distribution:
- **68.27%** of readings lie within $\pm 1\sigma$ of the mean.
- **95.45%** lie within $\pm 2\sigma$.
- **99.73%** lie within $\pm 3\sigma$.

## 2. Signal-to-Noise Ratio (SNR)
In industrial instrumentation, SNR quantifies signal quality in decibels:

$$\text{SNR}_{\text{dB}} = 20 \log_{10}\left(\frac{V_{\text{signal, RMS}}}{V_{\text{noise, RMS}}}\right) = 10 \log_{10}\left(\frac{P_{\text{signal}}}{P_{\text{noise}}}\right)$$

- **SNR > 30 dB**: High-integrity telemetry; suitable for closed-loop PID derivative control.
- **15 dB ≤ SNR ≤ 30 dB**: Moderate noise; apply digital low-pass filtering or moving average before alarm evaluation.
- **SNR < 15 dB**: Severe EMI or failing sensor; high probability of nuisance alarms (`ALM-SNR-LOW`). Inspect VFD cable routing and shield grounding.

## 3. Statistical Alarm Deadbands & False-Trip Probability
Setting a SCADA alarm threshold too close to normal operating mean causes high false-positive rates:
- At $2\sigma$ above baseline, a single-sample trigger has a ~2.28% one-sided false-alarm rate per scan! At 10 Hz polling, that triggers a nuisance alarm every ~4.4 seconds.
- **Best Practice**: Set alarm deadbands to at least $3\sigma$–$4\sigma$ of steady-state sensor noise AND require a persistence debounce timer (e.g., $M$-of-$N$ consecutive samples exceeding threshold).

## 4. Noise Reduction via Ensemble Averaging
Averaging $N$ independent noisy measurements with uncorrelated Gaussian noise reduces the noise standard deviation by $\sqrt{N}$:

$$\sigma_{\bar{y}} = \frac{\sigma}{\sqrt{N}}, \quad \Delta \text{SNR}_{\text{dB}} = 10 \log_{10}(N)$$

Averaging 16 FFT spectra or 16 steady-state pressure samples reduces noise amplitude by 4x (+12 dB SNR gain).
