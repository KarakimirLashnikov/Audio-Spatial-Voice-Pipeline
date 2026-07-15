# Data Model: Import True Model

## Model Adapter Configuration

Represents the pinned configuration for one true model-backed pipeline stage.

**Fields**:

- `stage`: One of `extraction`, `acoustic_priors`, or `spatialization`.
- `enabled`: Whether this adapter is intended to run for the stage.
- `model_family`: Human-readable model family name.
- `model_source`: Provider, repository, package, or local integration source.
- `model_checkpoint`: Checkpoint, version, release tag, or weight identifier.
- `license_or_usage`: License or usage constraint summary known to the operator.
- `local_asset_path`: User-provided local path or local cache location for weights/assets.
- `preprocessing_summary`: Required sample-rate, loudness, segmentation, normalization, channel, or
  alignment preprocessing.
- `supported_devices`: Devices the adapter may use, such as `cpu`, `cuda`, or provider-specific
  accelerators.
- `preferred_device`: Operator-selected device for a run.
- `allow_fallback`: Whether deterministic fallback may be used if this adapter is unavailable.
- `adapter_entrypoint`: Local adapter identifier or import path used by implementation code.

**Validation Rules**:

- `stage`, `model_family`, `model_source`, `model_checkpoint`, `local_asset_path`, and
  `preprocessing_summary` are required when `enabled` is true.
- `local_asset_path` must refer to a local filesystem path or cache location, not an HTTP/S3/GS URL.
- Real-model-only runs require enabled and available configurations for all three stages.
- `allow_fallback` must be false or ignored for real-model-only success semantics.

## Model Runtime Status

Represents setup and execution status for one model-backed stage during a run.

**Fields**:

- `stage`: Stage name.
- `mode`: `real_model`, `fallback`, or `unavailable`.
- `status`: `pending`, `running`, `succeeded`, or `failed`.
- `selected_device`: Device selected for the stage.
- `asset_resolved`: Whether required local assets were found and accepted.
- `resource_status`: Resource availability summary such as `available`, `insufficient`, or
  `unknown`.
- `started_at` / `completed_at`: Optional timestamps for observability.
- `failure_reason`: Required when status is `failed` or mode is `unavailable`.
- `actionable_correction`: Required for common setup/runtime failures.
- `progress_events`: Ordered status messages for diagnosis.

**Validation Rules**:

- Failed or unavailable statuses must include `failure_reason` and `actionable_correction`.
- Succeeded `real_model` status must include selected device and resolved model configuration
  reference.
- Fallback status must be explicitly represented; it cannot be hidden behind a successful stage.

## Model-Backed Stage Artifact

Extends the existing stage artifact concept for outputs created by real model adapters.

**Fields**:

- Existing stage artifact fields: artifact id, stage, status, artifact type, path, format, duration,
  sample rate, channel count, channel order, progress events, and failure reason.
- `produced_by`: `real_model`, `fallback`, or `mixed`.
- `adapter_config_id`: Identifier for the adapter configuration used.
- `runtime_status_id`: Identifier for runtime status captured during execution.
- `preprocessing_summary`: Resolved preprocessing actually applied.
- `smoke_test_status`: `passed`, `failed`, or `not_run`.
- `listening_review_path`: Optional path to local listening review notes/checklist.

**Validation Rules**:

- Successful real-model artifacts must pass mandatory audio/file contracts and representative smoke
  tests.
- Spatial audio artifacts must retain FOA channel convention/order when FOA output is produced.
- Listening review cannot change a failed mandatory contract into success.

## Baseline Comparison

Represents comparison between deterministic fallback and real-model runs for the same input.

**Fields**:

- `comparison_id`: Unique local comparison identifier.
- `source_run_id`: Real-model run identifier.
- `baseline_run_id`: Deterministic fallback run identifier.
- `shared_input_refs`: Local references to source media, target speaker reference, and target
  position used by both runs.
- `real_model_report_path`: Local verification report path for real-model run.
- `fallback_report_path`: Local verification report path for baseline run.
- `differences`: Structured summary of model provenance, artifact paths, duration, channel count,
  verification status, and mandatory violations.
- `review_notes`: Optional local reviewer notes.

**Validation Rules**:

- Both compared runs must refer to the same source media, target reference, and target position.
- Comparison must not overwrite either run directory.
- If the real-model run fails mandatory contracts, the comparison records failure and keeps fallback
  artifacts available for diagnosis.

## State Transitions

### Adapter Availability

`declared` → `validated` → `available` → `running` → `succeeded`

Failure transitions:

- `declared` → `unavailable` when local assets or dependencies are missing.
- `available` → `failed` when runtime execution fails.
- `failed` or `unavailable` → `fallback` only when fallback is explicitly allowed and the run is not
  real-model-only.

### Run Mode

- `fallback`: all stages use deterministic fallback.
- `mixed`: at least one stage uses real model and at least one stage uses fallback.
- `real_model_only`: all three stages use real model adapters; unavailable or failed adapters fail
  the run before success.
