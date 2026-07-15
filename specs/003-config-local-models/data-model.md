# Data Model: Configure Local Models

## Local Hardware Profile

Represents the workstation resource baseline used for readiness validation.

**Fields**:

- `profile_id`: Local identifier for the hardware profile.
- `system_memory_gb`: System memory in gigabytes. Default target: `16`.
- `cpu_cores`: Available CPU cores. Default target: `8`.
- `gpu_model`: GPU model name, e.g. `RTX3050`.
- `gpu_memory_gb`: GPU memory in gigabytes. Default target: `4`.
- `permitted_devices`: Devices that validation may select, such as `cpu` and `cuda`.

**Validation Rules**:

- Memory and core counts must be positive.
- GPU readiness is allowed only when the model entry declares compatibility with available VRAM.
- If GPU is not permitted, all entries must select CPU or fallback.

## Local Model Setup Entry

Represents one configured model family before export.

**Fields**:

- `model_family`: `ClearerVoice`, `NeRAF`, or `Helix`.
- `stage`: `extraction`, `acoustic_priors`, or `spatialization`.
- `model_source`: Provider, repository, package, or local integration source.
- `model_checkpoint`: Checkpoint, version, release tag, or weight identifier.
- `license_or_usage`: License or usage constraint summary.
- `local_asset_path`: Operator-provided local model path or local cache location.
- `preprocessing_summary`: Required sample-rate, loudness, segmentation, normalization, channel, or
  alignment preprocessing.
- `supported_devices`: Devices the model can use.
- `preferred_device`: Requested device.
- `allow_fallback`: Whether fallback may be exported if readiness is not ready.
- `lightweight_or_4gb_compatible`: Whether the configured checkpoint is declared safe for 4GB VRAM.
- `estimated_gpu_memory_gb`: Optional estimated GPU memory requirement.

**Validation Rules**:

- `local_asset_path` must be local and must exist for ready classification.
- Remote URLs and cloud storage paths are invalid.
- ClearerVoice maps to extraction, NeRAF maps to acoustic priors, and Helix maps to
  spatialization.
- NeRAF defaults to fallback-recommended on 4GB VRAM unless
  `lightweight_or_4gb_compatible` is true or estimated memory fits the profile. Helix v0.7 is
  treated as lightweight on 4GB VRAM when its local asset exists and no explicit over-VRAM estimate
  is declared.

## Model Readiness Report

Represents validation results for all configured model entries.

**Fields**:

- `report_id`: Local report identifier.
- `hardware_profile`: Hardware profile snapshot used for validation.
- `output_directory`: Ignored local run/output directory where report was written.
- `entries`: Per-model readiness results.
- `overall_status`: `ready`, `mixed`, or `blocked`.
- `created_at`: Report creation timestamp.

**Per-entry readiness fields**:

- `model_family`
- `stage`
- `classification`: `ready`, `fallback_recommended`, or `unavailable`.
- `selected_device`
- `resource_assessment`
- `reason`
- `actionable_correction`
- `can_export`

**Validation Rules**:

- Every configured model family must have exactly one readiness result.
- Unavailable entries require an actionable correction.
- Fallback-recommended entries can export only if fallback is explicitly allowed.

## Exported Adapter Configuration

Represents pipeline-compatible adapter configuration generated from a readiness report.

**Fields**:

- `export_id`: Local export identifier.
- `readiness_report_path`: Local path to the readiness report that authorized export.
- `output_path`: Ignored local output path where the adapter config is written.
- `real_model_only`: Whether export targets real-model-only execution.
- `adapters`: Adapter entries compatible with the existing true-model pipeline contract.

**Validation Rules**:

- Export requires a readiness report.
- Real-model-only export requires all three entries to be `ready`.
- Mixed-mode export may include fallback-permitted entries.
- Export must not overwrite an existing file unless replacement is explicitly requested.

## State Transitions

### Readiness

`declared` → `validated` → `ready`

Failure or fallback transitions:

- `declared` → `unavailable` when local path, license metadata, or required fields are invalid.
- `validated` → `fallback_recommended` when resources are insufficient but fallback is allowed.
- `fallback_recommended` → `ready` only after the operator updates the entry with a compatible
  checkpoint or device choice.

### Export

`not_requested` → `requested` → `exported`

Failure transitions:

- `requested` → `blocked` when readiness validation has not run.
- `requested` → `blocked` when real-model-only export includes any unavailable or fallback entry.
- `requested` → `blocked` when output overwrite would occur without explicit replacement.
