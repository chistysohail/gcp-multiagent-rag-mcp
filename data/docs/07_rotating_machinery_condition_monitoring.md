# Condition Monitoring for Pumps, Turbines, and Compressors

## 1. Centrifugal Pump Diagnostics (`RTU-PUMP-*`)
- **Blade-Pass Frequency (BPF)**: $\text{BPF} = N_{\text{blades}} \times (\text{RPM} / 60)$. For a 4-vane impeller at 1080 RPM (18 Hz), BPF = 72 Hz. Elevated BPF indicates impeller-to-cutwater clearance issues or flow recirculation.
- **Cavitation**: Produces broadband high-frequency random vibration (1 kHz – 10 kHz) due to collapsing vapor bubbles, alongside suction pressure fluctuations and elevated acoustic noise floor.

## 2. Steam & Gas Turbine Diagnostics (`RTU-TURBINE-*`)
- High rotational speeds (3000–12000 RPM, i.e., 50–200 Hz fundamental) generate harmonics and blade-pass frequencies extending into the multi-kHz range.
- **Oil Whirl / Oil Whip**: Sub-synchronous vibration appearing at $0.42\times\text{–}0.48\times$ shaft speed in journal bearings; requires immediate load adjustment to avoid bearing wipe.
- **Sampling Requirement**: Turbine vibration RTUs should sample at $f_s \ge 2000\text{–}10000\text{ Hz}$ depending on the highest harmonic monitored.

## 3. Reciprocating & Centrifugal Compressors (`RTU-COMPRESSOR-*`)
- Monitor discharge pulsation frequencies, rod-drop sensors, and valve impact acoustics.
- Surge onset manifests as low-frequency (1–15 Hz) flow and pressure oscillations coupled with rising discharge temperature; SCADA anti-surge controllers require low-latency (< 50 ms) signal filtering without excessive phase lag.
