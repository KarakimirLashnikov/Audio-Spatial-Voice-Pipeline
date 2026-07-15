# Tasks: Acoustic Quality Assessment

**Input**: Design documents from `/specs/005-acoustic-quality-assessment/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: The spec does not include explicit test-first requirements, but constitution principles IV (Testable Audio Quality Gates) and V (Observability) require verification. Contract validation tasks are included for the output schema and metric thresholds. Unit tests are included for each metric computation function since these are numerical DSP algorithms that must be verified.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel because it touches different files and has no dependency on incomplete tasks in the same phase
- **[Story]**: User story label for traceability (US1, US2, US3, US4)
- Every task includes an exact repository path

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create the quality assessment module skeleton and define metric thresholds configuration.

- [ ] T001 Create quality assessment module skeleton with dataclasses (QualityReport, StageAssessment, AcousticMetric, ChartData per data-model.md) and public function stubs in src/audio_pipeline/quality_assessment.py
- [ ] T002 [P] Add metric threshold configuration fixture from contracts/metric-thresholds.schema.json in tests/fixtures/metric-thresholds.json
- [ ] T003 [P] Add quality report output schema validation helpers in tests/contract/test_quality_report_helpers.py

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core metric computation functions, HTML template, and CLI integration — everything User Stories need.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [ ] T004 Implement audio loading and format detection: read WAV via soundfile, detect JSON fallback artifacts, extract source audio metadata from run-summary.json in src/audio_pipeline/quality_assessment.py
- [ ] T005 Implement Schröder backward integration, RT60, and EDT computation from RIR WAV data in src/audio_pipeline/quality_assessment.py
- [ ] T006 [P] Implement C50 and DRR computation from RIR WAV data in src/audio_pipeline/quality_assessment.py
- [ ] T007 [P] Implement SNR, SegSNR, and Pearson correlation computation for extraction stage (with reference audio) in src/audio_pipeline/quality_assessment.py
- [ ] T008 [P] Implement RMS energy, peak amplitude, crest factor, and tail duration computation for spatialization stage in src/audio_pipeline/quality_assessment.py
- [ ] T009 Implement metric-to-status mapping: compare computed values against thresholds, assign pass/warn/fail/na status, generate interpretation and suggestion text in src/audio_pipeline/quality_assessment.py
- [ ] T010 Implement STFT spectrogram computation (Hann window, 1024-pt FFT, 50% overlap) and waveform downsampling for chart data in src/audio_pipeline/quality_assessment.py
- [ ] T011 Implement base64 WAV encoding for audio preview snippets (first 10s, 16-bit PCM, resampled to 16kHz if needed) in src/audio_pipeline/quality_assessment.py
- [ ] T012 Implement `quality-report` CLI subcommand with --run-dir, --reference, --output arguments in src/audio_pipeline/cli.py
- [ ] T013 Implement overall grade computation: aggregate per-stage pass/warn/fail into a single overall_grade in src/audio_pipeline/quality_assessment.py

**Checkpoint**: All metric computation functions and CLI entry point exist; user story implementation can now begin.

---

## Phase 3: User Story 1 - Pipeline Operator Reviews Acoustic Quality Report (Priority: P1) 🎯 MVP

**Goal**: Generate a complete HTML report with per-stage metric tables, numeric values, before/after visual charts, and an overall pass/warn/fail summary that correctly flags corrupted inputs.

**Independent Test**: Run the pipeline with synthetic demo audio, generate the report, open in browser, verify (a) metric tables with values, (b) waveform/spectrogram/decay-curve charts, (c) overall summary correctly flags a deliberately corrupted input (e.g., silent extraction output).

### Implementation for User Story 1

- [ ] T014 [US1] Implement HTML report generator: produce self-contained HTML with embedded CSS (dark theme, responsive layout) and the overall summary header (run metadata, per-stage status badges, overall grade) in src/audio_pipeline/quality_assessment.py
- [ ] T015 [US1] Implement extraction stage HTML section: metric table (SNR/SegSNR/correlation with pass/warn/fail indicators) + spectrogram comparison chart (before/after in adjacent canvases) in src/audio_pipeline/quality_assessment.py
- [ ] T016 [US1] Implement acoustic priors stage HTML section: metric table (RT60/EDT/C50/DRR) + Schröder decay curve chart with -60dB threshold line and EDT slope annotation in src/audio_pipeline/quality_assessment.py
- [ ] T017 [US1] Implement spatialization stage HTML section: metric table (RMS/peak/crest/tail) + pre/post spectrum comparison chart in src/audio_pipeline/quality_assessment.py
- [ ] T018 [US1] Implement inline Canvas JavaScript for all chart types (waveform overlay, spectrogram, Schröder decay curve, spectrum comparison) — embedded as <script> tags in the HTML, zero external dependencies in src/audio_pipeline/quality_assessment.py
- [ ] T019 [US1] Wire up orchestrator: read run-summary.json, dispatch per-stage metric computation, render HTML sections, write final file, report progress to stderr in src/audio_pipeline/quality_assessment.py

**Checkpoint**: User Story 1 is independently functional — an operator can run `python -m audio_pipeline.cli quality-report runs/<id>` and get a complete HTML report with all metric tables and charts.

---

## Phase 4: User Story 2 - Operator Compares Before/After for Each Stage (Priority: P1)

**Goal**: Every chart shows clear before/after comparisons. Extraction shows noisy→clean→reference waveforms overlaid. Acoustic priors shows the full Schröder curve. Spatialization shows input→output spectra side by side.

**Independent Test**: Generate a report and visually confirm that for each of the three stages, at least two visual elements are presented side-by-side (waveforms, spectrograms, or spectra) labeled "before" and "after" with distinguishable differences.

### Implementation for User Story 2

- [ ] T020 [US2] Implement extraction waveform overlay chart: noisy input (gray), ClearerVoice output (blue), reference (green, if available) on a single time-aligned canvas in src/audio_pipeline/quality_assessment.py
- [ ] T021 [US2] Implement spectrogram comparison rendering: two side-by-side canvases with synchronized color scale (-80 to 0 dB), time-aligned axes, labeled "Before" and "After" in src/audio_pipeline/quality_assessment.py
- [ ] T022 [US2] Implement spectrum comparison chart: pre- and post-spatialization magnitude spectra overlaid as line plots on a single canvas with frequency axis in Hz/kHz in src/audio_pipeline/quality_assessment.py
- [ ] T023 [US2] Add axis labels, legends, and color key annotations to all charts (time in seconds, frequency in Hz or kHz, amplitude in dBFS, decay in dB) in src/audio_pipeline/quality_assessment.py

**Checkpoint**: All charts have proper before/after labeling and comparison elements.

---

## Phase 5: User Story 3 - Operator Gets Actionable Warnings (Priority: P2)

**Goal**: Every out-of-range metric shows a green/orange/red indicator and a human-readable suggestion. The report includes warning messages that explain possible causes and corrective actions.

**Independent Test**: Artificially degrade one stage (silent RIR, distant listener position, mismatched reference audio), generate the report, and verify the relevant metric shows the correct colored indicator and a suggestion text.

### Implementation for User Story 3

- [ ] T024 [US3] Implement per-metric threshold evaluation: compare computed value against pass/warn/fail ranges from metric-thresholds contract, assign status and generate interpretation text in src/audio_pipeline/quality_assessment.py
- [ ] T025 [US3] Implement suggestion generation for out-of-range metrics: map each (metric_name, fail_mode) to a specific human-readable suggestion string (e.g., "RT60 too short → Check NeRAF scene checkpoint") in src/audio_pipeline/quality_assessment.py
- [ ] T026 [US3] Implement visual status indicators in HTML: green check (✓), orange warning (⚠), red cross (✗) with CSS styling, displayed next to each metric value and in the stage header badge in src/audio_pipeline/quality_assessment.py
- [ ] T027 [US3] Implement per-stage warning summary: collect all warnings for a stage and display them in a collapsible alert box below the metric table in src/audio_pipeline/quality_assessment.py

**Checkpoint**: All metrics have colored status indicators and actionable suggestions.

---

## Phase 6: User Story 4 - Report Works Standalone (Priority: P3)

**Goal**: The HTML report is fully self-contained — zero external CSS/JS/font/image requests. It works offline and can be moved to any machine without breaking.

**Independent Test**: Generate a report, disconnect from the internet, open it in a fresh browser, verify all charts render and audio players work. Move the file to a different directory and repeat.

### Implementation for User Story 4

- [ ] T028 [US4] Implement base64 audio preview embedding: encode first 10s of each artifact as PCM WAV data URI, insert as <audio> element src in the report HTML in src/audio_pipeline/quality_assessment.py
- [ ] T029 [US4] Verify and enforce zero-external-dependency policy: ensure all CSS is inline in <style>, all JS is inline in <script>, no CDN URLs, no external font references, no external image sources in src/audio_pipeline/quality_assessment.py
- [ ] T030 [US4] Implement auto-downsampling for long audio: when input > 5 min, reduce waveform points to ≤ 10k/chart, cap spectrogram FFT at 512 bins, limit audio preview to 16 kbps mono in src/audio_pipeline/quality_assessment.py
- [ ] T031 [US4] Add edge case handling: silent input (flag, don't crash), very short audio < 1s (skip SegSNR, note duration), stereo/multi-channel downmix (compute on mono, note in report), missing stage artifacts (show "Skipped — artifact not found") in src/audio_pipeline/quality_assessment.py

**Checkpoint**: Report is fully portable. All US1-US3 features remain functional.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: Validate the complete feature against contracts, quickstart, and constitution requirements.

- [ ] T032 [P] Add contract test for quality report output schema in tests/contract/test_quality_report_contract.py
- [ ] T033 [P] Add contract test for metric threshold configuration in tests/contract/test_metric_thresholds_contract.py
- [ ] T034 [P] Add unit tests for RT60/EDT computation in tests/unit/test_quality_assessment.py
- [ ] T035 [P] Add unit tests for SNR/SegSNR/correlation computation in tests/unit/test_quality_assessment.py
- [ ] T036 [P] Add unit tests for C50/DRR computation in tests/unit/test_quality_assessment.py
- [ ] T037 [P] Add unit tests for RMS/peak/crest/tail computation in tests/unit/test_quality_assessment.py
- [ ] T038 Add integration test for full report generation (synthetic pipeline run → HTML output → parse and validate) in tests/integration/test_quality_assessment.py
- [ ] T039 [P] Run all existing tests to confirm no regressions: `pytest tests/ -v`
- [ ] T040 Run quickstart.md validation scenarios and record any environment-specific caveats in docs/audio-pipeline.md
- [ ] T041 [P] Update docs/audio-pipeline.md with quality-report usage, metric definitions, and threshold configuration guidance
- [ ] T042 Verify all tasks in specs/005-acoustic-quality-assessment/tasks.md are completed and update checkboxes to [X]

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies; can start immediately.
- **Foundational (Phase 2)**: Depends on Setup completion; blocks all user stories.
- **User Story 1 (Phase 3)**: Depends on Foundational; MVP.
- **User Story 2 (Phase 4)**: Depends on US1 (uses report HTML infrastructure), enhances charts.
- **User Story 3 (Phase 5)**: Depends on US1 (uses metric tables), adds status indicators and suggestions.
- **User Story 4 (Phase 6)**: Depends on US1 (uses report structure), adds portability and edge cases.
- **Polish (Phase 7)**: Depends on all desired user stories being complete.

### User Story Dependencies

- **US1**: Can start after Foundational; no dependency on US2/US3/US4. **This is the MVP.**
- **US2**: Builds on US1's chart rendering; adds comparison overlays and annotations.
- **US3**: Builds on US1's metric tables; adds threshold evaluation and suggestions.
- **US4**: Builds on US1's report; adds offline portability and edge case handling.
- US2, US3, US4 can be developed in any order after US1, but each depends on US1's core report infrastructure.

### Within Each Phase

- Foundation metric functions (T005-T008) can run in parallel — they compute independent metrics from different stage artifacts.
- US1 chart rendering (T015-T018) can run in parallel after T014 (HTML skeleton).
- US2 chart enhancements (T020-T022) can run in parallel.
- US3 components (T024-T027) are sequential — thresholds → suggestions → visual indicators → warning summaries.
- US4 components (T028-T031) can run in parallel with US2/US3 (different concerns).
- Polish tests (T032-T037) can all run in parallel after implementation is stable.

## Parallel Opportunities

- T002 and T003 in Setup phase.
- T005, T006, T007, T008 in Foundational (four independent metric computation functions).
- T015, T016, T017 within US1 (three stage-specific HTML sections).
- T020, T021, T022 within US2 (three chart types).
- T028, T029, T030, T031 within US4 (four independent portability concerns).
- T032 through T037 in Polish (six independent test files).

## Parallel Example: Foundational Phase

```text
Task: "Implement Schröder backward integration, RT60, EDT in quality_assessment.py"
Task: "Implement C50 and DRR computation in quality_assessment.py"
Task: "Implement SNR, SegSNR, Pearson correlation in quality_assessment.py"
Task: "Implement RMS, peak, crest, tail duration in quality_assessment.py"
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 setup.
2. Complete Phase 2 foundational metric functions and CLI integration.
3. Complete Phase 3 User Story 1 (full HTML report with metrics + charts).
4. Validate: `python -m audio_pipeline.cli quality-report runs/<id>` produces a complete HTML report.
5. Stop for review before adding comparison overlays (US2), warnings (US3), and portability (US4).

### Incremental Delivery

1. Setup + Foundational → all metric functions and CLI ready.
2. US1 → complete report with metrics and basic charts (MVP!).
3. US2 → before/after comparisons and chart annotations.
4. US3 → colored status indicators and actionable suggestions.
5. US4 → offline portability, audio previews, edge case handling.
6. Polish → tests, docs, quickstart validation.

### Validation Commands

```powershell
# After MVP (US1):
conda run -n clearvoice python -m audio_pipeline.cli quality-report runs/<run-id>

# After full implementation:
conda run -n clearvoice python -m pytest tests/contract/test_quality_report_contract.py tests/contract/test_metric_thresholds_contract.py tests/unit/test_quality_assessment.py tests/integration/test_quality_assessment.py -v
```

---

## Notes

- All metric computation is pure numpy/scipy — no AI models loaded during assessment.
- The HTML report uses vanilla JavaScript Canvas for charts — no charting library dependency.
- Base64 audio previews are limited to first 10 seconds at 16kHz mono to control file size.
- JSON fallback artifacts (non-NeRAF RIR) produce structural-only display with no acoustic decay metrics.
- When reference audio is absent, extraction SNR/SegSNR/correlation metrics display "Reference not provided" with status `na`.
- Edge cases (silent, short, stereo, missing artifacts) are handled in US4.
- Constitution principle IV (Testable Audio Quality Gates) is satisfied by the report itself being the quality gate artifact.
