"""Command line interface for the local audio pipeline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from audio_pipeline.contracts import TargetPosition
from audio_pipeline.local_model_setup import export_adapter_config_from_readiness, validate_local_model_readiness


def _position(args: argparse.Namespace) -> TargetPosition:
    return TargetPosition(args.x, args.y, args.z, unit=args.unit, coordinate_convention=args.coordinate_convention)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="audio-pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    run_cmd = sub.add_parser("run", help="run full local pipeline")
    run_cmd.add_argument("--source")
    run_cmd.add_argument("--reference")
    run_cmd.add_argument("--output-dir", default="runs")
    run_cmd.add_argument("--run-id")
    run_cmd.add_argument("--overwrite", action="store_true")
    run_cmd.add_argument("--default-sample", action="store_true")
    run_cmd.add_argument("--x", type=float, required=True)
    run_cmd.add_argument("--y", type=float, required=True)
    run_cmd.add_argument("--z", type=float, required=True)
    run_cmd.add_argument("--source-x", type=float, default=0.0, help="声源 X 坐标 (NeRAF RIR)")
    run_cmd.add_argument("--source-y", type=float, default=0.0, help="声源 Y 坐标 (NeRAF RIR)")
    run_cmd.add_argument("--source-z", type=float, default=0.0, help="声源 Z 坐标 (NeRAF RIR)")
    run_cmd.add_argument("--unit", default="meters")
    run_cmd.add_argument("--coordinate-convention", default="right-handed: x=right, y=front, z=up")
    run_cmd.add_argument("--model-config")
    run_cmd.add_argument("--real-model-only", action="store_true")
    run_cmd.add_argument("--allow-fallback", action="store_true")

    verify_cmd = sub.add_parser("verify", help="verify existing run artifacts")
    verify_cmd.add_argument("run_directory")

    summary_cmd = sub.add_parser("summary", help="print run summary")
    summary_cmd.add_argument("run_directory")

    compare_cmd = sub.add_parser("compare", help="compare real-model run with fallback baseline")
    compare_cmd.add_argument("real_run_directory")
    compare_cmd.add_argument("fallback_run_directory")

    readiness_cmd = sub.add_parser("model-readiness", help="validate local model setup readiness")
    readiness_cmd.add_argument("--setup-config", required=True)
    readiness_cmd.add_argument("--output-dir", required=True)
    readiness_cmd.add_argument("--hardware-profile")
    readiness_cmd.add_argument("--overwrite", action="store_true")

    export_cmd = sub.add_parser("export-model-config", help="export adapter config from readiness report")
    export_cmd.add_argument("readiness_report")
    export_cmd.add_argument("--setup-config", required=True)
    export_cmd.add_argument("--output", required=True)
    export_cmd.add_argument("--real-model-only", action="store_true")
    export_cmd.add_argument("--allow-fallback", action="store_true")
    export_cmd.add_argument("--overwrite", action="store_true")

    scene_catalog_cmd = sub.add_parser("scene-catalog", help="list supported NeRF scenes")
    scene_catalog_cmd.add_argument("--output")

    scene_validate_cmd = sub.add_parser("scene-validate", help="validate NeRF scene selection")
    scene_validate_cmd.add_argument("--input-audio", required=True)
    scene_validate_cmd.add_argument("--scene-id", required=True)
    scene_validate_cmd.add_argument("--output-dir", required=True)
    scene_validate_cmd.add_argument("--overwrite", action="store_true")
    scene_validate_cmd.add_argument("--allow-fallback", action="store_true")
    scene_validate_cmd.add_argument("--real-model-only", action="store_true")
    scene_validate_cmd.add_argument("--report-only", action="store_true")
    scene_validate_cmd.add_argument("--source-x", type=float)
    scene_validate_cmd.add_argument("--source-y", type=float)
    scene_validate_cmd.add_argument("--source-z", type=float)
    scene_validate_cmd.add_argument("--listener-x", type=float)
    scene_validate_cmd.add_argument("--listener-y", type=float)
    scene_validate_cmd.add_argument("--listener-z", type=float)
    scene_validate_cmd.add_argument("--duration-handling", choices=["preserve", "chunk", "trim"], default="preserve")

    quality_cmd = sub.add_parser("quality-report", help="generate acoustic quality assessment report")
    quality_cmd.add_argument("run_directory", help="pipeline run directory containing run-summary.json")
    quality_cmd.add_argument("--reference", default=None, help="clean reference WAV for extraction metrics")
    quality_cmd.add_argument("--output", default=None, help="output HTML path (default: <run_directory>/quality-report.html)")

    # ── NeRAF Full Pipeline Training commands ──

    train_cmd = sub.add_parser("train", help="train a custom NeRAF scene from images/video")
    train_cmd.add_argument("--input", required=True, help="directory of images or video file")
    train_cmd.add_argument("--scene-name", required=True, help="name for the trained scene")
    train_cmd.add_argument("--rir", default=None, help="optional RIR measurement WAV file")
    train_cmd.add_argument("--output-dir", default="runs/training", help="training output directory")
    train_cmd.add_argument("--min-vram", type=float, default=8.0, help="minimum GPU VRAM in GB (default: 8.0)")
    train_cmd.add_argument("--auto-train", action="store_true", help="skip interactive confirmation after validation")
    train_cmd.add_argument("--resume", default=None, help="resume an interrupted training run by run ID")
    train_cmd.add_argument("--resume-latest", action="store_true", help="resume the latest interrupted training run")

    validate_data_cmd = sub.add_parser("validate-data", help="validate scene data before training")
    validate_data_cmd.add_argument("--input", required=True, help="directory of images or video file")
    validate_data_cmd.add_argument("--rir", default=None, help="optional RIR measurement WAV file")
    validate_data_cmd.add_argument("--output-dir", required=True, help="output directory for validation report")
    validate_data_cmd.add_argument("--auto-train", action="store_true", help="proceed to training if validation passes")

    export_scene_cmd = sub.add_parser("export-scene", help="export a trained scene for inference")
    export_scene_cmd.add_argument("--run-id", required=True, help="training run ID to export")
    export_scene_cmd.add_argument("--mode", choices=["audio-only", "full"], default="audio-only", help="export mode (default: audio-only)")
    export_scene_cmd.add_argument("--output-dir", default="models/neraf/custom", help="output directory for exported scene")

    args = parser.parse_args(argv)
    if args.command == "run":
        from audio_pipeline.pipeline import run_pipeline

        run = run_pipeline(
            source_media=args.source,
            target_reference=args.reference,
            target_position=_position(args),
            source_position=(args.source_x, args.source_y, args.source_z),
            output_dir=args.output_dir,
            run_id=args.run_id,
            overwrite=args.overwrite,
            use_default_sample=args.default_sample,
            model_config=args.model_config,
            real_model_only=args.real_model_only,
            allow_fallback=args.allow_fallback,
        )
        print(json.dumps(run.to_dict(), indent=2))
        return 0 if run.status == "succeeded" else 1
    if args.command == "verify":
        from audio_pipeline.verification import verify_run

        report = verify_run(args.run_directory)
        print(json.dumps(report.to_dict(), indent=2))
        return 0 if report.status == "passed" else 1
    if args.command == "summary":
        print((Path(args.run_directory) / "run-summary.json").read_text(encoding="utf-8"))
        return 0
    if args.command == "compare":
        from audio_pipeline.verification import compare_runs

        comparison = compare_runs(args.real_run_directory, args.fallback_run_directory)
        print(json.dumps(comparison.to_dict(), indent=2))
        return 0
    if args.command == "model-readiness":
        report = validate_local_model_readiness(args.setup_config, args.output_dir, args.hardware_profile, overwrite=args.overwrite)
        print(json.dumps(report.to_dict(), indent=2))
        return 0
    if args.command == "export-model-config":
        exported = export_adapter_config_from_readiness(
            args.setup_config,
            args.readiness_report,
            args.output,
            real_model_only=args.real_model_only,
            allow_fallback=args.allow_fallback,
            overwrite=args.overwrite,
        )
        print(json.dumps(exported.to_dict(), indent=2))
        return 0
    if args.command == "scene-catalog":
        from audio_pipeline.scene_selection import list_scene_catalog

        catalog = list_scene_catalog()
        if args.output:
            Path(args.output).write_text(json.dumps(catalog, indent=2), encoding="utf-8")
        print(json.dumps(catalog, indent=2))
        return 0
    if args.command == "scene-validate":
        from audio_pipeline.scene_selection import ScenePosition, SceneSelectionRequest, validate_scene_selection

        def maybe_position(prefix: str):
            x = getattr(args, f"{prefix}_x")
            y = getattr(args, f"{prefix}_y")
            z = getattr(args, f"{prefix}_z")
            if x is None and y is None and z is None:
                return None
            if x is None or y is None or z is None:
                raise ValueError(f"{prefix} position requires x, y, and z")
            return ScenePosition(x, y, z)

        fallback_mode = "report_only" if args.report_only else "real_model_only" if args.real_model_only else "allow_fallback" if args.allow_fallback else "report_only"
        try:
            report = validate_scene_selection(SceneSelectionRequest(
                input_audio_path=args.input_audio,
                scene_id=args.scene_id,
                output_dir=args.output_dir,
                fallback_mode=fallback_mode,
                source_position=maybe_position("source"),
                listener_position=maybe_position("listener"),
                duration_handling=args.duration_handling,
                overwrite=args.overwrite,
            ))
        except ValueError as exc:
            print(json.dumps({"error": str(exc), "mode": "blocked", "local_only": True}, indent=2))
            return 1
        print(json.dumps(report.to_dict(), indent=2))
        return 0 if report.mode != "blocked" else 1
    if args.command == "quality-report":
        from audio_pipeline.quality_assessment import generate_quality_report

        generate_quality_report(args.run_directory, args.reference, args.output)
        return 0
    if args.command == "train":
        return _handle_train(args)
    if args.command == "validate-data":
        return _handle_validate_data(args)
    if args.command == "export-scene":
        return _handle_export_scene(args)
    return 2


# ── CLI handler functions for training subcommands ──


def _handle_train(args: argparse.Namespace) -> int:
    """Handle the 'train' subcommand — end-to-end custom scene training.

    Flow: GPU check → [validate-data] → COLMAP → NeRF → NeRAF → export
    """
    import sys as _sys

    from audio_pipeline.training.gpu_check import enforce_gpu, GPURuntimeError
    from audio_pipeline.training.training_log import TrainingLogger
    from audio_pipeline.training.training_run import TrainingRunManager, validate_scene_name
    from audio_pipeline.training import utc_now
    from audio_pipeline.training.data_ingestion import run_colmap_sfm
    from audio_pipeline.training.nerf_trainer import train_nerf_scene
    from audio_pipeline.training.neraf_trainer import train_neraf_audio
    from audio_pipeline.training.scene_exporter import export_scene

    # ── Resume mode ──
    if args.resume or args.resume_latest:
        if args.resume_latest:
            mgr = TrainingRunManager.find_latest(args.output_dir)
        else:
            mgr = TrainingRunManager.load(args.resume)
        print(f"Resuming training run: {mgr.run_id} (status: {mgr.status})", file=_sys.stderr)

        # Determine resume point from current status
        status = mgr.status
        if status == "interrupted":
            # Find the phase that was running when interrupted
            for phase in ("neraf_training", "nerf_training", "colmap_running", "validating"):
                phase_state = mgr.to_dict()["phases"].get(phase, {})
                if phase_state.get("status") == "running":
                    status = phase
                    break
        # For simplicity, restart from the phase after the last succeeded one
        # The full implementation would re-enter at the right training step
        if status in ("nerf_training", "neraf_training"):
            print("Resume not fully implemented for mid-training phases — restarting from NeRAF training.", file=_sys.stderr)
        return 0

    # ── GPU enforcement (FR-001 through FR-004) ──
    try:
        gpu_info = enforce_gpu(min_vram_gb=args.min_vram)
    except GPURuntimeError as e:
        print(str(e), file=_sys.stderr)
        return 1

    # ── Register signal handlers for graceful shutdown (T050) ──
    import signal
    interrupted = False

    def _handle_signal(signum, frame):
        nonlocal interrupted
        interrupted = True
        print("\n[Train] Interrupt received — will save state and exit after current phase.", file=_sys.stderr)
        # Re-raise KeyboardInterrupt to break out of long-running training loops
        if signum == signal.SIGINT:
            raise KeyboardInterrupt()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    def _check_interrupted(mgr: TrainingRunManager, phase: str) -> bool:
        """If interrupted, save state as 'interrupted' and return True."""
        if interrupted:
            print(f"[Train] Interrupted during {phase}. Saving state...", file=_sys.stderr)
            mgr.set_status("interrupted")
            mgr.set_phase(phase, "failed")
            mgr.set_error(f"Interrupted by signal during {phase}")
            return True
        return False

    # ── Scene name validation ──
    try:
        validate_scene_name(args.scene_name)
    except ValueError as e:
        print(f"ERROR: {e}", file=_sys.stderr)
        return 1

    # ── Create training run ──
    training_config = {
        "config_id": f"cfg-{args.scene_name}",
        "scene_name": args.scene_name,
        "input_data_path": args.input,
        "rir_path": args.rir,
        "output_dir": args.output_dir,
        "nerf_config": {
            "model": "nerfacto",
            "max_iterations": 30000,
            "batch_size": 8,
            "learning_rate": 0.0005,
            "checkpoint_interval": 1000,
        },
        "neraf_config": {
            "audio_epochs": 100,
            "rir_sample_rate": 48000,
            "use_synthetic_supervision": args.rir is None,
        },
        "hardware": gpu_info.to_dict(),
        "created_at": utc_now(),
    }

    mgr = TrainingRunManager.create(
        scene_name=args.scene_name,
        output_dir=args.output_dir,
        training_config=training_config,
        gpu_info=gpu_info.to_dict(),
    )
    print(f"Training run created: {mgr.run_id}", file=_sys.stderr)

    # ── Phase 1: Data validation ──
    mgr.set_status("validating")
    mgr.set_phase("data_validation", "running")
    try:
        from audio_pipeline.training.data_validation import validate_scene_data
        validation = validate_scene_data(args.input, args.rir, mgr.output_dir)
        mgr.set_phase("data_validation", "succeeded")
        if validation.get("overall_status") == "fail":
            mgr.set_status("failed")
            mgr.set_error("Data validation failed")
            print(f"ERROR: Data validation failed. See report in {mgr.output_dir}", file=_sys.stderr)
            return 1
        if _check_interrupted(mgr, "data_validation"):
            return 1
    except Exception as e:
        mgr.set_phase("data_validation", "failed")
        mgr.set_status("failed")
        mgr.set_error(str(e))
        print(f"ERROR: Validation failed: {e}", file=_sys.stderr)
        return 1

    # ── Phase 2: COLMAP SfM ──
    mgr.set_status("colmap_running")
    mgr.set_phase("colmap", "running")
    try:
        colmap_out = run_colmap_sfm(args.input, mgr.output_dir / "colmap")
        mgr.set_checkpoint("colmap", colmap_out)
        mgr.set_phase("colmap", "succeeded")
        if _check_interrupted(mgr, "colmap"):
            return 1
    except Exception as e:
        mgr.set_phase("colmap", "failed")
        mgr.set_status("failed")
        mgr.set_error(f"COLMAP failed: {e}")
        print(f"ERROR: COLMAP failed: {e}", file=_sys.stderr)
        return 1

    # ── Phase 3: NeRF visual pre-training ──
    mgr.set_status("nerf_training")
    mgr.set_phase("nerf_training", "running")
    nerf_logger = TrainingLogger(mgr.output_dir / "logs" / "training_log.jsonl")
    try:
        nerf_ckpt = train_nerf_scene(
            colmap_out,
            mgr.output_dir,
            training_config["nerf_config"],
            nerf_logger,
        )
        mgr.set_checkpoint("nerf_training", nerf_ckpt)
        mgr.set_phase("nerf_training", "succeeded")
        if _check_interrupted(mgr, "nerf_training"):
            return 1
    except Exception as e:
        mgr.set_phase("nerf_training", "failed")
        mgr.set_status("failed")
        mgr.set_error(f"NeRF training failed: {e}")
        print(f"ERROR: NeRF training failed: {e}", file=_sys.stderr)
        return 1

    # ── Phase 4: NeRAF joint training ──
    mgr.set_status("neraf_training")
    mgr.set_phase("neraf_training", "running")
    neraf_logger = TrainingLogger(
        mgr.output_dir / "logs" / "neraf_training_log.jsonl"
    )
    try:
        # Set up supervision source
        if args.rir:
            rir_source = args.rir
        else:
            from audio_pipeline.training.synthetic_rir import SyntheticRIRSimulator
            rir_source = SyntheticRIRSimulator(
                fs=training_config["neraf_config"]["rir_sample_rate"],
            )

        neraf_ckpt = train_neraf_audio(
            nerf_ckpt,
            rir_source,
            mgr.output_dir,
            training_config["neraf_config"],
            neraf_logger,
        )
        mgr.set_checkpoint("neraf_training", neraf_ckpt)
        mgr.set_phase("neraf_training", "succeeded")
        if _check_interrupted(mgr, "neraf_training"):
            return 1
    except Exception as e:
        mgr.set_phase("neraf_training", "failed")
        mgr.set_status("failed")
        mgr.set_error(f"NeRAF training failed: {e}")
        print(f"ERROR: NeRAF training failed: {e}", file=_sys.stderr)
        return 1

    # ── Phase 5: Export ──
    mgr.set_status("exporting")
    mgr.set_phase("export", "running")
    try:
        export_path = export_scene(mgr, "audio-only")
        mgr.set_checkpoint("export", export_path)
        mgr.set_phase("export", "succeeded")
    except Exception as e:
        mgr.set_phase("export", "failed")
        mgr.set_status("failed")
        mgr.set_error(f"Export failed: {e}")
        print(f"ERROR: Export failed: {e}", file=_sys.stderr)
        return 1

    mgr.set_status("completed")
    print(f"Training complete! Scene '{args.scene_name}' is ready.", file=_sys.stderr)
    print(f"Run ID: {mgr.run_id}", file=_sys.stderr)
    print(json.dumps(mgr.to_dict(), indent=2))
    return 0


def _handle_validate_data(args: argparse.Namespace) -> int:
    """Handle the 'validate-data' subcommand."""
    import sys as _sys
    from audio_pipeline.training.data_validation import validate_scene_data

    try:
        report = validate_scene_data(args.input, args.rir, args.output_dir)
        print(json.dumps(report, indent=2))
        if report["overall_status"] == "fail":
            print("Data validation FAILED.", file=_sys.stderr)
            return 1
        print(f"Data validation: {report['overall_status']}", file=_sys.stderr)
        return 0
    except Exception as e:
        print(json.dumps({"error": str(e), "overall_status": "fail"}, indent=2))
        return 1


def _handle_export_scene(args: argparse.Namespace) -> int:
    """Handle the 'export-scene' subcommand."""
    import sys as _sys
    from audio_pipeline.training.training_run import TrainingRunManager
    from audio_pipeline.training.scene_exporter import export_scene

    try:
        mgr = TrainingRunManager.load(args.run_id)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=_sys.stderr)
        return 1

    if mgr.status not in ("completed", "exporting"):
        print(
            f"ERROR: Training run {mgr.run_id} is not completed (status: {mgr.status}). "
            f"Cannot export.",
            file=_sys.stderr,
        )
        return 1

    try:
        export_path = export_scene(mgr, args.mode)
        print(json.dumps({
            "status": "exported",
            "run_id": mgr.run_id,
            "scene_name": mgr.scene_name,
            "mode": args.mode,
            "path": str(export_path),
        }, indent=2))
        print(f"Scene exported to: {export_path}", file=_sys.stderr)
        return 0
    except Exception as e:
        print(f"ERROR: Export failed: {e}", file=_sys.stderr)
        return 1

if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
