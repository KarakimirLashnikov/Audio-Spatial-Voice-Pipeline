# Tasks: Import True Model

**Input**: Design documents from `/specs/002-import-true-model/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: Constitution-driven audio quality, model traceability, resource/observability, and contract verification tasks are REQUIRED for this audio/model feature.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single Python project**: `src/audio_pipeline/`, `tests/` at repository root
- **Generated local artifacts**: `runs/<run-id>/` at repository root, ignored by git
- **Feature docs/contracts**: `specs/002-import-true-model/`

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Prepare real-model adapter configuration surface, docs, and local-only asset policy without changing runtime behavior yet.

- [X] T001 Verify Python packaging still includes new modules under src/audio_pipeline/ via pyproject.toml
- [X] T002 [P] Add real-model local asset/cache ignore and documentation notes for model weights in .gitignore and docs/audio-pipeline.md
- [X] T003 [P] Add true-model setup notes and example local configuration placeholder policy in docs/audio-pipeline.md
- [X] T004 [P] Add sample fixture policy for model configs and prohibited committed weights in tests/fixtures/README.md

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core adapter data structures, contract validation, configuration loading, local path enforcement, and runtime status primitives that MUST be complete before any user story can be implemented.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T005 Implement ModelAdapterConfig, ModelRuntimeStatus, ModelRunMode, and BaselineComparison dataclasses or typed structures in src/audio_pipeline/model_adapters.py
- [X] T006 Implement local-only model asset path validation and remote URL rejection for adapter configs in src/audio_pipeline/model_adapters.py
- [X] T007 Implement JSON loading and validation for one or more adapter configurations in src/audio_pipeline/model_adapters.py
- [X] T008 Extend StageArtifact or stage serialization support for produced_by, adapter_config_id, runtime_status_id, smoke_test_status, and listening_review_path in src/audio_pipeline/contracts.py
- [X] T009 Implement adapter availability checks and runtime status creation for missing assets, unsupported devices, and fallback eligibility in src/audio_pipeline/model_adapters.py
- [X] T010 Implement adapter dispatch interface that can call stage-specific real adapters or deterministic fallback without importing heavyweight model dependencies by default in src/audio_pipeline/model_adapters.py
- [X] T011 Extend verification helpers for model provenance completeness, fallback/mixed-mode reporting, and representative smoke-test status in src/audio_pipeline/verification.py
- [X] T012 [P] Write contract tests for model-adapter-config.schema.json in tests/contract/test_model_adapter_config_contract.py
- [X] T013 [P] Write contract tests for model-runtime-status.schema.json in tests/contract/test_model_runtime_status_contract.py
- [X] T014 [P] Write contract tests for baseline-comparison.schema.json in tests/contract/test_baseline_comparison_contract.py
- [X] T015 [P] Write unit tests for local-only model asset validation and remote URL rejection in tests/unit/test_model_adapters.py
- [X] T016 [P] Write unit tests for runtime status failure reasons and actionable corrections in tests/unit/test_model_adapters.py
- [X] T017 [P] Write unit tests for model provenance and smoke-test verification rules in tests/unit/test_model_verification.py

**Checkpoint**: Foundation ready - real model adapter configs can be loaded, validated, and reported before user story work begins.

---

## Phase 3: User Story 1 - Run With Real Model Adapters (Priority: P1) 🎯 MVP

**Goal**: A pipeline operator can configure approved real model-backed adapters for all three stages and run the local pipeline with real-model or explicitly mixed-mode behavior.

**Independent Test**: Enable real-model mode for a representative sample and confirm each selected model-backed stage produces a contract-valid local artifact with model metadata recorded in run summary and verification report.

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T018 [P] [US1] Write integration test for real-model-only successful adapter flow using lightweight local stub adapters in tests/integration/test_import_true_model.py
- [X] T019 [P] [US1] Write integration test for explicit mixed-mode fallback reporting in tests/integration/test_import_true_model.py
- [X] T020 [P] [US1] Write unit tests for per-stage adapter config selection and all-three-stage real-model-only requirements in tests/unit/test_model_adapters.py

### Implementation for User Story 1

- [X] T021 [US1] Extend extraction stage to accept adapter execution hooks while preserving deterministic fallback in src/audio_pipeline/stages/extraction.py
- [X] T022 [US1] Extend acoustic-prior stage to accept adapter execution hooks while preserving deterministic fallback in src/audio_pipeline/stages/acoustic_priors.py
- [X] T023 [US1] Extend spatialization stage to accept adapter execution hooks while preserving deterministic fallback in src/audio_pipeline/stages/spatialization.py
- [X] T024 [US1] Extend pipeline orchestration with model_config, real_model_only, and allow_fallback behavior in src/audio_pipeline/pipeline.py
- [X] T025 [US1] Add CLI options for local model config path, real-model-only mode, and explicit fallback permission in src/audio_pipeline/cli.py
- [X] T026 [US1] Write model runtime status and adapter provenance into run-summary.json and verification-report.json in src/audio_pipeline/pipeline.py and src/audio_pipeline/verification.py
- [X] T027 [US1] Add lightweight test stub adapters for extraction, acoustic priors, and spatialization in tests/fixtures/ or tests/integration/test_import_true_model.py

**Checkpoint**: User Story 1 should run all three adapter stages with local stub real-model behavior and explicit provenance, while existing fallback tests still pass.

---

## Phase 4: User Story 2 - Diagnose Model Setup and Runtime Failures (Priority: P2)

**Goal**: A pipeline operator can identify missing model assets, invalid configuration, unsupported devices, preprocessing mismatches, and model runtime errors without losing partial artifacts.

**Independent Test**: Provide an unavailable local model asset or unsupported runtime setting and confirm the run fails safely, preserves prior artifacts, reports the failing stage, and provides an actionable correction.

### Tests for User Story 2

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T028 [P] [US2] Write integration test for missing model asset failure in real-model-only mode in tests/integration/test_import_true_model.py
- [X] T029 [P] [US2] Write integration test for adapter runtime exception preserving earlier artifacts and logs in tests/integration/test_import_true_model.py
- [X] T030 [P] [US2] Write unit tests for unsupported device and preprocessing mismatch diagnostics in tests/unit/test_model_adapters.py

### Implementation for User Story 2

- [X] T031 [US2] Implement unavailable asset, unsupported device, and invalid configuration failure summaries in src/audio_pipeline/model_adapters.py
- [X] T032 [US2] Preserve partial real-model artifacts and logs on adapter failure in src/audio_pipeline/pipeline.py
- [X] T033 [US2] Add adapter runtime exception handling with failing stage, failure reason, and actionable correction propagation in src/audio_pipeline/pipeline.py
- [X] T034 [US2] Extend verification report generation to include model runtime status failures and unavailable-stage violations in src/audio_pipeline/verification.py
- [X] T035 [US2] Ensure CLI summary output exposes model setup/runtime diagnostics from runs/<run-id>/run-summary.json in src/audio_pipeline/cli.py

**Checkpoint**: User Story 2 should make model setup and runtime failures diagnosable independently and preserve local artifacts.

---

## Phase 5: User Story 3 - Compare Real Model Outputs Against Fallback Baselines (Priority: P3)

**Goal**: A reviewer can compare real model-backed artifacts with deterministic fallback artifacts for the same representative input to assess quality, reproducibility, and contract compliance.

**Independent Test**: Run the same representative sample with fallback and real-model or mixed-mode adapters, then confirm comparison metadata and reports expose provenance, artifact, duration, channel, and verification differences without overwriting artifacts.

### Tests for User Story 3

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T036 [P] [US3] Write integration test for fallback baseline plus real-model comparison workflow in tests/integration/test_import_true_model.py
- [X] T037 [P] [US3] Write unit tests for BaselineComparison same-input validation and non-overwrite behavior in tests/unit/test_model_verification.py
- [X] T038 [P] [US3] Write unit tests for failed real-model artifact comparison preserving fallback baseline in tests/unit/test_model_verification.py

### Implementation for User Story 3

- [X] T039 [US3] Implement baseline comparison creation and same-input validation in src/audio_pipeline/model_adapters.py or src/audio_pipeline/verification.py
- [X] T040 [US3] Add CLI command or option to compare a real-model run against a fallback baseline run in src/audio_pipeline/cli.py
- [X] T041 [US3] Write baseline-comparison.json with provenance, artifact path, duration, channel, status, and violation differences in src/audio_pipeline/verification.py
- [X] T042 [US3] Ensure comparison workflow never overwrites either compared run directory in src/audio_pipeline/config.py and src/audio_pipeline/verification.py
- [X] T043 [US3] Update specs/002-import-true-model/quickstart.md with finalized compare command and expected outcomes

**Checkpoint**: User Story 3 should compare real-model and fallback runs independently using local artifacts only.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Improve reliability, documentation, contract coverage, and validation across all real-model stories.

- [X] T044 [P] Update README.md to mention true-model adapter configuration and local-only model asset policy
- [X] T045 [P] Update docs/audio-pipeline.md with real-model-only, mixed-mode, missing asset failure, and comparison workflows
- [X] T046 [P] Add example local model adapter configuration documentation without real weights in docs/audio-pipeline.md
- [X] T047 Run all pytest suites and record results for real-model contract, unit, and integration tests in specs/002-import-true-model/quickstart.md
- [X] T048 Run quickstart fallback baseline and stub real-model representative sample scenarios and confirm artifacts remain local under runs/<run-id>/
- [X] T049 Validate tasks.md completeness against spec.md requirements FR-001 through FR-013 and success criteria SC-001 through SC-006 in specs/002-import-true-model/tasks.md
- [X] T050 Review generated artifacts and configs for accidental tracked media/model outputs and update .gitignore if needed

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately.
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories.
- **User Story 1 (Phase 3)**: Depends on Foundational completion - MVP for real-model adapter execution.
- **User Story 2 (Phase 4)**: Depends on Foundational completion and can use US1 adapter execution paths for runtime failures.
- **User Story 3 (Phase 5)**: Depends on Foundational completion and is most valuable after US1 produces real-model/mixed artifacts.
- **Polish (Phase 6)**: Depends on desired user stories being complete.

### User Story Dependencies

- **User Story 1 (P1)**: No dependency on other stories after Foundational phase.
- **User Story 2 (P2)**: Can be implemented after Foundational phase; final validation uses real-model execution from US1.
- **User Story 3 (P3)**: Can be implemented after Foundational phase; final validation uses fallback baseline plus US1 real-model/mixed outputs.

### Within Each User Story

- Tests MUST be written and fail before implementation.
- Adapter configuration and runtime status structures before orchestration changes.
- Stage adapter hooks before full pipeline real-model orchestration.
- Verification rules before marking any real-model run as succeeded.
- Story complete before moving to the next priority unless working in parallel on non-conflicting files.

### Parallel Opportunities

- T002-T004 can run in parallel after T001 packaging verification.
- T012-T017 can run in parallel after T005-T011 interfaces are sketched.
- T018-T020 can run in parallel before US1 implementation.
- T021-T023 can run sequentially or cautiously in parallel if coordinating stage files.
- T028-T030 can run in parallel before US2 implementation.
- T036-T038 can run in parallel before US3 implementation.
- T044-T046 can run in parallel during polish.

---

## Parallel Example: User Story 1

```bash
# Launch US1 tests together:
Task: "Write integration test for real-model-only successful adapter flow using lightweight local stub adapters in tests/integration/test_import_true_model.py"
Task: "Write integration test for explicit mixed-mode fallback reporting in tests/integration/test_import_true_model.py"
Task: "Write unit tests for per-stage adapter config selection and all-three-stage real-model-only requirements in tests/unit/test_model_adapters.py"

# Launch stage adapter hooks with coordination:
Task: "Extend extraction stage to accept adapter execution hooks while preserving deterministic fallback in src/audio_pipeline/stages/extraction.py"
Task: "Extend acoustic-prior stage to accept adapter execution hooks while preserving deterministic fallback in src/audio_pipeline/stages/acoustic_priors.py"
Task: "Extend spatialization stage to accept adapter execution hooks while preserving deterministic fallback in src/audio_pipeline/stages/spatialization.py"
```

## Parallel Example: User Story 2

```bash
# Launch US2 tests together:
Task: "Write integration test for missing model asset failure in real-model-only mode in tests/integration/test_import_true_model.py"
Task: "Write integration test for adapter runtime exception preserving earlier artifacts and logs in tests/integration/test_import_true_model.py"
Task: "Write unit tests for unsupported device and preprocessing mismatch diagnostics in tests/unit/test_model_adapters.py"
```

## Parallel Example: User Story 3

```bash
# Launch US3 tests together:
Task: "Write integration test for fallback baseline plus real-model comparison workflow in tests/integration/test_import_true_model.py"
Task: "Write unit tests for BaselineComparison same-input validation and non-overwrite behavior in tests/unit/test_model_verification.py"
Task: "Write unit tests for failed real-model artifact comparison preserving fallback baseline in tests/unit/test_model_verification.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational.
3. Complete Phase 3: User Story 1.
4. **STOP and VALIDATE**: Run representative real-model-only flow with lightweight local stub adapters and confirm all three stages report real_model mode with valid artifacts and metadata.
5. Demo if ready.

### Incremental Delivery

1. Complete Setup + Foundational → adapter contracts and runtime status primitives ready.
2. Add User Story 1 → run all three real-model adapter stages with local stubs → demo provenance and verification.
3. Add User Story 2 → fail missing asset/runtime cases → demo diagnosis workflow.
4. Add User Story 3 → compare fallback baseline with real-model/mixed run → demo reproducibility and contract comparison.
5. Each story adds value without breaking previous fallback pipeline behavior.

### Parallel Team Strategy

With multiple contributors:

1. Team completes Setup + Foundational together.
2. After Foundational:
   - Contributor A: User Story 1 adapter execution.
   - Contributor B: User Story 2 failure diagnostics.
   - Contributor C: User Story 3 comparison workflow.
3. Coordinate on shared files `src/audio_pipeline/model_adapters.py`, `src/audio_pipeline/pipeline.py`, `src/audio_pipeline/verification.py`, and `src/audio_pipeline/cli.py` to avoid conflicts.

---

## Notes

- [P] tasks = different files, no dependencies on incomplete tasks.
- [Story] label maps each task to a specific user story for traceability.
- Each user story is independently completable and testable.
- Verify tests fail before implementing.
- Include audio quality, file contract, model traceability, and resource/observability validation for all real-model changes.
- Avoid overwriting existing artifacts unless the user explicitly requests replacement.
- Keep all model assets, source media, run summaries, reports, intermediate artifacts, and final outputs local only.
- Do not commit model weights, generated audio, or run directories.
