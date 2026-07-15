# Feature Specification: Acoustic Quality Assessment

**Feature Branch**: `005-acoustic-quality-assessment`

**Created**: 2026-07-15

**Status**: Draft

**Input**: User description: "目前的验证只做了结构层面的检查（文件存在、非静音、声道数对），确实缺少声学质量的定量评估，我需要专业详细的、对每个步骤评估，定量表示，生成一份可视化的HTML报告，注意是每段处理前后都要。"

## Clarifications

### Session 2026-07-15

- Q: When audio exceeds 5 minutes causing potential timeout or HTML size over 20 MB, how should the system degrade? → A: Auto-downsample waveform resolution (max 10k points/chart), reduce spectrogram FFT bins (max 512), and lower audio preview bitrate (16 kbps mono), keeping all metric computations intact.
- Q: How should the report handle unexpected artifact formats (e.g., NeRAF fallback JSON instead of real RIR WAV)? → A: Detect file type at runtime: WAV files get full RIR metrics (RT60, EDT, C50, DRR, Schröder curve); JSON fallback artifacts get structural-only display (no decay metrics) with stage labeled "Fallback Mode — no acoustic metrics available."
- Q: How should progress/feedback be communicated during report generation? → A: Output stage-level progress to stderr ("Computing extraction metrics...", "Rendering charts..." etc.), and print the final report file path to stdout on completion.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Pipeline Operator Reviews Acoustic Quality Report (Priority: P1)

A pipeline operator has just run the full extraction → acoustic priors → spatialization pipeline. They want to see, in a single self-contained HTML report, whether each stage produced acoustically sound results — not just structurally valid files. The report shows quantitative metrics for each pipeline stage, comparing "before" and "after" where applicable, with visual charts that make degradation or improvement obvious at a glance.

**Why this priority**: This is the core deliverable. Without it, the operator cannot distinguish a pipeline run that barely passes structural checks from one that produces genuinely usable spatial audio. Every subsequent improvement to the assessment system builds on this report.

**Independent Test**: Run the pipeline with a known input (the project's synthetic demo sample or a provided noisy/clean pair), open the generated HTML report, and verify that it contains (a) per-stage metric tables with numeric values, (b) before/after waveform or spectrogram visualizations, and (c) an overall pass/warn/fail summary that correctly flags deliberately corrupted inputs.

**Acceptance Scenarios**:

1. **Given** a completed pipeline run with all three stages producing artifacts, **When** the operator opens the acoustic quality HTML report, **Then** the report displays extraction metrics (SNR improvement, correlation with reference if available), acoustic prior metrics (RT60, EDT, C50, DRR for NeRAF RIR), and spatialization metrics (RMS energy, peak, dynamic range, spectral balance), each with numeric values and visual charts.
2. **Given** a pipeline run where ClearerVoice produced a near-silent output, **When** the operator views the report, **Then** the extraction section is flagged with a warning and the SNR metric shows a value below the acceptable threshold.
3. **Given** a pipeline run where NeRAF RIR exhibits anomalously short RT60 (< 0.05s), **When** the operator views the report, **Then** the acoustic priors section is flagged and the RT60 chart clearly shows the truncated decay curve.

---

### User Story 2 - Operator Compares Before/After for Each Stage (Priority: P1)

The operator wants to understand how each processing stage changed the audio signal. For ClearerVoice, they want to see the noisy input waveform/spectrogram side-by-side with the cleaned output and the reference (if available). For NeRAF, they want to see the energy decay curve of the generated RIR. For spatialization, they want to compare the clean mono input spectrum against the spatialized output spectrum.

**Why this priority**: Before/after comparison is the most intuitive way for a human to validate audio processing quality. It surfaces obvious failures (e.g., ClearerVoice introduced artifacts, RIR has no decay tail, spatialization lost high frequencies) that numeric metrics alone might miss.

**Independent Test**: Generate a report for a pipeline run, open it in a browser, and visually confirm that for each of the three stages, there are at least two visual elements presented side-by-side (e.g., waveforms, spectrograms, or energy curves) labeled "before" and "after" with clearly distinguishable differences.

**Acceptance Scenarios**:

1. **Given** a pipeline run with both noisy source and clean reference provided, **When** the operator views the extraction section, **Then** they see three overlaid or adjacent waveforms: noisy input (gray), ClearerVoice output (blue), and reference (green), with the ClearerVoice output visibly closer to the reference than the noisy input is.
2. **Given** a pipeline run where NeRAF generated a real RIR WAV, **When** the operator views the acoustic priors section, **Then** they see a Schröder energy decay curve plot with the -60 dB threshold line marked, the RT60 value annotated, and the EDT slope overlaid.
3. **Given** a spatialized output from the NeRAF+Helix chain, **When** the operator views the spatialization section, **Then** they see the clean voice spectrum plotted above the spatialized output spectrum so they can visually check whether the frequency balance was preserved after RIR convolution and FOA rendering.

---

### User Story 3 - Operator Gets Actionable Warnings (Priority: P2)

When a metric falls outside its expected range, the report should not just show a number — it should explain what might be wrong and suggest corrective actions. For example, if DRR is too low, the report should note that the direct sound may be buried in reverb and suggest adjusting listener position closer to the source.

**Why this priority**: While raw metrics are useful for experts, actionable guidance makes the report usable by operators who may not be acoustics specialists. This is a P2 because the numeric metrics alone (P1) already provide value; the guidance layer enhances it.

**Independent Test**: Artificially degrade one stage (e.g., feed a silent file as RIR input, or use an extremely distant listener position), generate the report, and verify that the relevant metric is marked with a warning icon and a human-readable suggestion text.

**Acceptance Scenarios**:

1. **Given** a NeRAF RIR with RT60 < 0.05s (near-instant decay), **When** the report is generated, **Then** the RT60 metric is displayed with an orange warning badge and a note: "RT60 is unusually short. The RIR may not contain meaningful room acoustics. Check that the NeRAF scene checkpoint loaded correctly."
2. **Given** a spatialized output whose peak-to-RMS crest factor exceeds 20 dB, **When** the report is generated, **Then** the dynamic range metric shows a warning: "High crest factor detected. The spatialized output may contain transient artifacts or be under-normalized."
3. **Given** a ClearerVoice output whose correlation with the reference is below 0.5, **When** the report is generated, **Then** the correlation metric is flagged red with: "Low correlation with reference. The extracted voice may not match the target speaker. Verify that the reference audio belongs to the same speaker as the source."

---

### User Story 4 - Report Works Standalone (No Server, No Install) (Priority: P3)

The HTML report is fully self-contained: all CSS, JavaScript, chart data, and base64-encoded audio snippets are embedded inline. The operator can save the report, email it to a colleague, or archive it — and it will render correctly in any modern browser without internet access or additional dependencies.

**Why this priority**: This is a quality-of-life requirement. The core assessment value (P1/P2) doesn't depend on portability, but making the report portable significantly increases its practical utility in review workflows.

**Independent Test**: Generate a report, disconnect from the internet, open the HTML file in a fresh browser, and verify all charts render, all metrics are visible, and embedded audio players function.

**Acceptance Scenarios**:

1. **Given** a generated HTML report file, **When** opened in a browser with no internet connection, **Then** all charts, tables, and embedded audio previews render correctly without any external resource requests.
2. **Given** a generated HTML report file, **When** the file is moved to a different directory or machine, **Then** it opens and displays identically without any broken image/asset links.

---

### Edge Cases

- **Silent or near-silent input**: What happens when the source audio is essentially silent (< -60 dBFS RMS)? The extraction metrics should report zero or NaN SNR and the report should flag this clearly rather than crashing.
- **Very short audio (< 1 second)**: SegSNR and spectral analysis require minimum segment lengths. The report should degrade gracefully — compute what it can and note which metrics were skipped due to insufficient duration.
- **Missing reference audio**: When no clean reference is provided, ClearerVoice output quality metrics (SNR, SegSNR, correlation) cannot be computed. The report should omit those metrics and note "Reference audio not provided — extraction quality metrics unavailable."
- **Non-WAV or unusual sample rate inputs**: The assessment should handle any sample rate by computing metrics in the time/frequency domain without assuming a specific rate, resampling internally only when a metric requires it (e.g., octave-band RT60).
- **Pipeline run produced only partial artifacts**: If one stage failed and did not produce its output file, the report should show that stage's section as "Skipped — artifact not found" rather than omitting the section entirely.
- **Extremely long audio (> 10 minutes)**: Spectral analysis and waveform rendering should downsample or window intelligently to keep report generation time and HTML file size reasonable (< 50 MB total). When audio exceeds 5 minutes, the system automatically reduces waveform rendering resolution (max 10,000 points per channel per chart), downsamples spectrogram frequency resolution (max 512 FFT bins), and uses a lower audio preview bitrate (16 kbps mono) to stay within size limits while keeping all metric computations intact.
- **Stereo or multi-channel intermediates**: Some stages may produce multi-channel outputs (e.g., 4-channel FOA). Metrics should be computed on a per-channel basis or on a downmixed mono representation, clearly noted in the report.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST generate a single self-contained HTML report from a completed pipeline run directory, with no external dependencies (CSS, JS, fonts, or images loaded from the network).
- **FR-002**: The report MUST contain a dedicated section for each pipeline stage that produced artifacts: extraction, acoustic priors, and spatialization.
- **FR-003**: For the **extraction stage**, the report MUST compute and display:
  - **Waveform comparison chart**: overlaid or adjacent waveforms of the noisy input, ClearerVoice output, and reference audio (if provided)
  - **Spectrogram comparison**: pre- and post-extraction spectrograms
  - **SNR improvement** (dB): estimated as `10*log10(var(clean_output) / var(residual))`, where residual = output − reference (reference required)
  - **SegSNR** (dB): frame-based SNR averaged over 20ms windows (reference required)
  - **Correlation coefficient** (Pearson r): between output and reference waveforms (reference required)
  - When reference is absent, display "Reference audio not provided" in place of SNR/SegSNR/correlation metrics
- **FR-004**: For the **acoustic priors stage**, the report MUST compute and display:
  - If the artifact is a WAV file (real NeRAF RIR):
    - **Schröder energy decay curve**: backward-integrated squared impulse response, plotted on a dB scale vs. time
    - **RT60** (seconds): time for energy to decay from -5 dB to -65 dB, estimated via linear regression on the Schröder curve between -5 and -25 dB and extrapolated
    - **EDT** (seconds): early decay time, estimated as 6× the time for -10 dB decay from the peak, using the initial 10 dB slope
    - **C50** (dB): clarity index, `10*log10(energy_first_50ms / energy_after_50ms)`
    - **DRR** (dB): direct-to-reverberant ratio, `10*log10(peak² / mean_squared_energy_of_tail)`, where tail starts at the first local minimum after the direct peak
    - All metrics MUST be labeled with their expected ranges (e.g., "RT60 typical range for small rooms: 0.2–0.6s")
  - If the artifact is a JSON file (fallback mode) or has no WAV content, the stage MUST display "Fallback Mode — no acoustic metrics available" with the JSON structural content summarized, and no acoustic decay metrics computed
- **FR-005**: For the **spatialization stage**, the report MUST compute and display:
  - **Waveform comparison**: clean voice input vs. spatialized output, overlaid or adjacent
  - **Spectrum comparison**: pre- and post-spatialization magnitude spectra
  - **RMS energy** (dBFS), **peak amplitude** (dBFS), and **crest factor** (peak/RMS ratio in dB)
  - **Estimated tail duration** (seconds): time from the last peak above -20 dBFS to the point where the signal envelope drops below -60 dBFS — as a proxy for the convolution tail
- **FR-006**: Every metric MUST be accompanied by:
  - A numeric value with appropriate units and precision (e.g., "RT60 = 0.315 s")
  - A visual indicator (green check / orange warning / red cross) based on whether the value falls within the expected range for that metric
  - When the metric is outside the expected range, a human-readable suggestion for what might be wrong
- **FR-007**: The report MUST include an overall summary at the top with:
  - Pipeline run ID, timestamp, and input audio metadata (filename, duration, sample rate, channel count)
  - A pass/warn/fail badge per stage
  - An overall quality score or grade (e.g., "All stages within expected ranges" / "Warnings in 1 stage" / "Failures detected")
- **FR-008**: The system MUST accept a pipeline run directory path and an optional clean reference audio path as input, compute all metrics, and produce the HTML report at a user-specified output path. During generation, the system MUST output stage-level progress messages to stderr (e.g., "Computing extraction metrics...", "Rendering acoustic priors charts...") and print the final report file path to stdout upon completion.
- **FR-009**: For each audio artifact referenced in the report, the system MUST embed a small playable audio preview (first 10 seconds, base64-encoded as a data URI) so the operator can listen directly in the report.
- **FR-010**: Spectrogram and waveform charts MUST be rendered as inline vector graphics (SVG) or canvas elements with labeled axes (time in seconds, frequency in Hz or kHz, amplitude in dBFS).

### Audio and Model Contracts

- **Input**: A completed pipeline run directory containing `run-summary.json` and the stage artifact files it references (WAV for extraction output, WAV or JSON for acoustic priors, WAV for spatialization). Optionally, a separate clean reference WAV file path for extraction quality metrics.
- **Intermediate Artifacts Read**: The report reads but does not modify any pipeline artifacts. It accesses `clean_target_voice.wav`, `neraf_rir.wav` or `acoustic_priors.json`, and `target_spatial_foa.wav` from the standard run directory layout.
- **Output**: A single self-contained HTML file with embedded CSS, JavaScript, and base64-encoded audio snippets. All charting uses client-side JavaScript (no server-side rendering required for viewing).
- **Model Dependencies**: None — the assessment module is purely analytical. It does not load or invoke any AI models. It depends only on numerical computation libraries (numpy, scipy) for metric calculation.
- **Verification Criteria**: The report itself is the verification artifact. A companion check verifies that the HTML file (a) parses without errors, (b) contains all required metric sections, and (c) renders charts when opened in a headless browser.

### Key Entities

- **Acoustic Quality Report**: The generated HTML file. Contains a header with run metadata, a summary section, and one assessment section per pipeline stage. Each assessment section has metric tables, waveform/spectrogram charts, and embedded audio players.
- **Stage Assessment**: A sub-section of the report corresponding to one pipeline stage (extraction, acoustic priors, spatialization). It includes a stage status badge, a "before" visualization, an "after" visualization, a metric table with numeric values and visual indicators, and optional warning messages.
- **Acoustic Metric**: A single measurement computed from audio data. Has a name (e.g., "RT60"), a numeric value with units, a reference range, a status (pass/warn/fail), and an optional human-readable interpretation.
- **Audio Preview Snippet**: A base64-encoded WAV data URI embedded in the report HTML, limited to the first 10 seconds of an artifact for file size control, rendered as an HTML `<audio>` element.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: An operator can generate a complete acoustic quality report from a finished pipeline run in under 30 seconds of computation time for audio inputs up to 5 minutes in duration (excluding ClearVoice model loading time, which is not part of assessment).
- **SC-002**: The generated HTML report contains at least 12 distinct quantitative metrics across the three pipeline stages (extraction: SNR, SegSNR, correlation; acoustic priors: RT60, EDT, C50, DRR; spatialization: RMS, peak, crest factor, tail duration, plus at least one per-stage spectral metric).
- **SC-003**: Every metric in the report is accompanied by a green/orange/red status indicator based on the value falling within, marginally outside, or significantly outside the expected range for that metric type.
- **SC-004**: The report HTML file size is under 20 MB for pipeline runs with up to 5 minutes of input audio, including all embedded charts and audio previews.
- **SC-005**: When a clean reference audio is provided alongside the pipeline run, the extraction section includes the SNR improvement and correlation metrics. When no reference is provided, those metrics are omitted with a clear note.
- **SC-006**: 95% of deliberately corrupted pipeline artifacts (silent output, zero-length RIR, clipped spatialization) are flagged with at least one red fail indicator in the report.

## Assumptions

- The assessment module has access to the same Python environment as the pipeline (numpy, scipy, soundfile are available).
- Pipeline run directories follow the standard layout produced by `run_pipeline()` (with the recent `soundfile`-based I/O changes from spec 005 development).
- The HTML report does not need to support Internet Explorer; modern browsers (Chrome, Firefox, Edge, Safari from 2022+) are sufficient.
- Audio previews embedded in the report use the WAV format as a base64 data URI, which is supported by all modern browsers' `<audio>` elements.
- For the extraction stage, the "noisy input" file is the source audio file referenced in `run-summary.json` — if that file is no longer accessible, extraction before/after comparison is skipped with a note.
- The expected value ranges for each metric are based on general room acoustics and speech processing literature; they are advisory thresholds, not hard pass/fail criteria. The operator can adjust thresholds in a future configuration mechanism.
- Spectrograms use a standard STFT with Hann window, 1024-point FFT, and 50% overlap — these are reasonable defaults for speech-band audio.
