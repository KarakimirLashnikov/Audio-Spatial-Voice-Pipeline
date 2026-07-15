# Research: NeRF Scene Selection

## Decision: Use a fixed six-scene NeRF Synthetic catalog

**Decision**: The feature will expose a fixed six-scene subset of official NeRF Synthetic scenes. Planning and implementation will define stable scene identifiers, labels, local asset roots, metadata file requirements, coordinate bounds, usage metadata, and expected real/fallback artifact behavior for each scene.

**Rationale**: A fixed catalog makes validation deterministic and keeps invalid scene handling testable. It also prevents local directory contents from silently changing the user-facing choices or breaking reproducibility between runs.

**Alternatives considered**:

- Derive the first six scenes from local assets: rejected because local filesystem state would change the catalog and make tests less reproducible.
- Require a user-provided catalog before any run: rejected for the MVP because it adds setup burden and weakens the requirement that exactly six official scene choices are exposed.

## Decision: Preserve local-only execution and asset validation

**Decision**: The scene workflow will reject remote audio paths and remote scene asset paths. It will validate that the input audio and selected scene assets exist locally before model execution. Validation covers checkpoint/model files, scene metadata, acoustic-prior/RIR availability where required, license or usage metadata, and local output path safety.

**Rationale**: Existing project policy treats source media, generated artifacts, and model assets as local-only. This feature touches user audio and third-party model assets, so validation must prevent accidental uploads, downloads, or remote execution.

**Alternatives considered**:

- Automatically download missing official scenes: rejected because the specification explicitly forbids automatic downloads during validation/execution.
- Permit URL-based audio or asset paths: rejected because remote execution/download behavior is out of scope and would require a future specification.

## Decision: Deterministic placeholder fallback for missing real scene priors

**Decision**: If real scene assets or priors are unavailable and fallback is explicitly allowed, the workflow records the selected scene metadata and produces deterministic placeholder priors or reports clearly marked as non-real scene priors. Real-model-only execution fails when required assets are missing.

**Rationale**: This keeps the pipeline demonstrable while avoiding false claims that a generated prior came from official NeRF scene assets. It also aligns with the existing fallback pattern for acoustic priors and spatialization.

**Alternatives considered**:

- Disable fallback for all missing scenes: rejected because it prevents local experimentation when scene assets are incomplete.
- Use generic room priors while preserving the selected scene label: rejected because it could mislead reviewers into treating generic acoustics as scene-specific NeRF output.

## Decision: Scene parameters use explicit bounds and provenance

**Decision**: Each scene declares coordinate bounds. Source and listener positions must be finite, include units and coordinate convention, and fall within the selected scene's bounds. Out-of-bounds positions fail validation with an actionable correction. Default position values and user-provided values are recorded distinctly.

**Rationale**: Scene geometry varies. Silent clamping or warning-only validation can produce misleading acoustic priors and weaken reproducibility.

**Alternatives considered**:

- Clamp out-of-bounds positions: rejected because it changes user intent and can hide configuration mistakes.
- Treat bounds as warnings: rejected because invalid scene coordinates should not produce trusted model artifacts.

## Decision: Preserve accepted input duration by default

**Decision**: The default duration behavior preserves the accepted input audio duration. Optional chunking or trimming must be explicit and recorded in the scene parameter set and run report.

**Rationale**: The existing audio pipeline verifies duration and channel contracts. Preserving duration by default minimizes surprising output behavior and makes runs easier to compare.

**Alternatives considered**:

- Always trim/pad to scene-specific windows: rejected because it changes user media without an explicit request.
- Always chunk long audio: rejected because it complicates the MVP and report structure.

## Decision: Block real-model execution when license or usage metadata is missing

**Decision**: Missing scene license or usage metadata blocks real-model scene execution. Fallback/report-only mode may still produce a validation report explaining the missing metadata.

**Rationale**: The project constitution requires model-backed features to identify source, version/checkpoint, license or usage constraints, runtime dependencies, preprocessing, and traceability.

**Alternatives considered**:

- Warning-only license metadata: rejected because it allows unverifiable third-party asset use.
- Optional license metadata for local experiments: rejected because local-only execution does not remove usage/governance requirements.

## Decision: Extend existing Python CLI pipeline rather than add a new application surface

**Decision**: Implement scene selection as an extension of the existing Python package and CLI, adding scene catalog, validation, contracts, reporting, and tests under the current `src/audio_pipeline` and `tests` layout.

**Rationale**: The project already has CLI commands, local path validation, run summaries, model adapter configs, acoustic prior generation, spatialization, and verification reports. Extending these preserves architecture and avoids another interface layer.

**Alternatives considered**:

- Add a separate scene-selection app: rejected as unnecessary for the current local pipeline scope.
- Implement only documentation/config without CLI behavior: rejected because user stories require executable validation and reports.
