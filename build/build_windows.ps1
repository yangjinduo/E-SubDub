# E-SubDub 一键构建脚本（Windows）
# ====================================================================
# 产物：
#   build\dist\ESubDub\                        onedir 发行目录
#   build\dist\update-feed\                    Velopack 更新 feed
#     releases.win.json + 全量/增量 nupkg + ESubDub-Setup-Win64-<版本>.exe
#     （feed 内首装入口由 Inno 首装包以统一命名提供，取代 vpk 原生的
#      yangjinduo.E-SubDub-win-Setup.exe，见阶段 6.6）
#   build\dist\ESubDub-Setup-Win64-<版本>.exe        Inno 首装包
#     （向导式包装 Velopack Setup.exe：磁盘空间检测 / 分区选择沿用，
#      经 --installto 静默落盘到用户所选目录，见 installer_velopack.iss）
#
# 设计要点（方案 C）：主程序用 Nuitka standalone 冻结，但不含任何推理
# 依赖（torch / transformers / demucs / silero-vad 全部交给应用内
# .venv-ml / .venv-tts 子进程环境按需搭建）；两个 worker 脚本与
# 内置 ffmpeg、便携 CPython 以数据文件方式随包分发。
#
# 前置要求（构建机，一次性）：
#   1. Python 3.13 虚拟环境，且已安装（Nuitka 必须钉 4.2.2：4.3 的
#      Python 3.13 frame locals proxy 重写在 PySide6 6.9.3 冻结态触发
#      确定性 access violation——启动日志崩在 clicked.connect 的
#      lambda 上、事件查看器报 pyside6.abi3.dll 0xC0000005 偏移
#      0x183ea，两台不同显卡的测试机均复现；升级 Nuitka 前必须重新
#      做安装包双击启动冒烟测试）：
#        pip install -r build\requirements-freeze.txt nuitka==4.2.2
#   2. .NET SDK + vpk（Velopack 打包 CLI；本地完整打包复用本机已装 vpk，
#      脚本运行时先打印「打包方式提示」并推荐云端打包）。vpk 是 dotnet 用户级
#      全局工具（%USERPROFILE%\.dotnet\tools），本机所有项目共用一份：若其它
#      项目依赖旧版 vpk（如 1.2.0），不要只为本地打包执行 -g 升级，优先云端。
#      云端 release.yml 固定安装 vpk 1.3.39-g8d2844f：1.2.158~1.2.161 生成
#      delta 时把含非 ASCII 字符的路径直接交给 bundled zstd.exe，而 zstd 按
#      系统 ANSI 代码页解析参数——在 en-US 等非中文 locale 上，--packTitle
#      「声幕」产生的 声幕_ExecutionStub.exe 会变成 ??_ExecutionStub.exe
#      找不到文件；只要上一版与本版都含该文件，增量包必然失败（velopack#1105
#      经 PR #1113 修复，首发于 pre-release 1.3.39-g8d2844f）。中文 Windows
#      本机（CP936）旧版 vpk 也可正常打包。全新机器安装命令：
#        winget install Microsoft.DotNet.SDK.8
#        dotnet tool install -g vpk --version 1.3.39-g8d2844f
#   3. Inno Setup 6（必需——唯一安装入口 Inno 首装包及其许可协议页
#      依赖它，缺失即中止构建）；ISCC 依次从 PATH 与标准安装位置探测：
#        winget install -e --id JRSoftware.InnoSetup
#   4. C 编译器：优先 MSVC（VS Build Tools 的 VCTools）；缺失时
#      Nuitka 经 --assume-yes-for-downloads 自动下载 MinGW64 也可用。
#   5. 便携 CPython（python-build-standalone，随安装包分发给最终
#      用户）：提前手动下载解压到 build\runtime\python\；缺失时
#      脚本打印下载链接并中止（不自动下载）
#   6. 随包 VC++ 运行库（构建唯一 DLL 来源，不依赖构建机 System32 /
#      已安装 Redist）：build\vcredist\x64 下放置 14.52.37025.0 x64 的
#      5 个文件（msvcp140 / _1 / _2、vcruntime140 / _1），脚本启动
#      时校验，缺失即中止
#
# 用法（在项目根、已激活构建 venv 的终端中）：
#   .\build\build_windows.ps1                # 完整构建（onedir + 更新 feed + Inno 首装包）
#   .\build\build_windows.ps1 -SkipInstaller # 只产裸 onedir（跳过 vpk pack 与 Inno 全部步骤）
#   .\build\build_windows.ps1 -SkipNuitka    # 复用上次已组装好的 build\dist\ESubDub，跳过
#                                            # Nuitka 编译与 onedir 组装（上次在 vpk / Inno
#                                            # 阶段中断后续跑可省 10-40 分钟；可叠加 -SkipInstaller）
# ====================================================================

param(
    [switch]$SkipInstaller,
    # 跳过 Nuitka 编译与 onedir 组装，直接复用现有 build\dist\ESubDub
    # （仅当上次构建已走完第 5 步、中断在第 6 步 vpk / Inno 时可用）
    [switch]$SkipNuitka
)

$ErrorActionPreference = 'Stop'
$BuildDir = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $BuildDir
Set-Location -Path $ProjectRoot

# ---------- 0. 版本号（唯一真值源：app/core/config.py 的 APP_VERSION） ----------
$ConfigPy = Get-Content -Raw -Path (Join-Path $ProjectRoot 'app\core\config.py')
if ($ConfigPy -notmatch 'APP_VERSION:\s*str\s*=\s*"([^"]+)"') {
    throw "无法从 app\core\config.py 解析 APP_VERSION"
}
$Version = $Matches[1]
Write-Host "== E-SubDub v$Version 构建开始 ==" -ForegroundColor Cyan

# ---------- 0.1 打包方式提示（本地完整打包时最先显示） ----------
# 背景：云端 release.yml 钉定 vpk 1.3.39-g8d2844f（1.2.158~1.2.161 生成
# delta 时会把含中文的路径交给 bundled zstd.exe，在 en-US runner 上被 ANSI
# 代码页转成 ?? 而失败，velopack#1105 / PR #1113）。vpk 是 dotnet 用户级
# 全局工具（%USERPROFILE%\.dotnet\tools），本机所有项目共用一份；其它项目
# 若依赖旧版 vpk（如 1.2.0），不要只为本地打包升级全局 vpk，优先云端打包。
$VpkPinnedVersion = '1.3.39-g8d2844f'

# vpk 定位（与阶段 6.1 共用）：dotnet 全局工具默认位置优先，兜底 PATH
function Find-VpkExe {
    $GlobalVpk = Join-Path $env:USERPROFILE '.dotnet\tools\vpk.exe'
    if (Test-Path -LiteralPath $GlobalVpk -PathType Leaf) { return $GlobalVpk }
    $VpkCmd = Get-Command vpk -ErrorAction SilentlyContinue
    if ($VpkCmd) { return $VpkCmd.Source }
    return $null
}

# 读取 vpk 版本号（--help 头部即 "Velopack CLI <ver>"；--skip-updates 跳过联网自检）
function Get-VpkVersion {
    param([string]$Exe)
    if (-not $Exe) { return $null }
    $PrevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $Out = (& $Exe --skip-updates --help 2>&1 | Out-String)
        if ($Out -match 'Velopack CLI\s+([0-9][^\s,]*)') { return $Matches[1] }
    } catch {
    } finally {
        $ErrorActionPreference = $PrevEap
    }
    return $null
}

# 仅本地完整打包（未指定 -SkipInstaller 且非 GitHub Actions）时提示：
# 推荐云端打包，并写明本机将使用的 vpk 版本 / 缺 vpk 时需安装的钉定版本，
# 防止时间久了忘记全局 vpk 与其他项目共用，为本地测试打包误升级全局 vpk。
if (-not $SkipInstaller -and -not $env:GITHUB_ACTIONS) {
    $NoticeVpkExe = Find-VpkExe
    $NoticeVpkVer = if ($NoticeVpkExe) { Get-VpkVersion -Exe $NoticeVpkExe } else { $null }
    Write-Host ''
    Write-Host '==================== 打包方式提示（请先阅读） ====================' -ForegroundColor Yellow
    Write-Host '【推荐】云端打包：推版本 tag 后由 GitHub Actions 自动构建并发布，不改动本机环境：' -ForegroundColor Yellow
    Write-Host "    git tag v$Version" -ForegroundColor Yellow
    Write-Host "    git push origin v$Version" -ForegroundColor Yellow
    Write-Host "云端 runner 固定安装 vpk $VpkPinnedVersion（本项目钉定版本，含非 ASCII 路径增量修复）。" -ForegroundColor Yellow
    Write-Host ''
    Write-Host '你正在执行【本地完整打包】：第 6 步 vpk pack 将复用本机已安装的 vpk（脚本不会自动安装）：' -ForegroundColor Yellow
    if ($NoticeVpkExe) {
        $NoticeVpkVerText = if ($NoticeVpkVer) { $NoticeVpkVer } else { '版本未知' }
        Write-Host "    当前检测到：$NoticeVpkExe（$NoticeVpkVerText）" -ForegroundColor Yellow
    } else {
        Write-Host '    当前未检测到 vpk' -ForegroundColor Yellow
    }
    Write-Host "    仅当本机找不到 vpk 时，第 6 步才会中止并提示安装 vpk $VpkPinnedVersion：" -ForegroundColor Yellow
    Write-Host "      dotnet tool install -g vpk --version $VpkPinnedVersion" -ForegroundColor Yellow
    Write-Host '注意：vpk 是 dotnet 用户级全局工具（%USERPROFILE%\.dotnet\tools），本机所有项目共用一份。' -ForegroundColor Red
    Write-Host "      执行上面的 -g 安装/升级会覆盖全局 vpk；若其它项目依赖旧版 vpk（如 1.2.0），不要只为本地打包升级！" -ForegroundColor Red
    Write-Host '      中文 Windows 本机用旧版 vpk 也能正常打包，仅为本地测试打包请保留现状，优先云端打包。' -ForegroundColor Yellow
    Write-Host '==================================================================' -ForegroundColor Yellow
    Write-Host ''
}

# ---------- 0.5 随包 VC++ 运行库校验（唯一 DLL 来源：build\vcredist\x64） ----------
# Windows 部分用户机器的系统 MSVCP140.dll 较旧（如 14.34），新版
# llama-server 运行时会在 MSVCP140.dll 内触发 0xc0000005 崩溃。安装包
# 固定随包 Visual C++ 14.52.37025.0 x64 运行库：构建期一律从仓库内
# 该目录取文件，不使用构建机 System32 / 已安装 Redist 的版本。
$VcRedistDir = Join-Path $BuildDir 'vcredist\x64'
$VcRedistFiles = @(
    'msvcp140.dll',
    'msvcp140_1.dll',
    'msvcp140_2.dll',
    'vcruntime140.dll',
    'vcruntime140_1.dll'
)
$VcRedistMissing = @(
    $VcRedistFiles | Where-Object {
        -not (Test-Path -LiteralPath (Join-Path $VcRedistDir $_) -PathType Leaf)
    }
)
if ($VcRedistMissing.Count -gt 0) {
    throw "缺少随包 VC++ 运行库文件：$VcRedistDir 下未找到 $($VcRedistMissing -join '、')。请将 14.52.37025.0 x64 的 5 个运行库文件放入该目录后重跑构建"
}
$VcExpectedVersion = "$((Get-Item -LiteralPath (Join-Path $VcRedistDir 'msvcp140.dll')).VersionInfo.FileVersion)".Trim()
if ([string]::IsNullOrWhiteSpace($VcExpectedVersion)) {
    throw "无法读取 $VcRedistDir\msvcp140.dll 的文件版本，请确认随包运行库文件完好"
}
Write-Host "== 随包 VC++ 运行库已校验（v$VcExpectedVersion，来源 build\vcredist\x64）==" -ForegroundColor Green

# ---------- 1. 前置检查：Nuitka（版本必须钉 4.2.2，见脚本头部注释） ----------
# -SkipNuitka 时不重新编译，构建环境没装 Nuitka 也应能跑打包阶段，故整体跳过
if (-not $SkipNuitka) {
    $NuitkaPin = '4.2.2'
    $NuitkaVersion = (python -m nuitka --version 2>$null | Select-Object -First 1)
    if ([string]::IsNullOrWhiteSpace("$NuitkaVersion")) {
        throw "未检测到 Nuitka。请在构建环境执行：pip install -r build\requirements-freeze.txt nuitka==$NuitkaPin"
    }
    if ("$NuitkaVersion".Trim() -ne $NuitkaPin) {
        throw "当前 Nuitka 为 $NuitkaVersion，必须钉死 $NuitkaPin（4.3 会造成冻结态安装包双击即崩）。请执行：pip install nuitka==$NuitkaPin"
    }
}

# ---------- 2. 目录准备 ----------
$DistDir = Join-Path $BuildDir 'dist'          # 发行产物（onedir 目录 + 安装包）
$WorkDir = Join-Path $BuildDir 'work'          # Nuitka 中间产物（可随时删除）
$RuntimeStaging = Join-Path $BuildDir 'runtime'  # 便携 CPython 暂存（跨构建复用）
New-Item -ItemType Directory -Force -Path $DistDir, $WorkDir, $RuntimeStaging | Out-Null

# ---------- 3. 便携 CPython（随安装包分发的运行时组件） ----------
# 注意：它不参与编译（Nuitka 用构建环境自身的 Python），而是发行物
# 的一部分——冻结可执行无法 `sys.executable -m venv`，最终用户机器上
# 创建 .venv-ml / .venv-tts 依赖它作基础解释器。需提前手动下载并
# 解压（Win10+ 自带 tar，压缩包内自带顶层 python 文件夹）：
#     tar -xzf cpython-*-install_only_stripped.tar.gz -C build\runtime
# 最终 python.exe 必须位于 build\runtime\python\python.exe。
# -SkipNuitka 不重新组装 onedir，便携 CPython 已随上次组装进入 dist，不再要求暂存目录存在
if (-not $SkipNuitka) {
    $PyExe = Join-Path $RuntimeStaging 'python\python.exe'
    if (Test-Path $PyExe) {
        Write-Host "== 便携 CPython 已就绪（build\runtime\python）==" -ForegroundColor Green
    } else {
        Write-Host @"
未找到便携 CPython（$PyExe）。

请手动下载 python-build-standalone（CPython 3.13.5）并解压到 build\runtime\：

  Windows x86_64（本脚本目标平台）：
  https://github.com/astral-sh/python-build-standalone/releases/download/20250723/cpython-3.13.5+20250723-x86_64-pc-windows-msvc-install_only_stripped.tar.gz

  解压方法（Win10+ 自带 tar，解压后即为 build\runtime\python\）：
  tar -xzf cpython-3.13.5+20250723-x86_64-pc-windows-msvc-install_only_stripped.tar.gz -C build\runtime

  参考（macOS 安装包需在 macOS 机器上构建，Windows 上无法交叉打包）：
  macOS Apple Silicon：
  https://github.com/astral-sh/python-build-standalone/releases/download/20250723/cpython-3.13.5+20250723-aarch64-apple-darwin-install_only_stripped.tar.gz
  macOS Intel：
  https://github.com/astral-sh/python-build-standalone/releases/download/20250723/cpython-3.13.5+20250723-x86_64-apple-darwin-install_only_stripped.tar.gz
"@ -ForegroundColor Yellow
        throw "便携 CPython 未就绪：请按上述链接手动下载解压后重跑构建"
    }
}

# ---------- 4. Nuitka standalone（onedir） ----------
# 只编译主程序与 UI：推理大件全部在应用内子进程环境搭建，安装包
# 目标体积数百 MB（模型 15 GB+ 由应用内下载器完成）。
$MainDist = Join-Path $WorkDir 'main.dist'
if ($SkipNuitka) {
    Write-Host "== 已按 -SkipNuitka 跳过 Nuitka 编译（约省 10-40 分钟）==" -ForegroundColor Yellow
} else {
    if (Test-Path $MainDist) { Remove-Item -Recurse -Force $MainDist }

    Write-Host "== Nuitka 编译主程序（standalone / onedir，约 10-40 分钟）==" -ForegroundColor Cyan
    $NuitkaArgs = @(
        '--standalone'
        # 自动下载构建工具（ziglang / ccache / dependency walker；本机无
        # MSVC 时自动下载 MinGW64 编译器）
        '--assume-yes-for-downloads'
        "--output-dir=$WorkDir"
        '--output-filename=ESubDub.exe'
        '--enable-plugin=pyside6'
        # Qt 多媒体后端插件（PySide6\plugins\multimedia 的 ffmpeg /
        # windows media 后端 DLL）：QMediaPlayer 试听与视频播放必需，
        # 不在 pyside6 插件的 sensible 默认集内——缺它时 QtMultimedia
        # 模块可导入、播放器可构造，但 play() 无后端静默失败（实测
        # 冻结包各试听点全部无法播放，dist 内 qt-plugins 无 multimedia）
        # 注意选项名全小写：--include-qt-plugins（大写 Qt 会被 Nuitka
        # 直接判为未知选项退出）
        '--include-qt-plugins=sensible,multimedia'
        '--windows-console-mode=disable'
        '--windows-icon-from-ico=app\resources\logo\E-SubDub.ico'
        '--company-name=ESubDub'
        '--product-name=声幕（E-SubDub）'
        "--file-version=$Version"
        "--product-version=$Version"
        '--file-description=极简字幕与 AI 配音生成工具'
        '--copyright=E-SubDub Contributors'
        # ---- 构建环境可能装有推理大件（如复用开发主环境 venv 打包）：
        #      冻结态主程序运行时绝不 import 它们（推理全部在 .venv-ml /
        #      .venv-tts 子进程），显式排除，防止 Nuitka 静态跟随
        #      hardware.py dev 分支的 import torch 把 2.7 GB torch 编入
        '--nofollow-import-to=torch*'
        '--nofollow-import-to=transformers*'
        '--nofollow-import-to=demucs*'
        '--nofollow-import-to=silero_vad*'
        '--nofollow-import-to=onnxruntime*'
        # ---- worker 脚本：以数据文件随包分发，运行时由各自 venv 的
        #      Python 子进程执行（冻结态 app 包无磁盘源码，不能 import）
        '--include-data-files=app\pipeline\ml_worker.py=app\pipeline\ml_worker.py'
        '--include-data-files=app\pipeline\tts_worker.py=app\pipeline\tts_worker.py'
        # ---- 界面资源（图标 / LOGO）与内置 ffmpeg
        '--include-data-dir=app\resources\icons=app\resources\icons'
        '--include-data-dir=app\resources\logo=app\resources\logo'
        '--include-data-files=libs\windows\ffmpeg.exe=libs\windows\ffmpeg.exe'
        # 注意：torchaudio 垫片不得随包分发！冻结态 .venv-ml / .venv-tts
        # 均安装真包（2.8.0 剥离 C 扩展），应用根目录若存在垫片目录，凡以
        # 应用目录为 CWD 的子进程（python -c 冒烟测试等，sys.path[0]=CWD）
        # 会优先导入垫片（其 resample 依赖 scipy，venv 内未装）→ 误报
        # ImportError 掩盖真实状态（实测见 deploy 日志 2026-10-17）
        # ---- 带包数据的第三方库（CA 证书 / 语言识别模型）
        '--include-package-data=certifi'
        '--include-package-data=langid'
        'app\main.py'
    )
    # MSVC 默认按系统代码页（中文 Windows 为 936/GBK）解析 C 源码，而
    # Nuitka 生成的 build_definitions.h 是无 BOM 的 UTF-8；当 --product-name
    # 等元数据含中文（如「声幕（E-SubDub）」）时，多字节字符会把结尾引号
    # 一起吞掉，触发 C4819 / C2001「常量中有换行符」。通过 Nuitka 会继承
    # 的 CCFLAGS 环境变量给 MSVC 传 /utf-8（Nuitka 日志应出现
    # "Inherited CCFLAGS='/utf-8'"），不改英文产品名、也不改 Nuitka 源码。
    $PrevCcFlags = $env:CCFLAGS
    if ([string]::IsNullOrWhiteSpace($PrevCcFlags)) {
        $env:CCFLAGS = '/utf-8'
    } elseif ($PrevCcFlags -notmatch '(^|\s)/utf-8(\s|$)') {
        $env:CCFLAGS = "$PrevCcFlags /utf-8"
    }
    try {
        python -m nuitka @NuitkaArgs
        $NuitkaExit = $LASTEXITCODE
    } finally {
        if ($null -eq $PrevCcFlags) {
            Remove-Item Env:CCFLAGS -ErrorAction SilentlyContinue
        } else {
            $env:CCFLAGS = $PrevCcFlags
        }
    }
    if ($NuitkaExit -ne 0) {
        throw "Nuitka 编译失败（exit $NuitkaExit）"
    }
}

# ---------- 5. 组装 onedir 发行目录 ----------
$AppDist = Join-Path $DistDir 'ESubDub'
if ($SkipNuitka) {
    # 复用上次已组装好的发行目录（中断在第 6 步 vpk / Inno 的续跑场景）。
    # 做最小完整性校验 + 版本一致性校验，防止拿到半成品或改版本号前的旧 exe
    if (-not (Test-Path -LiteralPath (Join-Path $AppDist 'ESubDub.exe') -PathType Leaf)) {
        throw "已指定 -SkipNuitka，但未找到可复用的 onedir 发行目录（$AppDist\ESubDub.exe 不存在）。请先不带 -SkipNuitka 完整构建一次"
    }
    if (-not (Test-Path -LiteralPath (Join-Path $AppDist 'runtime\python\python.exe') -PathType Leaf)) {
        throw "已指定 -SkipNuitka，但现有 onedir 不完整（$AppDist\runtime\python\python.exe 不存在，可能上次在第 5 步组装中途中断）。请先不带 -SkipNuitka 完整构建一次"
    }
    # 版本元数据在 Nuitka 编译时写死进 exe：若编译后改过 APP_VERSION，
    # 复用旧 exe 会打出「安装包版本新、exe 版本旧」的错位包，必须拦下
    $ExeFileVersion = ("$((Get-Item -LiteralPath (Join-Path $AppDist 'ESubDub.exe')).VersionInfo.FileVersion)").Trim()
    $VersionParts = @($Version -split '\.')
    $ExeVersionParts = @($ExeFileVersion -split '\.')
    $SameVersion = $true
    for ($i = 0; $i -lt [Math]::Max($VersionParts.Count, $ExeVersionParts.Count); $i++) {
        # Nuitka 会把 "0.1.9" 补成 "0.1.9.0"，缺位按 0 对齐再比
        $a = if ($i -lt $VersionParts.Count) { $VersionParts[$i] } else { '0' }
        $b = if ($i -lt $ExeVersionParts.Count) { $ExeVersionParts[$i] } else { '0' }
        if ($a -ne $b) { $SameVersion = $false; break }
    }
    if (-not $SameVersion) {
        throw "复用的 ESubDub.exe 文件版本为 $ExeFileVersion，与当前 APP_VERSION=$Version 不一致（版本号在 Nuitka 编译时写死）。请先不带 -SkipNuitka 完整构建刷新 exe"
    }
    Write-Host "== 已按 -SkipNuitka 跳过 onedir 组装，复用现有发行目录：$AppDist（exe 版本 $ExeFileVersion）==" -ForegroundColor Yellow
} else {
    if (Test-Path $AppDist) { Remove-Item -Recurse -Force $AppDist }
    # 用 robocopy /MOVE 而非 Move-Item：刚编译出的 exe 常被杀毒软件
    # （Windows Defender 实时扫描等）短暂锁定，目录级 rename 要求内部
    # 零占用句柄，会报"访问被拒绝"；robocopy 逐文件复制并自动重试
    # （/R:5 /W:3 = 每个文件最多重试 5 次、间隔 3 秒），完成后删源目录
    robocopy $MainDist $AppDist /E /MOVE /R:5 /W:3 /NFL /NDL /NJH /NJS /NP
    if ($LASTEXITCODE -ge 8) {
        throw "main.dist 移动失败（robocopy exit $LASTEXITCODE）——多为杀毒软件锁定新生成的 exe，建议把项目 build 目录加入 Windows Defender 排除项后重跑"
    }

    # 开源声明随包分发（页脚「开源声明」入口在冻结态从安装目录按界面语言
    # 读取 CN/EN 对应文件；许可证义务：Apache-2.0/MIT 等要求分发时随附
    # 声明，PySide6 LGPL 须指明源码获取方式）
    Copy-Item -Force `
        -Path (Join-Path $ProjectRoot 'THIRD-PARTY-NOTICES-CN.html'), `
              (Join-Path $ProjectRoot 'THIRD-PARTY-NOTICES-EN.html') `
        -Destination $AppDist

    # 用户协议与免责声明随包分发（legal\ 四份 txt：EULA/disclaimer 各中英
    # 一份）。放 onedir 根（与 exe 同目录）而非经 Inno [Files] 落 {app}：
    # 应用实际运行于 {app}\current\，与 exe 同目录便于应用内「免责声明」
    # 入口按 exe 旁路径读取（同「开源声明」的定位逻辑）；且随 Velopack
    # 更新整体替换 current\，协议版本自动跟随应用刷新。文件须保持 UTF-8
    # 带 BOM（运行期读取依赖），修改时勿另存为 ANSI。安装向导许可页不用
    # 这四份 txt——它用 6.4 阶段生成的加粗 RTF（496 条格式条款提示义务）。
    Copy-Item -Force `
        -Path (Join-Path $ProjectRoot 'legal\EULA-zh.txt'), `
              (Join-Path $ProjectRoot 'legal\EULA-en.txt'), `
              (Join-Path $ProjectRoot 'legal\DISCLAIMER-zh.txt'), `
              (Join-Path $ProjectRoot 'legal\DISCLAIMER-en.txt') `
        -Destination $AppDist

    # 便携 CPython → 发行目录 runtime\python（env_setup 创建 venv 依赖它）；
    # Copy-Item 不创建中间目录，先显式建 runtime
    New-Item -ItemType Directory -Force -Path (Join-Path $AppDist 'runtime') | Out-Null
    Copy-Item -Recurse -Force `
        -Path (Join-Path $RuntimeStaging 'python') `
        -Destination (Join-Path $AppDist 'runtime\python')

    # ---- 随包 VC++ 运行库（14.52.37025.0）同步 ----
    # 唯一来源 build\vcredist\x64：Nuitka 会从构建环境带入旧版运行库，
    # 这里用随包 14.52 覆盖根目录 5 个文件。
    Copy-Item -Force `
        -Path ($VcRedistFiles | ForEach-Object { Join-Path $VcRedistDir $_ }) `
        -Destination $AppDist

    # 便携 CPython 自带旧版 msvcp140/vcruntime140，三件套覆盖为 14.52
    # （应用内创建的 .venv-ml / .venv-tts 均基于该便携解释器）
    $RuntimePythonDir = Join-Path $AppDist 'runtime\python'
    $VcPythonFiles = @('msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll')
    Copy-Item -Force `
        -Path ($VcPythonFiles | ForEach-Object { Join-Path $VcRedistDir $_ }) `
        -Destination $RuntimePythonDir

    # shiboken6：Nuitka 会把 PySide6/shiboken6 包内旧 14.44 运行库复制到
    # $AppDist\shiboken6\，与 Shiboken.pyd 同目录会优先于根目录 14.52 加载。
    # 清理这些重复副本，统一由根目录 14.52 提供（已核对 Shiboken.pyd 仅
    # 依赖 shiboken6.abi3.dll / VCRUNTIME140(_1)，PySide6 各模块的
    # MSVCP140(_1/_2) 也从根目录解析；14.52 不再随包 codecvt_ids 且无
    # 二进制导入它，故一并清理而非保留旧版）
    $ShibokenDir = Join-Path $AppDist 'shiboken6'
    if (Test-Path -LiteralPath $ShibokenDir) {
        Get-ChildItem -LiteralPath $ShibokenDir -File | Where-Object {
            $_.Name -match '^(msvcp140|vcruntime140|concrt140|vccorlib140|vcomp140|vcamp140)'
        } | Remove-Item -Force
    }

    # numpy.libs 内以哈希文件名（msvcp140-<hash>.dll）随 numpy 分发的旧
    # 14.40 msvcp140 副本：numpy 扩展按该文件名静态导入、不能删除，改为
    # 覆盖为随包 14.52 内容（导出符号向后兼容，文件名保持不变）
    $NumpyLibsDir = Join-Path $AppDist 'numpy.libs'
    if (Test-Path -LiteralPath $NumpyLibsDir) {
        Get-ChildItem -LiteralPath $NumpyLibsDir -File -Filter 'msvcp140-*.dll' | ForEach-Object {
            Copy-Item -Force `
                -LiteralPath (Join-Path $VcRedistDir 'msvcp140.dll') `
                -Destination $_.FullName
        }
    }
}

# 验收审计：发行目录内所有 VC++ 运行库副本必须为随包版本（防止后续
# 依赖升级再次混入旧版；发现残留直接中止构建；-SkipNuitka 复用的目录同样过审）
$VcStale = @(
    Get-ChildItem -LiteralPath $AppDist -Recurse -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -match '^(msvcp140|vcruntime140|concrt140|vccorlib140|vcomp140|vcamp140)' } |
        Where-Object { $_.VersionInfo.FileVersion -notlike "$VcExpectedVersion*" }
)
if ($VcStale.Count -gt 0) {
    $StaleList = ($VcStale | ForEach-Object {
        "{0}（{1}）" -f $_.FullName.Substring($AppDist.Length + 1), $_.VersionInfo.FileVersion
    }) -join '；'
    throw "发行目录仍包含非 $VcExpectedVersion 的 VC++ 运行库副本：$StaleList"
}

Write-Host "== onedir 发行目录就绪：$AppDist ==" -ForegroundColor Green

# ---------- 6. Velopack 更新包（vpk pack）+ Inno 首装包 ----------
# -SkipInstaller：跳过 vpk + Inno 全部步骤，只产裸 onedir（本地
# 冻结态测试布局：exe 直接在发行目录，无 current 父结构）
if ($SkipInstaller) {
    Write-Host "== 已按 -SkipInstaller 跳过 vpk pack 与 Inno 首装包（仅产裸 onedir）==" -ForegroundColor Yellow
} else {
    # ---- 6.1 vpk 定位与版本显示：优先 dotnet 用户级全局工具默认位置
    #      （dotnet tool install -g vpk 的产物），兜底 PATH；均缺失时中止
    #      并给指引（优先建议改用云端打包，避免为本地打包安装/升级全局 vpk）----
    $VpkExe = Find-VpkExe
    if (-not $VpkExe) {
        throw @"
未找到 vpk（Velopack 打包 CLI）。

【推荐】改用云端打包，无需在本机安装 vpk——推版本 tag 后由 GitHub Actions
完成构建与发布（云端 runner 固定安装 vpk $VpkPinnedVersion）：
  git tag v$Version
  git push origin v$Version

如确需本地完整打包，再安装 vpk。注意：dotnet tool install -g 装到
%USERPROFILE%\.dotnet\tools，为本机当前用户全局共享（不是本项目 / venv 私有），
若其它项目依赖旧版 vpk（如 1.2.0），安装 $VpkPinnedVersion 会把它覆盖：
  winget install Microsoft.DotNet.SDK.8
  dotnet tool install -g vpk --version $VpkPinnedVersion
"@
    }
    $VpkVersion = Get-VpkVersion -Exe $VpkExe
    $VpkVersionText = if ($VpkVersion) { $VpkVersion } else { '版本未知' }
    Write-Host "== 使用本机 vpk $VpkVersionText：$VpkExe ==" -ForegroundColor Cyan
    if ($VpkVersion -and $VpkVersion -ne $VpkPinnedVersion) {
        Write-Host "   提示：本机 vpk 与钉定版本 $VpkPinnedVersion 不同；中文 Windows 本机可正常打包，非中文 locale 的 Windows 建议云端打包或使用钉定版本" -ForegroundColor Yellow
    }

    # ---- 6.2 vpk pack：产出更新 feed（releases.win.json + 全量 nupkg +
    #      原生 Setup.exe；--noPortable 不产便携 zip——便携包解压即用、
    #      绕过 Inno 许可协议页，本项目只保留 Inno 首装包一种安装入口）。
    #      增量 delta 需 feed 中已存在
    #      上一版包：本地构建前可手动执行 vpk download github 拉取上一
    #      版；CI 由 release.yml 自动拉取。首版（或空 feed）只有全量包 ----
    $PackId = 'yangjinduo.E-SubDub'
    $UpdateFeedDir = Join-Path $DistDir 'update-feed'
    New-Item -ItemType Directory -Force -Path $UpdateFeedDir | Out-Null
    Write-Host "== vpk pack（Velopack 更新包，channel=win）==" -ForegroundColor Cyan
    $VpkArgs = @(
        'pack',
        '--packId', $PackId,
        '--packVersion', $Version,
        '--packDir', $AppDist,
        '--mainExe', 'ESubDub.exe',
        # packTitle 与 Inno 快捷方式名保持一致（声幕），避免 Velopack
        # 更新重建快捷方式时产生两套命名
        '--packTitle', '声幕',
        '--channel', 'win',
        # 应用全链路均为 x64（Nuitka 编译产物 / 便携 CPython / 随包 VC++
        # 运行库，Inno 首装包也限定 x64compatible）。不指定 --runtime 时
        # vpk 按 x86 兜底选择 Update.exe / Setup.exe / 启动桩（日志出现
        # WRN "No architecture specified with --runtime, defaulting to x86"），
        # 显式声明后 Velopack 运行时与启动桩均取 x64 版本
        '--runtime', 'win-x64',
        # 不产 Portable.zip：便携包无许可协议页，与"唯一安装入口"冲突
        '--noPortable',
        '--outputDir', $UpdateFeedDir,
        '--icon', (Join-Path $ProjectRoot 'app\resources\logo\E-SubDub.ico')
    )
    # 更新说明：build\release-notes.md 存在时随包内嵌，客户端「检查更新」
    # 弹窗展示的 NotesMarkdown 即来源于此（每次发版前更新该文件）。
    # vpk 会把文件原样内嵌（GitHub Release 正文同样取自它），因此 HTML
    # 注释 <!-- ... --> 作为本地备注在打包前剔除：写入 work 目录的净化
    # 副本再交给 vpk，本地文件中的注释不随包发布
    $ReleaseNotes = Join-Path $BuildDir 'release-notes.md'
    if (Test-Path $ReleaseNotes) {
        $NotesPublish = Join-Path $WorkDir 'release-notes-publish.md'
        $NotesContent = [regex]::Replace((Get-Content -Raw $ReleaseNotes), '(?s)<!--.*?-->', '')
        # 剥离注释后，清掉尾部因此孤立的分隔线（---）与空行
        $NotesContent = $NotesContent.TrimEnd() -replace '(\r?\n\s*)*-{3,}\s*$', ''
        [System.IO.File]::WriteAllText($NotesPublish, $NotesContent)
        $VpkArgs += @('--releaseNotes', $NotesPublish)
    } else {
        Write-Warning "未找到 $ReleaseNotes，本次更新包不含更新说明"
    }
    & $VpkExe @VpkArgs
    if ($LASTEXITCODE -ne 0) {
        throw "vpk pack 失败（exit $LASTEXITCODE）"
    }
    Write-Host "== 更新 feed 就绪：$UpdateFeedDir ==" -ForegroundColor Green

    # ---- 6.3 ISCC 定位：PATH 兜底标准安装位置（含每用户安装） ----
    $IsccExe = $null
    $IsccCmd = Get-Command ISCC -ErrorAction SilentlyContinue
    if ($IsccCmd) {
        $IsccExe = $IsccCmd.Source
    } else {
        foreach ($p in @(
            (Join-Path $env:LOCALAPPDATA 'Programs\Inno Setup 6\ISCC.exe'),
            'C:\Program Files\Inno Setup 6\ISCC.exe',
            'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
        )) {
            if (Test-Path -LiteralPath $p) { $IsccExe = $p; break }
        }
    }
    if (-not $IsccExe) {
        throw @"
未找到 ISCC（Inno Setup 6）。本项目唯一安装入口是带许可协议页的 Inno
首装包，ISCC 缺失时中止构建（不再回退 vpk 原生 Setup.exe——它没有
许可协议页，无法履行《民法典》496 条的格式条款提示义务）。请先安装后重跑：
  winget install -e --id JRSoftware.InnoSetup
"@
    } else {
        # ---- 6.4 EULA RTF：构建期从 legal\EULA-zh.txt 生成带加粗的 RTF
        #      交 Inno 许可页渲染（许可页为 RichEdit 控件，识别到 RTF
        #      开头 {\rtf 才按富文本渲染，\b 加粗生效）。依《民法典》
        #      第 496 条，免除/减轻己方责任、加重对方责任、限制对方
        #      主要权利的格式条款（第三条使用限制、第五条免责声明）须
        #      以加粗等合理方式提示，纯 txt 无格式能力。txt 仍是唯一
        #      真值源（随包分发的裸文本形态不变），RTF 为构建中间产物
        #      不进仓库；输出为纯 ASCII（非 ASCII 全部 \u 转义）且不
        #      带 BOM——BOM 会破坏 "{\rtf" 文件头识别 ----
        function ConvertTo-RtfEscape {
            param([string]$Text)
            $sb = [System.Text.StringBuilder]::new()
            foreach ($ch in $Text.ToCharArray()) {
                if ($ch -eq '\' -or $ch -eq '{' -or $ch -eq '}') {
                    [void]$sb.Append('\').Append($ch)
                } elseif ([int]$ch -lt 128) {
                    [void]$sb.Append($ch)
                } else {
                    # \uc1 语义下 '?' 为单字符回退占位（RichEdit 读 \u 时跳过）
                    $code = [int]$ch
                    if ($code -gt 32767) { $code -= 65536 }
                    [void]$sb.Append('\u').Append($code).Append('?')
                }
            }
            $sb.ToString()
        }

        $EulaRtfPath = Join-Path $WorkDir 'EULA-zh.rtf'
        $EulaLines = ([System.IO.File]::ReadAllText((Join-Path $ProjectRoot 'legal\EULA-zh.txt')) -replace "`r`n", "`n").Trim() -split "`n"
        $EulaRtfSb = [System.Text.StringBuilder]::new()
        [void]$EulaRtfSb.Append("{\rtf1\ansi\deff0{\fonttbl{\f0\fnil\fcharset134 SimSun;}}\uc1`n")
        $InKeySection = $false
        foreach ($EulaLine in $EulaLines) {
            # 加粗范围：重要提示段 + 第三条（使用限制）+ 第五条（免责
            # 声明）全文（含各自小节），其余章节标题关闭加粗状态
            if ($EulaLine -match '^三、使用限制' -or $EulaLine -match '^五、免责声明') {
                $InKeySection = $true
            } elseif ($EulaLine -match '^[一二四六七八九]、') {
                $InKeySection = $false
            }
            if ($InKeySection -or $EulaLine.StartsWith('重要提示：')) {
                [void]$EulaRtfSb.Append('{\b ').Append((ConvertTo-RtfEscape $EulaLine)).Append("\par}`n")
            } else {
                # 注意此处 \par 后没有 }：非加粗行无开组，多余的 } 会提前
                # 闭合整个 RTF 文档组，后续内容全部不被渲染
                [void]$EulaRtfSb.Append((ConvertTo-RtfEscape $EulaLine)).Append("\par`n")
            }
        }
        [void]$EulaRtfSb.Append('}')
        [System.IO.File]::WriteAllText($EulaRtfPath, $EulaRtfSb.ToString(), [System.Text.Encoding]::ASCII)
        Write-Host "== EULA RTF 已生成（加粗重要提示 + 第三/五条全文）：$EulaRtfPath ==" -ForegroundColor Green

        # ---- 6.5 Inno 首装包：向导（磁盘空间检测 / 分区选择 / 每用户
        #      安装）包装 Velopack Setup.exe，经 --installto "{app}"
        #      --silent 静默落盘到用户所选目录 ----
        Write-Host "== Inno Setup 编译首装包（lzma2 压缩，约数分钟）==" -ForegroundColor Cyan
        & $IsccExe `
            "/DAppVersion=$Version" `
            "/DVeloSetupPath=$(Join-Path $UpdateFeedDir "$PackId-win-Setup.exe")" `
            "/DEulaRtfPath=$EulaRtfPath" `
            (Join-Path $BuildDir 'installer_velopack.iss')
        if ($LASTEXITCODE -ne 0) {
            throw "ISCC 编译失败（exit $LASTEXITCODE）"
        }

        # ---- 6.6 Inno 首装包以统一命名进入 feed：删除 vpk 原生
        #      Setup.exe（yangjinduo.E-SubDub-win-Setup.exe），把 Inno 包
        #      以 ESubDub-Setup-Win64-<版本>.exe 复制进 feed，发布资产名与本地
        #      产物统一。改名不影响更新链路：releases.win.json 只引用
        #      nupkg，vpk download（下一版生成增量）只拉 Full nupkg，
        #      均不引用 Setup.exe；assets.win.json 的 Installer 条目同步
        #      改名保持元数据一致 ----
        $InnoSetupExe = Join-Path $DistDir "ESubDub-Setup-Win64-$Version.exe"
        if (-not (Test-Path -LiteralPath $InnoSetupExe)) {
            throw "Inno 首装包未找到：$InnoSetupExe"
        }
        $VeloSetupName = "$PackId-win-Setup.exe"
        $VeloSetupPath = Join-Path $UpdateFeedDir $VeloSetupName
        if (Test-Path -LiteralPath $VeloSetupPath) {
            Remove-Item -LiteralPath $VeloSetupPath -Force
        }
        Copy-Item -LiteralPath $InnoSetupExe -Destination $UpdateFeedDir
        $AssetsJsonPath = Join-Path $UpdateFeedDir 'assets.win.json'
        if (Test-Path -LiteralPath $AssetsJsonPath) {
            $AssetsJson = Get-Content -Raw -LiteralPath $AssetsJsonPath
            $AssetsJson = $AssetsJson.Replace($VeloSetupName, "ESubDub-Setup-Win64-$Version.exe")
            [System.IO.File]::WriteAllText($AssetsJsonPath, $AssetsJson)
        }
        Write-Host "== 首装包已进入 feed（统一命名 ESubDub-Setup-Win64-$Version.exe）==" -ForegroundColor Green
    }
}

Write-Host "== 构建完成（E-SubDub v$Version）==" -ForegroundColor Green
