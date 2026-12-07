# Signal Denoising: Moving Average, EWMA, and 1D Kalman Filtering

## 1. Moving Average (MA) Filter
An $M$-point moving average computes the arithmetic mean of the most recent $M$ samples:
- Reduces Gaussian white noise standard deviation by $\sqrt{M}$.
- Introduces a constant group delay of $(M - 1) / (2 f_s)$ seconds, which can destabilize fast PID control loops if $M$ is too large.

## 2. Exponentially Weighted Moving Average (EWMA)
First-order discrete low-pass filter widely used in PLC function blocks:

$$y[k] = \alpha \cdot x[k] + (1 - \alpha) \cdot y[k-1], \quad 0 < \alpha \le 1$$

- Effective time constant $\tau \approx \frac{\Delta t}{\alpha}$ for small $\alpha$.
- Memory-efficient (only stores one previous state $y[k-1]$).
- Trade-off: Smaller $\alpha$ gives smoother output (lower false-alarm variance) but increases lag during real process excursions.

## 3. 1D Kalman Filter for Noisy Transmitters
When both process dynamics (process noise covariance $Q$) and sensor measurement noise ($R = \sigma_{\text{sensor}}^2$) are known, a 1D Kalman filter dynamically computes the optimal Kalman gain $K_k$:
- High $R / Q$ (noisy sensor, slow process): low $K_k$ trusts the internal model more, rejecting sensor noise.
- Low $R / Q$ (clean sensor, fast transient): high $K_k$ tracks step changes rapidly with minimal lag.
- Outperforms fixed EWMA filters when sensors experience intermittent bursts of EMI noise or temporary telemetry dropouts.
