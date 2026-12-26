<div align="center">

# 声幕（E-SubDub）

![E-SubDub](app/resources/logo/E-SubDub.png)

## 声幕（E‑SubDub）— 声音克隆、AI 配音与视频字幕一体化工具

[English](README-EN.md) | 简体中文

</div>

> **名称由来**：中文名**声幕**——声，即声音克隆；幕，即字幕，亦合"银幕"的视频语境。英文名 E = Easy（容易，与中文"易"同音，操作简单）；SubDub = Subtitle + Dubbing（字幕 + 配音）。

- 平台：Windows / macOS
- 界面语言：简体中文 / English

## 界面预览

主窗口：

![主窗口](assets/main-window.png)

配音与字幕：

![配音与字幕](assets/dubbing-subtitles.png)

生成字幕：

![生成字幕](assets/generate-subtitles.png)

文本转语音：

![文本转语音](assets/text-to-speech.png)

在线大模型优化译文：

![在线大模型优化译文](assets/online-llm-optimize.png)

设置：

![设置](assets/settings.png)

## 应用场景

- **短剧出海与多语种译制**：批量导入剧集，通过原说话人音色克隆，自动完成多语种配音与双语字幕，助力短剧出海；也可将喜爱的电视剧译成正在学习的外语，让追剧变成外语学习素材。
- **有声书批量制作**：提供一段参考音频即可克隆音色，将文本批量合成为有声书音频，并按每句实际时长同步生成 SRT。
- **音视频字幕生成**：自动识别音视频中的人声，生成带时间轴的分句 SRT 字幕，省去手动听打。

### 生成效果演示

- [演示视频1](https://www.bilibili.com/video/BV19ea76RE1A/?spm_id_from=333.1387.homepage.video_card.click\&vd_source=de34c79a1e39f39a29a1f3ea3b98cad7)
- [演示视频2](https://www.bilibili.com/video/BV1t1a767ECH/?spm_id_from=333.1387.homepage.video_card.click\&vd_source=de34c79a1e39f39a29a1f3ea3b98cad7)

## 功能特性

- **三类任务入口**：任务列表顶部提供三个独立入口——**＋配音与字幕**（完整流程）、**＋生成字幕**（仅到译文审核）、**＋文本转语音**（纯 TTS）。
- **配音与字幕**：导入视频，选择源语言与目标语言，自动完成从音频提取到成品封装的完整流程。
- **文本转语音（纯 TTS）**：输入或拖入 TXT 文本，选择参考音频克隆音色，逐句合成语音；参考音频可先做人声分离（Demucs 去背景杂音，结果缓存于参考同目录，相同参考不重复分离，默认开启），支持文本语言自动识别（langid）、语速 0.5–2.0 倍、逐句情绪定制、输出 WAV / MP3 / M4A / FLAC，并可按每句实际时长同步生成 SRT 字幕。合成后进入语音复核：试听 / 连续试听、删除句子、点击情绪列直接更换情绪并即时重生成。
- **说话人识别转写**：基于 MOSS-Transcribe-Diarize，自动区分说话人并生成带时间轴的分句文本。
- **针对中文特别优化的翻译**：
  - 使用 Index-Translate-2B 模型翻译字幕；
  - 中文源语言额外启用 Index-Homura-2B 时长修正——按原语言每个句子的时长生成时长接近的译文，让配音与原片口型节奏对齐。
- **声音克隆配音**：基于 IndexTTS-2.5，从原片人声自动挑选参考音色，按说话人克隆音色合成配音，并支持时长伸缩对齐。
- **人工复核，或跳过复核批量执行**：
  - 文本审核：校对 ASR 转写结果；
  - 译文复核：修改翻译结果（自动同步回 SRT 字幕）；
  - 配音复核：逐句试听、修改译文并重新生成配音；批量重生成时可点击「停止生成」立即中止当前推理并清空未开始队列（下次重生成会自动重新加载 TTS 模型），重生成期间的连续试听会跳过正在重生成或文件缺失的句子；
  - 语音复核（文本转语音）：试听 / 连续试听、删除句子、点击情绪列更换情绪并即时重生成；
  - 也可跳过全部人工审核，执行批量任务。
- **在线大模型优化译文**：译文复核与配音复核窗口内置「在线大模型优化提示词」面板，可填写音视频介绍与优化要求，一键复制介绍、提示词及当前逐句翻译 JSON，粘贴给任意在线大模型优化；将回复（含修改说明和 JSON，或仅 JSON）粘贴回来并点击「应用并刷新」，即可按序号 / 时间轴自动匹配回填译文，支持逐句撤销；配音复核中还可勾选「应用后自动重新生成译文有变化的句子」。纯剪贴板交互，无需配置 API Key。
- **任务队列与断点续跑**：每个任务的工作目录以 manifest.json 记录各阶段状态；任务列表持久化（重启自动恢复），主窗口"继续"按钮一键把已中断 / 失败 / 已取消的任务重新入列，"停止"按钮中止整个队列（不影响任务窗口内"停止"仅停当前任务、队列继续的语义）。
- **任务日志（可选）**：设置中可勾选「保存任务日志」（默认关闭，仅对之后开始的任务生效，运行中切换不影响当前任务）。开启后，每个实际开始的任务在工作夹根目录的 `LOG/` 下新建一份独立日志（`LOG/<日期-时间>.log`，同秒重名自动顺延），记录任务窗口日志、设备与环境诊断、回退 CPU 的完整 traceback、推理子进程与 llama-server 的 stderr 诊断等，便于排查问题；日志不自动清理，工作夹临时文件清理不会触碰 `LOG/`。任务相关模块日志无论开关是否开启都不会写入启动日志 `startup*.log`（关闭时仅在任务窗口界面正常显示）。
- **流程结果查看**：点击任务窗口中已完成的流程卡片，即可打开该阶段的结果查看窗口——分段表格试听、逐句合成结果、成品封装预览（原视频 / 配音视频对照播放 + 双语字幕面板）等，并支持从该流程一键重跑。
- **双语字幕**：生成源语言 + 目标语言双语 SRT 字幕文件；预览面板中每条字幕左侧显示起止时间，并随播放进度自动高亮滚动。
- **资源自动管理**：模型经魔搭社区（ModelScope）自动下载；ML 推理环境（安装包形态为 `.venv-ml`）、TTS 虚拟环境（`.venv-tts`）与 llama.cpp 推理服务可一键搭建；启动时自动检测 CUDA / MPS / CPU 推理设备，并按实际 GPU 能力自动选择推理精度——CUDA 算力 ≥ 8.0 使用 bf16，7.x（如 GTX 1660）使用 fp16，其余显卡及 CPU / MPS 使用 fp32；TTS 以 fp16 加载失败（非显存不足）时自动回退 fp32。

## 快速开始

### 环境要求

- Python 3.13
- NVIDIA GPU（可选，CUDA 加速；无 GPU 时自动回退 CPU，速度较慢）
- 磁盘空间：约 16 GB

### 安装与启动

```bash
# 1. 创建虚拟环境并安装依赖（Windows PowerShell 示例；cmd 用户激活改用 venv\Scripts\activate.bat）
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 若 Activate.ps1 报"禁止运行脚本"（执行策略限制），先执行一次再重新激活：
# Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser

# 注意：torch 2.14 无配套 torchaudio，项目根目录的 torchaudio/ 垫片包
# 用于替代，切勿 pip install torchaudio

# 2. 启动
python app/main.py
```

> **注意**：整个应用始终在主虚拟环境（`venv/`）中启动运行；
> `.venv-tts/` 与 `.venv-ml/`（安装包形态的 ML 推理环境）仅由对应 worker 子进程自动调用，**不要**用它们启动 `app/main.py`。

> **目录布局（开发态）**：`models/`、`tools/`、`third_party/`、`.venv-tts/`、`.venv-ml/` 等大体积数据目录位于**项目根的上一级**（与 `E-SubDub/` 源码目录同级），镜像安装版的 [Velopack](https://velopack.io/) 布局（安装根下，数据与 `current/` 程序目录平级，跨自动更新保留）。首次启动自动创建。
>
> **从旧版本升级的开发者**：请把上述目录（`output/` 可选）从项目根手动搬移到上一级；`.venv-*` 搬移后如内部绝对路径失效，在设置窗口删除并一键重建即可（软件支持自动重建）。`app/`、`libs/`、`torchaudio/`、`venv/`、`build/`、`test/` 属于程序自身或开发文件，**不搬移**。

首次启动后：

1. 在主界面右上角 **设置** 中下载所需模型（ASR / 翻译 / 人声分离 / 配音）；
2. 在设置窗口 **运行环境** 行搭建 TTS 虚拟环境（.venv-tts）与 LLAMA 推理服务（llama.cpp）——源码运行时 ML 推理（人声分离 / 语音识别）直接复用主虚拟环境，仅安装包形态会自动搭建独立的 ML 推理环境（.venv-ml）。检测到 NVIDIA 显卡时，运行环境行会提示将显卡驱动保持为支持 CUDA 的最新版本；
3. 点击任务列表顶部的任务按钮创建任务：
   - **＋ 配音与字幕**：导入视频，配置源/目标语言，执行完整流程；
   - **＋ 生成字幕**：同上，但只产出字幕（无配音阶段；人声分离默认执行、可关闭）；
   - **＋ 文本转语音**：输入 TXT 文本 + 参考音频，克隆音色合成语音。

> **旧版本升级提示**：若旧版本已部署过 TTS 环境，更新后请在设置 → 运行环境重新点击一次「一键部署」以补齐 IndexTTS 源码的精度适配补丁（已存在的 `.venv-tts`、源码与依赖会自动跳过，只给 `infer_v2_5.py` 打补丁并重跑导入冒烟校验，不会重装环境）。

### 使用流程

```
导入视频 → 创建任务（配音与字幕 / 生成字幕）→（可选）人工复核 → 成品输出
输入文本 + 参考音频 → 创建任务（文本转语音）→ 成品输出
```

任务队列支持批量执行；任务列表自动持久化，重启后可恢复。中途取消或失败的任务，可在主窗口点击"继续"一键重新入列（也可重新导入同路径文件断点续跑）。

## 构建安装包（Windows）

打包前的准备（构建机，一次性）：

1. Python 3.13 构建虚拟环境（Nuitka 必须钉 4.2.2：4.3 在 PySide6 6.9.3 冻结态触发确定性崩溃，详见 `build\build_windows.ps1` 头部注释）：

```bash
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r build\requirements-freeze.txt nuitka==4.2.2
```

2. .NET SDK + vpk（[Velopack](https://velopack.io/) 打包 CLI，增量更新包与 GitHub Releases 自动更新依赖它）。推荐直接走**云端打包**（推 tag 由 GitHub Actions 在 runner 上安装钉定版本 `vpk 1.3.39-g8d2844f`，不影响本机）；本地完整打包复用本机已安装的 vpk（中文 Windows 下旧版 1.2.0 也可用），脚本启动时会先打印「打包方式提示」写明检测到的 vpk 版本并建议云端打包。vpk 是 dotnet 用户级全局工具（`%USERPROFILE%\.dotnet\tools`，本机所有项目共用一份），若其它项目依赖旧版 vpk，**不要**为本地打包执行 `-g` 升级（会覆盖全局 vpk 影响其它项目）。全新机器如需安装（`1.3.39-g8d2844f` 含非 ASCII 路径增量修复：1.2.158~1.2.161 在英文 locale 的 Windows 上会把 `--packTitle`「声幕」产生的 `声幕_ExecutionStub.exe` 交给 bundled zstd.exe 并因 ANSI 代码页变成 `??`，velopack#1105 / PR #1113）：

```bash
winget install Microsoft.DotNet.SDK.8
dotnet tool install -g vpk --version 1.3.39-g8d2844f
```

3. （可选）Inno Setup 6——缺失时跳过 Inno 首装包步骤（更新 feed 保留 vpk 原生 Setup.exe）；ISCC 从 PATH 与标准安装位置自动探测：

```bash
winget install -e --id JRSoftware.InnoSetup
```

4. C 编译器：优先 MSVC（VS Build Tools 的 VCTools）；缺失时 Nuitka 经 `--assume-yes-for-downloads` 自动下载 MinGW64，二选一即可。
5. 便携 CPython（[python-build-standalone](https://github.com/astral-sh/python-build-standalone)，随安装包分发给最终用户，部署期 `.venv-ml` / `.venv-tts` 以它为基础解释器）：手动下载 [cpython-3.13.5+20250723-x86\_64-pc-windows-msvc-install\_only\_stripped.tar.gz](https://github.com/astral-sh/python-build-standalone/releases/download/20250723/cpython-3.13.5+20250723-x86_64-pc-windows-msvc-install_only_stripped.tar.gz)，用 Win10+ 自带 tar 解压到 `build\runtime\`：

```bash
tar -xzf cpython-3.13.5+20250723-x86_64-pc-windows-msvc-install_only_stripped.tar.gz -C build\runtime
```

解压后应位于 `build\runtime\python\python.exe`。它是标准便携发行版，对任何 x64 Windows 机器通用，从其他机器拷贝亦可。

打包方法（在项目根、已激活构建 venv 的终端中）：

```powershell
.\build\build_windows.ps1                # 完整构建（onedir + Velopack 更新 feed + Inno 首装包）
.\build\build_windows.ps1 -SkipInstaller # 只产裸 onedir（跳过 vpk pack 与 Inno 全部步骤，本地冻结态测试用）
```

产物（版本号的唯一真值源是 `app/core/config.py` 的 `APP_VERSION`，脚本自动从该文件解析）：

| 产物                                  | 说明                                                                                                                                                                  |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `build\dist\ESubDub\`               | onedir 发行目录                                                                                                                                                         |
| `build\dist\update-feed\`           | Velopack 更新 feed：`releases.win.json` + 全量/增量 nupkg + `ESubDub-Setup-Win64-<版本>.exe`（feed 内首装入口：Inno 向导包以统一命名取代 vpk 原生 `yangjinduo.E-SubDub-win-Setup.exe`，发布资产名与本地构建产物一致） |
| `build\dist\ESubDub-Setup-Win64-<版本>.exe` | Inno 首装包：向导式包装 Velopack Setup.exe（磁盘空间检测 / 分区选择 / 每用户安装），经 `--installto` 静默落盘到用户所选目录                                                                                |

### 发版流程（每次出新版本）

发版前检查以下文件（版本相关内容的全部落点）：

| 文件                       | 修改内容                                                                                                                               |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| `app\core\config.py`     | `APP_VERSION` 改为新版本号（如 `"0.1.1"`），全链路唯一真值源                                                                                         |
| `build\release-notes.md` | **整文件重写**为当版更新说明（勿追加旧版内容：vpk 把整个文件内嵌进更新包，客户端「检查更新」弹窗与 GitHub Release 正文原样展示）；本地备注用 HTML 注释 `<!-- -->` 包裹，构建时自动剔除、不随包发布             |
| `legal\` 协议文件            | 仅当协议内容**实质变更**（非错字修正）时修改：更新文件首行版本号，并在 `release-notes.md` 里提一句"已更新用户协议/免责声明"让更新弹窗露出。协议文件须保持 **UTF-8 带 BOM**（Inno 许可页依赖），改完勿另存为 ANSI |

**方式一：云端发布（推荐）** —— 修改 commit 并 push 后打 tag，触发 `.github/workflows/release.yml` 自动完成构建与发布：

```bash
git tag v0.1.1
git push origin v0.1.1
```

CI 校验 tag 与 `APP_VERSION` 一致（不一致直接失败）、`vpk download github` 拉取上一版生成增量包、构建后 `vpk upload github --publish` 发布 Release。注意 `release-notes.md` 必须**先提交再打 tag**（CI 只能读到已 push 的内容）。

若 CI 构建失败：修复、commit、push 之后，删除旧 tag 重新打（tag 必须指向包含修复的新提交）。**注意：删除 tag 不会删除 GitHub 上已生成的 Release**——若上次运行已发布出 v0.1.1 Release（哪怕后续步骤失败），重跑前必须先在 GitHub 网页 Releases 页面把它删掉（连同资产文件），否则 `vpk upload` 会报 "There is already an existing release tagged 'v0.1.1'" 拒绝覆盖。
例如：

```bash
git tag -d v0.1.1                 # 删除本地 tag
git push origin :refs/tags/v0.1.1 # 删除远端 tag（触发不了任何构建）
git tag v0.1.1                    # 在当前已含修复的提交上重新打
git push origin v0.1.1            # 重新触发 CI
```

**方式二：本地构建发布** —— 项目根、已激活构建 venv 的终端：

```powershell
# 1.（可选）拉取上一版到 feed 目录，供 vpk pack 生成增量包
vpk download github --repoUrl https://github.com/yangjinduo/E-SubDub --outputDir build\dist\update-feed

# 2. 完整构建
.\build\build_windows.ps1

# 3. 发布到 GitHub Release（token 需有写权限，经 --token 传入——
#    vpk 不读 GITHUB_TOKEN 环境变量；或改用手动网页上传）
$token = '<你的 GitHub Token>'
vpk upload github --repoUrl https://github.com/yangjinduo/E-SubDub --publish --tag v0.1.1 --outputDir build\dist\update-feed --token $token
```

手动网页上传时，把 `build\dist\update-feed\` 内**全部文件**（`releases.win.json` + 全量/增量 nupkg + `ESubDub-Setup-Win64-<版本>.exe`）上传到对应 tag 的 Release，覆盖同名旧文件。

GitHub Token 获取（仅方式二的命令行上传需要，网页上传和云端发布都不需要）：打开 <https://github.com/settings/personal-access-tokens/new> 生成 Fine-grained token——Repository access 只选 `E-SubDub` 仓库，Permissions 里给 **Contents: Read and write**；生成后复制 `github_pat_` 开头的串，发布时贴进上面的 `$token` 变量。个人 token 只在运行命令时临时使用，**切勿写进任何文件提交到仓库**（不慎泄露立即回该页面撤销）。token **不是一次性的**：有效期内（生成时可选，默认 30 天，也可选更长或自定义日期）可反复用于多次发布，到期后重新生成一个即可；发版频率低的话，建议每次现用现生成短有效期 token。

发布后，已安装用户启动时后台自动检查（或设置窗口手动「检查更新」）即可增量升级。安装版布局：安装根下 `current\`（程序，随更新整体替换）与 `Update.exe`（更新器），`models\` 等数据目录与 `current\` 平级、跨更新保留。

## 流水线阶段

每个任务在用户设置的输出目录下按流程顺序分阶段落盘（首次创建任务时选择并记忆，可在任务设置面板修改）：

| #  | 阶段   | 目录        | 说明                                                       |
| -- | ---- | --------- | -------------------------------------------------------- |
| 01 | 音频提取 | `01_音频提取` | FFmpeg 提取完整音轨                                            |
| 02 | 人声分离 | `02_人声分离` | Demucs 分离人声 / 伴奏                                         |
| 03 | 语音识别 | `03_语音识别` | 说话人分离 + 分句转写                                             |
| 04 | 文本审核 | `04_文本审核` | 人工校对转写文本（可跳过）                                            |
| 05 | 翻译   | `05_翻译`   | Index-Translate-2B 翻译（中文源启用 Homura 时长修正）                 |
| 06 | 译文审核 | `06_译文审核` | 人工修改译文（可跳过）                                              |
| 07 | 配音生成 | `07_配音生成` | 参考音色挑选 + IndexTTS-2.5 声音克隆合成                             |
| 08 | 配音复核 | `08_配音复核` | 逐句试听 / 重生成（可跳过）                                          |
| 09 | 混音   | `09_混音`   | 配音与背景音混合                                                 |
| 10 | 封装输出 | `10_封装输出` | 成品归档：MKV 封装（音轨名 `AI dubbing {语言}`）+ 双语 SRT；纯字幕任务为 SRT 副本 |

**生成字幕**任务默认执行 01 / 02 / 03 / 04 / 05 / 06 / 10 阶段（"人声分离"开关默认开启：ASR 识别分离出的纯人声，背景音较大时准确率更高；取消勾选则跳过 02，直接用提取音轨识别。开关切换后 ASR 及下游阶段失效重跑）；成品 SRT 归档至 `10_封装输出`。

**文本转语音**任务使用独立的四阶段流程（同名工作目录）：

| #  | 阶段   | 目录        | 说明                                                  |
| -- | ---- | --------- | --------------------------------------------------- |
| 01 | 文本处理 | `01_文本处理` | 文本分句、语言检测（langid）、参考音频可选人声分离（Demucs，结果缓存于参考同目录）、编辑（情绪）结果落盘 |
| 02 | 语音合成 | `02_语音合成` | IndexTTS-2.5 按参考音频克隆音色逐句合成（含语速与情绪向量）                |
| 03 | 语音复核 | `03_语音复核` | 试听 / 连续试听、删除句子、点击情绪列更换情绪并即时重生成（可跳过）                 |
| 04 | 封装输出 | `04_封装输出` | 拼接句间静音，按任务名直写 WAV / MP3 / M4A / FLAC 成品，按实际时长生成 SRT |

## 代码架构

```
app/
├── main.py                  # 应用入口：启动日志兜底、VC++ 运行库启动同步、QApplication、全局样式、窗口图标
├── core/                    # 核心逻辑（与 UI 无关）
│   ├── config.py            # 全局配置：应用名 / 版本 / 目录路径（开发态、Velopack 安装态）/ LOGO
│   ├── i18n.py              # 轻量双语字典 + tr() + 全局设置（语言 / 主题等）持久化
│   ├── hardware.py          # 推理设备检测（CUDA / MPS / CPU）+ NVIDIA 显卡检测
│   ├── ffmpeg.py            # 内置 FFmpeg 路径定位（按平台）
│   ├── segment.py           # 分段数据结构（句子 / 说话人 / 时间轴）
│   ├── workspace.py         # 工作目录管理：阶段状态 manifest、断点续跑
│   ├── runner.py            # 流水线引擎：按阶段调度、跳过已完成、失效下游、人工审核暂停点
│   ├── tts_runner.py        # 文本转语音流水线引擎（分句 → 合成 → 语音复核 → 封装输出）
│   ├── langid_util.py       # 文本语言自动识别（langid，缺失时优雅降级）
│   ├── ai_prompt.py         # 在线大模型优化译文：解析回复 JSON + 按序号 / 时间轴匹配回填
│   ├── task_store.py        # 任务列表持久化：tasks.json 原子写 / 启动恢复
│   ├── task_manager.py      # 任务队列：串行调度、线程生命周期、任务窗口管理
│   ├── task_log.py          # 任务日志分流：按任务写入工作夹 LOG/，任务相关 logger 不写启动日志
│   ├── sleep_guard.py       # 系统休眠守卫：任务 / 下载 / 环境搭建期间阻止系统休眠
│   ├── updater.py           # 应用内自动更新：Velopack + GitHub Releases / 镜像 / 本地目录源
│   ├── updater_net.py       # 更新传输层：requests 拉取 feed / nupkg（走系统代理、超时、取消、校验）
│   └── vc_runtime.py        # 随包 VC++ 运行库同步：只升不降，同步三件套到 tools/llama.cpp
├── pipeline/                # 流水线各阶段实现
│   ├── audio_extract.py     # 01 音频提取
│   ├── separate.py          # 02 人声分离（Demucs）
│   ├── ref_separate.py      # 参考音频人声分离（TTS 任务/更换参考；双后缀缓存，跨语言互认）
│   ├── asr.py               # 03 语音识别（MOSS-Transcribe-Diarize + VAD 切块）
│   ├── ml_client.py         # ML 推理引擎：demucs / ASR worker 子进程管理
│   ├── ml_worker.py         # ML 子进程工作端（冻结态运行于 .venv-ml；按 GPU 能力选择精度）
│   ├── translate.py         # 05 翻译（含 Homura 时长修正二遍）
│   ├── subtitle.py          # SRT 字幕生成（内部阶段）
│   ├── voice_pick.py        # 07 参考音色挑选与逐句切片
│   ├── tts.py               # 07 配音合成（IndexTTS-2.5，独立 venv 子进程）
│   ├── tts_worker.py        # TTS 子进程工作端（按 GPU 能力选 bf16 / fp16 / fp32，fp16 加载失败回退 fp32）
│   ├── mix.py               # 09 混音
│   ├── mux.py               # 10 MKV 封装
│   ├── llm_engine.py        # llama.cpp llama-server 进程管理（翻译推理服务）
│   └── base.py              # 阶段公共基类 / 工具
├── resources/               # 资源管理
│   ├── model.py             # 资源注册（含声音克隆辅助模型三件套）/ 状态检测 / 删除
│   ├── downloader.py        # 模型下载器：纯 HTTP 直连魔搭 / hf-mirror，断点续传、多级兜底
│   ├── env_setup.py         # 运行环境搭建（.venv-ml、.venv-tts、llama.cpp 下载；IndexTTS 源码补丁含精度适配）
│   ├── deploy_log.py        # 部署日志：环境搭建 / 模型下载全过程记录（deploy日期.log）
│   ├── icons/               # 界面 SVG 图标（随主题着色）
│   └── logo/                # 应用 LOGO（.ico / .icns / .png）
└── ui/                      # PySide6 界面
    ├── main_window.py       # 主窗口：资源状态栏 + 任务列表 + 启动后台探测 + 系统监视 + 页脚
    ├── style.py             # 浅色 / 深色双主题（QSS + 显式 QPalette）
    ├── updater_flow.py      # 自动更新 UI 编排：后台检查 / 下载、确认与进度弹窗、重启安装
    ├── widgets/             # 可复用组件
    │   ├── resource_bar.py  # 资源状态栏（运行环境卡 + 资源卡片 + 设置按钮）
    │   ├── task_list.py     # 任务列表（状态 / 进度 / 继续与停止队列 / 右键菜单）
    │   ├── import_area.py   # 媒体文件导入区（拖拽 / 多选）
    │   ├── task_settings.py # 任务设置面板（媒体任务 / TTS 任务）
    │   ├── pipeline_panel.py # 流程步骤链 + 总进度 + 日志
    │   ├── segments_table.py # 分段表格 + 试听（文本审核与结果查看共用）
    │   ├── ai_prompt_panel.py # 在线大模型优化提示词面板（翻译 / 配音复核共用）
    │   ├── audio_player.py  # 音频试听条（QtMultimedia，缺失时回退 winsound）
    │   ├── subtitle_panel.py # 字幕面板（时间 + 字幕，随播放高亮）
    │   ├── system_monitor.py # 系统监视栏（CPU / 内存 / GPU 折线图）
    │   └── footer_bar.py    # 底部页脚（合规提示 / 反馈邮箱 / GitHub / 开源声明）
    └── dialogs/             # 窗口与对话框
        ├── task_dialog.py   # 三类任务窗口（配音与字幕 / 生成字幕 / 文本转语音）
        ├── resource_dialog.py # 统一设置窗口（语言 / 主题 / 运行环境 / 资源管理 / 更新 / 任务日志 / 防休眠）
        ├── asr_review_dialog.py # 文本审核（ASR 校对）
        ├── translation_review_dialog.py # 译文复核（含在线大模型优化面板）
        ├── tts_review_dialog.py # 配音复核（含在线大模型优化面板）
        ├── tts_voice_review_dialog.py # 文本转语音语音复核
        ├── voice_manage_dialog.py # 说话人音色管理
        ├── tts_edit_dialog.py # TTS 分句 / 情绪编辑
        ├── record_ref_dialog.py # 录制参考音频
        ├── stage_viewers.py # 流程结果查看窗口（各阶段定制 + 单阶段重跑）
        └── open_source_dialog.py # 开源软件声明窗口
```

**关键设计**：

- **阶段化落盘 + manifest 断点续跑**：每阶段产物固定子夹 + 完成标记，重复执行同文件任务时跳过已完成阶段；人工修改内容后由 runner 显式失效下游阶段。
- **任务列表持久化**：tasks.json 以原子写保存于用户配置目录（Windows `%LOCALAPPDATA%\ESubDub\`、macOS `~/Library/Application Support/ESubDub/`），任务列表与全局设置（界面语言、主题、任务日志、防休眠、更新加速镜像、声音克隆授权等）共用这一个文件；启动时恢复任务列表，上次运行中 / 排队中的任务标记为"已中断"，等待手动继续。工作夹内 manifest.json 记录阶段状态（断点复用的依据），与队列快照职责分离。
- **推理环境隔离（双虚拟环境）**：IndexTTS-2.5 与 MOSS-Transcribe-Diarize 所依赖的 transformers 版本（4.x / 5.x）不兼容，不能合用一个环境：TTS 运行于独立 `.venv-tts` 子进程（经 `tts_worker` 通信，torch / numpy 经 .pth 共享主环境或 `.venv-ml`）；安装包形态主程序无 Python 运行时，ML 推理（人声分离 / 语音识别）另建 `.venv-ml` 子进程运行（源码运行直接复用主环境）。TTS 模型跨「生成 / 复核」两阶段复用，复核结束统一释放。
- **推理精度自适应与回退**：TTS / ASR / demucs worker 按实际设备能力选择精度档位——CUDA 算力 ≥ 8.0 用 bf16，7.x（如 GTX 1660）用 fp16，其余及 CPU / MPS 用 fp32；TTS 以 fp16 加载因非显存不足失败时自动回退 fp32 重试。IndexTTS `infer_v2_5.py` 的精度分档补丁由一键部署幂等写入（`tts_runtime_ready` 校验「ESubDub 精度适配」标记，缺失即判未就绪并触发重新部署补齐）。
- **任务日志按任务分流**：开启「保存任务日志」后，任务实际开始时在工作夹 `LOG/` 下创建独立日志；任务相关模块 logger 与任务窗口日志（含 runner 进度消息、`log_emitted` 与进度回调）经 `app/core/task_log.py` 写入该文件，不再重复写启动日志。任务相关 logger 无论开关是否开启都禁止写入 `startup*.log`（关闭时仅在界面显示），全局 logger（i18n、更新、部署日志 `esubdub.deploy` 等）仍只写启动 / 部署日志。
- **LLM 推理外置**：翻译经 llama.cpp 的 llama-server（HTTP）推理，取消任务时立即终止服务进程。
- **在线大模型优化译文（可选）**：译文复核 / 配音复核内置剪贴板式提示词面板，不配置 API Key、不发起网络请求；大模型回复的解析与回填由 `app/core/ai_prompt.py` 完成（匹配优先级：id → 起止时间 → 数量一致时按数组顺序兜底），支持逐句撤销，配音复核可勾选自动重新生成译文有变化的句子。
- **应用内自动更新**：Velopack 全量 / 增量更新 + GitHub Releases（官方 / 镜像互备）；自建 `requests` 传输层走系统代理、带连接 / 读超时与看门狗，增量优先、失败回退全量，非 Velopack 安装环境优雅降级。
- **随包 VC++ 运行库保障**：构建时将 `build/vcredist/x64` 中的 14.52 x64 运行库组装到程序根目录、`runtime/python` 与 `numpy.libs` 并审计版本；启动与部署阶段把三件套同步到 `tools/llama.cpp`（只升不降、永不抛异常），避免旧系统 `MSVCP140.dll` 导致 llama-server 崩溃。
- **系统休眠守卫**：任务、模型下载或环境搭建进行期间阻止系统休眠（Windows `SetThreadExecutionState` / macOS `caffeinate`），活动结束自动解除，可在设置窗口关闭。
- **线程安全退出**：任务线程退出确认后才释放引用，避免 QThread 提前析构导致的崩溃。

## 模型清单

| 功能        | 模型                          | 来源（魔搭社区）                           |
| --------- | --------------------------- | ---------------------------------- |
| 人声分离      | Demucs（htdemucs）            | DiffSynth-Studio/Demucs-Repackage  |
| 语音识别      | MOSS-Transcribe-Diarize     | openmoss/MOSS-Transcribe-Diarize   |
| 字幕翻译      | Index-Translate-2B          | —                                  |
| 时长修正（中文源） | Index-Homura-2B（Q8\_0 GGUF） | Abu-Dju/Index-Homura-2B-Q8\_0-GGUF |
| 配音合成      | IndexTTS-2.5                | IndexTeam/IndexTTS-2.5             |

## 文件夹分类

大体积数据目录（`..\tools\`、`..\third_party\`、`..\.venv-tts\`、`..\.venv-ml\`、`..\models\`）在开发态位于**项目根的上一级**（`..\` 相对项目根，镜像安装版的 Velopack 布局，见「快速开始」）；安装版则位于安装根、与 `current\` 程序目录平级。

| 分类    | 目录                                                 | 说明                                                                 |
| ----- | -------------------------------------------------- | ------------------------------------------------------------------ |
| 运行必须  | `app/`                                             | 全部源代码                                                              |
| 运行必须  | `libs/`                                            | 内置 FFmpeg（windows/ffmpeg.exe、macos/Arm + Intel）                    |
| 运行必须  | `..\tools\llama.cpp\`                              | llama-server 推理服务 + CUDA DLL（可软件自动下载）                              |
| 运行必须  | `..\third_party\index-tts/`                        | IndexTTS 引擎源码                                                      |
| 运行必须  | `torchaudio/`                                      | torch 2.14 配套垫片包（demucs 依赖，勿 pip 安装覆盖）                             |
| 运行必须  | `..\.venv-tts/`                                    | TTS 专用虚拟环境（可软件自动重建）                                                |
| 运行必须  | `..\.venv-ml/`                                     | ML 推理虚拟环境（安装包形态使用，可软件自动重建）                                         |
| 运行必须  | `..\models/`                                       | 五个模型（可软件自动下载，已 gitignore）                                          |
| 运行时生成 | 输出目录                                               | 任务工作目录与成品（用户设置并持久化记忆，gitignore）                                    |
| 开发用   | `build\build_windows.ps1`                          | Windows 一键构建脚本（Nuitka 冻结 + vpk pack + Inno 首装包，见「构建安装包」）           |
| 开发用   | `build\installer_velopack.iss`                     | Inno 首装包配置（向导包装 Velopack Setup.exe：空间检查 / 分区选择 + --installto 静默落盘） |
| 开发用   | `build\requirements-freeze.txt`                    | 冻结构建最小依赖清单（不含推理大件）                                                 |
| 开发用   | `build\runtime\`                                   | 便携 CPython 暂存（手动下载解压，随安装包分发）                                       |
| 开发用   | `build\vcredist\x64\`                              | 随包固化的 Visual C++ 14.52.37025.0 x64 运行库（5 个 DLL，构建时组装并审计）         |
| 开发用   | `build\dist\`、`build\work\`                        | 构建产物（含 update-feed 更新 feed）与 Nuitka 中间目录（gitignore）                |
| 开发用   | `venv/`                                            | 主开发虚拟环境                                                            |
| 开发用   | `requirements.txt`、`.gitignore`                    | 依赖清单 / Git 忽略配置                                                    |
| 开发用   | `legal\`                                           | 用户协议（EULA）与免责声明中英文版（安装向导许可页引用，随包分发）                                |
| 测试    | `test/`                                            | e2e 冒烟、TTS 探针脚本 + 测试视频（gitignore）                                  |

## 声音克隆使用声明

本软件的声音克隆功能（视频配音与文本转语音）仅限在您拥有原音频声音合法使用权利的前提下使用，生成的配音与语音仅可用于合法用途。首次使用时软件将弹出授权确认。

完整法律文件见 [legal/](legal/) 目录：[最终用户许可协议（EULA，中文）](legal/EULA-zh.txt)、[使用声明与免责声明（中文）](legal/DISCLAIMER-zh.txt)（英文版见 [legal/EULA-en.txt](legal/EULA-en.txt)、[legal/DISCLAIMER-en.txt](legal/DISCLAIMER-en.txt)；安装包向导许可页与安装目录随附同一版本）。

> **IndexTTS-2.5 模型协议声明**：本软件集成了 IndexTTS-2.5（bilibili indextts2，受《bilibili 模型使用许可协议》约束，全文见 [THIRD-PARTY-NOTICES-CN.html](THIRD-PARTY-NOTICES-CN.html) 附录）。依该协议第 4.1a 条：本软件对原模型所作的任何改动均与原模型权利人 bilibili 无关，原权利人不对本软件及其衍生品进行背书、保证或担保，亦不对其承担任何责任。

## 特别感谢

本项目基于诸多优秀的开源模型、工具与框架开发完成，在此向所有开源开发者与社区致以诚挚的感谢！

### 开源模型致谢

- **[Demucs（htdemucs）](https://github.com/adefossez/demucs)**：感谢 Meta 及社区维护者开源的高精度人声分离模型，为本项目音频人声、伴奏分离核心能力提供支撑。
- **[MOSS-Transcribe-Diarize](https://github.com/OpenMOSS/MOSS-Transcribe-Diarize)**：感谢 openmoss 团队开源的带说话人区分的语音识别模型，实现精准的音频转写与分句识别。
- **Index 系列模型**：感谢 IndexTeam、Abu-Dju 等开发者开源的 [Index-Translate-2B](https://github.com/bilibili/Index-Translate)、[Index-Homura-2B](https://modelscope.cn/models/Abu-Dju/Index-Homura-2B-Q8_0-GGUF)、[IndexTTS-2.5](https://github.com/IndexTeam/IndexTTS) 模型，为本项目字幕智能翻译、中文时长适配、高质量声音克隆配音提供核心技术支持。

### 开源工具与引擎致谢

- **[llama.cpp](https://github.com/ggml-org/llama.cpp)**：感谢 llama.cpp 开源项目，提供轻量化、高性能的本地大模型推理服务，支撑翻译模型本地高效推理。
- **[FFmpeg](https://github.com/FFmpeg/FFmpeg)**：感谢 FFmpeg 开源多媒体框架，为项目提供音频提取、视频封装、音视频混音等全流程多媒体处理能力。
- **[Velopack](https://github.com/velopack/veloppack)**：感谢 Velopack 开源的安装与自动更新框架（MIT），为 Windows 安装包制作、增量更新与 GitHub Releases 自动更新提供核心支撑。

### 开发框架与社区致谢

- **[PySide6](https://wiki.qt.io/Qt_for_Python)**：感谢 PySide6 开源 GUI 框架，支撑本项目跨平台桌面客户端界面开发。
- **[PyTorch](https://github.com/pytorch/pytorch) / [Torchaudio](https://github.com/pytorch/audio)**：感谢 PyTorch 深度学习框架及 Torchaudio 音频处理工具库，为模型推理、音频预处理提供基础算力与技术支撑。
- **[魔搭社区（ModelScope）](https://github.com/modelscope/modelscope)**：感谢魔搭社区提供的模型托管、下载加速服务，为用户提供便捷的模型自动部署能力。
- **[langid](https://github.com/saffsd/langid)**：感谢 langid 开源文本语言检测工具，实现多语言文本自动识别适配。

同时感谢所有开源社区的开发者、贡献者，正是开源生态的蓬勃发展，让本项目的落地实现成为可能。

### 开源软件声明

本项目使用、随包分发或运行期部署的全部开源软件、模型及其许可证，统一收录于 [THIRD-PARTY-NOTICES-CN.html](THIRD-PARTY-NOTICES-CN.html)（英文版：[THIRD-PARTY-NOTICES-EN.html](THIRD-PARTY-NOTICES-EN.html)；随安装包分发，应用内页脚「开源声明」入口按界面语言展示对应版本）。该声明用于履行 Apache-2.0 / MIT 等许可证的随附义务，并注明 PySide6（LGPLv3）对应源码的获取方式。依赖版本升级时请同步更新该文件：主程序冻结清单见 `build\requirements-freeze.txt`，子环境清单见 `app\resources\env_setup.py`。

## 待完善功能

- **音色与情绪参考分离**：当前音色克隆与情绪参考共用同一参考音频；IndexTTS-2.5 本身支持音色与情绪分别指定不同参考文件。因暂无迫切需求尚未实现，后续可扩展为双参考输入，让音色复用与情绪定制互不牵制。
- **视频硬字幕消除**：可依托 ProPainter、STTN 等视频修复模型，智能去除视频内嵌硬字幕，还原干净视频画面，进一步完善视频本地化配音、字幕制作全流程。
- **唇形同步**：可依托 LatentSync、MuseTalk 等唇形同步模型，让配音后的画面口型与译文语音自然吻合，进一步提升译制视频的观看体验。

其中，视频硬字幕消除与唇形同步两项受限于本人设备显存资源不足，暂无法完成完整开发与实测适配。特此开源征集各位开发者、爱好者贡献代码，助力功能迭代完善，欢迎大家提交 PR 与 Issue，共同优化项目体验。

## 许可证

Apache 2.0
