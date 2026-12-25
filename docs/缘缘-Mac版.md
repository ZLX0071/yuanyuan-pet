# 缘缘桌宠 1.4 · 奶油卷毛

双击「缘缘桌宠.app」。她会落在当前屏幕下沿。右键点她，或从菜单栏小爪印选择「打开陪伴面板」。如果使用 Ice 隐藏了图标，可以从 Ice 找到小爪印。程序不占用 Dock 图标位。

## 先陪她玩一分钟

1. **双击散步**。缘缘起身转向，走到边缘转身。右键的「去散步」使用同一动作。慢走和追球小跑各有 12 帧，抬爪节奏随位移变化。
2. **摸摸头**。鼠标经过时会看向指针，点头会眯眼、歪头并冒出爱心。连续点击会延长抚摸。点身体可以看到邀请玩耍的动作。拖动超过 6 个逻辑点即可抱起，松手后落到当前屏幕下沿。
3. **右键选「玩球」**。小球弹跳减速，缘缘跑过去低头接球。选「回窝小睡」会跑到右下角再趴下。单击可以叫醒。
4. **调整尺寸**。小、标准、大分别为 0.23、0.28、0.36 倍。「日常」设置支持微调。初始幼年期标准窗口约 115 × 90 逻辑点，包含透明边距。成长阶段会影响体型。
5. **原地陪伴**。关掉「自由散步」可停止自主移动，仍能手动遛狗。开会前用「暂时隐藏」，从菜单栏爪印选「叫回来」。全屏检测无法覆盖所有会议软件。
6. 聊天可试「我回来了」「握手」「晚安」「记一下 买狗粮」「我的记事」。本地口令按规则匹配，离线记事不解析时间。自由对话与智能提醒抽取需配置 AI。

## 动作与素材

[调研记录](动作与交互参考.md)整理了 Dockitty、DockCat 和 VPet 的交互做法。1.4 默认使用 `pets/yuanyuan-silk`，有 18 个状态、82 个 484 × 380 PNG 文件。其中有 58 张不同的图，转身、起身等动作共用部分画面。首次升级从经典缘缘或奶油绒 3D 切到奶油卷毛，之后尊重手动选择。菜单栏「切换宠物」仍可选已安装的旧版。三个版本共享缘缘的养成档，奶油卷毛沿用 1.3 的体型设置。

以缘缘的设计图为参考，用内置 imagegen 生成六张原画表，再用 Core Graphics 读取透明通道、统一每帧的锚点和比例。制作过程见[原画提示词](奶油卷毛原画提示词.md)。本版无需 Blender 或实时三维渲染。步态是美术设计，未使用真狗动作捕捉。距离驱动选帧让行进节奏随实际位移变化，帧间仍可能看到轻微的脚掌或毛发变化。

每个状态可选 `timeline` 字段。每一项为零起算帧号和停留毫秒组成的数组。没有它时沿用原先的 fps。步行和跑动由位移选帧，过渡动作由起卧、转向和接球事件驱动。眼睛、耳朵、抬爪和低头的变化都已画入帧内，爱心、睡眠符号和上浮泡泡由 Qt 绘制。

### 可选的原画复用方法

项目已含应用所需的所有 PNG。原始图集仅在作者本机保留。重新导入时，将 walk、run、care、face、extra、transition 六个 PNG 放在仓库的 build/atlas-source 目录中，保留新版 manifest.json。以下命令从仓库根目录运行。重新组装会覆盖 1.4 的帧和清单，演示用模拟星空背景，未读取桌面。

```bash
mkdir -p build/silk
clang++ -std=c++17 tools/silk/atlas.cpp -framework ImageIO -framework CoreGraphics -framework CoreFoundation -o build/atlas
build/atlas build/atlas-source build/silk
python tools/silk/assemble.py
python scripts/check_gait.py --silk
python tools/puppy/preview.py build/preview.mp4
```

测试覆盖所有帧的透明边界、步态相位、折返、拖动打断、目光、追球、回窝及唤醒。步态相位测试衡量按距离选择最近帧的量化误差，无法替代真实脚掌轨迹观测。

## 存档与权限

- 打包版保存在 `~/Library/Application Support/YuanyuanPet/`。其中 `data` 是配置和存档，`pets` 是可编辑的宠物包。更新不会覆盖已存在的同名包。源码版默认保存在仓库自身目录。
- 此次未迁移旧 Windows 存档。需要保留进度时，先退出两端，备份新旧 data，再复制相应的 pet-缘缘.db。无需迁移 API 密钥。
- Mac 读取系统空闲时长，不安装键鼠监听，不支持 Windows 专用的打字识别、前台应用切换感知及全局静默热键。登录时启动请在系统设置的登录项中添加应用。
- 默认无 AI 配置。启用后会向所选服务发送聊天、相关记忆及养成上下文，密钥保存在本机 data/config.json。别把 data 目录发给别人。检查更新改为从菜单手动触发。
- 当前为 Apple Silicon 本机临时签名版本，未进行 Apple 公证。未验证 Windows 打包、长期耗电、热插拔、全屏切换及真实 AI 服务。

## 从源码复现

在 Apple Silicon Mac 的项目根目录执行以下命令。

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt "PyQt6==6.9.1" "PyQt6-Qt6==6.9.1" "pyinstaller==6.22.3"
python main.py
```

退出后可跑自动检查和构建。图形测试使用临时表单或存档，原生窗口测试会短暂显示缘缘。

```bash
for suite in loader import save sense m45 schedule p0 p1 motion platform panel companion upgrade14
do
  python "scripts/check_${suite}.py" || exit 1
done
python scripts/check_gait.py --silk
QT_QPA_PLATFORM=cocoa python scripts/check_companion.py
scripts/build_mac.sh
```

产物在 `dist/缘缘桌宠.app`。通过 `YUANYUAN_PROFILE` 可为测试指定独立存档路径。冒烟测试用 `--smoke 3`，截图在该路径的 `data/smoke`。宠物和面板截图不会抓取桌面内容。

### 可选的旧造型

仓库只保留旧版 3D 造型生成器。如果需要复现带旧造型的本机包，先运行 `python tools/puppy/build.py` 生成旧版素材，再运行 `python scripts/check_gait.py --legacy` 和 `scripts/build_mac.sh`。新版默认造型不需要这一步。
