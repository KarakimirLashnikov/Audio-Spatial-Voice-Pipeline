# Tasks: Configure Local Models

**Input**: Design documents from `/specs/003-config-local-models/`

**Prerequisites**: plan.md (required), spec.md (required for user stories), research.md, data-model.md, contracts/, quickstart.md

**Tests**: Constitution-driven model traceability, local-only policy, resource/observability, and contract verification tasks are REQUIRED for this audio/model setup feature.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3)
- Include exact file paths in descriptions

## Path Conventions

- **Single Python project**: `src/audio_pipeline/`, `tests/` at repository root
- **Generated local artifacts**: `runs/<run-id>/` at repository root, ignored by git
- **Feature docs/contracts**: `specs/003-config-local-models/`

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Prepare local model setup module, documentation, and ignored output policy for readiness reports and exported configs.

- [X] T001 Verify Python packaging includes new src/audio_pipeline/local_model_setup.py module via pyproject.toml package discovery
- [X] T002 [P] Verify .gitignore ignores runs/, model cache directories, model weight formats, generated audio, and local exported configs in .gitignore
- [X] T003 [P] Add local model setup overview for ClearerVoice, NeRAF, Helix v0.7, CPU 16GB/8-core, and RTX3050 4GB constraints in docs/audio-pipeline.md
- [X] T004 [P] Add fixture policy for local setup configs, readiness reports, and prohibited committed model weights in tests/fixtures/README.md

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core hardware profile, setup entry, readiness report, contract validation, local path enforcement, and export primitives that MUST be complete before any user story can be implemented.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [X] T005 Implement LocalHardwareProfile, LocalModelSetupEntry, ModelReadinessEntry, ModelReadinessReport, and ExportedAdapterConfiguration dataclasses or typed structures in src/audio_pipeline/local_model_setup.py
- [X] T006 Implement default RTX3050 4GB hardware profile with 16GB system memory and 8 CPU cores in src/audio_pipeline/local_model_setup.py
- [X] T007 Implement fixed model-family-to-stage mapping for ClearerVoice→extraction, NeRAF→acoustic_priors, and Helix→spatialization in src/audio_pipeline/local_model_setup.py
- [X] T008 Implement local-only model asset path validation and explicit no-download behavior for setup entries in src/audio_pipeline/local_model_setup.py
- [X] T009 Implement JSON loading for local model setup files and hardware profile overrides in src/audio_pipeline/local_model_setup.py
- [X] T010 Implement readiness classification rules for ready, fallback_recommended, and unavailable in src/audio_pipeline/local_model_setup.py
- [X] T011 Implement 4GB VRAM rules that default NeRAF to fallback_recommended unless compatible and treat Helix v0.7 as lightweight-ready when local assets exist in src/audio_pipeline/local_model_setup.py
- [X] T012 Implement ignored local output directory creation, collision avoidance, and overwrite protection for readiness reports and exported configs in src/audio_pipeline/local_model_setup.py
- [X] T013 Implement adapter config export conversion to existing true-model adapter config shape in src/audio_pipeline/local_model_setup.py
- [X] T014 [P] Write contract tests for local-hardware-profile.schema.json in tests/contract/test_local_hardware_profile_contract.py
- [X] T015 [P] Write contract tests for local-model-setup-entry.schema.json in tests/contract/test_local_model_setup_entry_contract.py
- [X] T016 [P] Write contract tests for model-readiness-report.schema.json in tests/contract/test_model_readiness_report_contract.py
- [X] T017 [P] Write contract tests for exported-adapter-config.schema.json in tests/contract/test_exported_adapter_config_contract.py
- [X] T018 [P] Write unit tests for local model setup path validation and remote URL rejection in tests/unit/test_local_model_setup.py
- [X] T019 [P] Write unit tests for hardware profile validation and model-family stage mapping in tests/unit/test_local_model_setup.py
- [X] T020 [P] Write unit tests for output overwrite protection in tests/unit/test_local_model_setup.py

**Checkpoint**: Foundation ready - setup files can be loaded, validated, classified, and exported safely before user story work begins.

---

## Phase 3: User Story 1 - Validate Local Model Readiness (Priority: P1) 🎯 MVP

**Goal**: A pipeline operator can configure local ClearerVoice, NeRAF, and Helix v0.7 entries and validate readiness against CPU 16GB/8-core and RTX3050 4GB constraints.

**Independent Test**: Provide local configuration entries for all three model families and confirm the readiness report classifies each stage as ready, fallback_recommended, or unavailable with selected device, reason, and actionable correction.

### Tests for User Story 1

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T021 [P] [US1] Write integration test for readiness validation of all three local model setup entries in tests/integration/test_config_local_models.py
- [X] T022 [P] [US1] Write unit tests for RTX3050 4GB GPU compatibility, NeRAF fallback recommendation rules, and Helix v0.7 lightweight readiness in tests/unit/test_local_model_setup.py
- [X] T023 [P] [US1] Write unit tests for unavailable missing local assets and actionable corrections in tests/unit/test_local_model_setup.py

### Implementation for User Story 1

- [X] T024 [US1] Implement validate_local_model_readiness() that produces ModelReadinessReport in src/audio_pipeline/local_model_setup.py
- [X] T025 [US1] Implement readiness report JSON writing under ignored local output directories in src/audio_pipeline/local_model_setup.py
- [X] T026 [US1] Add CLI command for model readiness validation with setup config, output directory, and hardware profile options in src/audio_pipeline/cli.py
- [X] T027 [US1] Ensure readiness reports include selected device, resource assessment, classification, reason, actionable correction, and can_export for each model in src/audio_pipeline/local_model_setup.py

**Checkpoint**: User Story 1 should independently validate local model readiness without downloading assets or running full model inference.

---

## Phase 4: User Story 2 - Generate Pipeline-Compatible Local Adapter Configuration (Priority: P2)

**Goal**: A pipeline operator can export validated ClearerVoice, NeRAF, and Helix v0.7 settings into a local adapter configuration consumable by the true-model pipeline.

**Independent Test**: Generate an adapter configuration from a readiness report, confirm it conforms to the existing model adapter config contract, and confirm no model weights are copied into the project workspace.

### Tests for User Story 2

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T028 [P] [US2] Write integration test for mixed-mode adapter config export after readiness validation in tests/integration/test_config_local_models.py
- [X] T029 [P] [US2] Write integration test for real-model-only export blocked by fallback_recommended or unavailable entries in tests/integration/test_config_local_models.py
- [X] T030 [P] [US2] Write unit tests for export requiring a readiness report and ready or fallback-permitted entries in tests/unit/test_local_model_setup.py
- [X] T031 [P] [US2] Write unit tests that exported configs conform to specs/002-import-true-model/contracts/model-adapter-config.schema.json in tests/unit/test_local_model_setup.py

### Implementation for User Story 2

- [X] T032 [US2] Implement export_adapter_config_from_readiness() in src/audio_pipeline/local_model_setup.py
- [X] T033 [US2] Implement real-model-only export blocking when any ClearerVoice, NeRAF, or Helix v0.7 entry is not ready in src/audio_pipeline/local_model_setup.py
- [X] T034 [US2] Implement mixed-mode export when fallback is explicitly allowed and fallback_recommended entries are marked fallback-permitted in src/audio_pipeline/local_model_setup.py
- [X] T035 [US2] Add CLI command for exporting model adapter configuration from readiness reports with output path, allow-fallback, real-model-only, and overwrite options in src/audio_pipeline/cli.py
- [X] T036 [US2] Ensure exported configs are written only under ignored local output paths and never copy model weights in src/audio_pipeline/local_model_setup.py

**Checkpoint**: User Story 2 should export pipeline-compatible local adapter configs only after readiness validation.

---

## Phase 5: User Story 3 - Document Local Setup and Resource Tradeoffs (Priority: P3)

**Goal**: A reviewer or future operator can inspect local setup guidance and understand expected resource tradeoffs for ClearerVoice, NeRAF, and Helix v0.7 on the declared workstation.

**Independent Test**: Follow the local setup guide with placeholder or actual local model paths and confirm readiness validation and export outcomes are understandable in under five minutes.

### Tests for User Story 3

> **NOTE: Write these tests FIRST, ensure they FAIL before implementation**

- [X] T037 [P] [US3] Write documentation validation or integration test that quickstart setup examples produce local-only readiness/export outputs in tests/integration/test_config_local_models.py
- [X] T038 [P] [US3] Write unit tests for documentation example setup config fields matching LocalModelSetupEntry requirements in tests/unit/test_local_model_setup.py

### Implementation for User Story 3

- [X] T039 [US3] Update docs/audio-pipeline.md with ClearerVoice, NeRAF, and Helix v0.7 local setup fields, resource risks, and fallback recommendations
- [X] T040 [US3] Update specs/003-config-local-models/quickstart.md with finalized readiness and export CLI commands and expected outcomes
- [X] T041 [US3] Add example placeholder local setup config JSON in docs/audio-pipeline.md or tests/fixtures/README.md without real model weights
- [X] T042 [US3] Document RTX3050 4GB behavior, NeRAF fallback defaults, Helix v0.7 lightweight readiness, and no-download policy in docs/audio-pipeline.md

**Checkpoint**: User Story 3 should make local setup and resource tradeoffs reviewable without reading implementation code.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Improve reliability, documentation, contract coverage, and validation across all local model setup stories.

- [X] T043 [P] Update README.md to mention local ClearerVoice/NeRAF/Helix v0.7 readiness validation and RTX3050 4GB constraints
- [X] T044 [P] Add troubleshooting notes for missing assets, remote paths, 4GB VRAM fallback, and overwrite protection in docs/audio-pipeline.md
- [X] T045 Run all pytest suites and record local-model setup test results in specs/003-config-local-models/quickstart.md
- [X] T046 Run quickstart readiness validation and adapter export scenarios with placeholder local assets under runs/<run-id>/ and confirm artifacts remain ignored/local
- [X] T047 Validate exported adapter config can be consumed by the existing true-model adapter config loader in src/audio_pipeline/model_adapters.py
- [X] T048 Validate tasks.md completeness against spec.md requirements FR-001 through FR-013 and success criteria SC-001 through SC-006 in specs/003-config-local-models/tasks.md
- [X] T049 Review generated readiness reports and exported configs for accidental tracked local paths/model outputs and update .gitignore if needed

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies - can start immediately.
- **Foundational (Phase 2)**: Depends on Setup completion - BLOCKS all user stories.
- **User Story 1 (Phase 3)**: Depends on Foundational completion - MVP for readiness validation.
- **User Story 2 (Phase 4)**: Depends on Foundational completion and uses readiness reports from US1.
- **User Story 3 (Phase 5)**: Depends on Foundational completion and is most useful after US1/US2 behavior is finalized.
- **Polish (Phase 6)**: Depends on desired user stories being complete.

### User Story Dependencies

- **User Story 1 (P1)**: No dependency on other stories after Foundational phase.
- **User Story 2 (P2)**: Requires readiness report behavior from US1 to validate export gating.
- **User Story 3 (P3)**: Can start after Foundational, but final documentation examples should reflect US1/US2 CLI behavior.

### Within Each User Story

- Tests MUST be written and fail before implementation.
- Hardware profile and setup entry entities before readiness rules.
- Readiness validation before adapter config export.
- Export verification before documenting finalized commands.
- Story complete before moving to the next priority unless working in parallel on non-conflicting files.

### Parallel Opportunities

- T002-T004 can run in parallel after T001 packaging verification.
- T014-T020 can run in parallel after T005-T013 interfaces are sketched.
- T021-T023 can run in parallel before US1 implementation.
- T028-T031 can run in parallel before US2 implementation.
- T037-T038 can run in parallel before US3 implementation.
- T043-T044 can run in parallel during polish.

---

## Parallel Example: User Story 1

```bash
# Launch US1 tests together:
Task: "Write integration test for readiness validation of all three local model setup entries in tests/integration/test_config_local_models.py"
Task: "Write unit tests for RTX3050 4GB GPU compatibility, NeRAF fallback recommendation rules, and Helix v0.7 lightweight readiness in tests/unit/test_local_model_setup.py"
Task: "Write unit tests for unavailable missing local assets and actionable corrections in tests/unit/test_local_model_setup.py"
```

## Parallel Example: User Story 2

```bash
# Launch US2 tests together:
Task: "Write integration test for mixed-mode adapter config export after readiness validation in tests/integration/test_config_local_models.py"
Task: "Write integration test for real-model-only export blocked by fallback_recommended or unavailable entries in tests/integration/test_config_local_models.py"
Task: "Write unit tests for export requiring a readiness report and ready or fallback-permitted entries in tests/unit/test_local_model_setup.py"
```

## Parallel Example: User Story 3

```bash
# Launch US3 tests together:
Task: "Write documentation validation or integration test that quickstart setup examples produce local-only readiness/export outputs in tests/integration/test_config_local_models.py"
Task: "Write unit tests for documentation example setup config fields matching LocalModelSetupEntry requirements in tests/unit/test_local_model_setup.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup.
2. Complete Phase 2: Foundational.
3. Complete Phase 3: User Story 1.
4. **STOP and VALIDATE**: Run readiness validation for placeholder local ClearerVoice, NeRAF, and Helix v0.7 entries and confirm classifications, selected devices, resource risks, and actionable corrections.
5. Demo if ready.

### Incremental Delivery

1. Complete Setup + Foundational → hardware/setup/readiness/export primitives ready.
2. Add User Story 1 → readiness validation for all three model families → demo local resource report.
3. Add User Story 2 → adapter config export after readiness → demo mixed-mode and real-model-only blocking.
4. Add User Story 3 → finalized documentation and examples → demo setup guide and quickstart.
5. Each story adds value without breaking existing fallback or true-model adapter pipeline behavior.

### Parallel Team Strategy

With multiple contributors:

1. Team completes Setup + Foundational together.
2. After Foundational:
   - Contributor A: User Story 1 readiness validation.
   - Contributor B: User Story 2 export workflow.
   - Contributor C: User Story 3 documentation and examples.
3. Coordinate on shared files `src/audio_pipeline/local_model_setup.py`, `src/audio_pipeline/cli.py`, `docs/audio-pipeline.md`, and `specs/003-config-local-models/quickstart.md` to avoid conflicts.

---

## Notes

- [P] tasks = different files, no dependencies on incomplete tasks.
- [Story] label maps each task to a specific user story for traceability.
- Each user story is independently completable and testable.
- Verify tests fail before implementing.
- Include model traceability, local-only path validation, resource/observability, and artifact ignore validation for all setup changes.
- Avoid overwriting existing generated readiness reports or exported configs unless the user explicitly requests replacement.
- Keep model assets, readiness reports, exported local configs, source media, run summaries, reports, intermediate artifacts, and final outputs local only.
- Do not commit model weights, generated audio, run directories, or generated local adapter configs.
