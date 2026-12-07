# Anti-Aliasing Analog Front-Ends and Digital Filters in RTUs

## 1. Why Digital Filters Cannot Undo Aliasing
A common engineering mistake is attempting to remove aliasing using a digital low-pass filter inside the PLC or SCADA historian *after* ADC conversion. Once a high-frequency component $f_{\text{sig}} > f_s / 2$ has been sampled, it is mathematically indistinguishable from its baseband alias $f_{\text{alias}}$. **Anti-aliasing filtering MUST happen in the analog domain before the ADC sampler.**

## 2. Analog Anti-Aliasing Filter Topologies
- **Butterworth Filter**: Maximally flat passband magnitude; roll-off of $-20n\text{ dB/decade}$ (where $n$ is filter order). Standard choice for vibration and process telemetry.
- **Bessel Filter**: Maximally flat group delay (linear phase); minimizes overshoot on step transients, ideal for pressure surge monitoring.
- **Chebyshev Type I**: Steeper roll-off than Butterworth for the same order, but introduces passband ripple (0.5–3 dB), which can distort FFT amplitude accuracy.

## 3. Digital Filtering Inside RTUs (FIR vs IIR)
Once properly anti-aliased and oversampled, digital filters clean remaining out-of-band noise:
- **FIR (Finite Impulse Response)**: Inherently stable and supports exact linear phase, preserving waveform shape, but requires more multiply-accumulate operations (higher tap count $M$).
- **IIR (Infinite Impulse Response)**: Lower computational overhead on constrained RTU microcontrollers, mimicking analog Butterworth/Chebyshev prototypes, but exhibits nonlinear phase and requires careful fixed-point stability verification.
- **50/60 Hz Notch Filter**: Narrow band-stop IIR filter ($Q = 10\text{–}30$) used to reject AC powerline hum induced on long 4–20 mA twisted-pair runs.
