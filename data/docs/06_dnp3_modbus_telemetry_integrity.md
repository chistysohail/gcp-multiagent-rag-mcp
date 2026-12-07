# DNP3 and Modbus Telemetry Integrity & Sequence of Events (SOE)

## 1. Protocol Comparison in Industrial SCADA
- **Modbus TCP / RTU**: Simple register-based request/response polling. Lacks native timestamps and unsolicited reporting; polling jitter introduces non-uniform sample intervals that degrade FFT accuracy if used for waveform capture.
- **DNP3 (IEEE 1815)**: Designed for electric utilities and water/oil SCADA. Supports time-stamped events (1 ms resolution), unsolicited Report-by-Exception (RBE), data quality flags (online, comm lost, over-range, chatter filter), and Secure Authentication (DNP3-SA).

## 2. Common Telemetry Integrity Failures
- **Non-Uniform Sampling Jitter**: Standard FFT assumes strictly uniform $\Delta t = 1/f_s$. Polling a sensor over Modbus TCP over congested Ethernet causes timing jitter, raising the FFT noise floor and broadening spectral peaks. Always sample locally on the RTU hardware clock and transmit buffered blocks.
- **Stale Value / Frozen Register (`ALM-COMM-STALE`)**: Detected when a live analog channel shows zero variance ($\sigma = 0$) over $K$ consecutive scans or a heartbeat counter stops incrementing.
- **Clock Skew & SOE Ordering**: Maintain NTP or IEEE 1588 PTP synchronization across all RTUs (< 5 ms skew) so cascade trips across substations can be reconstructed accurately.
