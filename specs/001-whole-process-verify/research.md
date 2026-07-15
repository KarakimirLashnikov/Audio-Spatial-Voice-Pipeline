# Research: Whole Process Verification

## Decision: Use a local run directory per pipeline execution

**Rationale**: The specification requires all reports and artifacts to remain local, failed-run
artifacts to be preserved, and reviewers to inspect inputs, intermediate artifacts, outputs, and
verification results. A per-run directory gives every stage a stable place to write artifacts and
keeps success and failure evidence together.

**Alternatives considered**:

- Single shared output directory: rejected because artifact collisions and overwrite protection are
  harder to enforce.
- External artifact store: rejected because the first implementation is explicitly local-only.

## Decision: Represent each pipeline stage with explicit artifact contracts

**Rationale**: The constitution requires modular pipeline contracts. Stage artifacts provide the
boundary between target speaker extraction, acoustic scene prior generation, spatialization, and
verification. Each artifact records format, channel count, duration, relationship to the source, and
model metadata where applicable.

**Alternatives considered**:

- Passing only in-memory objects between stages: rejected because it prevents independent
  verification and post-failure inspection.
- Free-form logs only: rejected because downstream validation and tests need structured fields.

## Decision: Implement model-backed stages behind adapters

**Rationale**: The README identifies ClearerVoice-Studio-style extraction, NeRAF-style acoustic
priors, and ImmerseDiffusion-style generation as target model families. Adapters allow the first
pipeline implementation to support stubs or configured local model assets while preserving the same
stage contracts and run summary fields.

**Alternatives considered**:

- Hard-coding one model stack into orchestration: rejected because model availability, setup, and
  licenses may vary.
- Training models as part of the feature: rejected because the spec scopes training out.

## Decision: Verification fails any mandatory audio contract violation

**Rationale**: The clarification session established that mandatory audio contract violations fail
the run. This keeps the term "verified" meaningful and aligns with constitution-required audio
quality gates.

**Alternatives considered**:

- Warn-only verification: rejected because invalid outputs could be reported as successful.
- Mixed critical/minor policy: rejected for v1 because mandatory contract boundaries are clearer and
  easier to test.

## Decision: Include or generate a tiny representative verification sample

**Rationale**: A default sample lets contributors run the whole workflow and verify task completion
without sourcing external media. The sample can be generated locally when redistribution of media is
undesirable.

**Alternatives considered**:

- Require every user to provide sample media: rejected because it increases setup friction and makes
  automated verification less repeatable.
- Only verify real user inputs: rejected because it does not support deterministic project-level
  validation.

## Decision: Use JSON schemas for public artifact contracts

**Rationale**: The feature is a Python CLI/library with structured local artifacts. JSON schemas are
simple to review, technology-neutral enough for documentation, and directly useful for contract
tests against run summaries and verification reports.

**Alternatives considered**:

- OpenAPI: rejected because no web API is planned for this feature.
- Markdown-only contracts: rejected because tests benefit from machine-readable schema fields.

## Decision: CPU-compatible path with optional acceleration metadata

**Rationale**: The target environment is local developer hardware. Model-backed production runs may
use GPUs, but the default verification sample must run or fail clearly without acceleration.
Recording selected device and fallback behavior satisfies observability and resource governance.

**Alternatives considered**:

- Require GPU for all runs: rejected because it blocks repeatable local validation for many
  contributors.
- Hide resource selection: rejected because users need diagnosable failures for long-running model
  stages.
