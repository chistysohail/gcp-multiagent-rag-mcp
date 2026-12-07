"""Simulated PLC/RTU telemetry and DSP Nyquist/aliasing analysis tools for MCP."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

RTU_CATALOG: dict[str, dict[str, Any]] = {
    "RTU-PUMP-01": {
        "rtu_id": "RTU-PUMP-01",
        "site": "Windsor Water Station - Booster Bay A",
        "asset_type": "Centrifugal Booster Pump (4-vane impeller, 1080 RPM)",
        "protocol": "Modbus TCP (10 ms PLC cyclic scan)",
        "status": "ALARM_ACTIVE",
        "sampling_rate_hz": 100.0,
        "dominant_signal_freq_hz": 72.0,
        "signal_frequencies_hz": [18.0, 36.0, 72.0],
        "noise_floor_db": -48.5,
        "snr_db": 24.2,
        "sensor_readings": {
            "vibration_rms_mm_s": 6.8,
            "suction_pressure_kpa": 215.4,
            "discharge_pressure_kpa": 680.1,
            "motor_current_amps": 44.6,
            "bearing_temp_c": 67.3,
        },
        "active_alarms": [
            {
                "code": "ALM-VIB-HI",
                "priority": "HIGH",
                "description": (
                    "Unexpected 28 Hz baseband vibration peak detected on SCADA FFT "
                    "(suspected aliasing from 72 Hz blade-pass frequency at 100 Hz sampling)."
                ),
            },
            {
                "code": "ALM-DSP-ALIAS",
                "priority": "HIGH",
                "description": "Dominant signal frequency exceeds Nyquist limit (50.0 Hz).",
            },
        ],
    },
    "RTU-TURBINE-02": {
        "rtu_id": "RTU-TURBINE-02",
        "site": "Cogeneration Plant - Unit 2",
        "asset_type": "Steam Turbine Generator (3600 RPM)",
        "protocol": "DNP3 over TLS (Buffered Edge ADC)",
        "status": "WARNING",
        "sampling_rate_hz": 500.0,
        "dominant_signal_freq_hz": 240.0,
        "signal_frequencies_hz": [60.0, 120.0, 240.0],
        "noise_floor_db": -55.0,
        "snr_db": 31.5,
        "sensor_readings": {
            "vibration_rms_mm_s": 4.1,
            "steam_inlet_temp_c": 412.0,
            "bearing_oil_pressure_kpa": 185.0,
            "shaft_speed_rpm": 3600.0,
        },
        "active_alarms": [
            {
                "code": "ALM-GUARD-BAND",
                "priority": "MEDIUM",
                "description": (
                    "4th harmonic (240 Hz) operates dangerously close to 250 Hz Nyquist limit; "
                    "anti-aliasing guard band insufficient."
                ),
            }
        ],
    },
    "RTU-COMPRESSOR-03": {
        "rtu_id": "RTU-COMPRESSOR-03",
        "site": "Gas Compression Skid - Line 3",
        "asset_type": "Centrifugal Gas Compressor",
        "protocol": "DNP3 (Hardware-Timed DMA Acquisition)",
        "status": "NOMINAL",
        "sampling_rate_hz": 2000.0,
        "dominant_signal_freq_hz": 120.0,
        "signal_frequencies_hz": [60.0, 120.0, 180.0],
        "noise_floor_db": -62.0,
        "snr_db": 38.4,
        "sensor_readings": {
            "vibration_rms_mm_s": 1.4,
            "discharge_temp_c": 88.2,
            "flow_rate_m3_h": 1450.0,
            "loop_current_ma": 12.4,
        },
        "active_alarms": [],
    },
    "RTU-SUBSTATION-04": {
        "rtu_id": "RTU-SUBSTATION-04",
        "site": "North 115kV Substation - Feeder B",
        "asset_type": "Transformer & Current Transformer Bay",
        "protocol": "DNP3-SA (IEEE 1815)",
        "status": "ALARM_ACTIVE",
        "sampling_rate_hz": 400.0,
        "dominant_signal_freq_hz": 60.0,
        "signal_frequencies_hz": [60.0, 180.0, 300.0],
        "noise_floor_db": -28.0,
        "snr_db": 11.8,
        "sensor_readings": {
            "phase_a_current_amps": 312.5,
            "oil_temp_c": 58.9,
            "noise_sigma_ma": 0.42,
            "loop_current_ma": 14.1,
        },
        "active_alarms": [
            {
                "code": "ALM-SNR-LOW",
                "priority": "HIGH",
                "description": (
                    "SNR dropped to 11.8 dB (< 15 dB threshold); "
                    "5th harmonic (300 Hz) also exceeds 200 Hz Nyquist limit."
                ),
            }
        ],
    },
}


def get_rtu_telemetry(rtu_id: str) -> dict[str, Any]:
    """Return simulated PLC/RTU telemetry including sampling rate, frequencies, and alarms."""
    normalized_id = rtu_id.strip().upper()
    if not normalized_id:
        raise ValueError("rtu_id must be a non-empty string.")

    timestamp = datetime.now(UTC).isoformat()
    if normalized_id in RTU_CATALOG:
        record = dict(RTU_CATALOG[normalized_id])
        record["timestamp_utc"] = timestamp
        record["known_asset"] = True
        return record

    # Deterministic fallback for arbitrary RTU identifiers
    seed = sum(ord(ch) for ch in normalized_id)
    sampling_rate = float(200 + (seed % 4) * 100)
    dominant_freq = float(45 + (seed % 90))
    alarms = []
    if dominant_freq > sampling_rate / 2.0:
        alarms.append(
            {
                "code": "ALM-DSP-ALIAS",
                "priority": "HIGH",
                "description": (
                    f"Dominant frequency {dominant_freq} Hz exceeds "
                    f"Nyquist limit {sampling_rate / 2.0} Hz."
                ),
            }
        )
    return {
        "rtu_id": normalized_id,
        "site": "Remote Telemetry Field Unit (Simulated)",
        "asset_type": "Generic Industrial RTU",
        "protocol": "Modbus TCP",
        "status": "ALARM_ACTIVE" if alarms else "NOMINAL",
        "sampling_rate_hz": sampling_rate,
        "dominant_signal_freq_hz": dominant_freq,
        "signal_frequencies_hz": [round(dominant_freq / 2.0, 2), dominant_freq],
        "noise_floor_db": -50.0,
        "snr_db": 26.5,
        "sensor_readings": {
            "vibration_rms_mm_s": 2.3,
            "loop_current_ma": 11.8,
        },
        "active_alarms": alarms,
        "timestamp_utc": timestamp,
        "known_asset": False,
    }


def analyze_signal(sampling_rate_hz: float, signal_freq_hz: float) -> dict[str, Any]:
    """Compute Nyquist limit, aliasing detection, folded frequency, and DSP guidance."""
    fs = float(sampling_rate_hz)
    f_sig = float(signal_freq_hz)

    if fs <= 0:
        raise ValueError("sampling_rate_hz must be strictly greater than 0.")
    if f_sig < 0:
        raise ValueError("signal_freq_hz must be non-negative.")

    nyquist_limit = fs / 2.0
    is_aliased = f_sig > nyquist_limit
    is_at_nyquist_boundary = f_sig == nyquist_limit
    nyquist_ratio = round(f_sig / nyquist_limit, 4) if nyquist_limit > 0 else 0.0
    oversampling_factor = round(fs / f_sig, 4) if f_sig > 0 else None

    # Exact folded alias frequency in [0, fs/2]
    fold_multiple = round(f_sig / fs)
    apparent_freq = round(abs(f_sig - fold_multiple * fs), 4)

    # Practical industrial anti-aliasing guard band: fs >= 2.5 * f_max
    recommended_min_fs = round(f_sig * 2.5, 2) if f_sig > 0 else round(fs, 2)
    recommended_waveform_fs = round(f_sig * 10.0, 2) if f_sig > 0 else round(fs, 2)
    recommended_aaf_cutoff = round(fs * 0.4, 2)

    recommendations: list[str] = []
    if is_aliased:
        severity = "CRITICAL_ALIASING"
        summary = (
            f"ALIASING DETECTED: Signal frequency ({f_sig} Hz) exceeds the Nyquist limit "
            f"({nyquist_limit} Hz for fs={fs} Hz). The signal folds into the baseband and "
            f"appears as a false {apparent_freq} Hz peak."
        )
        recommendations.extend(
            [
                (
                    f"Increase RTU sampling rate from {fs} Hz to at least {recommended_min_fs} Hz "
                    f"(2.5x practical anti-aliasing guard band) or {recommended_waveform_fs} Hz "
                    "for accurate time-domain transient capture."
                ),
                (
                    "Install or retune an analog anti-aliasing low-pass filter (e.g., 4th-order "
                    f"Butterworth) BEFORE the ADC with cutoff <= {recommended_aaf_cutoff} Hz "
                    "if fs cannot be raised."
                ),
                (
                    "Do not rely on post-ADC digital filtering inside the PLC; once aliased to "
                    f"{apparent_freq} Hz, the artifact is mathematically inseparable."
                ),
            ]
        )
    elif is_at_nyquist_boundary or (oversampling_factor is not None and oversampling_factor < 2.5):
        severity = "MARGINAL_GUARD_BAND"
        summary = (
            f"MARGINAL GUARD BAND: Signal frequency ({f_sig} Hz) is within the theoretical "
            f"Nyquist limit ({nyquist_limit} Hz), but oversampling factor ({oversampling_factor}x) "
            "is below the 2.5x industrial anti-aliasing margin."
        )
        recommendations.extend(
            [
                (
                    f"Increase sampling rate to at least {recommended_min_fs} Hz to provide an "
                    "adequate analog filter transition band."
                ),
                (
                    f"Verify analog anti-aliasing filter attenuation at {nyquist_limit} Hz "
                    "(target >= 40 dB rejection)."
                ),
            ]
        )
    else:
        severity = "NOMINAL"
        summary = (
            f"NO ALIASING: Signal frequency ({f_sig} Hz) is safely below the Nyquist limit "
            f"({nyquist_limit} Hz) with an oversampling factor of {oversampling_factor}x."
        )
        recommendations.append(
            f"Sampling configuration is healthy. Maintain analog anti-aliasing filter cutoff "
            f"near {recommended_aaf_cutoff} Hz and use a Hann window for FFT spectral analysis."
        )

    return {
        "sampling_rate_hz": fs,
        "signal_freq_hz": f_sig,
        "nyquist_limit_hz": round(nyquist_limit, 4),
        "nyquist_ratio": nyquist_ratio,
        "oversampling_factor": oversampling_factor,
        "is_aliased": is_aliased,
        "is_at_nyquist_boundary": is_at_nyquist_boundary,
        "apparent_freq_hz": apparent_freq,
        "recommended_min_sampling_rate_hz": recommended_min_fs,
        "recommended_waveform_sampling_rate_hz": recommended_waveform_fs,
        "recommended_anti_aliasing_cutoff_hz": recommended_aaf_cutoff,
        "severity": severity,
        "engineering_summary": summary,
        "recommendations": recommendations,
    }


MCP_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "get_rtu_telemetry",
        "description": (
            "Fetch simulated industrial PLC/RTU telemetry including sampling rate (Hz), "
            "dominant signal frequencies, SNR, sensor readings, and active SCADA alarms."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "rtu_id": {
                    "type": "string",
                    "description": "RTU asset identifier, e.g. RTU-PUMP-01 or RTU-TURBINE-02.",
                }
            },
            "required": ["rtu_id"],
        },
    },
    {
        "name": "analyze_signal",
        "description": (
            "Compute Nyquist limit, check for aliasing, calculate folded apparent frequency, "
            "and return structured industrial DSP recommendations."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "sampling_rate_hz": {
                    "type": "number",
                    "description": "ADC/RTU sampling rate in Hertz (must be > 0).",
                },
                "signal_freq_hz": {
                    "type": "number",
                    "description": "Signal frequency of interest in Hertz (must be >= 0).",
                },
            },
            "required": ["sampling_rate_hz", "signal_freq_hz"],
        },
    },
]
