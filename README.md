# 缘缘桌宠

[![CI](https://github.com/ZLX0071/yuanyuan-pet/actions/workflows/ci.yml/badge.svg)](https://github.com/ZLX0071/yuanyuan-pet/actions/workflows/ci.yml)

一只住在 Mac 或 Windows 桌面上的小狗。可以摸头、喂食、抛球，也可以一起专注，记下待办。日常陪伴可以离线使用，联网聊天需要自行配置。

![缘缘歪头、散步、追球和小睡](docs/yuanyuan-mac.png)

## 第一次使用

- **Apple Silicon Mac**　退出旧版后打开本地验收目录里的 `release/缘缘桌宠.app`。仅本地签名，未公证。[Mac 使用与构建](docs/缘缘-Mac版.md)
- **Windows x64**　从 [开发分支 CI](https://github.com/ZLX0071/yuanyuan-pet/actions/workflows/ci.yml?query=branch%3Acodex%2Fmac-daily) 选择成功的构建，下载 `YuanyuanPet-Windows-x64`，完整解压后启动 `YuanyuanPet.exe`。附件为未签名的杏仁柯基社区试用版。[Windows 使用与升级](docs/缘缘-Windows版.md)

1. 拖动小狗到喜欢的位置，右键打开陪伴面板。桌宠不见时，从菜单栏或系统托盘的爪印选择「把缘缘叫到当前屏幕」。
2. 点「手动抛球」，按住球拖动，看落点圆圈，松手扔出。右键点球收起。这个动作需要内置卷毛或柯基。
3. 想安静一会儿，在爪印菜单选择「安静陪我 30 分钟」。需要计时可以选「开始专注」。

[使用手册](docs/使用手册.md) 收录衣橱、生活角、陪伴日记、聊天、记事、提醒和日历设置。

联网后，聊天窗口会逐段显示回复，点「停止回复」可中止本轮和排队的消息。托盘把互动、衣橱、提醒和数据管理分组，常用的聊天、专注、提醒中心和召回仍在首层。详见[聊天与菜单](docs/使用手册.md#聊天与菜单)。

## 升级与隐私

先在「数据与管理 → 本地存档与备份」导出进度。旧的「缘缘」共享记录留给默认卷毛，经典图册从独立档案开始。杏仁使用单独的社区目录。切换版本前先退出旧进程。

备份含未加密的私人记录，请勿随反馈上传。普通 AI 聊天可能发送最近对话和记忆，本机倾诉留在本机。详见[存档安全](docs/存档安全.md)和[聊天与记忆设置](docs/使用手册.md)。

## 从源码启动

Mac 使用 Python 3.11。在仓库根目录运行以下命令。

```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements-mac.lock
.venv/bin/python main.py
```

Windows 使用 Python 3.12，在 PowerShell 中运行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## 开发与创作

- [创作指南](docs/创作指南.md) · [宠物包格式](docs/宠物包格式规范.md) · [创作工坊](创作工坊/)
- [产品需求](PRD-AI桌宠-缘缘.md) · [架构图](docs/架构图.md) · [迭代计划](docs/迭代计划.md)
- [变更记录](CHANGELOG.md) · [验收记录](REVIEW.md) · [版本构建](docs/版本构建.md)

源码许可见 [LICENSE](LICENSE)。个人形象和图标有单独的使用限制。社区素材检查通过后仍需核对依赖许可、对应源码和平台签名，当前构建仅供测试。
