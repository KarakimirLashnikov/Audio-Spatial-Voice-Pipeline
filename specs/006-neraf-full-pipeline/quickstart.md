# Quickstart: NeRAF Full Pipeline Framework

**Feature**: NeRAF Full Pipeline Framework (specs/006-neraf-full-pipeline)
**Prerequisites**: NVIDIA GPU (≥ 8 GB VRAM), CUDA toolkit, COLMAP on PATH, Python ≥ 3.11

## Overview

This guide demonstrates the end-to-end flow: training a custom NeRAF scene from images, exporting it for inference, and using it in the existing spatial audio pipeline. Each step is independently verifiable.

## Step 1: Environment Setup

```bash
# Install training dependencies (one-time)
pip install nerfstudio
pip install opencv-python           # for video frame extraction
pip install pyroomacoustics          # for synthetic RIR supervision (if no real RIR)

# Verify GPU is detected
python -c "import torch; assert torch.cuda.is_available(), 'CUDA GPU required'; print(torch.cuda.get_device_name(0))"
# Expected: prints GPU name (e.g., "NVIDIA GeForce RTX 4080")

# Verify COLMAP is on PATH
colmap --help
# Expected: COLMAP help text. If "command not found", install from https://colmap.github.io/
```

## Step 2: Validate Scene Data (User Story 2)

```bash
# Validate a directory of images (no RIR = synthetic supervision)
python -m audio_pipeline.cli validate-data \
  --input my_room_photos/ \
  --output-dir runs/validation

# Expected output: data-validation-report.json with all checks passing
# If checks fail, each failure includes a remediation suggestion

# Validate with an optional RIR measurement
python -m audio_pipeline.cli validate-data \
  --input my_room_photos/ \
  --rir my_room_rir.wav \
  --output-dir runs/validation
```

**Verification**: Open `runs/validation/data-validation-report.json`. Verify `overall_status` is `"pass"` (or `"warning"` for non-blocking issues). Verify all 5 check dimensions are present.

## Step 3: Train a Custom Scene (User Story 1)

```bash
# Full training: data validation → COLMAP → NeRF → NeRAF → export
python -m audio_pipeline.cli train \
  --input my_room_photos/ \
  --scene-name my_living_room \
  --output-dir runs/training \
  --auto-train        # skip interactive confirmation after validation passes

# Training progress logs written to runs/training/train-<id>/training_log.jsonl
# Human-readable progress echoed to stderr
```

**During training** (verify observability):
```bash
# In another terminal, tail the training log
tail -f runs/training/train-<id>/training_log.jsonl | jq '.'
# Expected: lines with iteration, loss, psnr, elapsed_seconds, gpu_memory_mb, timestamp
```

**Verification**: After completion, verify `run-summary.json` shows status `"completed"` and `exported_checkpoint_path` points to the exported scene.

## Step 4: Export a Scene (User Story 3)

```bash
# Export audio-only checkpoint from a completed training run
python -m audio_pipeline.cli export-scene \
  --run-id train-<id> \
  --mode audio-only \
  --output-dir models/neraf/custom

# Expected output: exported-scene.json + checkpoint.ckpt in models/neraf/custom/my_living_room/
```

**Verification**:
```bash
# Verify exported scene appears in the scene catalog
python -m audio_pipeline.cli scene-catalog
# Expected: "my_living_room" listed alongside the 8 pre-trained scenes

# Verify the existing model readiness check accepts it
python -m audio_pipeline.cli model-readiness \
  --setup-config models/local-model-setup.json \
  --output-dir runs/readiness-custom \
  --hardware-profile models/hardware-profile.json \
  --overwrite
# Expected: custom scene reported as "ready"
```

## Step 5: Use Custom Scene in Pipeline (Integration)

```bash
# Use the custom-trained scene exactly like pre-trained scenes
python run.py \
  --source mynoisy.wav \
  --ref myclean.wav \
  --nerf-scene my_living_room \
  --device cuda \
  --run-id custom-scene-test

# Expected: complete pipeline runs, producing spatial audio with the custom scene's RIR
```

**Verification**: Open `runs/custom-scene-test/quality-report.html`. Verify all stages passed and the acoustic priors stage reports `model_family: "NeRAF"` with `model_checkpoint: "my_living_room"`.

## GPU Enforcement Tests

```bash
# Test 1: No GPU → hard error
# (Run on a machine without CUDA or with CUDA_VISIBLE_DEVICES="")
CUDA_VISIBLE_DEVICES="" python -m audio_pipeline.cli train --input ./test_images/ --scene-name test
# Expected: non-zero exit code, error message "CUDA-capable GPU required", exits within 3 seconds

# Test 2: Insufficient VRAM → hard error
# (On a GPU with <8 GB VRAM)
python -m audio_pipeline.cli train --input ./test_images/ --scene-name test --min-vram 999
# Expected: non-zero exit code, error message "requires 999 GB VRAM, detected X GB"

# Test 3: COLMAP not on PATH → hard error before GPU work
# (Move colmap temporarily off PATH)
PATH=/usr/bin python -m audio_pipeline.cli train --input ./test_images/ --scene-name test
# Expected: non-zero exit code, error message "COLMAP not found on PATH", exits within 3 seconds
```

## Training Recovery

```bash
# Resume an interrupted training run
python -m audio_pipeline.cli train --resume train-<id>

# Or resume the latest interrupted run in an output directory
python -m audio_pipeline.cli train --resume-latest --output-dir runs/training

# Expected: training continues from the last saved checkpoint,
# with no more than 100 iterations of progress lost
```

## Synthetic Supervision Mode

```bash
# Train without RIR measurements (geometric simulation as supervision)
python -m audio_pipeline.cli train \
  --input my_room_photos/ \
  --scene-name synth_room \
  --no-rir    # triggers synthetic supervision

# Expected: exported scene metadata shows supervision: "synthetic"
# The smoke test still passes (non-silent RIR with plausible decay)
# but the quality caveat "lower spatial accuracy expected" is recorded
```
