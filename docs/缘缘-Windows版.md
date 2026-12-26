# Windows x64 使用与构建

## 第一次打开

在 [GitHub Actions](https://github.com/ZLX0071/yuanyuan-pet/actions/workflows/ci.yml?query=branch%3Acodex%2Fmac-daily) 选择通过验收的构建，登录 GitHub 后下载 YuanyuanPet-Windows-x64。构建附件保留 30 天。完整解压到新文件夹，再双击 YuanyuanPet.exe。请保留旁边的 _internal 文件夹。此测试包未做 Windows 发行商签名，系统可能提示未知发布者，使用前请核实来源。

右键缘缘或在任务栏通知区域找到爪印。提醒、专注、工作日历和离线互动均可在不配置 AI 的情况下使用。Windows 通知只显示待处理数量。专注模式下没有看到通知，可点桌宠数字角标回查。Ctrl+Alt+Y 切换静默，快捷键依赖 Windows 键鼠监听。监听不可用时可从菜单操作。

## 登录时自动启动

进入「设置 → 日常」，勾选「登录 Windows 时启动缘缘」后保存。更换安装目录时，如果旧启动项指向别的位置，可勾选「保存时改用当前版本」。不勾选会保留原路径。只改提醒、专注或体型不会重写启动项。

Windows 限制读取时会显示状态未知，仍可修改其他设置。更改启动项被拒时，日常设置已保存，可以重试或关闭窗口。这里显示的是应用登记的启动项，实际登录启动还取决于系统设置和组织策略。

## 升级与隐私

- 新版把个人数据放在 `%LOCALAPPDATA%\YuanyuanPet`。用资源管理器地址栏打开。退出应用后备份整个目录，新安装包会沿用同一用户的存档。
- 旧版在 EXE 旁有 data 文件夹时仍然原地保存。请先退出程序并备份，再将旧 data 与 pets 复制到新解压目录后启动。不要把两个已有存档直接合并。
- 希望随 U 盘携带时，在可写目录的 EXE 旁新建空文件 portable.flag 后首次启动。此模式的数据会随文件夹一起复制。分享程序时请用原始压缩包。
- 设置 YUANYUAN_PROFILE 可独立指定存档，优先于上述目录。源码运行默认使用项目目录。两个系统之间没有自动同步。

## 源码运行和验收

使用 Windows x64 Python 3.12，在仓库根目录用 PowerShell 执行。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt "pyinstaller>=6.11,<7"
.\scripts\build_portable.bat
```

脚本按共享清单作离线回归，再使用 Windows Qt 插件检查记事、日历和设置。打包后用临时中文目录两次启动 EXE，检查截图、数据库、用户修改和日志。通过后才输出 dist\YuanyuanPet，若已有目录则输出到单独子目录，具体路径见末行。只想从源码运行可双击「启动缘缘.bat」。

自动验收不注册开机启动，不开启真实键鼠监听。实际桌面还应检查多屏缩放、任务栏图标、锁屏和专注助手下的通知，以及系统安全软件是否影响热键。
