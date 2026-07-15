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
    return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
