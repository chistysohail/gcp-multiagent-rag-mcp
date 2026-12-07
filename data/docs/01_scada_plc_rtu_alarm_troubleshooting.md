# SCADA, PLC, and RTU Alarm Troubleshooting SOP (ISA-18.2)

## 1. Alarm Priority Hierarchy
Industrial SCADA systems follow ISA-18.2 alarm rationalization tiers to prevent operator alarm flooding:
- **Priority 1 (CRITICAL / Emergency)**: Immediate equipment damage, safety interlock trip, or loss of primary telemetry (e.g., `ALM-VIB-CRIT`, `ALM-PLC-WDT`, `ALM-ESD-TRIP`). Response SLA: < 2 minutes.
- **Priority 2 (HIGH / Warning)**: Process deviation approaching trip thresholds, signal aliasing suspicion, or degraded SNR (e.g., `ALM-DSP-ALIAS`, `ALM-SNR-LOW`, `ALM-420MA-DRIFT`). Response SLA: < 15 minutes.
- **Priority 3 (MEDIUM / Advisory)**: Polling retries, minor deadband excursions, or RTU clock skew > 250 ms.

## 2. Common PLC / RTU Fault Modes and Triage Steps
### 2.1 Watchdog Timer Fault (`ALM-PLC-WDT`)
- **Cause**: PLC scan cycle exceeded configured watchdog limit (typically 100–250 ms) due to infinite loop in ladder/ST logic, blocking I/O call, or overloaded communication task.
- **Triage**:
  1. Check CPU scan time histogram and peak task duration in PLC diagnostics.
  2. Verify whether high-frequency analog acquisition is starving the main logic scan.
  3. Inspect recent logic downloads or PID loop tuning changes.

### 2.2 Analog 4–20 mA Loop Fault (`ALM-AI-UNDERRANGE` / `ALM-AI-OVERRANGE`)
- **Cause**: Open wire (< 3.6 mA per NAMUR NE 43), loop power supply sag, shorted shield, or transmitter saturation (> 20.5 mA).
- **Triage**:
  1. Measure loop current in series with a calibrated process meter.
  2. Verify 24 VDC loop power supply ripple (< 50 mVpp).
  3. Confirm shield ground is terminated at ONE end only (control cabinet) to eliminate 50/60 Hz ground loops.

### 2.3 Spurious Vibration or Process Frequency Alarms (`ALM-VIB-HI` / `ALM-DSP-ALIAS`)
- **Cause**: Undersampled ADC input causing high-frequency mechanical vibration or VFD switching noise to fold back into the alarm band (aliasing).
- **Triage**:
  1. Pull live RTU telemetry (`get_rtu_telemetry`) to compare `sampling_rate_hz` against `dominant_signal_freq_hz`.
  2. Run Nyquist / aliasing verification (`analyze_signal`). If `signal_freq_hz > sampling_rate_hz / 2`, the alarm frequency is an alias artifact rather than a true low-frequency fault.
  3. Increase RTU sampling rate to at least `2.5x` the highest signal frequency of interest and verify the analog anti-aliasing low-pass filter cutoff.
