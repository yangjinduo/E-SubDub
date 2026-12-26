# -*- coding: utf-8 -*-
"""IndexTTS-2.5 推理子进程 worker（运行于 .venv-tts 独立环境）。

IndexTTS-2.5 官方依赖 transformers 4.52，与主环境（ASR 所需 5.x）冲突，
故由 app/pipeline/tts.py 的 TTSEngine 用 .venv-tts 的 Python 启动本脚本。

精度分档（worker 按实际 GPU 能力决定，结果写入 stderr 进任务日志）：
- CUDA 算力 >= 8.0（Ampere 及以后）：bf16；
- CUDA 7.x（如 GTX 1660 / Turing，支持 fp16、不支持 bf16）：fp16；
  fp16 加载或合成失败且非显存不足时自动回退 fp32 重新加载并重试；
- CPU / MPS / 其他：fp32。

协议（JSON Lines，一行一条）：
- 通道：stdin 收请求，原 stdout 回响应；第三方库的全部 stdout 输出在启动
  时重定向到 stderr（父进程读取后转发到界面日志），协议通道保持纯净；
- 启动参数：--model-dir <目录> --device <cuda|cpu>（精度由 worker 自选）；
- 加载完成：{"event": "ready"}；加载失败：{"event": "fatal", "error": ...,
  "kind": "memory" | "error"}（kind=memory 时父进程不再尝试 CPU 重试）；
- 请求：{"id": int, "text": str, "ref": str, "out": str, "lang": str,
         "duration_factor": float, "emo_vector": [8 floats]（可选）}
  响应：{"id": int, "ok": true, "duration": float}
        {"id": int, "ok": false, "error": str, "kind": ...}
  进度：{"id": int, "event": "progress", "frac": 0~1, "desc": str}（合成期间）
  duration_factor = IndexTTS 原生时长系数（1.0 正常，<1 更快 >1 更慢）；
  emo_vector 缺省 = 跟随参考音频情绪，传入时为 8 维权重向量
  [happy, angry, sad, afraid, disgusted, melancholic, surprised, calm]；
- {"cmd": "shutdown"} 或 stdin 关闭即退出；合成结果即时落盘，进程被 kill
  也不丢已完成句子。

路径约定（免 pip install，规避官方 requires-python <3.12 限制）：
- third_party/index-tts 加入 sys.path → 直接 import indextts 包；
- torchaudio 用 .venv-tts 内安装的 2.8.0（pip --no-deps 安装，且 C 扩展
  pyd/so 已剥离——它与共享的 torch 2.14 二进制不兼容，剥离后纯 Python 层
  的 transforms/functional/compliance.kaldi 照常工作，I/O 走 soundfile
  后端）；项目根仅 append 到 sys.path 末尾，其中的 torchaudio 极简替身
  只作未安装真包时的兜底，不得遮蔽真包。
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import traceback
from pathlib import Path

# 项目根（app/pipeline/tts_worker.py → 上两级）；third_party 官方仓库。
# 冻结态（Nuitka 安装包）third_party 位于安装目录而非脚本推导的项目
# 根，由父进程经 ESUBDUB_INDEX_REPO 环境变量显式指路（见 tts.py 的 load）
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_INDEX_REPO = Path(os.environ.get("ESUBDUB_INDEX_REPO") or _PROJECT_ROOT / "third_party" / "index-tts")
sys.path.insert(0, str(_INDEX_REPO))
# 项目根放末尾（不遮蔽 .venv-tts site-packages 里的真 torchaudio）。
# 冻结态脚本以数据文件方式随包分发于安装目录 → _PROJECT_ROOT=安装目录，
# 随包的 torchaudio 垫片在此；ESUBDUB_DATA_ROOT（数据根目录）若设置也
# 一并 append——两处垫片均只作未安装真包时的兜底
sys.path.append(str(_PROJECT_ROOT))
_data_root = os.environ.get("ESUBDUB_DATA_ROOT")
if _data_root:
    sys.path.append(_data_root)


def _redirect_stdout_to_stderr() -> int:
    """fd 1 → fd 2，返回原 stdout 的副本 fd 供协议通道使用。

    IndexTTS / transformers 的加载与推理会向 stdout 打印 ">> ..." 等信息，
    不重定向会混入 JSON Lines 协议导致父进程解析失败。
    """
    saved = os.dup(1)
    os.dup2(2, 1)
    sys.stdout = os.fdopen(2, "w", encoding="utf-8", errors="replace", buffering=1)
    return saved


def _classify(exc: BaseException) -> str:
    """把异常归类为 memory（内存/显存不足）或 error（其余）。"""
    text = f"{exc}"
    if isinstance(exc, MemoryError):
        return "memory"
    if getattr(exc, "winerror", None) == 1455 or "1455" in text:
        return "memory"  # Windows 页面文件不足
    lowered = text.lower()
    if type(exc).__module__.startswith("torch") and "out of memory" in lowered:
        return "memory"  # torch.cuda.OutOfMemoryError
    if "out of memory" in lowered or "page file" in lowered:
        return "memory"
    return "error"


def _diag(text: str) -> None:
    """诊断信息直接写 stderr（父进程泵入任务日志），强制刷新。"""
    print(f"[tts-worker] {text}", file=sys.stderr, flush=True)


def _select_precision(device: str) -> str:
    """按设备与 CUDA 算力选择精度：>=8.0 bf16、7.x fp16、其余 fp32。"""
    parts = [f"设备参数={device}"]
    precision = "fp32"
    try:
        import torch

        parts.append(f"torch={torch.__version__}")
        if device.startswith("cuda"):
            available = bool(torch.cuda.is_available())
            parts.append(f"cuda可用={available}")
            if available:
                try:
                    if ":" in device:
                        index = int(device.split(":", 1)[1])
                    else:
                        index = torch.cuda.current_device()
                    major, minor = torch.cuda.get_device_capability(index)
                    name = torch.cuda.get_device_name(index)
                    parts.append(f"显卡={name}")
                    parts.append(f"算力={major}.{minor}")
                    if major >= 8:
                        precision = "bf16"
                    elif major == 7:
                        precision = "fp16"
                except Exception as exc:  # noqa: BLE001 - 探测失败降级 fp32
                    parts.append(f"查询 CUDA 能力失败: {type(exc).__name__}: {exc}")
        elif device.startswith("mps"):
            parts.append("MPS 使用 fp32")
        else:
            parts.append("CPU 使用 fp32")
    except Exception as exc:  # noqa: BLE001 - 探测失败降级 fp32
        parts.append(f"检测 torch 设备失败: {type(exc).__name__}: {exc}")
    parts.append(f"选定精度={precision}")
    _diag("；".join(parts))
    return precision


def _create_tts(model_dir: str, device: str, precision: str):
    """按指定精度构造 IndexTTS2（fp32 = use_bf16/use_fp16 均 False）。"""
    from indextts.infer_v2_5 import IndexTTS2

    return IndexTTS2(
        cfg_path=str(Path(model_dir) / "config.yaml"),
        model_dir=model_dir,
        use_bf16=(precision == "bf16"),
        use_fp16=(precision == "fp16"),
        device=device,
    )


def _load_with_fallback(model_dir: str, device: str, precision: str):
    """加载模型；fp16 加载失败且非显存不足时回退 fp32 重试一次。

    返回 (tts, 实际精度)。异常向上抛给调用方（traceback 已打印到 stderr）。
    """
    try:
        return _create_tts(model_dir, device, precision), precision
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - 加载失败先记录再判断回退
        print(traceback.format_exc(), file=sys.stderr, flush=True)
        if precision != "fp16" or _classify(exc) == "memory":
            raise
        _diag(
            f"fp16 加载失败（{type(exc).__name__}: {exc}），"
            "非显存不足，自动回退 fp32 重新加载"
        )
        try:
            return _create_tts(model_dir, device, "fp32"), "fp32"
        except SystemExit:
            raise
        except BaseException:  # noqa: BLE001 - 回退也失败：记录 traceback 后上抛
            print(traceback.format_exc(), file=sys.stderr, flush=True)
            raise


def _release_model(tts, device: str) -> None:
    """释放旧模型引用并清 CUDA 缓存（fp16 -> fp32 回退重载前调用）。"""
    del tts
    gc.collect()
    try:
        import torch

        if device.startswith("cuda") and torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:  # noqa: BLE001 - 清缓存失败不影响后续重载
        pass


def _infer_request(tts, req: dict) -> float:
    """执行一次合成请求并返回落盘 WAV 时长（秒）。"""
    import soundfile as sf

    infer_kwargs = {
        "duration_factor": float(req.get("duration_factor") or 1.0),
    }
    emo_vector = req.get("emo_vector")
    if isinstance(emo_vector, (list, tuple)) and len(emo_vector) == 8:
        infer_kwargs["emo_vector"] = [float(v) for v in emo_vector]
    tts.infer(
        spk_audio_prompt=req["ref"],
        text=req["text"],
        lang=req.get("lang") or "zh",
        output_path=req["out"],
        **infer_kwargs,
    )
    info = sf.info(req["out"])
    return float(info.frames) / float(info.samplerate)


def main() -> int:
    parser = argparse.ArgumentParser(description="IndexTTS-2.5 TTS worker")
    parser.add_argument("--model-dir", required=True, help="IndexTTS-2.5 模型目录")
    parser.add_argument("--device", required=True, help="cuda / cuda:0 / cpu")
    args = parser.parse_args()

    proto_fd = _redirect_stdout_to_stderr()
    proto = os.fdopen(proto_fd, "w", encoding="utf-8", buffering=1)
    stdin = sys.stdin

    def send(obj: dict) -> None:
        try:
            proto.write(json.dumps(obj, ensure_ascii=False) + "\n")
        except (BrokenPipeError, OSError):
            raise SystemExit(2)  # 父进程已退出

    # ---- 选择精度并加载模型（一次）----
    precision = _select_precision(args.device)
    try:
        tts, precision = _load_with_fallback(args.model_dir, args.device, precision)
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 - 加载失败原样上报父进程
        # traceback 已在 _load_with_fallback 中打印到 stderr；协议只发摘要
        send({
            "event": "fatal",
            "error": f"{type(exc).__name__}: {exc}",
            "kind": _classify(exc),
        })
        return 3

    send({"event": "ready"})

    # IndexTTS2 内置 gr_progress 阶段锚点（0 起步 / 0.1 文本处理 /
    # 0.2+0.7·i/n 逐段生成 / 0.9 落盘）→ 转发为协议进度事件（父进程
    # 在锚点间插值后供复核窗口显示百分比）
    _current = {"rid": None}

    def _progress(frac, desc=""):
        rid = _current["rid"]
        if rid is not None:
            send({
                "id": rid, "event": "progress",
                "frac": float(frac), "desc": str(desc or ""),
            })

    tts.gr_progress = _progress

    # ---- 请求循环 ----
    for line in iter(stdin.readline, ""):
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        if req.get("cmd") == "shutdown":
            break
        rid = req.get("id")
        _current["rid"] = rid  # gr_progress 锚点归入当前请求
        try:
            try:
                duration = _infer_request(tts, req)
            except SystemExit:
                raise
            except BaseException as exc:  # noqa: BLE001 - 单句失败先判是否精度回退
                if precision != "fp16" or _classify(exc) == "memory":
                    raise
                print(traceback.format_exc(), file=sys.stderr, flush=True)
                # 7.x 显卡：fp16 运行期算子不支持等非显存不足错误 → 回退 fp32
                # 重新加载模型并重试本句一次（后续请求保持 fp32 精度）
                _diag(
                    f"fp16 合成失败（{type(exc).__name__}: {exc}），"
                    "非显存不足，回退 fp32 重新加载并重试本句"
                )
                old_tts, tts = tts, None
                _release_model(old_tts, args.device)
                try:
                    tts, precision = _load_with_fallback(
                        args.model_dir, args.device, "fp32",
                    )
                    tts.gr_progress = _progress
                    duration = _infer_request(tts, req)
                except SystemExit:
                    raise
                except BaseException as retry_exc:  # noqa: BLE001
                    print(traceback.format_exc(), file=sys.stderr, flush=True)
                    send({
                        "id": rid, "ok": False,
                        "error": f"{type(retry_exc).__name__}: {retry_exc}",
                        "kind": _classify(retry_exc),
                    })
                    continue
            send({"id": rid, "ok": True, "duration": duration})
        except SystemExit:
            raise
        except BaseException as exc:  # noqa: BLE001 - 单句失败不终止 worker
            print(traceback.format_exc(), file=sys.stderr, flush=True)
            send({
                "id": rid, "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "kind": _classify(exc),
            })
        finally:
            _current["rid"] = None
    return 0


if __name__ == "__main__":
    sys.exit(main())
