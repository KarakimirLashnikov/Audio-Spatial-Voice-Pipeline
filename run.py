#!/usr/bin/env python3
"""一键运行: 读取 params.json + 命令行覆盖, 自动就绪检查 → 导出 → 运行.

用法:
    python run.py                              # 使用 params.json 中的默认参数
    python run.py --source a.wav --ref b.wav   # 命令行覆盖 params.json
    python run.py --target-x 1.5               # 覆盖单个坐标值
    python run.py --helix-direction left --helix-distance near
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

CLI = [sys.executable, "-m", "audio_pipeline.cli"]
SETUP = "models/local-model-setup.json"
HARDWARE = "models/hardware-profile.json"
READINESS_DIR = "runs/readiness"
MODEL_CONFIG = "runs/local-model-readiness/model-config.json"
PARAMS_FILE = Path("params.json")

HELIX_DIRECTIONS = ["front", "front-right", "right", "back-right", "back", "back-left", "left", "front-left"]
HELIX_ELEVATIONS = ["down", "level", "up"]
HELIX_DISTANCES = ["near", "mid", "far"]
NERF_SCENES = ["EmptyRoom", "FurnishedRoom", "apartment_1", "apartment_2", "frl_apartment_2", "frl_apartment_4", "office_4", "room_2"]


def _get_available_scenes() -> list[str]:
    """Return built-in scenes + dynamically registered custom scenes."""
    try:
        from audio_pipeline.neraf_adapter import list_available_scenes
        return list_available_scenes()
    except ImportError:
        return list(NERF_SCENES)


def _load_params() -> dict:
    if PARAMS_FILE.exists():
        return json.loads(PARAMS_FILE.read_text(encoding="utf-8"))
    return {}


def step(cmd: list[str], label: str) -> bool:
    print(f"\n{'='*60}")
    print(f"  {label}")
    print(f"{'='*60}")
    r = subprocess.run(cmd)
    if r.returncode != 0:
        print(f"  ✗ 失败 (exit {r.returncode})")
        return False
    print(f"  ✓ 完成")
    return True


def main():
    params = _load_params()

    # 从 params.json 提取默认值
    target = params.get("target", {})
    source_pos = params.get("source_pos", {})
    helix = params.get("helix", {})

    parser = argparse.ArgumentParser(description="一键运行音频空间化流水线 (参数来自 params.json, 命令行覆盖)")

    # 音频
    parser.add_argument("--source", default=params.get("source", ""),
                        help="源音频 (嘈杂录音)")
    parser.add_argument("--ref", default=params.get("ref", ""),
                        help="参考音频 (干净人声)")

    # 听者位置 (笛卡尔)
    parser.add_argument("--target-x", type=float, default=target.get("x", 0.5),
                        help="听者 X (右)")
    parser.add_argument("--target-y", type=float, default=target.get("y", 1.0),
                        help="听者 Y (前)")
    parser.add_argument("--target-z", type=float, default=target.get("z", 0.2),
                        help="听者 Z (上)")

    # 声源位置 (笛卡尔, NeRAF RIR 用)
    parser.add_argument("--source-x", type=float, default=source_pos.get("x", 0.0),
                        help="声源 X (右)")
    parser.add_argument("--source-y", type=float, default=source_pos.get("y", 0.0),
                        help="声源 Y (前)")
    parser.add_argument("--source-z", type=float, default=source_pos.get("z", 0.0),
                        help="声源 Z (上)")

    # Helix 离散参数
    parser.add_argument("--helix-direction", default=helix.get("direction", "front"),
                        choices=HELIX_DIRECTIONS, help="Helix 方向")
    parser.add_argument("--helix-elevation", default=helix.get("elevation", "level"),
                        choices=HELIX_ELEVATIONS, help="Helix 仰角")
    parser.add_argument("--helix-distance", default=helix.get("distance", "mid"),
                        choices=HELIX_DISTANCES, help="Helix 距离")

    # NeRAF 场景
    parser.add_argument("--nerf-scene", default=params.get("nerf_scene", "EmptyRoom"),
                        choices=_get_available_scenes(), help="NeRAF 预训练场景")

    # 设备 & 输出
    parser.add_argument("--device", default=params.get("device", "cpu"),
                        choices=["cpu", "cuda"], help="推理设备")
    parser.add_argument("--output-dir", default=params.get("output_dir", "runs"),
                        help="输出目录")
    parser.add_argument("--run-id", default=params.get("run_id"), help="自定义运行 ID")
    parser.add_argument("--skip-setup", action="store_true",
                        default=params.get("skip_setup", False),
                        help="跳过就绪检查 (如果已经跑过)")

    args = parser.parse_args()

    # ── 1. 就绪检查 ──
    cmd1 = CLI + ["model-readiness", "--setup-config", SETUP, "--output-dir", READINESS_DIR,
                  "--hardware-profile", HARDWARE, "--overwrite"]
    if args.force_cpu if hasattr(args, 'force_cpu') else False:
        # 如果给了 --force-cpu, 将 hardware-profile 临时改为 CPU-only
        import tempfile, shutil
        tmp_hw = Path(tempfile.mktemp(suffix=".json"))
        hw = json.loads(Path(HARDWARE).read_text(encoding="utf-8"))
        hw["permitted_devices"] = ["cpu"]
        for model in json.loads(Path(SETUP).read_text(encoding="utf-8")).get("models", []):
            pass  # 不直接改 SETUP, 让它 fallback
        tmp_hw.write_text(json.dumps(hw))
        cmd1[cmd1.index("--hardware-profile") + 1] = str(tmp_hw)

    if not step(cmd1, "1/3 模型就绪检查"):
        return 1

    # ── 2. 导出 ──
    if not step(
        CLI + ["export-model-config", f"{READINESS_DIR}/readiness-report.json",
               "--setup-config", SETUP, "--output", MODEL_CONFIG,
               "--allow-fallback", "--overwrite"],
        "2/3 导出模型适配器配置",
    ):
        return 1

    # 注入 NeRAF 场景
    cfg = json.loads(Path(MODEL_CONFIG).read_text(encoding="utf-8"))
    for ad in cfg["adapters"]:
        if ad["model_family"] == "NeRAF":
            ad["model_checkpoint"] = args.nerf_scene
            ad["preprocessing_summary"] = (
                f"预训练场景 {args.nerf_scene}。声源={args.source_x},{args.source_y},{args.source_z} 听者={args.target_x},{args.target_y},{args.target_z}"
            )
    Path(MODEL_CONFIG).write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"  NeRAF 场景 → {args.nerf_scene}")
    print(f"  声源 ({args.source_x}, {args.source_y}, {args.source_z}) → 听者 ({args.target_x}, {args.target_y}, {args.target_z})")
    print(f"  Helix ({args.helix_direction}, {args.helix_elevation}, {args.helix_distance})")

    # ── 3. 运行 ──
    run_cmd = CLI + ["run",
                     "--x", str(args.target_x),
                     "--y", str(args.target_y),
                     "--z", str(args.target_z),
                     "--source-x", str(args.source_x),
                     "--source-y", str(args.source_y),
                     "--source-z", str(args.source_z),
                     "--output-dir", args.output_dir,
                     "--model-config", MODEL_CONFIG,
                     "--allow-fallback",
                     "--overwrite",
                     ]
    if args.source and args.ref:
        run_cmd += ["--source", args.source, "--reference", args.ref]
    else:
        run_cmd.append("--default-sample")

    if args.run_id:
        run_cmd += ["--run-id", args.run_id]

    if not step(run_cmd, "3/3 运行流水线"):
        return 1

    # ── 4. 生成声学质量报告 ──
    run_dir = f"{args.output_dir}/{args.run_id}" if args.run_id else None
    if run_dir is None:
        import glob
        runs = sorted(Path(args.output_dir).glob("*/run-summary.json"))
        if runs:
            run_dir = str(runs[-1].parent)

    if run_dir and Path(run_dir).exists():
        quality_cmd = CLI + ["quality-report", run_dir]
        if args.ref:
            quality_cmd += ["--reference", args.ref]
        quality_cmd += ["--output", str(Path(run_dir) / "quality-report.html")]
        step(quality_cmd, "4/4 生成声学质量报告")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
