"""硬件与推理设备检测。

提供两种检测方式：
- detect_device(): 基于 torch 的精确检测（torch 延迟导入，缺失时回退 CPU）
- detect_device_standalone(): 不依赖 torch 的粗粒度检测，供应用启动早期快速显示
"""

import platform
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class DeviceInfo:
    """推理设备信息。

    属性：
        device: 设备类型，"cuda" / "mps" / "cpu"
        name: 显卡名称（仅 CUDA 有值），随部署日志记录排查用
    """

    device: str
    name: str = ""


# CPU 的统一回退设备
_CPU = DeviceInfo(device="cpu")

# Windows 显示适配器设备类的注册表路径（枚举显卡 DriverDesc 用）
_WIN_GPU_CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


def detect_device() -> DeviceInfo:
    """精确设备检测。优先级：NVIDIA CUDA > macOS MPS > CPU（慢速）。

    - 开发态：当前解释器延迟导入 torch，任何异常安全回退 CPU；
    - 冻结态（Nuitka 安装包）：主程序无 torch，改用 .venv-ml 的 Python
      跑探测脚本（未搭建环境时退回注册表粗检，不阻塞启动）。
    """
    from app.core.config import is_frozen

    if is_frozen():
        return _detect_device_via_ml_venv()
    try:
        import torch  # 延迟导入：仅在调用时加载
    except Exception:
        # torch 未安装或导入失败，回退 CPU
        return _CPU
    return _detect_with_torch(torch)


def _detect_device_via_ml_venv() -> DeviceInfo:
    """冻结态设备探测：用 .venv-ml 的 Python 执行 torch 探测脚本。

    输出两行：设备类型（cuda/mps/cpu）与显卡名（仅 CUDA）。
    """
    import subprocess

    try:
        from app.pipeline.ml_client import get_ml_venv_python
    except Exception:
        return detect_device_standalone()

    py = get_ml_venv_python()
    if not py.is_file():
        return detect_device_standalone()

    script = (
        "import torch\n"
        "if torch.cuda.is_available():\n"
        "    print('cuda')\n"
        "    print(torch.cuda.get_device_name(0))\n"
        "elif (sys.platform == 'darwin'\n"
        "      and torch.backends.mps.is_available()):\n"
        "    print('mps')\n"
        "else:\n"
        "    print('cpu')\n"
    )
    script = script.replace("sys.platform", "__import__('sys').platform")
    try:
        from app.core.config import sanitized_subprocess_env

        proc = subprocess.run(
            [str(py), "-c", script],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=90,
            env=sanitized_subprocess_env(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        lines = [ln.strip() for ln in (proc.stdout or "").splitlines() if ln.strip()]
        if proc.returncode == 0 and lines:
            kind = lines[0]
            if kind == "cuda":
                return DeviceInfo(
                    device="cuda",
                    name=lines[1] if len(lines) > 1 else "",
                )
            if kind == "mps":
                return DeviceInfo(device="mps")
            return _CPU
    except (OSError, subprocess.SubprocessError):
        pass
    return detect_device_standalone()


def _detect_with_torch(torch) -> DeviceInfo:
    """基于已导入的 torch 做设备检测（开发态路径）。"""
    try:
        if torch.cuda.is_available():
            name = torch.cuda.get_device_name(0)
            return DeviceInfo(device="cuda", name=name)

        mps = getattr(torch.backends, "mps", None)
        if (
            sys.platform == "darwin"
            and platform.machine() == "arm64"
            and mps is not None
            and mps.is_available()
        ):
            return DeviceInfo(device="mps")
    except Exception:
        # 检测过程中出现异常，保守回退到 CPU
        return _CPU

    return _CPU


def _iter_windows_gpu_names():
    """遍历 Windows 注册表中显示适配器的 DriverDesc 描述，找不到时返回空列表。"""
    import winreg  # 局部导入：仅 Windows 存在

    names = []
    try:
        base = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _WIN_GPU_CLASS_KEY)
    except OSError:
        return names

    with base:
        index = 0
        while True:
            try:
                sub = winreg.OpenKey(base, f"{index:04d}")
            except OSError:
                # 子键枚举完毕
                break
            with sub:
                try:
                    desc, _ = winreg.QueryValueEx(sub, "DriverDesc")
                    names.append(str(desc))
                except OSError:
                    pass
            index += 1
    return names


def has_nvidia_gpu() -> bool:
    """是否检测到 NVIDIA 显卡（独立于 torch 设备检测）。

    Windows 复用 _iter_windows_gpu_names() 读取注册表显示适配器
    DriverDesc，名称大小写不敏感包含 nvidia 即返回 True（双显卡笔记本
    有独立 N 卡也算）；不依赖 DeviceInfo.device == "cuda"（那是 torch
    检测，驱动异常或未装 CUDA 版 torch 时会回退 cpu）。macOS/Linux
    直接返回 False；任何异常安全返回 False。
    """
    if sys.platform != "win32":
        return False
    try:
        return any(
            "nvidia" in str(name).lower()
            for name in _iter_windows_gpu_names()
        )
    except Exception:
        return False


def detect_device_standalone() -> DeviceInfo:
    """不依赖 torch 的粗粒度设备检测（启动早期快速显示用）。

    - Windows: 查注册表判断是否存在 NVIDIA 显卡
    - macOS: 按 platform.machine() 判断 Apple Silicon / Intel
    - 其余: 回退 CPU（慢速）
    """
    if sys.platform == "win32":
        for name in _iter_windows_gpu_names():
            if "nvidia" in name.lower():
                return DeviceInfo(device="cuda", name=name)
        return _CPU

    if sys.platform == "darwin":
        if platform.machine() == "arm64":
            return DeviceInfo(device="mps")
        return _CPU

    return _CPU
