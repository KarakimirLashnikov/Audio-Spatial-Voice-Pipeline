"""
NeRAF 轻量级推理适配器 — 无需 nerfstudio 依赖，直接从 checkpoint 加载音频模型。

支持预训练场景选择 (方案 B):
  EmptyRoom, FurnishedRoom (RAF, 48kHz 单声道 RIR)
  apartment_1/2, frl_apartment_2/4, office_4, room_2 (SoundSpaces, 22.05kHz 双耳 RIR)

核心推理流程:
  输入 (mic_pos, source_pos, rotation) → 位置编码 + 3D Grid 特征 → MLP 声场网络
  → log-STFT 谱图 → Griffin-Lim → RIR 波形
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

# ============================================================================
# 1. 编码器 (轻量级替代 nerfstudio encodings)
# ============================================================================

class NeRFEncoding(nn.Module):
    """正弦位置编码 — 等效于 nerfstudio.field_components.encodings.NeRFEncoding."""

    def __init__(self, in_dim: int, num_frequencies: int,
                 min_freq_exp: float = 0.0, max_freq_exp: float = 8.0,
                 include_input: bool = True):
        super().__init__()
        self.in_dim = in_dim
        self.num_frequencies = num_frequencies
        self.include_input = include_input
        freq_bands = 2.0 ** torch.linspace(min_freq_exp, max_freq_exp, num_frequencies) * math.pi
        self.register_buffer("freq_bands", freq_bands)

    def get_out_dim(self) -> int:
        return self.in_dim * (1 + 2 * self.num_frequencies) if self.include_input else self.in_dim * 2 * self.num_frequencies

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: [..., in_dim]
        encoded = []
        if self.include_input:
            encoded.append(x)
        x_scaled = x.unsqueeze(-1) * self.freq_bands  # [..., in_dim, num_freq]
        sin_feat = torch.sin(x_scaled).flatten(start_dim=-2)  # [..., in_dim*num_freq]
        cos_feat = torch.cos(x_scaled).flatten(start_dim=-2)  # [..., in_dim*num_freq]
        encoded.extend([sin_feat, cos_feat])
        return torch.cat(encoded, dim=-1)


class SHEncoding(nn.Module):
    """球谐函数编码 (levels=4, 输出 16 维) — 等效于 nerfstudio 的 tcnn SHEncoding."""

    def __init__(self, levels: int = 4):
        super().__init__()
        self.levels = levels
        self.out_dim = levels ** 2
        # C0 ~ C4 系数，与 tcnn CutlassMLP SH 编码一致
        C0 = 0.28209479177387814
        C1 = 0.4886025119029199
        C2 = [1.0925484305920792, 1.0925484305920792, 0.31539156525252005, 
              1.0925484305920792, 0.5462742152960396]
        C3 = [0.5900435899266435, 2.890611442640554, 0.4570457994644658,
              0.3731763325901154, 0.4570457994644658, 1.445305721320277,
              0.5900435899266435]
        self.register_buffer("_C0", torch.tensor(C0))
        self.register_buffer("_C1", torch.tensor(C1))
        self.register_buffer("_C2", torch.tensor(C2))
        self.register_buffer("_C3", torch.tensor(C3))

    def get_out_dim(self) -> int:
        return self.out_dim

    def forward(self, direction: torch.Tensor) -> torch.Tensor:
        # direction: [..., 3] 归一化方向向量
        x, y, z = direction[..., 0], direction[..., 1], direction[..., 2]
        x2, y2, z2 = x * x, y * y, z * z

        components = [
            self._C0.expand_as(x).unsqueeze(-1),                         # l=0
            self._C1 * y.unsqueeze(-1),                                   # l=1,m=-1
            self._C1 * z.unsqueeze(-1),                                   # l=1,m=0
            self._C1 * x.unsqueeze(-1),                                   # l=1,m=1
            self._C2[0] * x * y.unsqueeze(-1),                            # l=2,m=-2
            self._C2[1] * y * z.unsqueeze(-1),                            # l=2,m=-1
            self._C2[2] * (3.0 * z2 - 1.0).unsqueeze(-1),                # l=2,m=0
            self._C2[3] * x * z.unsqueeze(-1),                            # l=2,m=1
            self._C2[4] * (x2 - y2).unsqueeze(-1),                        # l=2,m=2
            self._C3[0] * y * (3.0 * x2 - y2).unsqueeze(-1),             # l=3,m=-3
            self._C3[1] * x * y * z.unsqueeze(-1),                        # l=3,m=-2
            self._C3[2] * y * (5.0 * z2 - 1.0).unsqueeze(-1),            # l=3,m=-1
            self._C3[3] * z * (5.0 * z2 - 3.0).unsqueeze(-1),            # l=3,m=0
            self._C3[4] * x * (5.0 * z2 - 1.0).unsqueeze(-1),            # l=3,m=1
            self._C3[5] * z * (x2 - y2).unsqueeze(-1),                   # l=3,m=2
            self._C3[6] * x * (x2 - 3.0 * y2).unsqueeze(-1),             # l=3,m=3
        ]
        return torch.cat(components, dim=-1)


# ============================================================================
# 2. ResNet3D (从 NeRAF_resnet3d.py 复制，无外部依赖)
# ============================================================================

def _conv3x3x3(in_planes: int, out_planes: int, stride: int = 1) -> nn.Conv3d:
    return nn.Conv3d(in_planes, out_planes, kernel_size=3, stride=stride, padding=1, bias=False)


class _Bottleneck3D(nn.Module):
    expansion = 4

    def __init__(self, in_planes: int, planes: int, stride: int = 1, downsample=None):
        super().__init__()
        self.conv1 = nn.Conv3d(in_planes, planes, kernel_size=1, bias=False)
        self.bn1 = nn.BatchNorm3d(planes)
        self.conv2 = _conv3x3x3(planes, planes, stride)
        self.bn2 = nn.BatchNorm3d(planes)
        self.conv3 = nn.Conv3d(planes, planes * 4, kernel_size=1, bias=False)
        self.bn3 = nn.BatchNorm3d(planes * 4)
        self.relu = nn.ReLU(inplace=True)
        self.downsample = downsample

    def forward(self, x):
        residual = x
        out = self.relu(self.bn1(self.conv1(x)))
        out = self.relu(self.bn2(self.conv2(out)))
        out = self.bn3(self.conv3(out))
        if self.downsample is not None:
            residual = self.downsample(x)
        out += residual
        return self.relu(out)


class ResNet3D(nn.Module):
    """3D ResNet50 主干。"""

    def __init__(self, in_channels: int = 7, grid_step: float = 1 / 128,
                 N_features: int = 1024):
        super().__init__()
        self.in_planes = 64
        self.N_features = N_features
        block = _Bottleneck3D
        self.conv1 = nn.Conv3d(in_channels, 64, kernel_size=5, stride=2, padding=2, bias=False)
        self.bn1 = nn.BatchNorm3d(64)
        self.relu = nn.ReLU(inplace=True)
        self.maxpool = nn.MaxPool3d(kernel_size=3, stride=2, padding=1)
        self.layer1 = self._make_layer(block, 64, 3)
        self.layer2 = self._make_layer(block, 128, 4, stride=2)
        self.layer3 = self._make_layer(block, 256, 6, stride=2)
        if N_features == 2048:
            self.layer4 = self._make_layer(block, 512, 3, stride=2)

        if grid_step >= 1 / 64 - 1 / 512:
            pool_size = 2 if N_features == 2048 else 4
        elif grid_step >= 1 / 128 - 1 / 512:
            pool_size = 4 if N_features == 2048 else 8
        else:
            pool_size = 8 if N_features == 2048 else 16
        self.avgpool = nn.AvgPool3d(pool_size, stride=1)

    def _make_layer(self, block, planes: int, blocks: int, stride: int = 1):
        downsample = None
        if stride != 1 or self.in_planes != planes * block.expansion:
            downsample = nn.Sequential(
                nn.Conv3d(self.in_planes, planes * block.expansion, kernel_size=1,
                          stride=stride, bias=False),
                nn.BatchNorm3d(planes * block.expansion),
            )
        layers = [block(self.in_planes, planes, stride, downsample)]
        self.in_planes = planes * block.expansion
        for _ in range(1, blocks):
            layers.append(block(self.in_planes, planes))
        return nn.Sequential(*layers)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        c1 = self.relu(self.bn1(self.conv1(x)))
        c2 = self.maxpool(c1)
        c2 = self.layer1(c2)
        c3 = self.layer2(c2)
        c4 = self.layer3(c3)
        if self.N_features == 2048:
            c5 = self.layer4(c4)
            out = self.avgpool(c5)
        else:
            out = self.avgpool(c4)
        return out


# ============================================================================
# 3. NeRAFAudioSoundField MLP (从 NeRAF_field.py 复制)
# ============================================================================

class NeRAFAudioSoundField(nn.Module):
    """NeRAF 声场 MLP: 编码特征 → log-STFT 谱图。"""

    def __init__(self, in_size: int, W: int, sound_rez: int = 1, N_frequencies: int = 513):
        super().__init__()
        self.soundfield = nn.ModuleList([
            nn.Linear(in_size, 5096),
            nn.Linear(5096, 2048),
            nn.Linear(2048, 1024),
            nn.Linear(1024, 1024),
            nn.Linear(1024, W),
        ])
        self.STFT_linear = nn.ModuleList([
            nn.Linear(W, N_frequencies) for _ in range(sound_rez)
        ])

    def forward(self, h: torch.Tensor) -> torch.Tensor:
        for layer in self.soundfield:
            h = layer(h)
            h = F.leaky_relu(h, negative_slope=0.1)
        outputs = []
        for layer in self.STFT_linear:
            out = layer(h)
            out = torch.tanh(out) * 10.0
            outputs.append(out.unsqueeze(1))
        return torch.cat(outputs, dim=1)  # [T, C, N_freq]


# ============================================================================
# 4. 独立 NeRAF 音频推理模型
# ============================================================================

@dataclass
class NeRAFSceneConfig:
    """预训练场景配置。"""
    name: str
    dataset: str          # "RAF" or "SoundSpaces"
    fs: int               # 采样率
    mic_ch: int           # 声道数 (1=单声道, 2=双耳)
    N_freq_stft: int      # STFT 频率 bins
    hop_len: int          # GriffinLim hop
    win_len: int          # GriffinLim win
    max_len: int          # RIR 时间帧数
    use_grid: bool
    grid_step: float
    N_features: int       # ResNet3D 特征维数
    W_field: int          # MLP 宽度
    aabb: torch.Tensor    # [2, 3] 场景包围盒

    # 预计算字段 (由 from_checkpoint 填充)
    checkpoint_path: Path = Path()
    grid: torch.Tensor = torch.empty(0)
    state_dict: dict | None = None

    # Custom scene provenance (for dynamically registered scenes)
    is_custom: bool = False
    supervision: str = ""  # "real_rir" or "synthetic"
    training_run_id: str = ""
    registration_source: str = ""  # "builtin" or "dynamic_scan"


_SCENE_REGISTRY: Dict[str, NeRAFSceneConfig] = {}


def _register_scene(name: str, dataset: str, fs: int, mic_ch: int,
                    N_freq_stft: int, hop_len: int, win_len: int,
                    max_len: int, N_features: int = 1024,
                    W_field: int = 512) -> NeRAFSceneConfig:
    cfg = NeRAFSceneConfig(
        name=name, dataset=dataset, fs=fs, mic_ch=mic_ch,
        N_freq_stft=N_freq_stft, hop_len=hop_len, win_len=win_len,
        max_len=max_len, use_grid=True, grid_step=1.0 / 128.0,
        N_features=N_features, W_field=W_field,
        aabb=torch.tensor([[-1.0, -1.0, -1.0], [1.0, 1.0, 1.0]]),
    )
    _SCENE_REGISTRY[name] = cfg
    return cfg


# RAF 场景 (48kHz, 单声道)
_register_scene("EmptyRoom", "RAF", 48000, 1, 513, 256, 512,
                int(0.32 * 48000) // 256)  # 60 frames
_register_scene("FurnishedRoom", "RAF", 48000, 1, 513, 256, 512,
                int(0.32 * 48000) // 256)

# SoundSpaces 场景 (22.05kHz, 双耳)
_SS_SCENES = {
    "apartment_1":       {"max_len": 107, "N_features": 2048},
    "apartment_2":       {"max_len": 76,  "N_features": 1024},
    "frl_apartment_2":   {"max_len": 84,  "N_features": 2048},
    "frl_apartment_4":   {"max_len": 98,  "N_features": 2048},
    "office_4":          {"max_len": 79,  "N_features": 1024},
    "room_2":            {"max_len": 81,  "N_features": 1024},
}
for _name, _cfg in _SS_SCENES.items():
    _register_scene(_name, "SoundSpaces", 22050, 2, 257, 128, 512,
                    _cfg["max_len"], N_features=_cfg["N_features"])

# ============================================================================
# 5. NeRAF 推理模型
# ============================================================================

class NeRAFInferenceModel(nn.Module):
    """从 checkpoint 直接加载的独立 NeRAF 音频推理模型。"""

    def __init__(self, scene_config: NeRAFSceneConfig):
        super().__init__()
        self.cfg = scene_config

        # 编码器
        self.time_encoding = NeRFEncoding(in_dim=1, num_frequencies=10,
                                          min_freq_exp=0.0, max_freq_exp=8.0,
                                          include_input=True)
        self.position_encoding = NeRFEncoding(in_dim=3, num_frequencies=10,
                                              min_freq_exp=0.0, max_freq_exp=8.0,
                                              include_input=True)
        self.rot_encoding = SHEncoding(levels=4)

        # 输入维度
        input_ch_time = self.time_encoding.get_out_dim()   # 21
        input_ch_pose = self.position_encoding.get_out_dim()  # 63
        input_ch_rot = self.rot_encoding.get_out_dim()      # 16

        # ResNet3D + Grid
        if scene_config.use_grid:
            grid_size = [0, 1, 0, 1, 0, 1]
            self.grid_size = grid_size
            self.grid_step = scene_config.grid_step
            self.register_buffer(
                "grid",
                torch.zeros(7, int((grid_size[1] - grid_size[0]) / self.grid_step),
                            int((grid_size[3] - grid_size[2]) / self.grid_step),
                            int((grid_size[5] - grid_size[4]) / self.grid_step),
                            dtype=torch.float32),
            )
            self.resnet3d = ResNet3D(in_channels=7, grid_step=self.grid_step,
                                     N_features=scene_config.N_features)
            # 计算 ResNet 输出维度
            with torch.no_grad():
                dummy = torch.zeros(1, 7, self.grid.shape[1], self.grid.shape[2],
                                    self.grid.shape[3])
                res_out = self.resnet3d(dummy)
                grid_feat_dim = int(res_out.numel())
            field_in = grid_feat_dim + input_ch_time + input_ch_pose * 2 + input_ch_rot
        else:
            grid_feat_dim = 0
            field_in = input_ch_time + input_ch_pose * 2 + input_ch_rot

        self.field = NeRAFAudioSoundField(
            in_size=field_in,
            W=scene_config.W_field,
            sound_rez=scene_config.mic_ch,
            N_frequencies=scene_config.N_freq_stft,
        )

        # GriffinLim 用于 STFT→波形转换
        self.griffin_lim_nfft = (scene_config.N_freq_stft - 1) * 2
        self.griffin_lim_win = scene_config.win_len
        self.griffin_lim_hop = scene_config.hop_len

    @classmethod
    def from_checkpoint(cls, scene_name: str, weights_dir: Path) -> "NeRAFInferenceModel":
        """从预训练 checkpoint 加载模型。

        Args:
            scene_name: 场景名称 (e.g. 'EmptyRoom', 'apartment_1')
            weights_dir: weights/ 目录路径
        """
        if scene_name not in _SCENE_REGISTRY:
            available = list(_SCENE_REGISTRY.keys())
            raise ValueError(f"未知场景 '{scene_name}'。可用: {available}")

        scene_config = _SCENE_REGISTRY[scene_name]
        dataset_type = "RAF" if scene_config.dataset == "RAF" else "SoundSpaces"

        # 查找 checkpoint
        scene_dir = weights_dir / dataset_type / f"{scene_name}_NeRAF" / "NeRAF"
        if not scene_dir.exists():
            raise FileNotFoundError(f"场景 checkpoint 目录不存在: {scene_dir}")

        # 找到最新的时间戳目录
        timestamp_dirs = sorted([d for d in scene_dir.iterdir() if d.is_dir() and d.name[0].isdigit()])
        if not timestamp_dirs:
            raise FileNotFoundError(f"未找到 checkpoint 时间戳目录: {scene_dir}")
        ts_dir = timestamp_dirs[-1]

        # 在 nerfstudio_models 中找 checkpoint 文件
        models_dir = ts_dir / "nerfstudio_models"
        ckpt_files = list(models_dir.glob("step-*.ckpt"))
        if not ckpt_files:
            raise FileNotFoundError(f"未找到 .ckpt 文件: {models_dir}")
        checkpoint_path = ckpt_files[-1]  # 取最后一个 step

        # 加载 checkpoint (nerfstudio 格式: {'pipeline': {state_dict_keys}})
        ckpt = torch.load(str(checkpoint_path), map_location="cpu", weights_only=False)
        pipeline_state = ckpt["pipeline"]

        # 构建模型
        scene_config.checkpoint_path = checkpoint_path
        model = cls(scene_config)

        # 加载状态字典
        # nerfstudio ckpt 使用 _model.audio_model.* 和 audio_model.* 两种前缀
        model_state: Dict[str, torch.Tensor] = {}

        # Grid 单独处理
        grid_key = "audio_model.grid"
        if grid_key in pipeline_state:
            model_state["grid"] = pipeline_state[grid_key].clone()

        # 提取音频模型权重 (去掉 _model.audio_model. 或 audio_model. 前缀)
        for key, value in pipeline_state.items():
            for prefix in ("_model.audio_model.", "audio_model."):
                if key.startswith(prefix):
                    clean_key = key[len(prefix):]
                    if clean_key == "grid":
                        continue  # 已经单独处理
                    # 跳过 tcnn params 和 non-persistent 缓冲
                    if "tcnn_encoding" in clean_key:
                        continue
                    model_state[clean_key] = value.clone()
                    break

        model.load_state_dict(model_state, strict=False)
        model.eval()
        return model

    def _normalize_positions(self, positions: torch.Tensor) -> torch.Tensor:
        """将世界坐标归一化到 [0, 1] (SceneBox.get_normalized_positions)。"""
        aabb = self.cfg.aabb.to(positions.device)
        aabb_min, aabb_max = aabb[0], aabb[1]
        normalized = (positions - aabb_min) / (aabb_max - aabb_min)
        # Clamp 到 [0, 1]
        selector = ((normalized > 0.0) & (normalized < 1.0)).all(dim=-1, keepdim=True)
        return normalized.clamp(0.0, 1.0) * selector.float()

    def _stft_to_waveform(self, stft_log: torch.Tensor) -> np.ndarray:
        """log-STFT 谱图 → Griffin-Lim 波形。

        Args:
            stft_log: [C, N_freq, T] log-STFT 谱图
        Returns:
            wav: [C, samples] numpy array
        """
        import torchaudio
        mag = torch.clamp(torch.exp(stft_log) - 1e-3, 0.0, 10000.0)
        # GriffinLim 期望 [1, N_freq, T] 或 [C, N_freq, T]
        griffin_lim = torchaudio.transforms.GriffinLim(
            n_fft=self.griffin_lim_nfft,
            win_length=self.griffin_lim_win,
            hop_length=self.griffin_lim_hop,
            power=1,
        )
        wav = griffin_lim(mag.cpu())
        return wav.numpy()

    def forward(self, mic_positions: torch.Tensor, source_positions: torch.Tensor,
                rotations: torch.Tensor) -> torch.Tensor:
        """推理前向传播，返回 log-STFT 谱图 [T, C, N_freq]。
        
        Args:
            mic_positions: [B, 3] 麦克风/听者位置 (世界坐标)
            source_positions: [B, 3] 声源位置 (世界坐标)
            rotations: [B, 3] 方向 (归一化余弦) [cos(θ), 0, sin(θ)] → [0,1]
        """
        T = self.cfg.max_len
        device = next(self.parameters()).device

        time_query = torch.arange(0, T, device=device).unsqueeze(-1).float() / float(T - 1.0)

        # 位置归一化
        mic_norm = self._normalize_positions(mic_positions.to(device))
        src_norm = self._normalize_positions(source_positions.to(device))
        rot = rotations.to(device)

        # 编码
        time_enc = self.time_encoding(time_query)              # [T, 21]
        mic_enc = self.position_encoding(mic_norm)              # [B, 63]
        src_enc = self.position_encoding(src_norm)              # [B, 63]
        rot_enc = self.rot_encoding(rot)                        # [B, 16]

        # 扩展到所有时间帧
        B = mic_enc.shape[0]
        mic_enc = mic_enc.unsqueeze(0).expand(T, -1, -1)        # [T, B, 63]
        src_enc = src_enc.unsqueeze(0).expand(T, -1, -1)        # [T, B, 63]
        rot_enc = rot_enc.unsqueeze(0).expand(T, -1, -1)        # [T, B, 16]
        time_enc = time_enc.unsqueeze(1).expand(-1, B, -1)      # [T, B, 21]

        if self.cfg.use_grid:
            with torch.no_grad():
                grid = self.grid.unsqueeze(0).to(device)           # [1, 7, 128, 128, 128]
                res_feat = self.resnet3d(grid)                     # [1, N_feat, 1, 1, 1]
                grid_feat = res_feat.flatten(start_dim=1).squeeze(0)  # [N_feat]
                grid_feat = grid_feat.unsqueeze(0).unsqueeze(0).expand(T, B, -1)  # [T, B, N_feat]

            h = torch.cat([grid_feat, time_enc, mic_enc, src_enc, rot_enc], dim=-1)
        else:
            h = torch.cat([time_enc, mic_enc, src_enc, rot_enc], dim=-1)

        # MLP 前向
        h_flat = h.reshape(T * B, -1)
        field_out = self.field(h_flat)                           # [T*B, C, N_freq]
        field_out = field_out.reshape(T, B, self.cfg.mic_ch, self.cfg.N_freq_stft)

        # 转置 → [T, C, N_freq] (B=1)
        return field_out[:, 0, :, :]  # [T, C, N_freq]

    @torch.no_grad()
    def generate_rir(self, mic_position: Tuple[float, float, float],
                     source_position: Tuple[float, float, float],
                     rotation_deg: float = 0.0,
                     device: str = "cpu") -> np.ndarray:
        """生成房间脉冲响应 (RIR)。

        Args:
            mic_position: 听者/麦克风位置 (x, y, z) 米
            source_position: 声源位置 (x, y, z) 米
            rotation_deg: 声源朝向角度 (度)
            device: 推理设备 ('cpu' 或 'cuda')

        Returns:
            rir: [C, samples] numpy array, C=声道数
        """
        self.to(device)

        # 方向编码 (与 NeRAF 一致)
        rad = np.deg2rad(rotation_deg)
        rot_vec = np.array([np.cos(rad), 0.0, np.sin(rad)])
        rot_vec = (rot_vec + 1.0) / 2.0  # 归一化到 [0, 1]

        mic_t = torch.tensor(np.array([mic_position]), dtype=torch.float32)
        src_t = torch.tensor(np.array([source_position]), dtype=torch.float32)
        rot_t = torch.tensor(np.array([rot_vec]), dtype=torch.float32)

        # 推理
        stft_log = self.forward(mic_t, src_t, rot_t)   # [T, C, N_freq]
        stft_log = stft_log.permute(1, 2, 0)            # [C, N_freq, T]

        # log-STFT → 波形
        wav = self._stft_to_waveform(stft_log)
        return wav


# ============================================================================
# 6. 场景查找与便捷 API
# ============================================================================

def list_available_scenes() -> List[str]:
    """列出所有可用预训练场景。"""
    return sorted(_SCENE_REGISTRY.keys())


def get_scene_config(scene_name: str) -> NeRAFSceneConfig:
    """获取场景配置。"""
    if scene_name not in _SCENE_REGISTRY:
        raise ValueError(f"未知场景 '{scene_name}'。可用: {list_available_scenes()}")
    return _SCENE_REGISTRY[scene_name]


def load_neraf_model(scene_name: str, weights_dir: str | Path = "models/neraf/weights",
                     device: str = "cpu") -> NeRAFInferenceModel:
    """便捷加载函数。

    Args:
        scene_name: 场景名称
        weights_dir: NeRAF weights 目录路径
        device: 推理设备
    """
    # For custom scenes, weights_dir is the checkpoint file path itself
    weights_path = Path(weights_dir)
    if scene_name in _SCENE_REGISTRY and _SCENE_REGISTRY[scene_name].is_custom:
        cfg = _SCENE_REGISTRY[scene_name]
        model = NeRAFInferenceModel.from_checkpoint(scene_name, cfg.checkpoint_path.parent)
    else:
        model = NeRAFInferenceModel.from_checkpoint(scene_name, weights_path)
    model.to(device)
    model.eval()
    return model


# ============================================================================
# 7. 动态场景注册 (自定义训练场景)
# ============================================================================

_CUSTOM_SCENES_DIR = Path("models/neraf/custom")


def register_custom_scene(
    name: str,
    scene_config: NeRAFSceneConfig,
    checkpoint_path: str | Path,
) -> NeRAFSceneConfig:
    """Register a custom-trained scene in the global scene registry.

    Args:
        name: Scene identifier (used with --nerf-scene).
        scene_config: NeRAFSceneConfig with scene parameters.
        checkpoint_path: Path to the exported checkpoint file.

    Returns:
        The registered NeRAFSceneConfig.

    Raises:
        ValueError: If a scene with this name is already registered.
    """
    if name in _SCENE_REGISTRY:
        existing = _SCENE_REGISTRY[name]
        if not existing.is_custom:
            raise ValueError(
                f"Cannot register custom scene '{name}': "
                f"name conflicts with built-in scene. Choose a different name."
            )
        # Overwriting an existing custom scene is allowed (re-registration)
    scene_config.name = name
    scene_config.checkpoint_path = Path(checkpoint_path)
    scene_config.is_custom = True
    scene_config.registration_source = "dynamic_scan"
    _SCENE_REGISTRY[name] = scene_config
    return scene_config


def _scan_custom_scenes(base_dir: str | Path | None = None) -> list[str]:
    """Auto-discover exported custom checkpoints from a directory.

    Scans subdirectories of `base_dir` for exported checkpoint files
    (exported_scene.json + checkpoint.ckpt) and registers them.

    Args:
        base_dir: Directory to scan. Defaults to models/neraf/custom/.

    Returns:
        List of newly registered scene names.
    """
    import json as _json

    scan_dir = Path(base_dir) if base_dir else _CUSTOM_SCENES_DIR
    if not scan_dir.exists():
        return []

    registered: list[str] = []
    for scene_dir in scan_dir.iterdir():
        if not scene_dir.is_dir():
            continue
        metadata_path = scene_dir / "exported_scene.json"
        checkpoint_path = scene_dir / "checkpoint.ckpt"
        if not metadata_path.exists() or not checkpoint_path.exists():
            continue

        try:
            metadata = _json.loads(metadata_path.read_text(encoding="utf-8"))
            scene_name = metadata["scene_name"]

            # Skip if already registered (idempotent)
            if scene_name in _SCENE_REGISTRY:
                continue

            cfg = NeRAFSceneConfig(
                name=scene_name,
                dataset=metadata.get("dataset_type", "RAF"),
                fs=metadata["sample_rate"],
                mic_ch=metadata["mic_ch"],
                N_freq_stft=metadata.get("N_freq_stft", 513),
                hop_len=metadata.get("hop_len", 256),
                win_len=metadata.get("win_len", 512),
                max_len=metadata.get("max_len", 60),
                use_grid=True,
                grid_step=1.0 / 128.0,
                N_features=metadata.get("N_features", 1024),
                W_field=metadata.get("W_field", 512),
                aabb=torch.tensor(metadata.get("aabb", [[-1, -1, -1], [1, 1, 1]])),
                checkpoint_path=checkpoint_path,
                is_custom=True,
                supervision=metadata.get("supervision", "synthetic"),
                training_run_id=metadata.get("source_training_run", ""),
                registration_source="dynamic_scan",
            )
            _SCENE_REGISTRY[scene_name] = cfg
            registered.append(scene_name)
        except Exception:
            # Skip malformed export directories
            continue

    return registered


# Auto-scan custom scenes at import time
_scan_custom_scenes()
