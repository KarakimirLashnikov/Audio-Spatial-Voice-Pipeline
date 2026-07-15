# Tasks: NeRF Scene Selection

**Input**: Design documents from `/specs/004-nerf-scene-selection/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Contract and audio/model verification tasks are included because this feature affects acoustic priors, generated artifacts, model provenance, and local-only validation.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel because it touches different files and has no dependency on incomplete tasks in the same phase
- **[Story]**: User story label for traceability
- Every task includes an exact repository path

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Prepare shared scene-selection files and contract tests without changing runtime behavior yet.

- [ ] T001 Create scene selection module skeleton with dataclasses and public function stubs in src/audio_pipeline/scene_selection.py
- [ ] T002 [P] Add scene catalog contract fixture examples for six-scene catalog validation in tests/fixtures/scene-catalog-valid.json
- [ ] T003 [P] Add invalid scene catalog fixture examples for missing license and unsupported scene validation in tests/fixtures/scene-catalog-invalid.json
- [ ] T004 [P] Add scene contract schema loading helpers for specs/004-nerf-scene-selection/contracts in tests/contract/test_scene_contract_helpers.py

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core catalog, request, report, and validation infrastructure required before any user story implementation.

**⚠️ CRITICAL**: No user story work can begin until this phase is complete.

- [ ] T005 Implement OfficialNeRFScene, SceneSelectionRequest, SceneParameterSet, and SceneRunReport dataclasses in src/audio_pipeline/scene_selection.py
- [ ] T006 Implement fixed six-scene NeRF Synthetic catalog constants with stable IDs, labels, local asset paths, metadata paths, coordinate bounds, and usage metadata fields in src/audio_pipeline/scene_selection.py
- [ ] T007 Implement local path, remote path rejection, output overwrite protection, and scene ID membership validation helpers in src/audio_pipeline/scene_selection.py
- [ ] T008 Implement input audio inspection integration using existing verification.inspect_audio in src/audio_pipeline/scene_selection.py
- [ ] T009 Implement coordinate bounds validation and default source/listener/duration provenance tracking in src/audio_pipeline/scene_selection.py
- [ ] T010 Implement scene readiness classification for ready, fallback_permitted, and blocked states in src/audio_pipeline/scene_selection.py
- [ ] T011 Implement deterministic non-real placeholder prior/report writer for explicit fallback mode in src/audio_pipeline/scene_selection.py
- [ ] T012 Implement scene run report serialization under local output directories in src/audio_pipeline/scene_selection.py

**Checkpoint**: Foundation ready; user story implementation can now begin.

---

## Phase 3: User Story 1 - Select Official Pretrained Scene (Priority: P1) 🎯 MVP

**Goal**: A pipeline operator can provide a local input audio file, choose one of six official pretrained NeRF scenes, and get validation/report artifacts that record the selected scene before inference.

**Independent Test**: Provide a valid local mono or stereo audio file and each supported scene ID; confirm valid selections are accepted, invalid selections are rejected with all six valid IDs, and generated artifacts record selected scene metadata.

### Tests for User Story 1

- [ ] T013 [P] [US1] Add contract test for exact six-scene catalog schema in tests/contract/test_scene_catalog_contract.py
- [ ] T014 [P] [US1] Add contract test for scene selection request schema in tests/contract/test_scene_selection_request_contract.py
- [ ] T015 [P] [US1] Add unit tests for valid and invalid scene ID validation in tests/unit/test_scene_selection.py
- [ ] T016 [P] [US1] Add integration test for scene-catalog CLI output listing exactly six choices in tests/integration/test_nerf_scene_selection.py
- [ ] T017 [P] [US1] Add integration test for scene-validate rejecting unsupported scene IDs before inference in tests/integration/test_nerf_scene_selection.py

### Implementation for User Story 1

- [ ] T018 [US1] Implement scene catalog listing function returning exactly six stable scene choices in src/audio_pipeline/scene_selection.py
- [ ] T019 [US1] Add scene-catalog CLI command in src/audio_pipeline/cli.py
- [ ] T020 [US1] Implement scene selection validation for local input audio path and supported scene ID in src/audio_pipeline/scene_selection.py
- [ ] T021 [US1] Add scene-validate CLI command with --input-audio, --scene-id, --output-dir, --overwrite, --allow-fallback, and --real-model-only arguments in src/audio_pipeline/cli.py
- [ ] T022 [US1] Write selected scene metadata and expected acoustic-prior output path into scene run report in src/audio_pipeline/scene_selection.py
- [ ] T023 [US1] Ensure unsupported scene errors list all six valid scene identifiers in src/audio_pipeline/scene_selection.py

**Checkpoint**: User Story 1 is independently functional and testable as the MVP.

---

## Phase 4: User Story 2 - Configure Scene Parameters (Priority: P2)

**Goal**: A pipeline operator can configure source/listener positions, duration handling, and fallback/real-model-only behavior with reproducible parameter provenance.

**Independent Test**: Run the same input audio against a fixed scene with two different source/listener parameter sets and confirm reports differ traceably, defaults are recorded, out-of-bounds positions fail, and fallback is clearly marked as non-real.

### Tests for User Story 2

- [ ] T024 [P] [US2] Add unit tests for default source/listener positions and duration preserve provenance in tests/unit/test_scene_selection.py
- [ ] T025 [P] [US2] Add unit tests for coordinate bounds validation failures in tests/unit/test_scene_selection.py
- [ ] T026 [P] [US2] Add contract test for scene run report parameter and mode fields in tests/contract/test_scene_run_report_contract.py
- [ ] T027 [P] [US2] Add integration test for fallback mode producing non-real placeholder priors or reports in tests/integration/test_nerf_scene_selection.py
- [ ] T028 [P] [US2] Add integration test for real-model-only blocking when assets are missing in tests/integration/test_nerf_scene_selection.py

### Implementation for User Story 2

- [ ] T029 [US2] Add source/listener coordinate CLI arguments and duration handling CLI argument to scene-validate in src/audio_pipeline/cli.py
- [ ] T030 [US2] Implement default position selection and defaults_used/user_provided parameter recording in src/audio_pipeline/scene_selection.py
- [ ] T031 [US2] Enforce selected scene coordinate bounds with actionable corrections in src/audio_pipeline/scene_selection.py
- [ ] T032 [US2] Implement explicit fallback mode that writes deterministic placeholder priors or reports marked as non-real scene priors in src/audio_pipeline/scene_selection.py
- [ ] T033 [US2] Implement real-model-only blocking for missing checkpoints, metadata, acoustic priors, license metadata, or usage metadata in src/audio_pipeline/scene_selection.py
- [ ] T034 [US2] Preserve accepted input audio duration by default and record chunking or trimming only when explicitly requested in src/audio_pipeline/scene_selection.py

**Checkpoint**: User Stories 1 and 2 work independently and preserve reproducible parameter provenance.

---

## Phase 5: User Story 3 - Review Scene Catalog and Outputs (Priority: P3)

**Goal**: A reviewer or future operator can inspect the scene catalog and completed scene reports to understand scene identity, local assets, license/usage status, parameters, mode, and generated artifacts.

**Independent Test**: Open the catalog and run summary/report; verify all six scenes have stable identifiers, labels, expected asset paths, coordinate bounds, usage constraints, and completed runs include input audio, scene, parameter, mode, and artifact path details.

### Tests for User Story 3

- [ ] T035 [P] [US3] Add contract test for scene run report schema in tests/contract/test_scene_run_report_contract.py
- [ ] T036 [P] [US3] Add unit tests for missing license or usage metadata blocking real-model execution in tests/unit/test_scene_selection.py
- [ ] T037 [P] [US3] Add integration test for completed report containing scene asset status, license status, parameters, mode, and artifact paths in tests/integration/test_nerf_scene_selection.py

### Implementation for User Story 3

- [ ] T038 [US3] Include license_or_usage metadata status and resource notes in scene catalog output in src/audio_pipeline/scene_selection.py
- [ ] T039 [US3] Include input audio metadata, selected scene metadata, local asset status, parameter values, mode, and artifact paths in scene report serialization in src/audio_pipeline/scene_selection.py
- [ ] T040 [US3] Add summary-friendly report output for scene-validate CLI JSON responses in src/audio_pipeline/cli.py
- [ ] T041 [US3] Ensure missing license or usage metadata blocks real-model execution while fallback/report-only mode explains the missing metadata in src/audio_pipeline/scene_selection.py

**Checkpoint**: All user stories are independently functional and reviewable.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Validate contracts, docs, and quickstart behavior across all stories.

- [ ] T042 [P] Update README.md with scene-catalog and scene-validate usage examples and local-only scene asset policy
- [ ] T043 [P] Update docs/audio-pipeline.md with six-scene catalog, coordinate bounds, fallback/report-only behavior, and real-model-only blocking guidance
- [ ] T044 Run contract, unit, and integration tests for scene selection using conda run -n clearvoice python -m pytest tests/contract tests/unit tests/integration
- [ ] T045 Run quickstart validation commands from specs/004-nerf-scene-selection/quickstart.md and record any environment-specific caveats in docs/audio-pipeline.md
- [ ] T046 Review generated reports and artifacts to confirm they remain under ignored local runs/ directories and do not copy source audio or model weights into tracked files
- [ ] T047 Verify all tasks in specs/004-nerf-scene-selection/tasks.md are completed and update checkboxes to [X]

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies; can start immediately.
- **Foundational (Phase 2)**: Depends on Setup completion; blocks all user stories.
- **User Story 1 (Phase 3)**: Depends on Foundational; MVP.
- **User Story 2 (Phase 4)**: Depends on Foundational and can use US1 CLI/reporting paths, but remains independently testable.
- **User Story 3 (Phase 5)**: Depends on Foundational and can use US1/US2 report outputs, but remains independently testable.
- **Polish (Phase 6)**: Depends on desired user stories being complete.

### User Story Dependencies

- **US1**: Can start after Foundational; no dependency on US2 or US3.
- **US2**: Can start after Foundational; integrates with US1 command/report paths when available.
- **US3**: Can start after Foundational; reviews catalog/report outputs from US1 and US2.

### Within Each User Story

- Contract/unit/integration tests should be written before implementation tasks.
- Scene data models and validation helpers precede CLI exposure.
- CLI commands precede quickstart verification.
- Each story checkpoint should be validated before moving to the next priority.

## Parallel Opportunities

- T002, T003, and T004 can run in parallel after T001.
- T013 through T017 can run in parallel because they target separate tests or separate behavior assertions.
- T024 through T028 can run in parallel after Foundational and US2 scope is clear.
- T035 through T037 can run in parallel after report fields are defined.
- T042 and T043 can run in parallel after CLI behavior is stable.

## Parallel Example: User Story 1

```text
Task: "Add contract test for exact six-scene catalog schema in tests/contract/test_scene_catalog_contract.py"
Task: "Add contract test for scene selection request schema in tests/contract/test_scene_selection_request_contract.py"
Task: "Add unit tests for valid and invalid scene ID validation in tests/unit/test_scene_selection.py"
Task: "Add integration test for scene-catalog CLI output listing exactly six choices in tests/integration/test_nerf_scene_selection.py"
Task: "Add integration test for scene-validate rejecting unsupported scene IDs before inference in tests/integration/test_nerf_scene_selection.py"
```

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 setup.
2. Complete Phase 2 foundational scene module and validation primitives.
3. Complete Phase 3 User Story 1.
4. Validate catalog listing and scene ID/input audio validation independently.
5. Stop for review before adding parameter/fallback behavior.

### Incremental Delivery

1. Setup + Foundational → scene catalog/request/report primitives ready.
2. US1 → scene catalog and valid/invalid selection MVP.
3. US2 → parameter bounds, duration behavior, fallback, real-model-only blocking.
4. US3 → reviewer-facing catalog/report completeness.
5. Polish → docs, quickstart, full validation.

### Validation Commands

```powershell
conda run -n clearvoice python -m pytest tests/contract/test_scene_catalog_contract.py tests/contract/test_scene_selection_request_contract.py tests/contract/test_scene_run_report_contract.py
conda run -n clearvoice python -m pytest tests/unit/test_scene_selection.py
conda run -n clearvoice python -m pytest tests/integration/test_nerf_scene_selection.py
```

## Notes

- Keep all source audio, scene assets, generated priors, logs, reports, and output audio local.
- Do not download official scene assets automatically during validation or execution.
- Placeholder fallback priors/reports must never be labeled as real NeRF scene priors.
- Missing license or usage metadata blocks real-model scene execution.
- Preserve existing Helix and NeRAF RIR behavior unless a task explicitly changes integration points.
