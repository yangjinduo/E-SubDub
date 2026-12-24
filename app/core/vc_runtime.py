# -*- coding: utf-8 -*-
"""随包 VC++ 运行库同步辅助（无 Qt 依赖）。

Windows 部分用户机器的系统 MSVCP140.dll 较旧（如 14.34），新版
llama-server 运行时会在 MSVCP140.dll 内触发 0xc0000005 崩溃。安装包
随包携带 Visual C++ 14.52.37025.0 x64 运行库（根目录 5 个文件，由
build/build_windows.ps1 从仓库 build/vcredist/x64 固化）；llama-server.exe
位于 DATA_ROOT/tools/llama.cpp 并从当前目录启动，可能找不到应用根目录
的 vcruntime140_1.dll 等，因此在启动与部署时把三件套同步到其目录。

同步规则：目标文件缺失，或随包源文件版本比目标新时复制（只升不降；
同版本或目标更新时跳过）；目标被占用则跳过该文件并记录日志；任何
异常都不抛出、不弹窗、不阻塞启动。
"""

from __future__ import annotations

import logging
import os
import shutil
import struct
import sys
from pathlib import Path

from app.core.config import AppConfig, is_frozen

logger = logging.getLogger(__name__)

# tools/llama.cpp 需要的三件套（llama-server 及其依赖运行时需要）
LLAMA_VC_RUNTIME_DLLS: tuple[str, ...] = (
    "msvcp140.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
)

# 随包根目录的 5 个 VC++ 运行库文件（与 build/vcredist/x64 一致）
BUNDLED_VC_RUNTIME_DLLS: tuple[str, ...] = (
    "msvcp140.dll",
    "msvcp140_1.dll",
    "msvcp140_2.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
)


def windows_file_version(path: Path) -> tuple[int, int, int, int] | None:
    """读取 Windows PE 文件的 FileVersion（VS_FIXEDFILEINFO），失败返回 None。

    走系统 version.dll 的 GetFileVersionInfoW / VerQueryValueW API；非
    Windows 或文件无版本资源 / 读取失败时返回 None（调用方据此保守跳过）。
    """
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        path_str = str(path)
        version = ctypes.WinDLL("version", use_last_error=True)
        version.GetFileVersionInfoSizeW.argtypes = [
            wintypes.LPCWSTR, ctypes.c_void_p,
        ]
        version.GetFileVersionInfoSizeW.restype = wintypes.DWORD
        version.GetFileVersionInfoW.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        ]
        version.GetFileVersionInfoW.restype = wintypes.BOOL
        version.VerQueryValueW.argtypes = [
            ctypes.c_void_p,
            wintypes.LPCWSTR,
            ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(wintypes.UINT),
        ]
        version.VerQueryValueW.restype = wintypes.BOOL

        size = version.GetFileVersionInfoSizeW(path_str, None)
        if not size:
            return None
        buf = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(
            path_str, 0, size, ctypes.cast(buf, ctypes.c_void_p)
        ):
            return None
        info_ptr = ctypes.c_void_p()
        info_len = wintypes.UINT()
        if not version.VerQueryValueW(
            ctypes.cast(buf, ctypes.c_void_p),
            "\\",
            ctypes.byref(info_ptr),
            ctypes.byref(info_len),
        ):
            return None
        if not info_ptr.value or info_len.value < 16:
            return None
        # VS_FIXEDFILEINFO：dwSignature/dwStrucVersion 之后是
        # dwFileVersionMS（高 16 位主版本、低 16 位次版本）与 dwFileVersionLS
        ms, ls = struct.unpack("<II", ctypes.string_at(info_ptr.value + 8, 8))
        return (ms >> 16, ms & 0xFFFF, ls >> 16, ls & 0xFFFF)
    except Exception:
        return None


def format_file_version(ver: tuple[int, int, int, int] | None) -> str:
    """版本元组转可读字符串（None 显示"未知"）。"""
    if ver is None:
        return "未知"
    return ".".join(str(part) for part in ver)


def _source_dirs(source_dir: Path | None) -> tuple[Path, ...]:
    """随包源目录候选（按优先级）。

    - 显式传入 source_dir：仅用该目录（测试 / 特殊调用）；
    - 冻结态：只用应用根目录（随包 14.52 文件，不依赖构建机系统 DLL）；
    - 开发态：优先项目根，根目录没有随包 DLL 时回退仓库
      build/vcredist/x64；仍缺失则由调用方逐个记录日志并跳过。
    """
    if source_dir is not None:
        return (Path(source_dir),)
    if is_frozen():
        return (AppConfig.APP_ROOT,)
    return (
        AppConfig.APP_ROOT,
        AppConfig.APP_ROOT / "build" / "vcredist" / "x64",
    )


def _find_source(name: str, candidates: tuple[Path, ...]) -> Path | None:
    for base in candidates:
        candidate = base / name
        if candidate.is_file():
            return candidate
    return None


def _copy_file_atomic(src: Path, dst: Path) -> None:
    """先复制到同目录临时文件再原子替换（目标被占用时抛 OSError）。"""
    tmp = dst.with_name(f".{dst.name}.{os.getpid()}.tmp")
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


def sync_vc_runtime_files(
    target_dir: Path,
    dll_names: tuple[str, ...] = LLAMA_VC_RUNTIME_DLLS,
    *,
    source_dir: Path | None = None,
    log: logging.Logger | None = None,
) -> list[str]:
    """把随包 VC++ DLL 同步到目标目录（只升不降，绝不抛异常）。

    返回实际复制（新增或升级）的文件名列表。目标文件缺失或源版本
    更新时复制；同版本或目标更新时跳过；文件版本无法读取时保守跳过；
    目标被占用等单文件失败仅记日志并继续其余文件。
    """
    log = log or logger
    copied: list[str] = []
    try:
        root = Path(target_dir)
        candidates = _source_dirs(source_dir)
        for name in dll_names:
            try:
                src = _find_source(name, candidates)
                if src is None:
                    log.info(
                        "[VC] 未找到随包 %s（查找目录：%s），跳过该文件",
                        name, "；".join(str(p) for p in candidates),
                    )
                    continue
                dst = root / name
                src_ver = windows_file_version(src)
                if not dst.is_file():
                    _copy_file_atomic(src, dst)
                    copied.append(name)
                    log.info(
                        "[VC] %s 缺失，已从 %s 复制（版本 %s）",
                        name, src, format_file_version(src_ver),
                    )
                    continue
                dst_ver = windows_file_version(dst)
                if src_ver is None or dst_ver is None:
                    log.warning(
                        "[VC] %s 版本无法读取（源=%s，目标=%s），跳过更新",
                        name, format_file_version(src_ver),
                        format_file_version(dst_ver),
                    )
                    continue
                if src_ver > dst_ver:
                    _copy_file_atomic(src, dst)
                    copied.append(name)
                    log.info(
                        "[VC] %s 已更新：%s（%s → %s）",
                        name, dst, format_file_version(dst_ver),
                        format_file_version(src_ver),
                    )
                else:
                    log.debug(
                        "[VC] %s 目标版本 %s 不低于随包 %s，跳过",
                        name, format_file_version(dst_ver),
                        format_file_version(src_ver),
                    )
            except OSError as e:
                # 目标被 llama-server / 杀软占用等：跳过该文件，不影响启动
                log.warning("[VC] %s 同步失败（可能被占用），跳过：%s", name, e)
            except Exception as e:  # noqa: BLE001 - 同步失败绝不影响调用方
                log.warning("[VC] %s 同步异常，跳过：%s", name, e)
    except Exception as e:  # noqa: BLE001 - 同步失败绝不影响调用方
        log.warning("[VC] 同步 VC++ 运行库失败（已忽略）：%s", e)
    return copied


def sync_llama_vc_runtime(
    target_dir: Path | None = None,
    *,
    source_dir: Path | None = None,
    log: logging.Logger | None = None,
) -> list[str]:
    """将随包 VC++ 三件套同步到 tools/llama.cpp（只升不降，永不抛异常）。

    仅在目标目录存在 llama-server.exe 时同步；target_dir 缺省为
    AppConfig.TOOLS_DIR / "llama.cpp"（即 env_setup.LLAMA_TOOLS_DIR）。
    返回实际复制的文件名列表。
    """
    log = log or logger
    try:
        if sys.platform != "win32":
            return []
        root = (
            Path(target_dir) if target_dir is not None
            else AppConfig.TOOLS_DIR / "llama.cpp"
        )
        exe = root / "llama-server.exe"
        if not exe.is_file():
            log.debug("[VC] 未找到 %s，跳过 VC++ 运行库同步", exe)
            return []
        return sync_vc_runtime_files(
            root, LLAMA_VC_RUNTIME_DLLS, source_dir=source_dir, log=log,
        )
    except Exception as e:  # noqa: BLE001 - 同步失败绝不影响调用方
        log.warning("[VC] 同步 llama.cpp VC++ 运行库失败（已忽略）：%s", e)
        return []
