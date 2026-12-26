# 缘缘桌宠维护复核 · 2026-12-26

基于 ZLX0071/yuanyuan-pet 的 6c8f18a，分支 codex/modernize。保留应用版本 1.4.0、宠物包格式和现有配置路径。只做本地构建，未推送或发布。

## 启动与复测

在仓库根目录执行。Apple Silicon 本机构建可直接打开 dist/缘缘桌宠.app。双击使用默认用户目录，隔离试用请运行下列命令。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
"dist/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

源码运行和重新打包可用以下命令。若已有 .venv 可跳过创建。临时目录在当前终端有效，重用同一路径即可复测持久化。

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt pyinstaller pillow
export YUANYUAN_PROFILE="$(mktemp -d)"
python main.py --smoke 3
bash scripts/build_mac.sh
for f in scripts/check_*.py; do
  [ "$f" = scripts/check_ai.py ] && continue
  QT_QPA_PLATFORM=offscreen python "$f" || exit 1
done
```

## 范围和结果

基线有 14 套可离线运行的检查，全部通过。功能覆盖宠物包载入和导入、迁移与存档、拖拽与行走、养成和陪伴面板、作息、感知、喝水久坐提醒、专注、日历、记事与可选 AI。两位子助手分别检查计时日历和 AI 离线路径，主助手负责界面、存储、接线和构建。

| 范围 | 本次处理及验证 |
| --- | --- |
| 聊天和记事 | 模式标识、本地快捷口令、保留输入草稿、纯文本转义、滚动列表和删除确认。测试键盘发送、查看、40 条滚动、取消删除、完成与空列表。输入「记一下 10分钟后 喝水」或「记一下 明天 09:30 开会」，确认回复包含时间。 |
| 设置 | 统一奶油色和绿色主操作，提醒与免打扰输入联动。实际抓取 Cocoa 日常、作息、AI、聊天和记事窗口，修复深色系统下时间输入、表头、按钮对比度。离屏验证非法时间、非有限时长、模拟连接和保存。 |
| 专注与提醒 | 剩余秒数向上取整并限制下界，完成只结算一次，全屏不发完成横幅。托盘重开提醒重新计时。检查无效间隔、免打扰、延后和重新启用。日历忽略取消事件与非法间隔，按窗口计算每日和每周重复，支持 COUNT、UNTIL。 |
| 隐私和可靠性 | 显式记事只在本地执行，模拟开启 AI 后验证私密内容未进入请求。5 token 模拟额度耗尽后没有二次提取或后续请求。聊天、提取、摘要、主动搭话共用该宠物用量。限制响应大小，不向日志输出记忆事实、作息标签或错误正文。配置同目录原子替换，损坏原件保留。测试替换失败和数据库锁定不会误删存档。 |

最终 macOS arm64、Python 3.11.18、PyQt6 6.12.2、PyInstaller 6.22.3 下 16/16 套离线脚本通过。原有 companion、gait、import、loader、m45、motion、p0、p1、panel、platform、save、schedule、sense、upgrade14，新增 offline 7 例和 timers 5 例。应用级检查覆盖菜单、面板、Esc、体型、追球、喂食、冷却、专注、静默恢复、握手、回窝及模拟服务。构建、codesign --verify --deep --strict 与打包程序隔离启动通过，默认包加载 82 帧，3 秒冒烟生成桌宠及面板截图，正常退出。工作区证据在 build/check_*.py.log、build/mac.log 和 build/latest 指向的隔离目录。构建产物和临时数据不提交。

## 第二轮环境接入

新增 OpenAI 兼容进程配置，默认模型 deepseek-v4.1-flash。只允许对显式指定的 HTTPS 地址使用环境密钥，避免读取旧配置中的其他地址。模拟请求检查模型、认证头、目标路径、token 统计、禁用和无效地址。设置页已验证连接测试、字段锁定、留空禁用及保存时不写入进程密钥。复跑 16 套离线脚本，offline 共 9 例，覆盖企业网关显式授权和私网拒绝路径。重新构建并验证本地签名与离屏启动。

## 边界与待验证

- 纯 PyQt6 项目，无 Web 入口，手机及桌面浏览器测试不适用。未实测 Windows 打包、系统热键、自启、远端 CI、多显示器、长时间运行或系统通知实际送达。macOS 本地签名未公证。Cocoa 截图工具出现输入法服务通信警告，中文输入法组合输入未人工验收。
- 未调用真实 AI、付费服务或在线更新。check_ai.py 是真实请求入口，已排除。手动输入密钥仍以明文存放，手动配置的 HTTP 兼容保留，建议 HTTPS。额度依赖服务返回用量，单次请求可超额，连接测试独立。普通 AI 对话会携带历史、记忆和宠物状态。切换服务前需注意历史沿用。
- 本地口令支持明确的分钟、小时、今天、明天和日期时间。未解析的自然语言可能作为无定时记事保存。应用退出期间无法通知。日历限浮动时间与 UTC，未实现 TZID 时区转换、EXDATE 和高级重复规则。

## 第三轮 · 离线提醒与专注

基于 b17af0d，保留已有环境配置、HTTPS 限制与应用版本。上文关于 HTTP 兼容的旧记录已由 HTTPS 限制取代。

- 陪伴面板和托盘共用剩余时间。暂停冻结剩余秒数，恢复后续计，暂停期间允许提醒。原有静默、全屏、免打扰优先。提前结束不记数，自然到点结算一次，显示今日完成数。退出应用不保存本轮计时。
- 托盘「提醒」可查看下次喝水和起身时间，选择完成重新计时或 10 分钟后再提醒。只调整当前轮次，重启仍按原间隔计时。
- 新到期记事保留在列表顶部直到完成、删除或延后，旧版已提醒记录保持归档。延后使用原 ID 和本地存档，从点击起计算十分钟。修正时间显示截断和面板在气泡退出时偶发消失。
- 16 套离线脚本全部通过，含 check_timers 7 例和 check_offline 10 例。模拟时间覆盖重复暂停、超出原截止时间、暂停中取消、改时长、失效 ID、跨日延后及重开 SQLite。check_companion 在 offscreen 和 macOS Cocoa 均通过，使用临时目录、模拟系统通知和网络，点击面板暂停、托盘继续、喝水延后与完成、记事处理，短时钟只增加一次今日计数。证据在 build/check_*.py.log 和 build/int-mac.log。
- Apple Silicon 构建在主工作目录 work/v3-pet/缘缘桌宠.app。codesign --verify --deep --strict 通过，成品在独立 YUANYUAN_PROFILE 中运行 --smoke 3，生成面板及桌宠截图并退出。日志在 build/mac-v3.log、build/v3-sign.log 和 build/v3-smoke.*/data/logs。可用下列命令从仓库根隔离启动。

```bash
env -u YUANYUAN_AI_API_KEY YUANYUAN_PROFILE="$(mktemp -d)" "../../v3-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

本轮未验证 Windows、系统通知实际送达、长时休眠、输入法组合输入和公证。Cocoa 测试出现 IMK 通信警告，交互断言通过。未使用真实用户目录或付费模型，未推送或部署。
