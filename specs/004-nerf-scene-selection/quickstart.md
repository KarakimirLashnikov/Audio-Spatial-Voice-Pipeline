# Quickstart: NeRF Scene Selection

This guide validates the scene-selection feature end to end after implementation.

## Prerequisites

- Run commands from the repository root.
- Use the project Python environment. On this workstation, prefer the existing `clearvoice` conda environment.
- Keep scene assets and generated run outputs local.
- Prepare or verify a six-scene catalog using a fixed subset of official NeRF Synthetic scenes.
- Place official scene assets under local ignored model/data directories before real-model-only validation.

## 1. List the scene catalog

```powershell
conda run -n clearvoice python -m audio_pipeline.cli scene-catalog
```

Expected outcome:

- Exactly six scenes are listed.
- Each scene includes `scene_id`, label, expected local asset path, coordinate bounds, license/usage metadata status, and readiness status.
- No remote downloads or uploads occur.

## 2. Validate an input audio file and scene selection

```powershell
conda run -n clearvoice python -m audio_pipeline.cli scene-validate `
  --input-audio tests/fixtures/sample_input.wav `
  --scene-id <one-of-six-scene-ids> `
  --output-dir runs/scene-validation `
  --allow-fallback `
  --overwrite
```

Expected outcome:

- The input audio path is local, readable, non-silent, and recorded with sample rate, channel count, and duration.
- The selected scene ID is accepted.
- The report records scene label, local asset status, license/usage metadata status, coordinate convention, and readiness/fallback outcome.
- All generated files remain under `runs/scene-validation`.

## 3. Reject an unsupported scene

```powershell
conda run -n clearvoice python -m audio_pipeline.cli scene-validate `
  --input-audio tests/fixtures/sample_input.wav `
  --scene-id not-a-scene `
  --output-dir runs/scene-invalid `
  --allow-fallback `
  --overwrite
```

Expected outcome:

- Validation fails before model execution.
- The error or report lists all six valid scene identifiers.
- No model inference starts.

## 4. Validate coordinate bounds

```powershell
conda run -n clearvoice python -m audio_pipeline.cli scene-validate `
  --input-audio tests/fixtures/sample_input.wav `
  --scene-id <one-of-six-scene-ids> `
  --source-x 999 --source-y 999 --source-z 999 `
  --listener-x 0 --listener-y 1 --listener-z 0 `
  --output-dir runs/scene-bounds `
  --allow-fallback `
  --overwrite
```

Expected outcome:

- Validation fails because source coordinates are outside the selected scene bounds.
- The report gives an actionable correction and records the selected scene bounds.

## 5. Confirm fallback reporting for missing real assets

```powershell
conda run -n clearvoice python -m audio_pipeline.cli scene-validate `
  --input-audio tests/fixtures/sample_input.wav `
  --scene-id <scene-with-missing-assets> `
  --output-dir runs/scene-fallback `
  --allow-fallback `
  --overwrite
```

Expected outcome:

- The run does not claim to produce real NeRF scene priors.
- Deterministic placeholder priors or reports are clearly marked as non-real scene priors.
- Selected scene metadata and missing asset corrections are preserved.

## 6. Confirm real-model-only blocking behavior

```powershell
conda run -n clearvoice python -m audio_pipeline.cli scene-validate `
  --input-audio tests/fixtures/sample_input.wav `
  --scene-id <scene-with-missing-assets-or-license> `
  --output-dir runs/scene-real-only `
  --real-model-only `
  --overwrite
```

Expected outcome:

- Validation fails when required scene assets, license metadata, or usage metadata are missing.
- The report states that real-model execution is blocked.

## 7. Run automated validation

```powershell
conda run -n clearvoice python -m pytest tests/contract tests/unit tests/integration
```

Expected outcome:

- Scene catalog contracts pass.
- Scene request/report validation tests pass.
- Existing audio pipeline contract tests remain passing.
