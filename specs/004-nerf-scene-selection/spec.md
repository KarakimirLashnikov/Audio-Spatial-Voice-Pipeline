# Feature Specification: NeRF Scene Selection

**Feature Branch**: `004-nerf-scene-selection`

**Created**: 2026-07-15

**Status**: Draft

**Input**: User description: "使用NeRF官方预训练的6个场景，用户输入声音文件和选择场景等参数"

## Clarifications

### Session 2026-07-15

- Q: Which source defines the six supported official pretrained NeRF scenes? → A: A fixed six-scene subset of official NeRF Synthetic scenes, with stable IDs documented during planning.
- Q: What should fallback mode do when real scene assets are missing? → A: Fallback records scene metadata and produces deterministic placeholder priors/reports, clearly marked as non-real scene priors.
- Q: How should output duration be handled by default? → A: Preserve the accepted input audio duration unless the operator explicitly requests chunking or trimming.
- Q: How should out-of-bounds scene coordinates be handled? → A: Each scene declares coordinate bounds; out-of-bounds source/listener positions fail validation with an actionable correction.
- Q: How should missing scene license or usage metadata be handled? → A: Missing license or usage metadata blocks real-model scene execution; fallback/report-only mode may explain the missing metadata.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Select Official Pretrained Scene (Priority: P1)

A pipeline operator can provide a local input audio file, choose one of six official pretrained NeRF scenes, and receive scene-aware acoustic priors or spatialization-ready scene parameters without preparing a custom scene capture.

**Why this priority**: The six official pretrained scenes are the fastest path to useful local experiments. The operator needs a clear scene choice and audio input path before any acoustic-prior or spatialization output can be trusted.

**Independent Test**: Can be tested by providing a valid local mono or stereo audio file, selecting each official scene by identifier, and confirming that the system accepts valid selections, rejects invalid selections, and records the selected scene in the generated run artifacts.

**Acceptance Scenarios**:

1. **Given** a valid local input audio file and one of the six supported scene identifiers, **When** the operator starts the scene-based workflow, **Then** the system validates the input and records the selected scene, scene metadata, and expected acoustic-prior output path.
2. **Given** an unsupported scene identifier, **When** the operator starts the workflow, **Then** the system refuses the run before inference and lists the six valid scene choices.
3. **Given** the selected official scene assets are missing locally, **When** validation runs, **Then** the system reports the missing scene assets and gives an actionable correction without downloading or uploading any media.

---

### User Story 2 - Configure Scene Parameters (Priority: P2)

A pipeline operator can choose scene parameters such as listener/source position, output duration handling, and whether to use real NeRF-derived priors or deterministic fallback for unavailable scene assets.

**Why this priority**: Scene choice alone is not enough for reproducible spatial audio. Position and fallback choices determine the acoustic-prior interpretation and must be recorded for later verification.

**Independent Test**: Can be tested by running the same input audio against a fixed scene with two different source/listener parameter sets and confirming that the produced metadata and artifact paths differ in a traceable way.

**Acceptance Scenarios**:

1. **Given** a valid scene and input audio, **When** the operator supplies source/listener position parameters, **Then** the system records those parameters with units and coordinate convention.
2. **Given** no optional position or duration parameters are supplied, **When** the workflow runs, **Then** the system uses documented position defaults, preserves the accepted input audio duration by default, and records that defaults were used.
3. **Given** real scene priors are unavailable and fallback is explicitly allowed, **When** the workflow runs, **Then** the system records selected scene metadata and produces deterministic placeholder priors or reports clearly marked as non-real scene priors.

---

### User Story 3 - Review Scene Catalog and Outputs (Priority: P3)

A reviewer or future operator can inspect a catalog of the six official pretrained NeRF scenes and understand what each scene represents, where its local assets are expected, and how outputs were generated.

**Why this priority**: The scene catalog makes the workflow repeatable and prevents hidden assumptions about scene identity, coordinates, licenses, and local asset paths.

**Independent Test**: Can be tested by opening the catalog or command summary and verifying that all six official scenes have stable identifiers, human-readable labels, local asset requirements, and usage constraints.

**Acceptance Scenarios**:

1. **Given** the operator requests available scenes, **When** the scene catalog is displayed, **Then** all six official pretrained scenes are listed with identifiers, labels, expected asset paths, and status.
2. **Given** a completed run, **When** the reviewer inspects the run summary, **Then** it includes the input audio path, selected scene identifier, scene asset status, parameter values, model/fallback mode, and generated artifact paths.

---

### Edge Cases

- The input audio path is missing, remote, unreadable, silent, or not an audio file.
- The selected scene identifier is misspelled or not one of the six official pretrained scenes.
- A scene is listed in the catalog but its local checkpoint, metadata, or derived acoustic-prior assets are missing.
- Input audio has a sample rate or channel count that requires preprocessing before scene-based generation.
- The operator requests real-model-only mode while the selected scene assets are unavailable.
- The operator requests output to a path that would overwrite an existing local artifact.
- Scene coordinate parameters are outside the selected scene's declared bounds; validation fails with an actionable correction.
- The selected scene license or usage metadata is missing; real-model scene execution is blocked, while fallback/report-only mode may explain the missing metadata.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST expose exactly six official pretrained NeRF scene choices through stable scene identifiers and human-readable labels, using a fixed six-scene subset of official NeRF Synthetic scenes whose exact IDs are documented before implementation.
- **FR-002**: The system MUST allow an operator to provide a local input audio file and select one official pretrained scene before generating scene-based acoustic priors or spatialization-ready metadata.
- **FR-003**: The system MUST reject remote input audio paths and remote scene asset paths unless a future specification explicitly allows remote execution or downloads.
- **FR-004**: The system MUST validate that the input audio exists, is readable, has audio content, and records sample rate, channel count, and duration before model execution.
- **FR-005**: The system MUST validate selected scene assets locally and report missing checkpoints, scene metadata, acoustic-prior files, license metadata, or usage metadata with actionable corrections; missing license or usage metadata MUST block real-model scene execution while allowing fallback/report-only mode to explain the missing metadata.
- **FR-006**: The system MUST reject unsupported scene identifiers and list all six valid scene identifiers in the error or validation report.
- **FR-007**: The system MUST record source/listener position parameters with units and coordinate convention, including whether values were user-provided or defaults; each scene MUST declare coordinate bounds, and out-of-bounds source/listener positions MUST fail validation with an actionable correction. When no duration option is provided, the workflow MUST preserve the accepted input audio duration unless the operator explicitly requests chunking or trimming.
- **FR-008**: The system MUST preserve the local-only artifact policy: input audio, scene metadata, generated priors, logs, reports, and output audio remain under local ignored run/output directories.
- **FR-009**: The system MUST support explicit fallback behavior when real NeRF scene assets are unavailable by recording selected scene metadata and deterministic placeholder priors or reports clearly marked as non-real scene priors; it MUST fail real-model-only execution when required scene assets are missing.
- **FR-010**: The system MUST include selected scene identifier, scene label, scene asset status, input audio metadata, parameters, model/fallback mode, and output artifact paths in the run summary or scene report.
- **FR-011**: The system MUST protect existing output files from accidental overwrite unless the operator explicitly requests replacement.
- **FR-012**: The system MUST provide documentation or a catalog view that explains the six official pretrained scenes, expected local asset locations, usage constraints, and resource notes.

### Audio and Model Contracts *(include for audio/model features)*

- **Input Audio/Media**: The operator provides a local audio file. The workflow must record readability, duration, sample rate, channel count, non-silent status, and any preprocessing needed for scene-based generation.
- **Intermediate Artifacts**: Scene-based acoustic priors may include RIR WAV files, scene metadata, or structured prior reports. Artifacts must state units, coordinate convention, scene identifier, and relation to the selected input audio.
- **Output Audio**: If the workflow produces spatial audio directly, it must state output format, sample rate, duration, channel count, and FOA channel convention/order when FOA is produced.
- **Model Dependencies**: Each official scene must declare scene identifier, scene label, model/checkpoint source, local asset path, license or usage constraints, supported devices, and required preprocessing.
- **Verification Criteria**: Validation must check local path safety, input audio readability, scene identifier membership, scene asset availability, parameter bounds, artifact locality, and reproducibility metadata.

### Key Entities *(include if feature involves data)*

- **Official NeRF Scene**: Represents one of the six supported pretrained scenes, including stable identifier, label, source, usage constraints, local asset paths, coordinate bounds, expected outputs, and status.
- **Scene Selection Request**: Represents the operator's input audio path, selected scene identifier, source/listener parameters, fallback mode, output directory, and overwrite preference.
- **Scene Parameter Set**: Represents source position, listener position, coordinate convention, distance units, duration handling where the default preserves accepted input audio duration, optional chunking or trimming behavior, and whether defaults were used.
- **Scene Run Report**: Represents validation and execution results, including input audio metadata, selected scene metadata, model/fallback mode, generated artifacts, warnings, and actionable corrections.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of scene validation reports list the selected scene identifier, scene label, local asset status, license/usage metadata status, and whether the scene is ready, fallback-permitted, or blocked.
- **SC-002**: 100% of invalid scene selections are rejected before model execution and include the six valid scene identifiers.
- **SC-003**: 100% of accepted input audio files have recorded sample rate, channel count, duration, and non-silent status before scene-based generation begins.
- **SC-004**: 100% of generated scene reports and artifacts remain under ignored local output directories and do not copy source audio or model weights into tracked project files.
- **SC-005**: A pipeline operator can select an official pretrained scene, provide an input audio file, and understand the readiness/fallback outcome in under five minutes.
- **SC-006**: 100% of completed runs record scene parameters and model/fallback provenance sufficiently for another operator to reproduce the same scene selection.

## Assumptions

- The six official pretrained NeRF scenes are treated as a fixed catalog for this feature, with stable identifiers and local asset paths maintained by the operator.
- The operator has obtained the official scene assets according to their provider licenses before running real-model-only scene workflows.
- The workflow remains local-only: no source audio upload, no remote model execution, and no automatic download during validation or execution.
- Existing audio pipeline conventions, local artifact policy, run summaries, verification reports, and fallback behavior remain authoritative.
- If a scene-specific real NeRF prior cannot be generated locally, explicit fallback may be used only for deterministic placeholder priors or reports clearly marked as non-real scene priors while preserving scene selection metadata.
