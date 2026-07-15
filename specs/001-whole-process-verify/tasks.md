# Tasks: Whole Process Verification

**Input**: Design documents from `/specs/001-whole-process-verify/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: Constitution-driven audio quality and contract verification tasks are REQUIRED for this audio/model feature.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single Python project**: `src/audio_pipeline/`, `tests/` at repository root
- **Generated local artifacts**: `runs/<run-id>/` at repository root, ignored by git
- **Feature docs/contracts**: `specs/001-whole-process-verify/`

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Initialize project packaging, source tree, test tree, and local artifact policy.

- [X] T001 Create Python package and test directory structure in src/audio_pipeline/, src/audio_pipeline/stages/, tests/contract/, tests/integration/, and tests/unit/
- [X] T002 Create package marker files in src/audio_pipeline/__init__.py and src/audio_pipeline/stages/__init__.py
- [X] T003 Create project packaging metadata with Python 3.11+, numpy, audio I/O, pytest, and jsonschema dependencies in pyproject.toml
- [X] T004 [P] Add generated artifact ignore rules for runs/, *.wav, and model cache outputs in .gitignore
- [X] T005 [P] Create documentation stub for local-only artifacts and model adapter setup in docs/audio-pipeline.md
- [X] T006 [P] Add sample data policy notes for generated verification media in tests/fixtures/README.md

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core contracts, configuration, artifact paths, and verification primitives that MUST be complete before any user story can be implemented.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T007 Implement dataclasses or typed structures for SourceMedia, TargetSpeakerReference, TargetPosition, StageArtifact, PipelineRun, and VerificationReport in src/audio_pipeline/contracts.py
- [X] T008 Implement JSON schema loading and validation helpers for specs/001-whole-process-verify/contracts/*.schema.json in src/audio_pipeline/contracts.py
- [X] T009 Implement run directory creation, collision avoidance, and overwrite protection helpers in src/audio_pipeline/config.py
- [X] T010 Implement progress event and stage status recording helpers in src/audio_pipeline/pipeline.py
- [X] T011 Implement audio file inspection helpers for existence, readability, duration, sample rate, channel count, and non-silent checks in src/audio_pipeline/verification.py
- [X] T012 Implement default representative sample generation or lookup in src/audio_pipeline/samples.py
- [X] T013 [P] Write unit tests for run directory collision and overwrite protection in tests/unit/test_artifact_paths.py
- [X] T014 [P] Write unit tests for audio inspection and mandatory contract checks in tests/unit/test_audio_contracts.py
- [X] T015 [P] Write contract tests for pipeline-run.schema.json in tests/contract/test_pipeline_run_contract.py
- [X] T016 [P] Write contract tests for stage-artifact.schema.json in tests/contract/test_stage_artifact_contract.py
- [X] T017 [P] Write contract tests for verification-report.schema.json in tests/contract/test_verification_report_contract.py

**Checkpoint**: Foundation ready - user story implementation can now begin in priority order or in parallel where dependencies allow.

---

## Phase 3: User Story 1 - Produce Verified End-to-End Audio (Priority: P1) 🎯 MVP

**Goal**: A user can run one local workflow from noisy monaural source media, target speaker reference, and target 3D position to verified spatial audio output.

**Independent Test**: Run the default verification sample and confirm clean target voice, acoustic priors, spatial audio output, run summary, and verification report are produced locally with a passed status.

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T018 [P] [US1] Write integration test for the default successful full workflow in tests/integration/test_whole_process_verify.py
- [X] T019 [P] [US1] Write unit tests for target 3D position validation in tests/unit/test_audio_contracts.py
- [X] T020 [P] [US1] Write verification rule tests for mandatory success checks in tests/unit/test_verification_rules.py

### Implementation for User Story 1

- [X] T021 [P] [US1] Implement target speaker extraction stage adapter with deterministic local fallback output in src/audio_pipeline/stages/extraction.py
- [X] T022 [P] [US1] Implement acoustic-prior stage adapter with deterministic local fallback JSON output in src/audio_pipeline/stages/acoustic_priors.py
- [X] T023 [P] [US1] Implement spatialization stage adapter with deterministic local FOA WAV fallback output in src/audio_pipeline/stages/spatialization.py
- [X] T024 [US1] Implement orchestration for extraction → acoustic priors → spatialization → verification in src/audio_pipeline/pipeline.py
- [X] T025 [US1] Implement CLI command for full pipeline run with source media, target speaker reference, target x/y/z position, and output directory in src/audio_pipeline/cli.py
- [X] T026 [US1] Implement run-summary.json writing with inputs, selected model metadata, stage statuses, progress events, and local artifact paths in src/audio_pipeline/pipeline.py
- [X] T027 [US1] Implement verification-report.json writing and successful-run status updates in src/audio_pipeline/verification.py
- [X] T028 [US1] Wire default representative sample generation into CLI and pipeline validation in src/audio_pipeline/samples.py and src/audio_pipeline/cli.py

**Checkpoint**: User Story 1 should produce a verified local end-to-end sample run independently.

---

## Phase 4: User Story 2 - Inspect Stage Outputs (Priority: P2)

**Goal**: A pipeline operator can inspect every stage output, status, contract, progress event, and failure reason without rerunning the whole process.

**Independent Test**: Complete or fail a run, then inspect the run summary and stage artifacts to confirm each stage has named inputs, outputs, status, timing/progress data, and contract fields.

### Tests for User Story 2

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T029 [P] [US2] Write integration test for run summary stage inspection after a successful run in tests/integration/test_whole_process_verify.py
- [X] T030 [P] [US2] Write unit tests for failed-run artifact preservation and failed status recording in tests/unit/test_artifact_paths.py
- [X] T031 [P] [US2] Write unit tests for progress events and actionable failure messages in tests/unit/test_verification_rules.py

### Implementation for User Story 2

- [X] T032 [US2] Extend PipelineRun and StageArtifact serialization with timing, progress events, failure reasons, and model metadata in src/audio_pipeline/contracts.py
- [X] T033 [US2] Implement failed-run preservation for partial artifacts and logs in src/audio_pipeline/pipeline.py
- [X] T034 [US2] Implement failure summaries for invalid input, missing artifacts, failed checks, and unavailable resources in src/audio_pipeline/verification.py
- [X] T035 [US2] Add CLI command or option to print a run summary from runs/<run-id>/run-summary.json in src/audio_pipeline/cli.py
- [X] T036 [US2] Document inspection workflow and failed-run artifact behavior in docs/audio-pipeline.md

**Checkpoint**: User Story 2 should make successful and failed stage outputs inspectable independently.

---

## Phase 5: User Story 3 - Verify Reproducible Results (Priority: P3)

**Goal**: A reviewer can rerun verification against existing artifacts and confirm mandatory audio contracts, reproducibility metadata, and reviewability outcomes.

**Independent Test**: Run verification independently against artifacts from a previous run and confirm the report repeats mandatory checks, fails contract violations, and exposes review metadata in under 5 minutes.

### Tests for User Story 3

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T037 [P] [US3] Write integration test for independent verification of previously generated artifacts in tests/integration/test_whole_process_verify.py
- [X] T038 [P] [US3] Write unit test for mandatory audio contract violation failing the run in tests/unit/test_verification_rules.py
- [X] T039 [P] [US3] Write unit test for local-only report and artifact path enforcement in tests/unit/test_artifact_paths.py

### Implementation for User Story 3

- [X] T040 [US3] Implement independent verification entry point that reads existing run artifacts in src/audio_pipeline/verification.py
- [X] T041 [US3] Add CLI command for verification-only runs against runs/<run-id>/ artifacts in src/audio_pipeline/cli.py
- [X] T042 [US3] Implement mandatory violation aggregation and failed verification status propagation in src/audio_pipeline/verification.py
- [X] T043 [US3] Add reproducibility metadata checks for selected models, checkpoint/version, preprocessing, target position, and source artifact references in src/audio_pipeline/verification.py
- [X] T044 [US3] Update quickstart validation command examples and expected outcomes in specs/001-whole-process-verify/quickstart.md

**Checkpoint**: User Story 3 should verify previously generated artifacts and fail mandatory contract violations independently.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Improve reliability, documentation, and project-level validation across all stories.

- [X] T045 [P] Add README usage summary linking to docs/audio-pipeline.md and specs/001-whole-process-verify/quickstart.md in README.md
- [X] T046 [P] Add developer notes for optional model adapter configuration and CPU fallback behavior in docs/audio-pipeline.md
- [X] T047 Run all pytest suites and record results for contract, unit, and integration tests in specs/001-whole-process-verify/quickstart.md
- [X] T048 Run the quickstart default sample scenario and confirm generated artifacts remain local under runs/<run-id>/
- [X] T049 Validate tasks.md completeness against spec.md requirements FR-001 through FR-015 and success criteria SC-001 through SC-006 in specs/001-whole-process-verify/tasks.md
- [X] T050 Review generated artifacts for accidental tracked media/model outputs and update .gitignore if needed

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately.
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories.
- **User Story 1 (Phase 3)**: Depends on Foundational completion - MVP and prerequisite for most real artifacts.
- **User Story 2 (Phase 4)**: Depends on Foundational completion and can reuse US1 outputs for validation.
- **User Story 3 (Phase 5)**: Depends on Foundational completion and is most valuable after US1 produces artifacts.
- **Polish (Phase 6)**: Depends on desired user stories being complete.

### User Story Dependencies

- **User Story 1 (P1)**: No dependency on other stories after Foundational phase.
- **User Story 2 (P2)**: Can be implemented after Foundational phase, but final validation uses US1 successful/failed runs.
- **User Story 3 (P3)**: Can be implemented after Foundational phase, but final validation uses US1 generated artifacts.

### Within Each User Story

- Tests MUST be written and fail before implementation.
- Contract and entity changes before orchestration changes.
- Stage adapters before full pipeline orchestration.
- Verification rules before marking any run as succeeded.
- Story complete before moving to the next priority unless working in parallel on non-conflicting files.

### Parallel Opportunities

- T004-T006 can run in parallel after T001-T003 decisions are understood.
- T013-T017 can run in parallel after T007-T012 interfaces are sketched.
- T018-T020 can run in parallel before US1 implementation.
- T021-T023 can run in parallel because each stage lives in a different file.
- T029-T031 can run in parallel before US2 implementation.
- T037-T039 can run in parallel before US3 implementation.
- T045-T046 can run in parallel during polish.

---

## Parallel Example: User Story 1

```bash
# Launch US1 tests together:
Task: "Write integration test for the default successful full workflow in tests/integration/test_whole_process_verify.py"
Task: "Write unit tests for target 3D position validation in tests/unit/test_audio_contracts.py"
Task: "Write verification rule tests for mandatory success checks in tests/unit/test_verification_rules.py"

# Launch stage adapters together:
Task: "Implement target speaker extraction stage adapter with deterministic local fallback output in src/audio_pipeline/stages/extraction.py"
Task: "Implement acoustic-prior stage adapter with deterministic local fallback JSON output in src/audio_pipeline/stages/acoustic_priors.py"
Task: "Implement spatialization stage adapter with deterministic local FOA WAV fallback output in src/audio_pipeline/stages/spatialization.py"
```

## Parallel Example: User Story 2

```bash
# Launch US2 tests together:
Task: "Write integration test for run summary stage inspection after a successful run in tests/integration/test_whole_process_verify.py"
Task: "Write unit tests for failed-run artifact preservation and failed status recording in tests/unit/test_artifact_paths.py"
Task: "Write unit tests for progress events and actionable failure messages in tests/unit/test_verification_rules.py"
```

## Parallel Example: User Story 3

```bash
# Launch US3 tests together:
Task: "Write integration test for independent verification of previously generated artifacts in tests/integration/test_whole_process_verify.py"
Task: "Write unit test for mandatory audio contract violation failing the run in tests/unit/test_verification_rules.py"
Task: "Write unit test for local-only report and artifact path enforcement in tests/unit/test_artifact_paths.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational.
3. Complete Phase 3: User Story 1.
4. **STOP and VALIDATE**: Run the default sample workflow and confirm clean voice, acoustic priors, spatial audio, run summary, and verification report are produced locally.
5. Demo if ready.

### Incremental Delivery

1. Complete Setup + Foundational → contracts and verification primitives ready.
2. Add User Story 1 → run full default sample → demo verified output.
3. Add User Story 2 → inspect successful/failed stages → demo diagnosis workflow.
4. Add User Story 3 → rerun verification on prior artifacts → demo reproducibility and contract failure handling.
5. Each story adds value without breaking previous stories.

### Parallel Team Strategy

With multiple contributors:

1. Team completes Setup + Foundational together.
2. After Foundational:
   - Contributor A: User Story 1 pipeline execution.
   - Contributor B: User Story 2 inspection/failure behavior.
   - Contributor C: User Story 3 verification-only flow.
3. Coordinate on shared files `src/audio_pipeline/contracts.py`, `src/audio_pipeline/pipeline.py`, and `src/audio_pipeline/verification.py` to avoid conflicts.

---

## Notes

- [P] tasks = different files, no dependencies on incomplete tasks.
- [Story] label maps each task to a specific user story for traceability.
- Each user story is independently completable and testable.
- Verify tests fail before implementing.
- Include audio quality, file contract, model traceability, and resource/observability validation for audio/model changes.
- Avoid overwriting existing artifacts unless the user explicitly requests replacement.
- Keep all run summaries, reports, intermediate artifacts, and final outputs local only.
