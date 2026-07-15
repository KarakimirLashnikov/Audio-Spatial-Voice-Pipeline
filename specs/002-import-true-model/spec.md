# Feature Specification: Import True Model

**Feature Branch**: `002-import-true-model`

**Created**: 2026-07-15

**Status**: Draft

**Input**: User description: "import true model"

## Clarifications

### Session 2026-07-15

- Q: Which true model stages must be in scope for the first implementation? → A: Integrate true model adapters for all three stages: target speaker extraction, acoustic-prior estimation, and spatial audio generation.
- Q: How should model assets and checkpoints be supplied for true-model runs? → A: Users provide local paths or local cache locations for all model assets; weights are not copied into the project.
- Q: What should real-model-only mode require when any required stage adapter is unavailable? → A: Real-model-only mode requires all three stage adapters; if any is unavailable, the run fails before success.
- Q: What validation level is required before real-model outputs can be treated as successful? → A: Real-model outputs must pass objective audio contracts and representative smoke tests; listening review is recorded separately.
- Q: Where should model identity, preprocessing, and local asset paths be pinned? → A: Each adapter configuration must pin model family, checkpoint/version, source, license/usage constraints, preprocessing, and local asset paths.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Run With Real Model Adapters (Priority: P1)

A pipeline operator can configure approved real model-backed adapters for target speaker extraction, acoustic-prior estimation, and spatial audio generation, then run the existing local pipeline with those adapters instead of deterministic fallback behavior.

**Why this priority**: The current workflow proves the end-to-end contract with deterministic local fallbacks. The next highest value is allowing the same workflow to use true model outputs while preserving verification and local artifact guarantees.

**Independent Test**: Can be tested by enabling real-model mode for a default or user-provided sample and confirming that each selected model-backed stage produces a contract-valid local artifact with model metadata recorded in the run summary and verification report.

**Acceptance Scenarios**:

1. **Given** real model adapters are configured and required model assets are available locally, **When** the operator runs the pipeline in real-model mode, **Then** the pipeline uses model-backed outputs for configured stages and records selected model family, checkpoint/version, source, device, preprocessing, and fallback status.
2. **Given** a real model stage succeeds, **When** verification runs, **Then** the produced artifact must satisfy the same mandatory audio and file contracts as fallback-generated artifacts.
3. **Given** a model-backed stage is not configured for a stage, **When** fallback is explicitly allowed, **Then** the run may use deterministic fallback for that stage while clearly marking the stage as fallback in the summary and report.

---

### User Story 2 - Diagnose Model Setup and Runtime Failures (Priority: P2)

A pipeline operator can quickly identify missing model assets, invalid configuration, unsupported devices, preprocessing mismatches, and model runtime errors without losing partial artifacts from earlier stages.

**Why this priority**: Real model integration introduces external dependencies and resource constraints. Operators need actionable diagnosis to make the feature usable on local workstations.

**Independent Test**: Can be tested by intentionally providing an unavailable model asset or unsupported runtime setting and confirming that the run fails safely, preserves prior artifacts, reports the failing stage, and provides an actionable correction.

**Acceptance Scenarios**:

1. **Given** a required model checkpoint is unavailable, **When** the operator starts a real-model run without fallback permission, **Then** the run fails before reporting success and names the missing resource plus the affected stage.
2. **Given** the selected accelerator is unavailable or lacks required resources, **When** the model stage starts, **Then** the run reports the selected device, the failure reason, and a suggested CPU or configuration fallback if supported.
3. **Given** a model stage fails after earlier stages produced artifacts, **When** the run ends, **Then** all completed artifacts and failure logs remain local and inspectable under the run directory.

---

### User Story 3 - Compare Real Model Outputs Against Fallback Baselines (Priority: P3)

A reviewer can compare real model-backed artifacts with deterministic fallback artifacts for the same representative input to assess quality, reproducibility, and contract compliance before relying on the model-backed path.

**Why this priority**: Real models should improve product value, but reviewers need a repeatable way to detect regressions and understand differences from the existing baseline.

**Independent Test**: Can be tested by running the same representative sample once with fallback stages and once with real model-backed stages, then confirming that both runs produce comparable verification reports and review metadata.

**Acceptance Scenarios**:

1. **Given** fallback and real-model runs for the same input, **When** the reviewer opens their reports, **Then** they can identify differences in selected models, artifact paths, duration, channel count, and verification outcomes.
2. **Given** a real-model artifact violates a mandatory contract, **When** comparison is performed, **Then** the real-model run is marked failed and the fallback baseline remains available for diagnosis.

---

### Edge Cases

- Real model dependencies are installed but a checkpoint or weight file is missing.
- Model license or usage constraints are unknown or incompatible with local processing.
- A model produces an unreadable, silent, wrong-channel, or duration-mismatched artifact.
- Real model inference exceeds local CPU/GPU memory or runtime limits.
- A stage supports true model execution while another stage still requires deterministic fallback.
- Preprocessing required by the model changes sample rate, channel count, loudness, or timing alignment.
- Two runs target the same output directory or run identifier.
- The operator requests real-model-only execution while at least one stage lacks a configured real model.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST allow an operator to choose real-model execution for supported pipeline stages while retaining deterministic fallback as an explicitly reported option.
- **FR-002**: The system MUST support independent real model configuration for target speaker extraction, acoustic-prior estimation, and spatial audio generation stages.
- **FR-003**: The system MUST validate that each adapter configuration pins required model assets, licenses or usage constraints, preprocessing requirements, local asset paths or cache locations, and local runtime resources before a model-backed stage is treated as available.
- **FR-004**: The system MUST record selected model family, model source, checkpoint/version, preprocessing summary, selected device, and fallback status for every stage in the run summary.
- **FR-005**: The system MUST keep all model inputs, intermediate artifacts, final audio outputs, summaries, reports, logs, and model metadata local unless a future specification explicitly permits external transfer.
- **FR-006**: The system MUST fail a real-model-only run before success when any of the three required stage adapters is unavailable, misconfigured, or missing required local assets.
- **FR-007**: The system MUST preserve completed artifacts and write an actionable failure reason when a real model stage fails.
- **FR-008**: The system MUST verify real model outputs with the same mandatory audio, artifact, reproducibility, and representative smoke-test checks used by the existing verified pipeline before marking a real-model run successful.
- **FR-009**: The system MUST identify whether each artifact was produced by a real model, deterministic fallback, or a mixed-mode dependency chain.
- **FR-010**: The system MUST provide a repeatable representative-sample workflow for comparing real model-backed outputs against fallback outputs.
- **FR-011**: The system MUST reject or fail verification for real model artifacts that are missing, unreadable, silent, wrong-channel, missing required channel convention, or duration-mismatched beyond the accepted tolerance.
- **FR-012**: The system MUST expose enough setup and runtime status for an operator to determine the next corrective action in under five minutes for common model configuration failures.
- **FR-013**: The system MUST record any listening-review checklist or notes separately from automated success status so subjective review cannot override failed mandatory contracts.

### Audio and Model Contracts *(include for audio/model features)*

- **Input Audio/Media**: Real model-backed stages use the same local noisy monaural source media, target speaker reference, and user-provided target 3D position accepted by the existing verified pipeline. Preprocessing must declare any sample-rate, loudness, segmentation, channel, or alignment changes.
- **Intermediate Artifacts**: Target speaker extraction must produce a clean voice artifact with duration, sample rate, channel count, readability, non-silence, model provenance, and preprocessing metadata. Acoustic-prior estimation must produce a structured local artifact that declares scene-prior values, units, source model metadata, and relationship to the source media.
- **Output Audio**: Spatial audio output must declare format, sample rate, bit depth or dtype, duration, channel count, and FOA channel convention/order when FOA output is produced.
- **Model Dependencies**: Each adapter configuration must pin model family, checkpoint or version, source, license or usage constraints, required local asset path or cache location, preprocessing requirements, supported devices, and fallback behavior. Model weights are referenced from user-provided local locations and are not copied into the project workspace.
- **Verification Criteria**: Verification must repeat mandatory artifact checks, audio readability checks, non-silence checks, channel layout checks, duration alignment checks, local-only path checks, model metadata completeness checks, and representative smoke tests for real model-backed runs. Listening review may be recorded as separate review metadata but is not required for automated success.

### Key Entities *(include if feature involves data)*

- **Model Adapter Configuration**: Represents the pinned model family, checkpoint/version, source, license or usage constraints, user-provided local asset path or cache location, preprocessing requirements, supported devices, runtime device preference, and fallback permission for one pipeline stage.
- **Model Runtime Status**: Represents setup validation, selected device, resource availability, stage start/completion status, failure reason, and actionable correction for a model-backed stage.
- **Model-Backed Stage Artifact**: Represents a clean voice, acoustic-prior, or spatial audio artifact produced by a true model, including model provenance and contract metadata.
- **Baseline Comparison**: Represents the relationship between a deterministic fallback run and a real-model run for the same input, including shared input references and verification outcomes.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of successful real-model runs include complete model provenance for every stage: model family, source, checkpoint/version, preprocessing summary, selected device, and fallback status.
- **SC-002**: 100% of missing model asset or unavailable runtime failures identify the failing stage, unavailable resource, and at least one actionable correction in the run summary or verification report.
- **SC-003**: 100% of real model-produced audio artifacts pass the same mandatory readability, non-silence, duration, channel contract, and representative smoke-test checks required by the verified fallback pipeline before a run can be marked successful.
- **SC-004**: A reviewer can determine whether each stage used a real model or fallback in under five minutes using only local run artifacts.
- **SC-005**: The representative-sample comparison workflow produces both fallback and real-model verification reports for the same input without overwriting existing artifacts.
- **SC-006**: No source media, model-generated artifacts, reports, logs, or model metadata are uploaded, exported, or published during normal local execution.

## Assumptions

- The initial true-model integration targets all three pipeline stages identified by the project documentation: target speaker extraction, acoustic-prior estimation, and generative spatial audio.
- Operators are responsible for obtaining any model weights, checkpoints, licenses, and permissions required by third-party model providers, then pinning those assets and preprocessing details in the relevant adapter configuration.
- Deterministic fallback remains available for development, testing, and mixed-mode runs, but real-model-only execution requires all three stage adapters to be available and contract-valid.
- Real model assets are user-provided local files or locally cached resources referenced by path; copying model weights into the project workspace, remote model execution, and cloud upload are out of scope for this feature.
- Existing run summary, verification report, local artifact, overwrite-protection, and failure-preservation behavior remain authoritative for this feature.
