# Implementation Plan: Acoustic Quality Assessment

**Branch**: `005-acoustic-quality-assessment` | **Date**: 2026-07-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/005-acoustic-quality-assessment/spec.md`

## Summary

Add a post-pipeline acoustic quality assessment module that reads a completed pipeline run directory, computes 12+ quantitative metrics across all three stages (extraction SNR/SegSNR/correlation, acoustic priors RT60/EDT/C50/DRR, spatialization RMS/peak/crest/tail), and generates a single self-contained HTML report with inline charts, metric tables, actionable warnings, and embedded audio previews. The report requires no internet connection to view and can be archived or shared.

## Technical Context

**Language/Version**: Python 3.11+
**Primary Dependencies**: numpy, scipy, soundfile (already in project); no new server/framework dependencies — HTML generation uses string templating, client-side charts use inline vanilla JavaScript + Canvas/SVG
**Storage**: Read-only access to pipeline run directories; writes a single HTML file
**Testing**: pytest (existing project standard)
**Target Platform**: Windows 11 (primary), cross-platform Python (macOS/Linux compatible)
**Project Type**: CLI tool — new subcommand `quality-report` under existing `audio_pipeline.cli`
**Performance Goals**: Report generation < 30s for ≤ 5 min audio (SC-001); HTML < 20 MB (SC-004)
**Constraints**: No model loading during assessment; offline-capable HTML output; embedded audio limited to first 10s per artifact
**Scale/Scope**: Single report per pipeline run; handles up to 10 min input audio

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment | Status |
|-----------|-----------|--------|
| **I. Target Speaker Fidelity** | This feature is a measurement tool — it does not transform audio. It quantifies how well the existing pipeline preserves the target speaker via SNR/correlation metrics. No regression to speaker fidelity. | ✅ PASS |
| **II. Modular Pipeline Contracts** | The quality report reads stage artifacts via the existing `run-summary.json` contract and standard file layout. It documents its own input contract (run dir + optional reference) and output contract (HTML report). Does not alter pipeline boundaries. | ✅ PASS |
| **III. Reproducible Model Integration** | The assessment module loads zero AI models. It depends only on numpy/scipy/soundfile for numerical analysis. The report records which model/checkpoint produced each artifact (read from `run-summary.json`) for traceability. | ✅ PASS |
| **IV. Testable Audio Quality Gates** | This feature IS the quality gate. Every metric has a defined computation method, expected range, and pass/warn/fail threshold. Representative test cases (silent input, corrupt RIR, clipped output) are defined in spec SC-006. | ✅ PASS |
| **V. Observability and Resource Governance** | Progress reported to stderr during generation. Report includes run metadata, device used, checkpoint names, and artifact paths. Resource constraints declared: < 30s compute, < 20 MB output, no GPU required. | ✅ PASS |

**Gate Result**: All 5 principles PASS. No violations to justify.

## Project Structure

### Documentation (this feature)

```text
specs/005-acoustic-quality-assessment/
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output
└── tasks.md             # Phase 2 output (/speckit-tasks)
```

### Source Code (repository root)

```text
src/audio_pipeline/
├── quality_assessment.py    # NEW: metric computation + HTML report generation
├── cli.py                   # MODIFIED: add `quality-report` subcommand
├── pipeline.py              # UNCHANGED
├── verification.py          # UNCHANGED (structural checks remain)
├── stages/                  # UNCHANGED
└── ...
```

**Structure Decision**: Single new module `quality_assessment.py` under existing `src/audio_pipeline/` package. The CLI extension is a small addition to `cli.py`. No new directories, no new packages. This follows the project's existing pattern: each major capability (verification, scene_selection, model_adapters) is a single module with a CLI subcommand.

## Complexity Tracking

> No constitution violations to justify.
