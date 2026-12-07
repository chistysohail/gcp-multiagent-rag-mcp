# Nyquist-Shannon Sampling Theorem & Industrial Aliasing Prevention

## 1. Fundamental Theorem
The Nyquist-Shannon sampling theorem states that a continuous-time bandlimited signal with maximum frequency component $f_{\max}$ can be reconstructed without distortion if and only if the sampling rate $f_s$ strictly exceeds twice the maximum frequency:

$$f_s > 2 \cdot f_{\max}$$

The threshold $f_N = f_s / 2$ is called the **Nyquist frequency** (or Nyquist limit).

## 2. Aliasing Mechanics and Folded Frequency Formula
When an input signal contains energy at $f_{\text{sig}} > f_N$, discrete sampling cannot distinguish $f_{\text{sig}}$ from lower-frequency sinusoids. The high-frequency energy **folds back** into the baseband $[0, f_N]$ at an apparent aliased frequency:

$$f_{\text{alias}} = \left| f_{\text{sig}} - k \cdot f_s \right|, \quad \text{where } k = \text{round}\left(\frac{f_{\text{sig}}}{f_s}\right)$$

### Industrial Example
Suppose a centrifugal pump RTU (`RTU-PUMP-01`) samples an accelerometer at $f_s = 100\text{ Hz}$ ($f_N = 50\text{ Hz}$), while an impeller blade-pass vibration occurs at $f_{\text{sig}} = 72\text{ Hz}$:
- $k = \text{round}(72 / 100) = 1$
- $f_{\text{alias}} = |72 - 1 \times 100| = 28\text{ Hz}$
- The SCADA FFT display falsely shows a strong 28 Hz peak, which an operator might misdiagnose as a 1680 RPM shaft unbalance rather than a 72 Hz blade-pass frequency!

## 3. Practical Engineering Guard Bands
Ideal brick-wall anti-aliasing filters do not exist in physical hardware. Because real analog low-pass filters (4th–8th order Butterworth or Bessel) require a finite transition band:
- **Minimum Industrial Guard Band**: Set $f_s \ge 2.5 \times f_{\max}$ (commonly $2.56 \times f_{\max}$ in vibration analyzers like ISO 10816 / ISO 20816).
- **Anti-Aliasing Filter Cutoff**: Set analog low-pass cutoff $f_c \approx 0.4 \times f_s$ so attenuation reaches at least 40–60 dB at $f_N = 0.5 f_s$.
- **Time-Domain Waveform Fidelity**: For accurate peak-to-peak transient capture on PLCs, sample at $f_s \ge 10 \times f_{\max}$.

## 4. PLC Scan-Time Pitfall
Reading an analog input inside a 10 ms PLC cyclic task caps the effective sampling rate at $f_s = 100\text{ Hz}$ ($f_N = 50\text{ Hz}$), regardless of how fast the ADC hardware converts internally. High-speed vibration and acoustic channels must use dedicated buffered DMA/high-speed counter cards or edge DSP modules.
