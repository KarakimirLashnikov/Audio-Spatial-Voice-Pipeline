# Quickstart: Configure Local Models

This guide validates local ClearerVoice, NeRAF, and Helix v0.7 setup readiness for a
workstation with 16GB system memory, 8 CPU cores, and RTX3050 4GB VRAM. It does not download model
assets or run remote model execution.

## Prerequisites

- Existing audio pipeline package and tests are available.
- Operator has obtained model weights/checkpoints according to each provider's license.
- Model asset paths are local filesystem paths or local cache locations.
- Generated readiness reports and exported adapter configs are written under ignored local output
  directories such as `runs/<run-id>/`.
- No model weights, generated reports, source media, or exported local configs are committed to git.

## Commands

From the repository root, run commands with `PYTHONPATH=src` until the package is installed in
editable mode.

Example readiness validation shape after implementation:

```bash
python -m audio_pipeline.cli model-readiness --setup-config path/to/local-model-setup.json --output-dir runs/local-model-readiness --hardware-profile default-rtx3050-4gb
```

Example export shape after implementation:

```bash
python -m audio_pipeline.cli export-model-config runs/local-model-readiness/readiness-report.json --output runs/local-model-readiness/model-config.json --allow-fallback
```

The exact CLI flags may be finalized during implementation, but behavior must match this guide:
manual local paths, no downloads, hardware-aware readiness, validation-before-export, ignored local
outputs, and adapter config compatibility.

**Validation recorded on 2026-07-15**: `python -m pytest` passed with 55 tests. The local model readiness scenario produced `runs/local-model-readiness/readiness-report.json`; ClearerVoice was ready, NeRAF is fallback-recommended on RTX3050 4GB VRAM while Helix v0.7 is ready when its local lightweight asset exists, and mixed-mode adapter export produced `runs/local-model-readiness/model-config.json` locally.

## Scenario 1: Validate local readiness

1. Create a local setup config for ClearerVoice, NeRAF, and Helix v0.7.
2. Include source, checkpoint/version, license or usage constraints, preprocessing summary, local
   asset path, supported devices, preferred device, fallback policy, and 4GB-compatible marker when
   applicable.
3. Run readiness validation with the RTX3050 4GB hardware profile.

**Expected outcome**:

- ClearerVoice, NeRAF, and Helix v0.7 each receive one classification: `ready`,
  `fallback_recommended`, or `unavailable`.
- NeRAF defaults to `fallback_recommended` on 4GB VRAM unless explicitly marked
  lightweight or 4GB-compatible; Helix v0.7 is expected `ready` when its local lightweight asset
  exists and no explicit over-VRAM estimate is declared.
- The readiness report includes selected device, resource assessment, reason, actionable correction,
  and local output path.

## Scenario 2: Reject remote or missing assets

1. Configure one model entry with an HTTP/S3/GS URL or a missing local path.
2. Run readiness validation.

**Expected outcome**:

- Remote URLs are rejected.
- Missing local paths are marked unavailable.
- No download is attempted.
- The report gives an actionable correction to provide a valid local path or cache location.

## Scenario 3: Export mixed-mode adapter config

1. Run readiness validation where ClearerVoice and Helix v0.7 are ready and NeRAF is
   fallback-recommended with fallback explicitly allowed.
2. Request adapter config export with fallback allowed.

**Expected outcome**:

- Export succeeds only after readiness validation.
- Exported config conforms to the existing true-model adapter configuration contract.
- Exported config clearly marks fallback-permitted stages.
- Output is written under the ignored local output directory.

## Scenario 4: Block unsafe real-model-only export

1. Run readiness validation where any model family is unavailable or fallback-recommended.
2. Request real-model-only export.

**Expected outcome**:

- Export fails.
- The blocking model family and stage are identified.
- The report explains the required correction, such as providing a local asset path or declaring a
  lightweight 4GB-compatible checkpoint.

## Scenario 5: Overwrite protection

1. Export a local adapter config to an ignored output path.
2. Attempt to export again to the same path without explicit replacement.

**Expected outcome**:

- Export is refused.
- Existing generated config remains unchanged.
- The operator receives a clear instruction to choose a new path or explicitly request replacement.

## Contract references

- Local hardware profile: [contracts/local-hardware-profile.schema.json](./contracts/local-hardware-profile.schema.json)
- Local model setup entry: [contracts/local-model-setup-entry.schema.json](./contracts/local-model-setup-entry.schema.json)
- Model readiness report: [contracts/model-readiness-report.schema.json](./contracts/model-readiness-report.schema.json)
- Exported adapter configuration: [contracts/exported-adapter-config.schema.json](./contracts/exported-adapter-config.schema.json)
- Entity model: [data-model.md](./data-model.md)
