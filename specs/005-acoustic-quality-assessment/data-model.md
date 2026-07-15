# Data Model: Acoustic Quality Assessment

## StageArtifactMetrics

Root container for all metrics computed from a single pipeline stage's output artifact.

### Fields

- `stage`: One of `extraction`, `acoustic_priors`, `spatialization`
- `artifact_path`: Path to the artifact file being assessed
- `artifact_format`: `wav` or `json` (determines which metrics are computable)
- `status`: Overall stage status — `pass`, `warn`, `fail`, or `skipped`
- `metrics`: List of `AcousticMetric` objects
- `charts`: List of `ChartData` objects
- `warnings`: Human-readable warning messages
- `audio_preview_b64`: Base64-encoded WAV data URI (first 10s, null if artifact missing)

### Validation Rules

- `stage` must be one of the three pipeline stages
- `metrics` must be non-empty when `artifact_format == "wav"` and the stage is not skipped
- `status` is derived: `fail` if any metric is red, `warn` if any metric is orange, `pass` otherwise

---

## AcousticMetric

A single quantitative measurement with its value, expected range, and status indicator.

### Fields

- `name`: Metric name (e.g., "RT60", "SNR Improvement")
- `value`: Numeric value (float, may be NaN if uncomputable)
- `unit`: Units string (e.g., "s", "dB", "ratio")
- `precision`: Number of decimal places for display
- `expected_range`: `[min, max]` tuple defining the pass range
- `warn_range`: Optional `[[warn_low_low, warn_low_high], [warn_high_low, warn_high_high]]` — values in these ranges get orange warning
- `status`: `pass` (green), `warn` (orange), `fail` (red), or `na` (not applicable — e.g., reference-required metrics when no reference provided)
- `interpretation`: Human-readable explanation of what the value means
- `suggestion`: Actionable correction hint when `status != pass`

### Per-Stage Metric Definitions

#### Extraction Stage (ClearerVoice)

| Metric | Unit | Expected Range | Requires Reference |
|--------|------|---------------|-------------------|
| SNR Improvement | dB | > 3.0 | Yes |
| SegSNR | dB | > 2.0 | Yes |
| Pearson Correlation | ratio [0,1] | > 0.7 | Yes |

#### Acoustic Priors Stage (NeRAF RIR, WAV only)

| Metric | Unit | Expected Range | Warn Range |
|--------|------|---------------|------------|
| RT60 | s | 0.1 – 2.0 | < 0.05 or > 5.0 |
| EDT | s | 0.05 – 1.5 | < 0.02 or > 3.0 |
| C50 | dB | > -5.0 | < -10.0 |
| DRR | dB | > -10.0 | < -20.0 |

#### Spatialization Stage

| Metric | Unit | Expected Range | Warn Range |
|--------|------|---------------|------------|
| RMS Energy | dBFS | -40 – 0 | < -60 (near-silent) |
| Peak Amplitude | dBFS | -20 – 0 | < -40 |
| Crest Factor | dB | 3 – 20 | > 25 |
| Tail Duration | s | > 0.05 | < 0.01 (no tail) |

### Validation Rules

- A metric with `requires_reference = True` must have `status = na` when no reference audio is provided
- A metric with value `NaN` must have `status = fail` and a suggestion explaining the computation failure
- `value` must be a finite float or `NaN` (never None, inf, or -inf)

---

## ChartData

Data for a single chart in the HTML report.

### Fields

- `chart_id`: Unique DOM id for the canvas element
- `chart_type`: `waveform`, `spectrogram`, `decay_curve`, `spectrum_comparison`
- `title`: Chart title displayed above the canvas
- `series`: List of `ChartSeries` objects
- `x_label`: X-axis label (e.g., "Time (s)", "Frequency (Hz)")
- `y_label`: Y-axis label (e.g., "Amplitude", "Magnitude (dB)")
- `width`: Canvas width in pixels (default 800)
- `height`: Canvas height in pixels (default 300)

### Validation Rules

- `chart_id` must be a valid HTML id (alphanumeric + hyphens, no spaces)
- `series` must not be empty
- `chart_type` must be one of the four defined types

---

## ChartSeries

A single data series within a chart.

### Fields

- `label`: Legend label (e.g., "Noisy Input", "ClearerVoice Output")
- `color`: CSS color string (e.g., "#888888", "#4A90D9", "#2ECC71")
- `x_data`: JSON-serializable array of X values (float list)
- `y_data`: JSON-serializable array of Y values (float list, same length as x_data)
- `line_style`: `solid`, `dashed`, or `dotted`

For `chart_type = spectrogram`:
- `x_data`: Time bins array
- `y_data`: Frequency bins array
- `magnitude_2d`: 2D float array [freq_bins × time_bins] in dB

---

## QualityReport

The top-level report entity that aggregates all stage assessments.

### Fields

- `report_id`: Unique identifier (derived from run_id + timestamp)
- `run_id`: Pipeline run ID from `run-summary.json`
- `generated_at`: ISO 8601 timestamp
- `source_audio_metadata`: Dict with `filename`, `duration_seconds`, `sample_rate_hz`, `channel_count`
- `reference_audio_provided`: Boolean
- `reference_audio_path`: String or null
- `stage_assessments`: Dict mapping stage name → `StageArtifactMetrics`
- `overall_grade`: `pass` (all green), `warn` (≥1 orange, 0 red), `fail` (≥1 red)

### State Transitions

1. `pending`: Report generation requested
2. `computing_extraction`: Extraction metrics being computed
3. `computing_priors`: Acoustic priors metrics being computed
4. `computing_spatialization`: Spatialization metrics being computed
5. `rendering_html`: HTML file being assembled
6. `completed`: Report written to disk
7. `failed`: Unrecoverable error during generation
