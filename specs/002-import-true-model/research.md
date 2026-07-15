# Research: Import True Model

## Decision: Use per-stage pinned adapter configurations

**Rationale**: Target speaker extraction, acoustic-prior estimation, and spatial audio generation
have different model families, input contracts, preprocessing needs, device requirements, and asset
locations. Pinning configuration per stage makes provenance complete and avoids hidden global state.

**Alternatives considered**:

- Single project-level model profile: simpler to configure, but too coarse for stages with different
  providers and preprocessing.
- Per-run free-form model selection only: flexible, but weakens reproducibility unless resolved
  details are copied into a stable adapter configuration.

## Decision: Reference model assets by local path or cache location only

**Rationale**: The project constitution requires generated assets and model weights to define
tracked/ignored/downloaded status. User-provided local paths keep licensed or large model weights
out of git and avoid duplicating third-party artifacts in the project workspace.

**Alternatives considered**:

- Copy model weights into the project: easier path management but risks large commits and license
  mistakes.
- Automatic downloads: convenient, but introduces network dependency and ambiguous provider terms.
  This can be added later with explicit cache and license handling.

## Decision: Real-model-only mode requires all three stage adapters

**Rationale**: The clarified scope requires all three stages to be in the first implementation. A
real-model-only run must not silently become mixed-mode because that makes quality and regression
results ambiguous.

**Alternatives considered**:

- At least one true model stage: useful for incremental experimentation but insufficient for
  real-model-only semantics.
- Mixed-mode by default: practical for development, but must be explicit and reported as fallback.

## Decision: Keep deterministic fallback for development and comparison

**Rationale**: Existing deterministic fallback provides a stable baseline for contract tests,
representative samples, and comparison when real models fail or change behavior.

**Alternatives considered**:

- Remove fallback after adding real models: would reduce diagnosability and make CI dependent on
  third-party model availability.
- Treat fallback and real outputs as equivalent: rejected because summaries and reports must clearly
  identify provenance.

## Decision: Success requires objective contracts and representative smoke tests

**Rationale**: Automated success should depend on repeatable checks: file existence, readability,
non-silence, duration alignment, channel count/order, local-only paths, model metadata completeness,
and a small representative run. Listening review is valuable but subjective, so it is recorded
separately and cannot override failed mandatory contracts.

**Alternatives considered**:

- Require listening review before success: high assurance but impractical for automated local runs.
- Only validate artifact shape: too weak for model-backed audio changes and violates the testable
  audio quality gate principle.

## Decision: Adapter dispatch should be optional and dependency-light

**Rationale**: The base package should remain installable and testable without heavyweight research
model dependencies. Adapter code should validate configuration and gracefully report unavailable
providers unless the operator supplies local dependencies and assets.

**Alternatives considered**:

- Add all third-party model packages as required dependencies: simpler imports but impractical for
  users without GPU stacks and can make tests brittle.
- Shell out to external scripts only: easy integration with research repos but harder to validate
  structured runtime metadata and errors.
