# Feature Specification: Configure Local Models

**Feature Branch**: `003-config-local-models`

**Created**: 2026-07-15

**Status**: Draft

**Input**: User description: "Config ClearerVoice / NeRAF / Helix v0.7 in local, the CPU 16GB 8Cores, GPU 4GB RTX3050"

## Clarifications

### Session 2026-07-15

- Q: How should readiness validation use the RTX3050 4GB GPU for model selection? → A: Prefer GPU only for model entries explicitly marked as fitting within 4GB VRAM; otherwise recommend CPU or fallback.
- Q: How should model weights and checkpoints be obtained during local setup validation? → A: Operator provides all local model paths/checkpoints manually; validation never downloads model assets.
- Q: How should NeRAF and Helix v0.7 readiness be classified on 4GB VRAM? → A: Treat NeRAF as fallback-recommended by default unless explicitly marked lightweight/4GB-compatible; treat Helix v0.7 as lightweight-ready when its local asset exists and no explicit over-VRAM estimate is declared.
- Q: What must happen before exporting pipeline-compatible adapter configuration? → A: Readiness validation is required before export; only ready or explicitly fallback-permitted entries can be exported.
- Q: Where should generated readiness reports and exported adapter configs be stored? → A: Store generated readiness reports and adapter configs under ignored local run/output directories such as `runs/<run-id>/`.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Validate Local Model Readiness (Priority: P1)

A pipeline operator can configure local ClearerVoice, NeRAF, and Helix v0.7 model entries for the existing audio pipeline and validate whether the local workstation can run each model within the declared CPU, memory, and GPU constraints.

**Why this priority**: Before running true model stages, the operator needs a safe readiness check that confirms local paths, hardware suitability, model metadata, and fallback decisions without wasting time on a full pipeline run that is likely to fail.

**Independent Test**: Can be tested by providing local configuration entries for all three model families and confirming the readiness report classifies each stage as ready, fallback-recommended, or unavailable with a concrete reason.

**Acceptance Scenarios**:

1. **Given** local configuration entries for ClearerVoice, NeRAF, and Helix v0.7 and declared workstation resources of CPU 16GB memory, 8 CPU cores, and RTX3050 4GB GPU, **When** the operator runs readiness validation, **Then** the system reports whether each model can be used locally, which device is selected, and what resource constraints apply.
2. **Given** a model path is missing or a resource requirement exceeds local capacity, **When** readiness validation runs, **Then** the system marks only that model stage unavailable or fallback-recommended and provides an actionable correction.
3. **Given** all model entries are available but one model is too large for 4GB GPU memory, **When** validation runs, **Then** the system selects CPU or fallback if allowed, or fails readiness for that stage if no safe local option is declared.

---

### User Story 2 - Generate Pipeline-Compatible Local Adapter Configuration (Priority: P2)

A pipeline operator can turn validated ClearerVoice, NeRAF, and Helix v0.7 settings into a local adapter configuration that the existing true-model pipeline can consume without copying model weights into the project.

**Why this priority**: Validation is useful only if it produces a configuration artifact that the pipeline can use consistently for real-model-only and mixed-mode runs.

**Independent Test**: Can be tested by generating a local adapter configuration from validated model settings, then confirming that the existing model adapter config contract accepts it and that no model weights are copied into the project workspace.

**Acceptance Scenarios**:

1. **Given** validated model entries for all three model families, **When** the operator exports the adapter configuration, **Then** the output includes stage mapping, model family, checkpoint/version, source, license or usage constraints, preprocessing summary, supported devices, preferred device, fallback policy, and local asset path or cache location for each stage.
2. **Given** the operator requests real-model-only configuration, **When** any of the three model families is unavailable, **Then** configuration export fails and identifies the blocking stage.
3. **Given** the operator allows mixed-mode configuration, **When** one model is unavailable, **Then** the exported configuration marks the available true-model stages and the fallback-permitted stage explicitly.

---

### User Story 3 - Document Local Setup and Resource Tradeoffs (Priority: P3)

A reviewer or future operator can inspect local setup guidance and understand expected resource tradeoffs for ClearerVoice, NeRAF, and Helix v0.7 on the declared workstation.

**Why this priority**: These model families have different installation, licensing, preprocessing, and resource profiles. Clear setup guidance reduces repeated configuration mistakes and makes local-only operation reviewable.

**Independent Test**: Can be tested by following the local setup guide with placeholder or actual local model paths and confirming that readiness validation and configuration export outcomes are understandable in under five minutes.

**Acceptance Scenarios**:

1. **Given** the operator opens the local setup documentation, **When** they review the hardware and model sections, **Then** they can identify expected CPU/GPU use, memory risks, local asset requirements, and fallback recommendations for each model family.
2. **Given** the operator needs to update a model checkpoint, **When** they follow the documentation, **Then** they know which local path, checkpoint/version, license, preprocessing summary, and verification fields must be updated.

---

### Edge Cases

- ClearerVoice is available locally but NeRAF or Helix v0.7 is missing.
- A model appears installed but the configured checkpoint path is missing or points to a remote URL.
- The RTX3050 4GB GPU is available but a selected model is too large for GPU execution.
- CPU-only execution is possible but expected to be slow for a stage.
- Model license or usage constraints are unknown.
- Model preprocessing requirements conflict with the pipeline audio contracts.
- The operator requests real-model-only mode while any one of the three model families is unavailable.
- Generated configuration would overwrite an existing local configuration file.
- A model requires source media or derived artifacts to leave the local machine.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST allow an operator to declare local configuration entries for ClearerVoice, NeRAF, and Helix v0.7 model families.
- **FR-002**: The system MUST map ClearerVoice to target speaker extraction, NeRAF to acoustic-prior estimation, and Helix v0.7 to spatial audio generation unless a future specification explicitly changes the mapping.
- **FR-003**: The system MUST record declared local workstation resources, including 16GB system memory, 8 CPU cores, and RTX3050 4GB GPU, as the resource baseline for readiness validation; GPU readiness is allowed only for model entries explicitly marked as fitting within 4GB VRAM.
- **FR-004**: The system MUST validate operator-provided local model asset paths or cache locations, reject remote URL or cloud storage locations for model assets, and never download missing model assets during readiness validation.
- **FR-005**: The system MUST validate that each model entry includes model family, source, checkpoint/version, license or usage constraints, preprocessing summary, local asset path or cache location, supported devices, preferred device, and fallback policy.
- **FR-006**: The system MUST classify each model stage readiness as ready, fallback-recommended, or unavailable with a reason and actionable correction; NeRAF MUST be fallback-recommended by default on 4GB VRAM unless the entry is explicitly marked lightweight or 4GB-compatible, while Helix v0.7 MUST be ready when its local asset exists and no explicit over-VRAM estimate is declared.
- **FR-007**: The system MUST fail real-model-only configuration export when any of ClearerVoice, NeRAF, or Helix v0.7 is unavailable or unsafe for the declared local resources.
- **FR-008**: The system MUST support mixed-mode configuration export when fallback is explicitly allowed and unavailable or resource-constrained stages are clearly marked.
- **FR-009**: The system MUST ensure exported adapter configuration conforms to the true-model adapter configuration contract used by the pipeline and is generated only after readiness validation from entries classified as ready or explicitly fallback-permitted.
- **FR-010**: The system MUST store generated readiness reports and exported adapter configurations under ignored local run or output directories such as `runs/<run-id>/`, and MUST NOT copy model weights, checkpoints, source media, generated audio, or reports into tracked project files.
- **FR-011**: The system MUST preserve local-only operation and reject any setup path that requires uploading source media, model-generated artifacts, reports, logs, or model metadata.
- **FR-012**: The system MUST provide setup documentation that explains resource expectations, fallback recommendations, and required metadata for each model family.
- **FR-013**: The system MUST provide an overwrite-protection behavior for generated local configuration files unless the operator explicitly requests replacement.

### Audio and Model Contracts *(include for audio/model features)*

- **Input Audio/Media**: The configured models must support the existing local noisy monaural source media, target speaker reference, and user-provided target 3D position workflow. Any preprocessing that changes sample rate, channel count, loudness, segmentation, or time alignment must be declared before the model is marked ready.
- **Intermediate Artifacts**: ClearerVoice readiness covers clean target voice output requirements. NeRAF readiness covers structured acoustic-prior output with declared units and relationship to the source media. Each intermediate artifact must remain local and reviewable.
- **Output Audio**: Helix v0.7 readiness covers spatial audio output with declared format, sample rate, duration, bit depth or dtype, channel count, and FOA channel convention/order when FOA is produced.
- **Model Dependencies**: ClearerVoice, NeRAF, and Helix v0.7 entries must declare source, checkpoint/version, license or usage constraints, local asset path or cache location, supported devices, preferred device, preprocessing summary, and fallback behavior.
- **Verification Criteria**: Readiness validation must check local path validity, required metadata completeness, declared hardware constraints, local-only operation, adapter configuration contract compatibility, and availability of fallback when a model is unavailable or resource-constrained.

### Key Entities *(include if feature involves data)*

- **Local Hardware Profile**: Represents the operator's workstation resource baseline, including system memory, CPU core count, GPU model, GPU memory, and permitted execution devices.
- **Local Model Setup Entry**: Represents one configured model family with source, checkpoint/version, usage constraints, local asset path/cache, preprocessing summary, supported devices, preferred device, and fallback policy.
- **Model Readiness Report**: Represents readiness classification for ClearerVoice, NeRAF, and Helix v0.7, including selected device, resource assessment, failure or fallback reason, actionable correction, and local ignored output path.
- **Exported Adapter Configuration**: Represents the pipeline-compatible configuration generated after readiness validation from local model setup entries that are ready or explicitly fallback-permitted, stored under an ignored local run or output directory.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of readiness reports classify ClearerVoice, NeRAF, and Helix v0.7 individually as ready, fallback-recommended, or unavailable with an actionable reason.
- **SC-002**: 100% of exported real-model-only configurations include valid entries for all three model families and fail export if any one is unavailable.
- **SC-003**: 100% of exported mixed-mode configurations identify which stages use true models and which stages require fallback.
- **SC-004**: 100% of model setup entries reject remote model asset locations and accept only local filesystem paths or local cache locations.
- **SC-005**: A pipeline operator can determine the selected device, resource risk, and next corrective action for each model family in under five minutes from the readiness report.
- **SC-006**: No model weights, checkpoints, generated media, reports, or logs are copied into tracked project files during setup, validation, or export.

## Assumptions

- The local workstation baseline for this feature is 16GB system memory, 8 CPU cores, and an RTX3050 GPU with 4GB VRAM.
- ClearerVoice is the target speaker extraction model family, NeRAF is the acoustic-prior model family, and Helix v0.7 is the spatial audio generation model family.
- Model weights and checkpoints are obtained manually by the operator according to each provider's license and are referenced by local path or local cache location; readiness validation never downloads missing assets.
- The RTX3050 4GB GPU may be used only for model entries explicitly marked as fitting within 4GB VRAM; otherwise readiness validation recommends CPU execution or fallback for resource-constrained stages. NeRAF defaults to fallback-recommended on this GPU unless a lightweight or 4GB-compatible checkpoint is declared; Helix v0.7 is treated as lightweight-ready when its local asset exists and no explicit over-VRAM estimate is declared.
- Remote model execution, cloud upload, automatic public download, committing model assets to git, and storing generated readiness reports or exported local adapter configs in tracked project files are out of scope.
- Existing true-model adapter contracts, local artifact policy, verification reports, and fallback pipeline behavior remain authoritative.
