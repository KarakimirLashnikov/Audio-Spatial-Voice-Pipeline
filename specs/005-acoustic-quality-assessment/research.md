# Research: Acoustic Quality Assessment

## Decision: Use pure Python DSP (numpy/scipy) for all metric computation

**Decision**: All acoustic metrics (RT60, EDT, C50, DRR, SNR, SegSNR, crest factor, spectral analysis) are computed using numpy and scipy without any external acoustic analysis libraries.

**Rationale**: The project already depends on numpy and scipy. These libraries provide all required primitives: FFT (scipy.fft), signal filtering (scipy.signal), statistical functions (numpy), and WAV I/O (soundfile). An additional dependency like `acoustics` or `pyroomacoustics` would add installation complexity for metrics that are straightforward to implement from first principles. The spec explicitly requires the computation formulas — implementing them directly ensures full control over edge cases.

**Alternatives considered**:
- `pyroomacoustics`: Full-featured but heavy (C++ extensions, 50+ MB). Overkill for computing 8 metrics from WAV data.
- `python-acoustics`: Lightweight but unmaintained (last release 2019). Risk of Python 3.11+ incompatibility.
- `librosa`: Already used by ClearVoice internally but adds 100+ MB in dependencies. The spec's metrics are time-domain (RT60, EDT) or simple spectral (spectrograms), not requiring librosa's advanced features.

## Decision: Schröder backward integration for RT60/EDT

**Decision**: Compute RT60 via the Schröder method: reverse-cumulative-sum of squared samples, convert to dB, fit linear regression on the -5 to -25 dB region, extrapolate to -60 dB. EDT uses the same curve but fits only the initial -0 to -10 dB slope and multiplies by 6.

**Rationale**: This is the ISO 3382-1 standard method for room acoustics measurements. The Schröder curve is robust to noise floor and provides a smooth decay profile. Linear regression on the early decay region (-5 to -25 dB) avoids contamination from the noise floor at lower levels.

**Alternatives considered**:
- Envelope peak-picking with exponential fit: Less robust to noise, more sensitive to the exact peak detection.
- Octave-band RT60 (6 frequency bands): Adds ~3x computation and chart complexity. Deferred to future enhancement; broadband RT60 is sufficient for initial quality gate.

## Decision: Frame-based SegSNR with 20ms non-overlapping windows

**Decision**: SegSNR computes SNR on 20ms rectangular windows (no overlap), then averages across frames. Silent frames (RMS < -60 dBFS) are excluded from the average to avoid division-by-zero inflation.

**Rationale**: 20ms is the standard speech processing frame size (matches the spec). Non-overlapping frames keep computation O(N) and prevent correlated measurements. Excluding silent frames prevents the metric from being dominated by gaps between utterances.

**Alternatives considered**:
- 50% overlapping Hann windows: More accurate for spectral metrics but SegSNR is a time-domain metric; overlap adds computation without benefit.
- Frequency-weighted SegSNR (fwSegSNR): Requires perceptual weighting curves; over-engineered for a quality gate metric.

## Decision: DRR via direct peak vs. tail RMS

**Decision**: DRR computed as `10*log10(peak_amplitude² / mean_squared_amplitude_of_tail)`. The tail begins at the first local minimum in the envelope after the direct sound peak (minimum search range: 5ms to 50ms after peak). If no clear minimum is found, fall back to using the sample at `peak_index + int(0.01 * sample_rate)` as the tail start.

**Rationale**: This is the most common DRR definition in room acoustics. Using the first envelope minimum avoids including early reflections in the "direct" portion while being simple to detect. The 5-50ms search range covers typical direct-to-early-reflection gaps.

**Alternatives considered**:
- Fixed 5ms direct / rest as reverberant: Too coarse — may include strong early reflections in the "direct" component.
- Full onset detection with threshold crossing: Fragile with soft attacks or noise-floor RIRs.

## Decision: Client-side chart rendering with inline Canvas + vanilla JS

**Decision**: The HTML report renders all charts (waveforms, spectrograms, Schröder curves, spectral comparisons) using inline JavaScript that draws on HTML5 Canvas elements. Chart data is embedded as JSON arrays directly in `<script>` tags. No external charting library (Chart.js, D3, Plotly) is loaded.

**Rationale**: The spec requires zero external dependencies (FR-001). All needed chart types are straightforward 2D plots (time series, spectra, decay curves) that can be rendered with ~200 lines of vanilla Canvas code. Avoiding a charting library eliminates version compatibility issues and keeps the report truly offline-forever.

**Alternatives considered**:
- SVG-based charts: Easier to style but slower to render for 10k+ data points (waveform plots). Canvas is faster for pixel-dense plots.
- Base64-embedded Chart.js: Would work offline but adds ~200KB to every report. Not worth it for simple plots.
- Server-side matplotlib PNG: Would increase report size by 5-10x (images vs JSON data arrays) and look pixelated when zoomed.

## Decision: Audio previews as base64 PCM WAV data URIs

**Decision**: Embed the first 10 seconds of each artifact as a base64-encoded 16-bit PCM WAV data URI in an HTML `<audio>` element. 10-second clips at 16kHz mono are ~320KB each (base64), keeping total report size manageable.

**Rationale**: All modern browsers support WAV in `<audio>` elements. PCM WAV can be generated from numpy arrays with minimal code (using the `wave` module or manual header construction). 10 seconds is enough to hear speech quality and reverb character without bloating the report.

**Alternatives considered**:
- MP3 encoding: Requires an MP3 encoder (lame, ffmpeg) as an external dependency. Violates the "no external dependencies" goal for the assessment module.
- Opus in WebM container: Better compression but requires more complex encoding. Browser support for inline Opus is slightly less universal.
- Full-duration embedding: Would make reports > 100 MB for 5-minute audio inputs. 10-second clips are sufficient for spot-checking.

## Decision: STFT spectrograms with Hann window, 1024-point FFT, 50% overlap

**Decision**: Spectrograms use `scipy.signal.stft` with `nperseg=1024`, `noverlap=512`, `window='hann'`. Magnitude in dB is `20*log10(|STFT| + ε)` with `ε = 1e-10` to avoid log(0). Display range clipped to `[-80, 0]` dB.

**Rationale**: This matches the spec assumption. 1024-point FFT gives ~21 Hz resolution at 22.05 kHz (sufficient for speech). Hann window provides good sidelobe suppression. The -80 dB floor matches typical audio dynamic range.

**Alternatives considered**:
- 2048-point FFT: Better frequency resolution but 2x computation for minimal benefit in speech-band analysis.
- Mel-spectrogram: Perceptually motivated but less intuitive for engineers inspecting frequency balance. Deferred to future enhancement.
