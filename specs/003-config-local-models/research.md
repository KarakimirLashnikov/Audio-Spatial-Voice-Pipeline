# Research: Configure Local Models

## Decision: Operator-provided local model assets only

**Rationale**: The project is local-only and model licenses vary. Requiring the operator to provide
local model paths/checkpoints keeps downloads, licensing, and storage explicit and auditable.

**Alternatives considered**:

- Automatic download into a cache: convenient but adds network dependency and ambiguous provider
  terms.
- Metadata-only validation without checking paths: easier to implement but fails too late during
  pipeline execution.

## Decision: Use hardware profile as a readiness baseline, not a benchmark

**Rationale**: The local setup layer should prevent obvious resource mismatches before full model
execution. It records 16GB memory, 8 CPU cores, RTX3050 4GB VRAM, and permitted devices, then
classifies model entries using declared resource metadata.

**Alternatives considered**:

- Run full model inference benchmarks: more accurate but slow and may fail destructively on memory.
- Ignore hardware until runtime: too late for safe setup and weakens actionable diagnostics.

## Decision: 4GB VRAM requires explicit compatibility declaration

**Rationale**: RTX3050 4GB can be useful for small/lightweight checkpoints but is risky for larger
NeRAF configurations. GPU readiness requires an explicit 4GB-compatible flag or
memory requirement within the profile.

**Alternatives considered**:

- Prefer GPU whenever detected: risks out-of-memory failures.
- Disable GPU entirely: overly conservative for lightweight checkpoints.

## Decision: NeRAF defaults to fallback-recommended while Helix v0.7 is lightweight-ready on 4GB VRAM

**Rationale**: NeRAF is likely more resource-intensive than target speaker extraction and should
remain fallback-recommended by default on RTX3050 4GB unless the operator declares a lightweight or
4GB-compatible checkpoint. Helix v0.7 replaces the unavailable ImmerseDiffusion path as a lightweight
spatialization model and is treated as ready when its local asset exists and no explicit over-VRAM
estimate is declared.

**Alternatives considered**:

- Treat all local paths as ready: ignores memory risk for NeRAF.
- Keep ImmerseDiffusion as the spatialization target: blocks practical local experimentation because
  public code/weights are unavailable.

## Decision: Readiness validation gates export

**Rationale**: Exported adapter config becomes runnable input to the true-model pipeline. Requiring
readiness first prevents unsafe or incomplete entries from becoming pipeline configuration.

**Alternatives considered**:

- Export anytime and let the pipeline fail later: weak diagnostics and delayed feedback.
- Export only fully ready real-model-only configs: prevents useful mixed-mode fallback workflows.

## Decision: Reports and exported configs go to ignored local output directories

**Rationale**: Readiness reports and exported configs can include local paths, license summaries, and
hardware details. Keeping them under `runs/<run-id>/` or another ignored output directory avoids
accidental commits and preserves local-only policy.

**Alternatives considered**:

- Store under specs for review: risks committing local paths and sensitive metadata.
- Console-only output: not reviewable and hard to feed into the pipeline.
