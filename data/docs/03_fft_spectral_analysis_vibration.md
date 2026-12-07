# Fast Fourier Transform (FFT) Spectral Analysis for Rotating Machinery

## 1. Discrete Fourier Transform & Frequency Resolution
The Fast Fourier Transform (FFT) converts a block of $N$ time-domain samples collected at sampling rate $f_s$ into frequency-domain bins spaced by the frequency resolution $\Delta f$:

$$\Delta f = \frac{f_s}{N} = \frac{1}{T_{\text{acq}}}$$

where $T_{\text{acq}} = N / f_s$ is the total acquisition window duration in seconds.
- **Key Insight**: Increasing $f_s$ raises the Nyquist limit $f_N = f_s / 2$, while increasing $T_{\text{acq}}$ (more samples $N$ at fixed $f_s$) sharpens frequency resolution $\Delta f$.
- To resolve 1 Hz motor slip sidebands around 60 Hz, $T_{\text{acq}}$ must be at least 1.0 second (ideally 2–4 seconds for $\Delta f \le 0.5\text{ Hz}$).

## 2. Spectral Leakage & Window Functions
When a signal frequency does not complete an exact integer number of cycles inside the capture window $T_{\text{acq}}$, discontinuities at window boundaries cause **spectral leakage** (energy smearing into adjacent bins). Applying a window function mitigates leakage:
- **Hann Window**: Best general-purpose choice for SCADA vibration spectra; good frequency resolution with -31.5 dB first sidelobe suppression.
- **Flat-Top Window**: Best for precise amplitude calibration (< 0.1 dB amplitude error) when measuring exact RMS vibration severity, at the expense of wider main lobe.
- **Rectangular (Uniform) Window**: Use only for impact hammer transients that decay to zero within the window.

## 3. Diagnostic Fault Frequencies
- **1x Shaft Speed (RPM / 60)**: Mass unbalance, bent shaft, or rotor eccentricity.
- **2x Shaft Speed**: Angular or parallel shaft misalignment, mechanical looseness.
- **2x Line Frequency (100 Hz or 120 Hz)**: Stator eccentricity or loose stator laminations in AC induction motors.
- **Bearing Characteristic Frequencies**: Non-integer multiples of shaft speed (BPFO, BPFI, BSF, FTF) often appearing between 3x and 12x RPM, requiring $f_s \ge 5\text{ kHz}$ on high-speed turbines and compressors.
