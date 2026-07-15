# Data Model: NeRF Scene Selection

## OfficialNeRFScene

Represents one of the six fixed official pretrained NeRF Synthetic scenes exposed by this feature.

### Fields

- `scene_id`: Stable identifier used by operators and reports. Required; unique across the six-scene catalog.
- `label`: Human-readable scene label. Required.
- `source`: Official model or dataset source reference. Required.
- `model_checkpoint`: Scene checkpoint or pretrained asset identifier. Required for real-model execution.
- `local_asset_path`: Local directory where scene assets are expected. Required; must be local.
- `metadata_path`: Local scene metadata file path. Required for real-model execution.
- `acoustic_prior_path`: Optional local precomputed prior or RIR path when available.
- `license_or_usage`: License or usage constraints. Required for real-model execution.
- `supported_devices`: Supported execution devices such as `cpu` or `cuda`.
- `coordinate_convention`: Coordinate convention for scene parameters. Required.
- `unit`: Distance unit, defaulting to meters unless the scene declares otherwise.
- `coordinate_bounds`: Minimum and maximum valid coordinates for source/listener positions.
- `resource_notes`: Human-readable notes about memory, disk, or runtime constraints.
- `status`: One of `ready`, `fallback_permitted`, or `blocked` after validation.

### Validation Rules

- Exactly six scenes must exist in the catalog.
- `scene_id` values must be stable, non-empty, and unique.
- `local_asset_path`, `metadata_path`, and `acoustic_prior_path` must be local paths when present.
- Missing license or usage metadata blocks real-model execution.
- Missing required scene assets blocks real-model-only execution.
- Coordinate bounds must be present before validating user positions.

## SceneSelectionRequest

Represents an operator request to run scene-based validation or generation.

### Fields

- `input_audio_path`: Local input audio file path. Required.
- `scene_id`: Selected official scene identifier. Required.
- `source_position`: Source coordinate set. Optional; defaults must be recorded when omitted.
- `listener_position`: Listener coordinate set. Optional; defaults must be recorded when omitted.
- `duration_handling`: `preserve`, `chunk`, or `trim`. Default is `preserve`.
- `fallback_mode`: Explicit fallback permission or real-model-only mode.
- `output_dir`: Local ignored run/output directory. Required.
- `overwrite`: Whether existing output artifacts may be replaced. Default false.

### Validation Rules

- `input_audio_path` must exist, be readable, be local, and contain non-silent audio.
- `scene_id` must match one of the six catalog scene IDs.
- Remote input audio paths and remote scene asset paths are rejected.
- Existing output artifacts are protected unless `overwrite` is explicitly true.
- `duration_handling=preserve` keeps accepted input duration unless chunking or trimming is explicitly requested.

## SceneParameterSet

Represents source/listener parameter provenance for a selected scene.

### Fields

- `source_position`: Coordinate triple with unit and convention.
- `listener_position`: Coordinate triple with unit and convention.
- `coordinate_convention`: Canonical convention used for the run.
- `unit`: Distance unit.
- `scene_bounds`: Bounds copied from the selected scene for validation/reporting.
- `duration_handling`: Duration behavior used for the run.
- `defaults_used`: List of parameters populated from defaults.
- `user_provided`: List of parameters explicitly supplied by the operator.

### Validation Rules

- All coordinate values must be finite numbers.
- Source and listener positions must fall within the selected scene's declared bounds.
- Defaults must be distinguishable from user-provided values in the run report.

## SceneRunReport

Represents validation and execution outcomes for scene selection.

### Fields

- `run_id`: Stable run identifier.
- `input_audio_metadata`: Readability, sample rate, channel count, duration, and non-silent status.
- `selected_scene`: Scene identifier, label, source, local asset status, and license/usage metadata status.
- `parameters`: SceneParameterSet used for the run.
- `mode`: `real_model`, `fallback`, `report_only`, or `blocked`.
- `artifacts`: Generated scene metadata, priors, RIR WAV, spatial audio, logs, and verification paths.
- `warnings`: Non-blocking warnings.
- `actionable_corrections`: Corrections for missing assets, invalid IDs, invalid coordinates, or missing metadata.
- `local_only`: Boolean confirming local-only execution.

### State Transitions

1. `requested`: Request received but not validated.
2. `validated`: Input audio, scene ID, paths, metadata, and parameters pass validation.
3. `ready`: Real scene assets and metadata are available.
4. `fallback_permitted`: Real scene assets are missing but explicit fallback is allowed.
5. `blocked`: Invalid input, unsupported scene, missing required metadata, missing assets in real-model-only mode, or unsafe output overwrite.
6. `completed`: Report and artifacts were written under the local output directory.

### Validation Rules

- Reports must list scene ID, scene label, asset status, license/usage metadata status, readiness outcome, model/fallback provenance, and artifact paths.
- Generated reports and artifacts must remain under ignored local output directories.
- Placeholder fallback priors/reports must be clearly marked as non-real scene priors.
