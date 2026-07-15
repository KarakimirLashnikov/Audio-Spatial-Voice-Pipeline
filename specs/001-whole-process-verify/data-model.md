# Data Model: Whole Process Verification

## Entity: Source Media

**Purpose**: Represents the noisy monaural video used as the primary input.

**Fields**:

- `source_media_id`: Stable identifier derived from path and content metadata.
- `path`: Local filesystem path.
- `audio_present`: Whether a usable audio track exists.
- `duration_seconds`: Duration of the source audio timeline.
- `channel_count`: Expected to be 1 for monaural input.
- `sample_rate_hz`: Detected or declared audio sample rate.
- `permission_confirmed`: User assertion that they can process the media.

**Validation rules**:

- Must exist and be readable before a run starts.
- Must contain a non-silent usable audio track.
- Must not be uploaded, exported, or published by this feature.

## Entity: Target Speaker Reference

**Purpose**: Identifies the speaker to extract and spatialize.

**Fields**:

- `reference_id`: Stable identifier derived from path and content metadata.
- `path`: Local filesystem path.
- `duration_seconds`: Duration of reference audio.
- `sample_rate_hz`: Detected or declared sample rate.
- `quality_status`: `valid`, `too_short`, `silent`, `unreadable`, or `no_match`.

**Validation rules**:

- Must exist and be readable.
- Must be long enough and non-silent for speaker identity guidance.
- If no matching target speaker is found in source media, the extraction stage fails.

## Entity: Target Position

**Purpose**: Defines where the target speaker should be placed in the generated spatial output.

**Fields**:

- `x`: User-provided horizontal position value.
- `y`: User-provided depth position value.
- `z`: User-provided vertical position value.
- `unit`: Unit for the position, defaulting to meters unless specified otherwise.
- `coordinate_convention`: The convention used to interpret axes.

**Validation rules**:

- Must be provided for each full pipeline run.
- Must contain three finite numeric coordinates.
- Coordinate convention must be recorded in the run summary.

## Entity: Pipeline Run

**Purpose**: One complete attempt to process source media into verified spatial audio.

**Fields**:

- `run_id`: Unique run identifier.
- `status`: `pending`, `running`, `succeeded`, or `failed`.
- `created_at`: Local timestamp when run metadata is created.
- `completed_at`: Local timestamp when the run reaches a terminal state.
- `source_media`: Reference to Source Media.
- `target_speaker_reference`: Reference to Target Speaker Reference.
- `target_position`: Reference to Target Position.
- `stages`: Ordered list of Stage Artifacts and stage statuses.
- `run_directory`: Local filesystem directory for all artifacts.
- `summary_path`: Local path to `run-summary.json`.
- `verification_report_path`: Local path to `verification-report.json` when available.

**State transitions**:

- `pending` → `running` when validation and orchestration start.
- `running` → `succeeded` only after all stages complete and verification passes.
- `running` → `failed` when an input, stage, resource, or verification failure occurs.
- Failed runs preserve partial artifacts with failed status.

## Entity: Stage Artifact

**Purpose**: A named output or partial output from a pipeline stage.

**Fields**:

- `artifact_id`: Unique identifier within a run.
- `stage`: `extraction`, `acoustic_priors`, `spatialization`, or `verification`.
- `status`: `pending`, `running`, `succeeded`, or `failed`.
- `path`: Local artifact path.
- `artifact_type`: `clean_voice`, `acoustic_priors`, `spatial_audio`, `report`, or `log`.
- `format`: File format such as WAV or JSON.
- `duration_seconds`: Duration for audio artifacts.
- `sample_rate_hz`: Sample rate for audio artifacts.
- `channel_count`: Channel count for audio artifacts.
- `channel_order`: Channel convention/order for spatial output when applicable.
- `model_family`: Model family or adapter used when applicable.
- `model_checkpoint`: Checkpoint or version identifier when applicable.
- `preprocessing_summary`: Input preparation applied for this artifact.
- `failure_reason`: Clear reason when status is failed.

**Validation rules**:

- Successful artifacts must exist, be readable, and match their declared contract.
- Spatial audio artifacts must declare channel count and FOA channel convention/order when FOA is
  used.
- Model-backed artifacts must include model metadata sufficient for reproduction.

## Entity: Verification Report

**Purpose**: Human-readable and machine-checkable record of validation outcomes.

**Fields**:

- `report_id`: Unique report identifier.
- `run_id`: Associated Pipeline Run identifier.
- `status`: `passed` or `failed`.
- `checks`: Ordered list of verification checks.
- `mandatory_contract_violations`: List of mandatory failures; any item fails the run.
- `listening_checklist`: Manual review checklist when perceptual quality cannot be fully automated.
- `artifact_contract_summary`: Summary of artifact paths and audio contract fields.
- `review_time_target_minutes`: Target review time, set to 5 minutes for the run summary.

**Validation rules**:

- Must be produced for every completed or failed verification attempt.
- Must fail if mandatory artifacts are missing, unreadable, silent, duration-mismatched beyond
  tolerance, or have incorrect channel count/order.
- Must identify the failing stage and at least one actionable correction for failed runs.
