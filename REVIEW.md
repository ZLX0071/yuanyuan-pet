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

## 第四轮 · 退出恢复与唤醒补发

基于 b9d3d2f。本节取代第三轮关于退出丢失轮次、喝水与久坐间隔重置的描述。保留现有版本号、宠物存档和时长设置，旧存档缺少截止时间时从正常间隔开始，不推测已丢失的轮次。

- 使用绝对截止时间，启动、暂停、继续、提前结束即保存。暂停只保存剩余秒数。跨夜按原截止日记账，SQLite 事务一起更新每日计数、清除会话、登记待发通知。运行中退出和休眠均消耗时间，手动改系统时间会影响截止判断。
- 保存喝水和久坐下一次到期时间，包括十分钟延后。恢复后不循环追发旧周期。专注、静默、免打扰和全屏结束后合并提示。定时记事保留待办，ICS 对开始后 30 分钟内的事件补发，持久化去重标识和时间，不保存日程正文。托盘「提醒 → 最近提醒」只在内存保留最近 10 条。
- 17/17 套离线脚本通过，计时专项 10 例。check_recovery.py 分别在 offscreen、macOS Cocoa 连续启动 7 个进程，共用临时存档，验证运行中重启、暂停重启、模拟休眠跨夜、全屏到点、解除后合并、重复启动去重、离线过期与历史回看。check_companion.py 在两种平台插件下均通过。复测命令如下。

```bash
.venv/bin/python scripts/check_timers.py
.venv/bin/python scripts/check_recovery.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
env -u YUANYUAN_AI_API_KEY YUANYUAN_PROFILE="$(mktemp -d)" "../../v4-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet" --smoke 3
codesign --verify --deep --strict "../../v4-pet/缘缘桌宠.app"
```

Apple Silicon 成品在 work/v4-pet，使用 packaging/mac.spec 重新构建，严格验签和 3 秒启动截图通过。另用临时 SQLite 和离屏插件将成品启动 4 次，验证 701.2 秒暂停值保留、免打扰期间过期记一次、解除后清除待发标记并顺延喝水时间、再次启动不重复。日志在 build/check_*.py.log、build/recovery-mac.log、build/companion-mac.log、build/mac-v4.log、build/v4-sign.log 和 build/v4-verify.*/data/logs。

未让实体设备真实休眠。通过跳变系统时间的测试替身模拟睡眠间隔。通知测试检查应用请求和持久化结果，未验证操作系统在锁屏、权限限制或系统专注模式下实际展示横幅。Windows、长时间实机运行和公证待验证。未使用真实用户配置、联网服务或付费模型。

## 第五轮 · Mac 提醒中心与漏提醒处理

基于 93f4879，保留原应用版本、包标识、已有记事和计时存档。无需新系统权限。采用所有提醒先存为待处理、再请求横幅的方式，不依赖锁屏、系统专注或通知阅读回执。Mac 横幅只显示数量，不另弹含正文的桌宠气泡。用户主动点击「测试通知」才会发测试横幅。

- 点击桌宠数字角标、陪伴面板「提醒」或菜单栏「提醒中心」可进入。待处理和已延后跨重启保留，最近 10 条通知摘要只放在内存里。喝水、久坐同类合并，完成后重置周期，关闭开关时移除。记事完成与原记事列表同步。确认日历或专注不删除事件、不撤销奖励。延后每次增加 10 分钟。
- 新增的待处理存档只记录日常类型、时间、计数、日历摘要标识和延后状态。记事沿用原本地数据。日历标题取自本机 ICS，源文件失效时显示「日历事项」。保留启动或唤醒时日历补发窗口 30 分钟的限制。旧版本仅存在内存的通知摘要无法找回。
- 17/17 套离线脚本通过，check_timers 12 例。check_recovery 在离屏和 Cocoa 下各完成 7 次启动，模拟通知请求无反馈与 PermissionError、全屏跨夜、重启恢复，验证无私人正文、数字角标入口、四类待处理项、关闭后保留、延后重启、完成和清空角标。检查日历标题不重复存入待处理数据，移除源文件后可继续确认。check_companion 在 Cocoa 与离屏均通过。复测用下列命令。

```bash
.venv/bin/python scripts/check_timers.py
.venv/bin/python scripts/check_recovery.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
env -u YUANYUAN_AI_API_KEY YUANYUAN_PROFILE="$(mktemp -d)" "../../v5-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet" --smoke 3
codesign --verify --deep --strict "../../v5-pet/缘缘桌宠.app"
```

使用 packaging/mac.spec 生成 Apple Silicon 应用到主目录 work/v5-pet，严格本地验签、独立目录 3 秒启动截图通过。另以仅有测试数据的离屏存档连续启动成品 2 次，检查 3 条待处理项、桌宠角标和面板数量，番茄钟只结算一次。证据见 build/v5-recovery-mac.log、build/v5-companion-mac.log、build/mac-v5.log、build/v5-sign.log、build/v5-pet.png、build/v5-panel.png 和 build/check_*.py.log。

未实际锁定设备、切换用户系统专注模式或更改系统通知权限。模拟了这些情况下横幅未被看到、请求失败的结果，未核实 macOS 通知中心实际投递。Cocoa 窗口预览出现 IMK 通信警告，未人工验收中文输入法。Windows 和公证未测试。未使用真实用户数据、付费服务，未推送发布。

## 第六轮 · 提醒中心筛选、批量处理与撤销

基于 c90d8f9，保留原存档结构、版本号及包标识。本地 Apple Silicon 产物在 work/v6-pet/缘缘桌宠.app。

- 在「待处理」和「已延后」中按五类筛选，支持多词搜索内容、日期和时间。每页 30 项，区分勾选本页和全选当前结果，筛选、切换标签及翻页清空选择。刷新时新到的提醒不会被自动勾选。
- 选中项批量完成或延后 10 分钟，记事、提醒和计时调整在一个 SQLite 事务中提交，写入成功后更新界面和角标。一次处理同批到期的记事，避免逐项重写全表。
- 右上角撤销按钮或列表中的 ⌘Z 支持最近 10 次提醒中心操作，单条和批量均可。按原位置恢复记事和原时间，保留其他新增项，遇到已变更的目标会跳过并提示。历史仅在进程内，退出应用后清空，托盘快捷操作和独立记事窗的修改不入栈。

### 隔离验证

18/18 套离线脚本通过，未执行真实联网的 check_ai.py。新 check_inbox.py 在 offscreen 和 Cocoa 均通过 5 项。覆盖 75 条积压记事、分类搜索、翻页、跨页全选、新到达条目不误选、多类型延后和撤销、关窗重开、写入失败重试、两项状态冲突、快捷键及历史上限。check_recovery 在两个平台插件中分别完成 7 个进程恢复场景，加入了清空 4 项再撤销、核对角标和记事的断言。check_companion 原生和离屏通过。

```bash
.venv/bin/python scripts/check_inbox.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_inbox.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
codesign --verify --deep --strict "../../v6-pet/缘缘桌宠.app"
env -u YUANYUAN_AI_API_KEY YUANYUAN_PROFILE="$(mktemp -d)" "../../v6-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet" --smoke 3
```

用 packaging/mac.spec 重新构建，严格本地验签及隔离启动截图通过。成品另用临时存档连续启动两次，75 条记事、喝水和专注共 77 项保持一致，番茄钟只结算一次。日志见 build/check_*.py.log、build/iboxmac.log、build/v6-recovery-mac.log、build/v6-companion-mac.log、build/mac-v6.log、build/v6-sign.log。界面截图使用模拟数据。

未测试 Windows、远端 CI、公证及中文输入法组合输入。Cocoa 测试出现 IMK 通信警告，窗口交互断言通过。没有更改真实用户配置、发送真实通知或请求付费模型，未推送或部署。

## 本轮 · 完成历史与跨重启撤销

基于 8bcc363。提醒中心新增「已完成」和「历史与隐私」。默认按宠物在原 SQLite 存档保留最近 30 批完成和 10 次可撤销的完成或延后。旧版存档无需转换，无法补回旧版已经移除且未留存的条目。已进入提醒中心的记事在「我的记事」点完成也会记录，直接删除不会生成完成记录。

- 支持按完成时间、类别和关键字查找，单条和跨页恢复、确认清除。恢复直接回到待处理，撤销回到操作前。跳过冲突、重复及停用条目，不重复计入专注。批次局部恢复后其余条目仍可撤销。
- 操作记录和提醒同事务提交。延后仅保留状态、标识和摘要，完成记事为支持恢复保留原文与原有字段。日程标题读取本地来源。存档未加密，启用 SQLite secure_delete，无法保证清除系统备份或磁盘快照。
- 清除所选同时清除关联撤销和本次运行全部通知摘要，需确认。清空全部或切换「仅本次运行」不改变待处理及已延后。仅本次运行仍有内存撤销，退出后清空。开启本地保存会包含本次记录。

### 本轮验证与启动

仅测试数据，清除 AI 环境变量并隔离配置。18 个离线 check 脚本通过，排除真实模型脚本 check_ai.py。check_inbox 在 offscreen 和 Cocoa 各通过 10 项，覆盖 79 项混合批处理、筛选、部分恢复、撤销保留上限、同 ID 冲突、异常记录、取消清除、写入失败和隐私切换。check_recovery 在两种平台插件各通过 9 个独立进程，含完成后重启撤销、恢复、再次重启复核角标和专注次数。Cocoa check_companion 通过。界面预览为 Cocoa 测试数据实拍。

用 packaging/mac.spec 构建 arm64 应用，ad hoc 严格深度验签与 3 秒隔离启动通过。另以同一临时存档启动成品 4 次，前两次保持 77 项且专注只结算一次。用源码在启动间完成两条、延后一条，第三次启动后读取历史并撤销延后、恢复一条、清除另一条，第四次确认剩 76 项且历史为空。成品启动采用 smoke，提醒按钮交互由源码 Cocoa 窗口实测。日志见 build/check_*.py.log、build/v7-inbox-mac.log、build/v7-recovery-mac.log、build/v7-companion-mac.log、build/mac-v7.log 和 build/v7-sign.log。

在仓库根目录执行，复测重启时沿用同一个临时目录。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
unset YUANYUAN_AI_API_KEY YUANYUAN_AI_BASE_URL YUANYUAN_AI_MODEL YUANYUAN_AI_TRUSTED_HOST
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_inbox.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
codesign --verify --deep --strict "../../v7-pet/缘缘桌宠.app"
"../../v7-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

未验证真实锁屏和系统专注通知、中文输入法组合输入、Windows、远程 CI 和 Apple 公证。Cocoa 出现输入法通信警告，交互断言通过。未使用真实用户存档或真实通知，未调用付费模型，未推送、部署。

## 本轮 · 灵活改期与跨重启恢复

基于 76958c3。在「待处理」「已延后」保留原来逐项顺延 10 分钟的快捷按钮，新增「改期…」和「批量改期…」。快捷时长从点击时计算，提供 10 分钟、30 分钟、1 小时、2 小时。明天默认本机 09:00，可继续改日期和时间。预览最终时刻，拦截已过及无法转换的本地时刻。批量可统一提前或推迟，未改时间的条目不占用撤销记录。弹窗期间所选项变化则整批取消。

复用原有记事、日常、日程、专注和撤销存档，沿用本地隐私选项。一次改期对应一次撤销，可恢复各自原计划，遇到已到期或后来修改的条目跳过。改期不改日历源、专注统计或日常周期。菜单栏和「我的记事」保持原十分钟快捷操作。

### 隔离验收与启动

- 使用临时存档与模拟通知，取消 AI 相关环境变量。18 个离线检查脚本通过，排除真实模型 check_ai.py。check_inbox 共 14 项，含跨年明天、跨页 78 条混合改期、精确时长、提前、跨重启撤销、过期、取消、弹窗期间数据变化、写入失败和历史隐私回归。一次并行 Cocoa 快捷键检查未通过，改用等待窗口激活替代固定等待，随后 offscreen 一轮、Cocoa 连续两轮全部通过。
- check_recovery 在 offscreen 和 Cocoa 各完成 13 次进程启动。新增改期、未到点、到点和再次启动四个阶段，核对角标、记事、专注次数和模拟通知只触发一次。Cocoa check_companion 通过。
- Cocoa 625 × 620 窗口实测跨页选择 38 条、明天预览、过期禁用、已延后与撤销，另检查日历弹层。测试截图在 build/v8-0.png 至 build/v8-4.png、build/cal8.png。
- packaging/mac.spec 重新构建 Apple Silicon 应用。本地 ad hoc 严格深度验签、三秒 smoke 和交付副本复验通过。另用一份临时存档连续启动成品 5 次。前两次复核 77 条待处理，启动间用源码统一改期到明天 09:00，第三次启动后检查时间并用源码撤销、再改期到三秒后。过期后第四次启动补回 77 条，第五次仍为 77 条，专注只结算一次。成品以 smoke 启动，按钮交互用源码 Cocoa 窗口验证。
- 证据见 build/check_*.py.log、build/v8-inbox-{offscreen,cocoa}.log、build/v8-recovery-mac.log、build/v8-companion-mac.log、build/mac-v8.log、build/v8-sign.log。输入法服务有通信警告，未测中文组合输入、真实锁屏与休眠、切换时区、夏令时重复时段、Windows、远端 CI 或 Apple 公证。未更改真实配置、发送真实通知、调用付费服务、推送或部署。

仓库根目录隔离复测，重启时沿用同一临时目录。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
unset YUANYUAN_AI_API_KEY YUANYUAN_AI_BASE_URL YUANYUAN_AI_MODEL YUANYUAN_AI_TRUSTED_HOST
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_inbox.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
codesign --verify --deep --strict "../../v8-pet/缘缘桌宠.app"
"../../v8-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

## 本轮 · 重复提醒

基于 1d8bd13。在提醒中心顶部点「＋ 重复提醒」新建，输入事项和起始时间，预览未来三次。新增「重复」标签管理计划。原有记事、日历、日常提醒与专注沿用原存档。

- 支持每天、工作日、每周多选及每 1 至 365 天或周。工作日指周一至周五，无节假日调休表。多周周期以起始日期所在周的周一为基准，排除起始时间之前的日期。
- 原定时间与本次时间分开存储。本次改期、跳过和完成都不改变周期。跨多期的延后合并为一次。漏过多期或之前没有处理时，同一计划只保留一条，按最近一期补回。跳过不写入完成历史。编辑重排本次和后续，停止需确认。
- 计划和历史使用原有本机 SQLite 事务，历史最多撤销 10 次操作，含新增、修改、停止、跳过、改期与完成。下一期已触发时不覆盖新状态。计划及关联操作记录包含原文，未加密。「仅本次运行」不影响计划，清除历史不停止计划。

### 验收和复现

- 临时配置和测试数据，清除 AI 环境变量。18 个离线 check 脚本全部通过，排除真实模型脚本 check_ai.py。check_inbox 在 offscreen 及独立 Cocoa 下各通过 18 项，包含工作日跨周、隔周多选、闰日、空白或无星期、异常规则、跨期延后、跳过和混合批量完成、冲突、写入故障、隐私、停止及跨重启撤销。额外用固定随机种子 1023 逐日枚举核对 500 组日期及周期，下一期和已存在的最近一期均一致。
- check_recovery 在两种 Qt 平台插件各跑 16 个独立进程，增加新建周期、到点、跳过、重启撤销与完成后下一期断言。Cocoa check_companion 通过。并行测试期间有一次键盘测试等待窗口激活超时，独立串行复跑原生 18 项连续两轮通过。输入法服务有通信警告。625 × 620 原生窗口查看列表及跨年时间，实际操作新建、跳过、撤销和停止确认。截图使用模拟数据。
- packaging/mac.spec 构建 Apple Silicon 应用，三秒隔离启动和本地 ad hoc 严格深度验签通过。成品共用同一临时存档另启动 5 次。模拟离线 10 天，前两次均只有一条待处理。启动之间用源码进行本次改期、跳过、连续撤销两次和完成，确认后续仍按原周期且只记录一次完成。成品以 smoke 模式启动，按钮交互由源码原生窗口验证。
- 日志在 build/check_*.py.log、build/v9-inbox-{offscreen,cocoa}.log、build/v9-recovery-mac.log、build/v9-companion-mac.log、build/mac-v9.log 和 build/v9-sign.log。未测试真实锁屏与系统休眠、切换时区、夏令时跳变、中文组合输入、Windows、远程 CI 及 Apple 公证。未使用真实存档、发送真实通知、调用付费服务、推送或部署。

仓库根目录启动与复测，重启时沿用同一个临时目录。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
unset YUANYUAN_AI_API_KEY YUANYUAN_AI_BASE_URL YUANYUAN_AI_MODEL YUANYUAN_AI_TRUSTED_HOST
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_inbox.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
codesign --verify --deep --strict "../../v9-pet/缘缘桌宠.app"
"../../v9-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

## 本轮 · 中国大陆工作日与个人例外

基于 b91955e。新建重复提醒可选「工作日（中国大陆）」。旧版工作日规则保留「固定周一至周五」，编辑时可切换。内置国务院办公厅[2026 年安排](https://www.beijing.gov.cn/zhengce/zhengcefagui/202511/t20251104_4258873.html)和[2027 年安排](https://gaj.wuhan.gov.cn/jmzx/gwyxx/202611/t20261106_2875651.html)，日历离线使用，其他年份按周一至周五并提示。按本机日历和时钟计算，不强制北京时间。

- 打开「例外日期」，在日历选择指定提醒、指定跳过或还原当天。支持从下拉列表跳回原日期。「应用到预览」后，保存外层编辑才会写入。例外只作用于本条计划，优先于统一放假和补班，也可用于普通周期。
- 更改其他日期不会重置当前待处理和本次改期。编辑存入原有本机撤销记录，默认可跨重启撤销。节假日重启时，旧期待办留在提醒中心，不补发工作日横幅。主动改到休息日的本次提醒照常处理。
- 未接入在线日历或外部账户，沿用原本地存档与历史隐私设置。未收录单位特殊安排，日历更新方式见 docs/缘缘-Mac版.md。

### 复核记录

- 仅临时配置、模拟时钟与通知、测试数据。18 个离线 check 脚本均通过，未运行真实服务 check_ai.py。check_inbox 在 offscreen 和 Mac Cocoa 各通过 22 项。用例覆盖两年逐日生成预期序列、连续长假、周末补班、跨年回退、个人增删例外、异常日期、还原与取消、旧版规则、单次改期保留和跨重启撤销。另以随机种子 43 对照逐日枚举，500 组混合日历和日期例外结果一致。
- check_recovery 在两种 Qt 平台插件各完成 20 次独立启动。新增隔离存档，检查元旦重启保留旧期待办且不发横幅，1 月 4 日周日补班触发一次，编辑例外后再次重启并撤销。Cocoa check_companion 通过。原生 625 × 620 提醒中心及弹窗截图在 build/v10-0.png 到 build/v10-3.png，涵盖春节默认计划、例外选择、修改后预览和列表。
- packaging/mac.spec 构建 Apple Silicon 应用，ad hoc 严格深度验签、三秒 smoke 与交付副本复验通过。另用同一临时库启动成品 4 次，启动之间通过源码设置例外及撤销。固定星期保持 2027 年 2 月 5 日，大陆工作日跳至 14 日，指定跳过后为 15 日，跨重启撤销恢复 14 日。成品用 smoke 启动，按钮交互由源码 Cocoa 窗口验证。
- 日志见 build/check_*.py.log、build/v10-inbox-cocoa.log、build/v10-recovery-mac.log、build/v10-companion-mac.log、build/mac-v10.log、build/v10-sign.log。输入法服务有通信警告。未验证跨时区和夏令时切换、真实系统休眠与通知、中文组合输入、Windows、远程 CI、Apple 公证。未使用真实用户存档或付费模型，未推送部署。

仓库根目录执行以下命令可隔离复测和启动。重启复测请沿用同一临时目录。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
unset YUANYUAN_AI_API_KEY YUANYUAN_AI_BASE_URL YUANYUAN_AI_MODEL YUANYUAN_AI_TRUSTED_HOST
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_inbox.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
codesign --verify --deep --strict "../../v10-pet/缘缘桌宠.app"
"../../v10-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

## 本轮 · 离线更新工作日历与全局例外

基于 1181407。提醒中心顶部新增「工作日历」。可从内置或已导入年份导出年度模板，编辑后导入 UTF-8 CSV。每个文件一个年度，支持覆盖、移除并恢复默认。年度模板只含日期和放假或补班类型。新年份示例截图的 2028 年数据为虚构测试数据，不代表正式安排。

- 文件限制 64 KB，校验编码、表头、列数、日期、类型、重复与冲突、跨年和空表。拒绝非法输入，保留先前预览。只能校验格式，不能核实文件是否完整或来自官方。保存前请核对整年，未列日期按星期处理。
- 全局例外可单日或连续设置 1 至 366 天，作用于当前宠物全部中国大陆工作日计划。单条例外优先，其后为全局、年度和普通星期。普通周期、固定周一至周五、已到期或本次改期保留。年度导入不含全局例外。预览列出变更日期及受影响的下次时间。
- 日历、计划变更与撤销一次提交，本机存档未加密，不上传或依赖原 CSV。日历更新作为单次操作纳入原有 10 次撤销上限。「仅本次运行」下日历仍保留，撤销退出清空。发现并修复撤销时重新安排先前跳过的补班日期，已补回归用例。无修改时不会写入新的日历记录。

### 本轮验收与启动

- 隔离临时存档，仅用模拟数据、系统通知替身及测试时钟。18 个离线检查脚本通过，排除真实服务 check_ai.py。check_inbox 在 offscreen 和 Cocoa 各通过 28 项，覆盖错误文件、模板读回、范围设置、取消、覆盖优先级、单次改期、跨重启回退、写入故障、历史隐私和先跳过再撤销。额外用固定种子 741 对比 1000 组年度、全局与单条例外，正常计划更新时间与新建结果一致。
- check_recovery 在 offscreen 和 Cocoa 各通过 24 个独立进程，包含导入后重启、应用全局调整和跨进程逐次撤销。Cocoa check_companion 通过。实际检查 625 × 620 主窗口和弹窗，使用临时 CSV 替代原生文件选择结果。未实测系统文件选择面板、真实锁屏及休眠、跨时区和夏令时、中文组合输入、Windows、远程 CI 或 Apple 公证。Cocoa 有输入法通信警告。
- packaging/mac.spec 构建 arm64 应用，3 秒隔离 smoke、ad hoc 深度严格验签及交付副本复验通过。成品另连续启动 4 次，启动之间用源码导入和设置 3 天全局休假，再分两次撤销。三条模拟计划下次日期依次为 1 月 4/3/4 日、7/3/4 日、4/3/4 日、3/3/3 日。成品使用 smoke 启动，按钮交互通过源码原生窗口验证。
- 日志见 build/check_*.py.log、build/v11-inbox-cocoa.log、build/v11-recovery-mac.log、build/v11-companion-mac.log、build/mac-v11.log 和 build/v11-sign.log。截图为 build/v11-0.png 至 build/v11-3.png。未使用真实用户数据或付费模型，未推送部署。

在仓库根目录隔离复测。重启时沿用同一个临时目录。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
unset YUANYUAN_AI_API_KEY YUANYUAN_AI_BASE_URL YUANYUAN_AI_MODEL YUANYUAN_AI_TRUSTED_HOST
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_inbox.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
codesign --verify --deep --strict "../../v11-pet/缘缘桌宠.app"
"../../v11-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

## 本轮 · 工作日历检查中国政府网通知

基于 8a55760。提醒中心 → 工作日历 → 选择年度 → 检查官方更新。启用中国大陆工作日计划时，本地检查当年覆盖情况，从 10 月起也检查次年。缺年会提示，未覆盖年份按周一至周五和本地例外运行。启动和提示均不自动联网。

- 仅手动请求中国政府网国务院文件目录和对应通知。固定 HTTPS 地址及路径，拒绝重定向，限制大小和等待时间，核验机关、标题、文号、签发日期、节日完整性、星期、时长和冲突。检查不上传计划或个人例外。来源可回查。
- 预览显示日期差异和下一次提醒会变化的计划。确认后替换所选年度（含此前导入的 CSV），保留其他年度、全局和单条计划例外、待处理及单次改期。可在提醒中心撤销，默认跨重启保留最近 10 次操作。仅本次运行模式退出后清空撤销记录。
- 断网、通知缺失、网页变更无法解析等情况保留本地日历，可继续导入 CSV。不经代理，必须使用代理的网络可能无法在线检查。

### 验证结果

- 临时存档、虚构计划，19 个 offscreen 离线脚本通过，排除调用真实服务的 check_ai.py。新增 check_official_calendar.py 的 7 项在 offscreen 与 Cocoa 均通过，覆盖来源、重定向、异常数据、超时、缺年、取消、写入失败和持久化撤销。已加入 CI 配置。
- Cocoa 的 check_recovery 通过 24 个独立进程场景，check_companion 通过。check_inbox 默认排序下有窗口激活等待超时（第 139 行，2.5 秒），键盘用例单独通过，移至首项后相同 28 项全部通过。默认顺序的焦点问题仍待确认。系统有输入法通信警告。
- 真实只读检查 https://www.gov.cn/zhengce/zhengceku/gwywj/index.htm 对应公开目录。2026 年 39 条、2027 年 34 条与内置逐日一致，检查时目录未列出 2028 年。Cocoa 源码窗口用临时缺两天的年度表实点检查、预览、取消、应用和撤销，确认框用测试替身。3 条计划中 2 条改期，单条例外生效。模拟 2027 年 11 月验证缺年提示。
- PyInstaller 构建 Apple Silicon 成品，原包及交付副本均通过本地 ad hoc 深度严格验签。三秒 smoke 通过。另用同一临时库启动成品 4 次，在启动之间用源码应用实查的 2027 年数据与撤销。三条计划的 2 月日期从 (5,5,5) 到 (14,5,16)，再次启动仍为 (14,5,16)，撤销后恢复 (5,5,5)，同时核对来源与例外。
- 日志位于本地 build 下的 check_*.py.log、v12-live.log、v12-inbox-cocoa.log、v12-inbox-reordered.log、v12-official-cocoa.log、v12-recovery-mac.log、v12-companion-mac.log、mac-v12.log 和 v12-sign.log。未在打包应用内手点联网流程，未验证未来政府网站改版、真实断网或代理、锁屏休眠、Windows、远程 CI 和 Apple 公证。

### 隔离复测与启动

在仓库根目录运行。跨启动复测沿用同一个临时目录。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
unset YUANYUAN_AI_API_KEY YUANYUAN_AI_BASE_URL YUANYUAN_AI_MODEL YUANYUAN_AI_TRUSTED_HOST
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_official_calendar.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_inbox.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_recovery.py
codesign --verify --deep --strict "../../v12-pet/缘缘桌宠.app"
"../../v12-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

## 本轮 · 可选的工作日历自动检查

基于 de477b0。提醒中心 → 工作日历 → 开启自动检查。默认关闭，当前宠物的设置立即保存，独立于日历编辑。关闭会清除检查缓存、时间和去重记录，并忽略在途响应。不会创建系统后台任务。

- 开启即查当年和次年。常规每 7 天，10 至 12 月每 24 小时。应用重启或唤醒后到期只补一次。未收录按常规周期再查，失败分别等 1 小时、6 小时、24 小时，之后每天重试。后台共用一次公开目录读取，沿用手动检查的来源和内容校验。只传公开请求，缓存保存在本机 SQLite。
- 与本机年度安排比较，按日期内容跨重启去重。系统通知仅显示年份，桌宠隐藏、全屏、应用免打扰及专注运行期间推迟。即使通知失败也保留菜单和提醒中心入口。缓存可离线预览，确认才应用，保留全局与单条例外，沿用原撤销和隐私设置。
- 19 个离线脚本均通过，排除真实服务 check_ai.py。官方日历专项在 offscreen 和 Cocoa 各通过 14 项，覆盖默认关闭、开关写入失败、取消在途、超时、来源异常、断网恢复、去重、变更再次提醒、过期预览、例外、重启和撤销。check_recovery 两种模式各 24 个独立进程，check_companion 两种模式通过。
- 临时存档的 Cocoa 窗口实际点击开启、查看横幅、取消确认、确认应用和撤销，625 × 620 提醒中心及 568 × 620 日历窗口截图见交付目录。公开目录及通知实查，3 条测试计划中 2 条变更。额外用隔离源码进程模拟免打扰和系统通知抛错，确认静默时菜单入口存在、解除后只尝试投递一次、失败后提醒中心可预览。
- PyInstaller 构建 arm64，原包及交付副本均通过本地 ad hoc 深度严格验签，3 秒启动自检通过。在同一临时库另启动成品 5 次，打包应用在模拟免打扰配置下自动读取公开通知，2026 年 39 条、2027 年 34 条与内置逐日一致。启动之间用源码模拟通知消费、确认应用、撤销和关闭，检查下次时间没有因重启而延后。三条计划 2 月日期依次为 (5,5,5)、(14,5,16)、(14,5,16)、(5,5,5)，第 5 次验证已关闭。
- 未等待真实跨周或跨年，断网、唤醒时间和通知失败采用模拟。未验证真实锁屏、系统专注模式、系统通知展示、未来通知格式变化、Windows、远程 CI 或 Apple 公证。原生界面点击在源码 Cocoa 窗口完成。构建及测试日志在仓库本地 build 目录。
- Cocoa 默认顺序复现上一轮键盘测试焦点超时。测试在激活前先将目标窗口置前，保持原有超时与全部断言，默认顺序连续两次 28 项通过，offscreen 28 项通过。Cocoa 仍有系统输入法通信警告。

### 隔离验证和启动

在仓库根目录运行，沿用相同临时目录可复测重启。正常使用可直接打开交付的应用。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
unset YUANYUAN_AI_API_KEY YUANYUAN_AI_BASE_URL YUANYUAN_AI_MODEL YUANYUAN_AI_TRUSTED_HOST
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_official_calendar.py
QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_inbox.py
codesign --verify --deep --strict "../../v13-pet/缘缘桌宠.app"
"../../v13-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

## 本轮 · 工作日历稍后提醒、忽略与历史

基于 7106359。先按 docs/迭代计划.md 划分场景并复现，再逐项开发、回归、复核窗口和构建。AGENTS.md 将这一流程写入本项目后续开发约定。scripts/verify_mac.py 负责从离线回归到成品自检的可重复步骤，失败时保留日志并停止交付，由当前开发助手定位修复。不会常驻、定时改代码或推送。

### 用户路径与兼容性

- 提醒中心 → 工作日历 → 当前年或次年的官方差异。可选 1 小时、明天 09:00、3 天、一周，或只忽略该年本版。仅移出所选年份的官方预览，其他年度和个人例外保留。出现不同日期时重新提醒，重复检查同样日期不重置选择。
- 手动检查无需授权后台联网。主动设置的稍后和忽略独立于联网开关，关掉检查仍能按本机时间处理已存安排。隐藏时可从「检查与更新历史」定位年份，点「恢复提示」重新显示预览入口。确认应用仍走原来的确认框和提醒中心撤销。
- 新增本机摘要最近 60 条，可按检查结果、日历变更和提醒设置筛选。摘要不含计划文字。单独清空摘要不修改提醒或撤销栈。全局清空和仅本次运行沿用历史隐私设置。日历变更和摘要同事务提交。旧版缓存没有稍后字段时照常读取。

### 发现和修复

- 真实点选稍后菜单时发现 Qt 菜单动作可能不带布尔参数，已适配并测试菜单触发。
- 检查结果与历史改为原子写入后，将写盘失败测试移到实际批量事务。另查到手动再检查可能吃掉已经预约的提醒，现保留同一版本的到期时间及待通知状态。
- 增测两年同时更新只延后一年、关闭自动检查后离线提醒、同一版忽略与新版重新提示、数据损坏、清空、跨重启恢复及撤销。应用级隔离测试禁用网络，模拟免打扰后通知接口抛错，确认只尝试一次且菜单和提醒中心仍显示入口。
- Cocoa 窗口用临时数据读取公开通知，实际走通提醒中心横幅、明早再提醒、恢复、忽略、历史定位、取消确认、应用和撤销。检查提醒中心 625 × 620、日历 568 × 620 和历史 520 × 480。

### 运行

仓库根目录执行 `.venv/bin/python scripts/verify_mac.py`，按输出的目录查看 RESULT.md 和 release/缘缘桌宠.app。直接启动本轮成品并使用全新临时存档可执行以下命令。

```bash
export YUANYUAN_PROFILE="$(mktemp -d)"
unset YUANYUAN_AI_API_KEY YUANYUAN_AI_BASE_URL YUANYUAN_AI_MODEL YUANYUAN_AI_TRUSTED_HOST
"../../v14-pet/缘缘桌宠.app/Contents/MacOS/YuanyuanPet"
```

### 本地验收结果

- 首轮脚本在 Cocoa 面板测试检测到回窝期间有额外点击和拖动，位置断言失败，自动阻止打包。仅在面板测试中隔离测试宠物的鼠标输入，保留原始位置和睡眠断言。独立 gait 和 motion 测试仍直接验证拖拽。正式应用的指针处理不变。
- 重新完整执行 scripts/verify_mac.py 通过。19 组离线测试（排除真实服务 check_ai.py），4 组 Cocoa 测试。两种模式下日历专项各 22 项，提醒中心各 28 项，恢复各 24 个进程，桌宠面板均通过。额外用固定种子 1401 测试 1200 次延后、忽略、恢复、静默、清空与重载组合，18 次应提醒均只触发一次，手动模式无网络线程。日志见 build/verification/20261226-131637-aj9pe5zj 和 build/v14boot.log。
- Apple Silicon 成品、工作目录及交付副本均通过本地 ad hoc 深度严格验签和启动检查。另用同一临时库存档启动成品 5 次，在启动间用源码驱动稍后、忽略、恢复、应用和撤销。验证历史逐次保留，普通计划的 2 月提醒由 5 日改为 14 日后撤销到 5 日，单条例外保持 5 日，全局例外保留。
- 未验证真实跨周等待、休眠锁屏、系统专注和通知权限下的可见性。相关时间和故障使用模拟。窗口操作通过源码 Cocoa 验证，打包应用使用隔离启动模式。未执行 Windows、远程 CI、Apple 公证、发布或推送。

## 日常记事与提醒衔接

本轮从真实用户日常记录开始。同会话复核，未委派独立评审。远端 a1208f3 与本地 1181407 的 Git 文件树一致，从该远端基线接入其后四轮工作日历和验收改动，并保留原本地分支。交付目标为单独的 codex/mac-daily 分支，保持 main 不变。

### 发现和改进

- 原「我的记事」只能查看、完成和删除。增加本地新建、草稿、编辑、相对时间、取消定时、自选日期时间。按到点、今天、以后和未定时分组。⌘N 新建，⌘S 保存，⌘F 查找。大列表每页 30 条。
- 原先尚未到点的记事可能直接移除且无法找回。现在提前完成、未定时完成也入档，支持跨重启恢复和撤销。新建、编辑、延后与其他提醒共用有限撤销栈。永久删除前二次确认，同时清理关联记录和本次通知摘要。
- 未来事项提供直接改期，避免误把远期安排提前到 10 分钟后。提醒中心「接下来」合并下一次重复计划、定时记事与已延后事项，不重复计入待处理数量。没有待处理事项时，面板提示本轮专注时段内的排期数量，不展示标题。
- 首轮完整回归发现只有时区日期的旧记录被新筛选规则遗漏。保留原测试，补齐此类记录的稳定标识和缺省标题，并验证二次装载不变。写入失败保留编辑稿，编辑期间已触发的提醒不会被过期稿覆盖。
- 原生 Cocoa 窗口实查 650 × 535、580 × 500 的记事窗与 625 × 620 的提醒中心。修正深色外观下卡片间的黑底、滚动条和按钮拥挤。验证标签、搜索、分页、新建、改期、取消、撤销、永久删除和仅本次运行。测试使用虚构数据，未读取个人存档或调用付费服务。

### 本地复现

在 Apple Silicon Mac 的仓库根目录运行 `.venv/bin/python scripts/verify_mac.py`。每次使用独立目录，失败停止打包。成功后打开日志目录的 `release/缘缘桌宠.app`。单独检查使用 `QT_QPA_PLATFORM=cocoa .venv/bin/python scripts/check_notes.py`。应用集成测试使用临时目录和系统通知替身。

### 验收结果

- 修复时区旧数据兼容性问题后重新全量运行。20 组离线测试、5 组 Cocoa 测试均通过。两种模式下分别完成记事 14 项、提醒中心 28 项、官方日历 22 项和恢复 24 个进程场景，桌宠回窝及专注面板交互通过。记录在本机 build/verification/20261226-132742-76xpfiae/RESULT.md。
- Apple Silicon 应用完成构建、本地 ad hoc 深度严格验签、副本复验和隔离启动。另在同一临时数据库启动成品五次，验证旧时间记录补齐且保留扩展字段。启动间通过源码写入、编辑、提前完成并逐次撤销，交替核对下一次排期和历史，最后只剩原记录。
- 核查公开提交范围，排除个人数据、凭据、测试临时目录、应用包及本机绝对路径。未测试 Windows、远程工作流、真实锁屏和休眠、系统通知展示、跨时区旅行和 Apple 公证。窗口交互通过源码 Cocoa 实测，成品运行采用隔离启动模式。未授权合并主分支或发布安装包。

## 双平台桌宠 · Windows x64 与 Apple Silicon

- 新增 Windows 用户目录与旧便携存档识别，默认安装位置无需写入用户数据。资源复制采用临时目录，失败后可重试。保留现有宠物包和自定义文件。
- Windows 修正 64 位窗口和显示器句柄、桌面全屏误判、源码启动参数与无限重试。通知隐藏待办正文，保留数字角标。Mac 仍使用原有 Application Support 目录。
- 两端共用 scripts/desktop_checks.py 的 21 组隔离检查。Windows 第一轮桌宠交互完成后进程异常退出，未上传成品。将测试存档的清理移到父进程，在子进程退出并释放文件后执行。原有断言保留。
- 源码运行与复测见 [Windows 指南](docs/缘缘-Windows版.md) 和 [Mac 指南](docs/缘缘-Mac版.md)。Windows 运行 scripts/build_portable.bat，Mac 执行 .venv/bin/python scripts/verify_mac.py。仅使用临时数据、模拟通知与本地测试替身。
- [Windows 原生构建 d6b152e](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51903978722) 通过 21 组离线与 3 组 Windows Qt 检查，包含真实 Win32 调用。EXE 在含空格的中文临时存档目录下连续启动两次，复核面板截图、日志、SQLite 和宠物文件。下载的 [构建附件](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51903978722/artifacts/17895505007) 为 56,992,403 字节，SHA-256 为 c7818ed4681eb9f255a5523ffbe6b316f390553d702eadb212102715c33f64d3，与上传记录一致。ZIP 校验正常，含 x64 EXE、Qt Windows 插件、7 份宠物清单，无测试数据库或日志。GitHub 附件保留至 2027-01-25。
- 未验证实体 Windows 电脑多屏缩放、真实锁屏和专注模式通知投递、全局热键及开机启动注册。Windows 未做 Authenticode 签名，Mac 为本地签名，未公证。仅更新开发分支，不发布 Release。
- Mac 最终复跑 21 组离线检查和 5 组 Cocoa 窗口检查通过。仅 Win32 专属用例在 Mac 跳过，由 Windows 执行。重新构建 Apple Silicon 应用，原件、交付副本均通过 codesign --verify --deep --strict，隔离启动并正常退出。

## 登录启动与日常设置 · d151f1f

复现了读取启动项被拒时表单异常，以及任意保存都会写启动项的风险。现在仅在明确更改登录启动或选择切换到当前路径后写入。读取被拒显示未知，允许保存其他设置。写入被拒前已调用提醒和专注设置持久化，界面支持重试或退出。既有路径不会因单独调整提醒而改变。

同会话对照复核。测试使用注册表替身，覆盖路径相符、路径变化、缺项、权限拒绝、取消、重试和关闭。Qt 离屏窗口 530 × 572 检查了旧路径提示及按钮。Mac 21 组离线与 5 组 Cocoa 回归通过，Win32 专属用例只在 Windows 执行。Apple Silicon 成品重新打包、隔离启动，原件与交付副本通过严格验签。没有修改真实启动项或验证实际登录、组织策略、多屏和锁屏行为。Mac 仅本地签名，Windows 无发行商签名。

[Windows 运行记录](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51904609998) 通过 21 组离线、3 组原生 Qt 检查和两次 EXE 启动。核对日志中两次启动项交互测试与两次成品运行。[附件](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51904609998/artifacts/17894873235) SHA-256 与下载副本一致，为 16a12134de292d4c073f047ba4a8327b42c5c428ec4c64c0d52f474712154753。

## 找回桌宠与隐藏隐私 · 17b0447

同会话复核。复现了暂时隐藏后聊天窗仍显示草稿的问题。旧实例已经运行时，新进程此前只记日志就退出。现在同一存档的再次启动通过持锁进程号发送空请求，已有实例在下一次检查时消费并删除，连续请求可以合并。托盘可直接召回至当前屏幕下沿，Windows 单击打开面板。普通恢复保留可用站位，隐藏及召回不更改暂停状态，也不会展开聊天。记事、设置等独立弹窗不在隐藏范围内。

测试数据使用临时存档。scripts/check_desktop.py 模拟负坐标副屏、可用区和旧屏断开，scripts/check_companion.py 操作 Qt 窗口与托盘，验证草稿保留、屏幕越界、重复启动合并、专注暂停及不打开聊天。Mac 的 scripts/verify_mac.py 完成 21 组离屏及 5 组 Cocoa 测试，Win32 专属用例交由 Windows 执行。Apple Silicon 应用和副本通过严格验签与启动。再从交付副本直接运行两个进程，确认只生成一个数据库、只召回一次、未残留请求文件。

未实测实体多屏插拔、混合 DPI、任务栏重启或系统锁屏。Mac 双进程测试直接运行应用内可执行文件，Finder 对已运行应用的再次打开不保证启动新进程，推荐菜单栏召回。Mac 为本地签名，未公证。Windows 无发行商签名。

[Windows 原生 CI](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51905265223) 通过 21 组离屏、3 组原生 Qt 检查。源码交互测试在 Windows 离屏窗口发送托盘激活信号并重复启动。EXE 实际启动两次核对中文存档，再用 QLockFile 模拟持锁实例，确认第三次启动生成召回请求并退出。[下载附件](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51905265223/artifacts/17895088830) 与上传 SHA-256 一致，为 dc8f70cbfe29604f2a3869d1aa63c162c0c16f9ac89de5955ed9866e79ee8cd6。

## 静默恢复、通知重发和隐私 · a96cbdb / 1a6111e

同会话对照复核。此前静默直接跳过日历扫描，恢复后仅回看 30 分钟。现在记录暂停提醒的起始时间，恢复时重新读取本机 ICS，补查上限为 24 小时，首次启动维持 30 分钟。原有待办不因超过补查窗口而删除。批次同时提交记事、日常下次触发、日程去重和专注通知状态，成功后才请求系统横幅。提交异常时保留待处理来源，10 秒后重试。

横幅只显示数量，未额外持久化日程正文。Qt 明确报告发送异常时，打开提醒中心会看到提示。「重发摘要」不改待办，静默、全屏、应用内专注及免打扰期间不重发。系统可能接受请求但压制展示，应用没有已读回执。切换静默后，旧的异步聊天回复不再弹到桌面。聊天记录、原始记事以及主动打开的详情窗口仍按原有本地设置工作。

### 验收证据

- scripts/check_recovery.py 使用 27 个独立进程阶段，含 3 个新增阶段。静默、重启、12 条记事与 1 条日历集中到期，模拟首次请求被拒，断言仅一次自动请求、一次明确重发、批量完成及撤销、再次重启不再通知。核对测试日志和横幅不含样例正文。
- scripts/check_timers.py 的 15 项通过，含模拟磁盘满回滚、重新提交和重复日程去重。另测静默超过两天时 24 小时边界与提前 15 分钟边界，已取消项和超界 1 秒均未补发。scripts/check_companion.py 验证模拟聊天回复不在切换静默后弹出。离屏预览用 625 × 620 窗口检查多页积压、错误提示和重发按钮。
- Mac 21 组离屏与 5 组原生 Cocoa 检查通过。Win32 专属用例仅由 Windows 执行。重新打包 Apple Silicon 版本，应用与交付副本严格验签通过，隔离启动正常。
- 仅用临时配置、模拟时钟及通知替身。未实测实体电脑的锁屏、系统专注助手、通知权限或实际多小时休眠。Mac 本地签名，未公证。Windows 未做发行商签名。
- 追加离屏压力场景。105 条测试记事在静默下到期，依次模拟全屏和免打扰。全部解除后请求一条准确计数的摘要，角标显示 99+，辅助功能名称保留 105。连续两次隐藏和恢复均未多发。
- Windows 首次回归在测试清理时触发 WinError 32，未上传附件。修正数据库与临时目录的关闭顺序，并将补查边界、取消日程加入固定测试。未删除失败断言。
- [Windows 最终复跑](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51906315443) 完成 21 组离屏及 3 组原生 Qt 检查，日志确认 quiet_start、quiet_release、quiet_again 均通过。实际 EXE 两次启动和持锁交接验证通过。[构建附件](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51906315443/artifacts/17896315616) 下载副本为 56,999,818 字节，SHA-256 与上传值一致，为 a3496b2e6b25ac89db45d288cef3bca73bd56956e41537561b7a54e952e4e7bd。

## 存档保护、备份与中断恢复 · ade8351 / 7ee6f7e

同会话对照复核。先用拒绝 SQLite 读取权限的临时库复现了读取失败返回默认值的问题。现在只有缺失键才取默认值，桌面启动严格校验数据库与各项 JSON，发现损坏不会自动隔离后新建空库。旧脚本的自动隔离接口仍保留。运行时存档异常或剩余空间低于 64 MiB 会提示检查。未正常退出时，重启显示检查入口，恢复最后成功提交的状态。

- 托盘或菜单栏爪印 → 本地存档与备份。可以检查并试写、打开目录、按需导出校验后的当前宠物数据。启动检测到损坏时可选择同名备份，明确确认后从 KV 重建，保留损坏原件，再替换。拒绝残缺备份和未合并的 SQLite 日志。没有自动备份。导出文件未加密，含个人记录，不包含 config.json、宠物图片或 ICS 源文件。
- 一次提交养成变化与冷却记录，退出位置与统计同时保存。专注、日常提醒写入失败不保留未成功的操作状态。配置文件替换前刷新到磁盘。原本在提醒中心关闭后仍然持续读库的定时器也已修复。
- 初轮 Mac 日历和提醒中心测试出现关闭数据库后继续读取的错误。Windows 首轮在包含该窗口的记事测试进程异常退出，未生成成品。改为仅在提醒中心可见时启动定时器，补充关闭、重开、隐藏测试。22 项日历和 29 项提醒中心专项通过后重跑两端全套。
- scripts/check_storage.py 覆盖 9 个场景，包括 SQLite 页上限触发的真实 SQLITE_FULL、只读试写、排他锁、强制终止未提交事务、原文件保护、操作取消、校验及恢复。Mac 额外在临时目录移除写权限，验证提示后恢复权限并按原路径重试成功。离屏预览使用测试路径，490 × 409。
- Mac 最终 22 组离屏和 6 组 Cocoa 通过。Win32 专用检查仅 Windows 执行。Apple Silicon 打包、严格验签、复验副本和正常启动通过。scripts/check_crash.py 对独立测试成品进程强制中断，再次启动检测到旧会话，保留暂停剩余 300 秒，数据库 quick_check 返回 ok，正常退出清除标记。
- 未填满真实系统磁盘，不模拟物理断电、硬件损坏或真实企业 Windows ACL。未提交输入和未保存修改不能保证恢复。Mac 本地签名未公证，Windows 未做发行商签名。使用隔离数据，没有访问用户存档，没有设置定时任务。
- [Windows 最终 CI](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51907453353) 在 7ee6f7e 通过 22 组离屏与 4 组原生 Qt 检查，9 项存档检查分别运行一次。EXE 通过两次独立启动、重复启动交接、强制终止和再次启动。确认暂停专注数据及正常退出标记。[Windows x64 附件](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/51907453353/artifacts/17896730753) 下载副本为 57,013,887 字节，SHA-256 与 GitHub 上传值一致，为 41f8b7734da3251c5c3bad289f5728cd27fb433a36ffffb497d4b4e18eb93083。
- 本轮交接分支 codex/mac-daily，代码提交 ade8351、7ee6f7e，最后一笔只更新说明与证据。本窗口未创建 PR，未合并 main 或发布。

## 2026-12-27 · 奶油卷毛日常动作与衣橱

从 94e9d3c 开始，沿用 codex/mac-daily。实现 d729e25，测试隔离修复 b37e3fa。启动方式见文首。复测用 .venv/bin/python scripts/verify_mac.py 或 Windows x64 下 python scripts/build_windows.py。

- 右键陪伴面板或托盘进入衣橱。可独立选头饰、颈饰和整套配色。试穿不修改桌面，应用成功后桌面和面板立即刷新。恢复原装也需应用。原有宠物包、提醒和养成继续使用原路径。
- 按 18 组 82 帧校准。颈饰在趴睡、低头吃饭及低头接球时遮挡。小睡中试颈饰会回到坐姿。日常动作复用原画，新增伸懒腰、闻闻和张望三段编排。托盘可点播，闲时低频播放，专注或暂停时抑制，摸头和拖动能打断。
- 仅在本地键 wardrobe.v1.yuanyuan-silk 保存 head、neck、dye 三个枚举，单独校验未知值。其他画风需新增自己的定位表及物品目录。未启用在线社区、上传或外部脚本。未读取个人存档或调用付费模型。
- check_wardrobe 覆盖真实按钮、Esc、逐帧绘制、SQLite 只读回滚、重试与重开数据库。check_fitting 走托盘、面板、桌面、尺寸及点播联动。check_gestures 覆盖打断、专注、打盹和旧包。Mac 原生目视检查了衣橱、面板和桌宠。首轮 Windows 交互完成后，测试清理仍占用的锁文件时报 WinError 32，改为临时目录由父进程管理，Qt 子进程退出后清理并检查日志。
- Mac 最终 25 组离屏、9 组 Cocoa 通过。Apple Silicon 本地签名，构建、复制、交付版和 ZIP 解压后均通过 codesign 严格深度校验。成品通过启动和强制中断恢复。用隔离的紫色贝雷帽与领结存档连续两次 Cocoa 启动交付版，核对截图、数据库及正常退出标记。Mac ZIP SHA-256 为 8b5b05e26114cb1c0fe464fc8d8135940fd94d9eecda6bb69a511a32e9864a91。未做 Apple 公证。
- [Windows 最终 CI](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52093932243) 在 b37e3fa 通过 25 组离屏、7 组原生 Qt 检查。EXE 通过两次启动、重复启动召回和中断恢复。[x64 压缩包](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52093932243/artifacts/17969168876) 共 57,028,838 字节，上传 SHA-256 为 538e3e87cb14e94dc360a3a430dbb5d23d27261a30e37953925ba714a0144d5c。未做 Windows 发行商签名或实体机多屏目视检查。
- 同会话对照验收通过，动作模块由子助手实现和专项验证，主助手复核差异和两端回归。未合并 main 或发布。
- Windows 下载副本 SHA-256 与上传记录一致，ZIP 逐文件 CRC 通过，根目录含 YuanyuanPet.exe。

## 2026-12-27 · 小衣服与轻扫互动

从 11b00b3 继续，代码 fa0dac9，沿用 codex/mac-daily。右键默认奶油卷毛，点衣橱选小衣服和配色。动作在衣橱预览或菜单栏、托盘点播。启动与复测命令沿用前文。

- 条纹衫、针织衫和背带装共享身体轮廓，使用不同纹理、缝线与细节。按站坐、奔跑、趴睡、低头、拖动和挥爪校准，绘制在配饰下方。两种配色相互独立。原衣橱本地记录新增 body 和 fabric，老穿搭无需迁移，未知衣服退回不穿，兼容已有配饰。
- 新增挥爪招呼、趴下眯眯和歪头蹭蹭，用现有原画编排。鼠标仅在桌宠窗口内检测，不增加全局监听。坐好后无按键左右往返一次可触发，1.8 秒识别窗口、5 秒冷却。离开、拖动、专注和暂停等路径由 check_gestures 覆盖。
- check_wardrobe 逐帧比较 3 × 82 种衣服组合的像素、透明通道和顶部保护区。Cocoa 下复制位图可能丢失 sRGB 标签，改为直接比较像素字节。覆盖损坏字段、旧档、Esc、只读失败重试、恢复原装与再次打开。check_fitting 验证桌面、陪伴面板、缩放、托盘。额外离屏 125% 测得原单列布局超出 640 × 640 可用区域，修复后窗口 448 × 572，滚动时保留底部操作。
- 同会话复核。子助手负责互动和动作专项，主助手负责衣服、界面、集成及验收。隔离数据，无模型调用、用户文件上传或定时任务。旧包 yuanyuan 有实测，仓库没有早期 yuanyuan-3d 素材，额外的 check_gait.py --legacy 无法运行。未覆盖 Windows 多屏实体机和第三方画风的服装适配。
- Mac 25 组离屏、9 组 Cocoa、成品启动、强制中断恢复和深度严格验签通过。交付副本用隔离的紫色背带装、红色配饰连续两次启动，确认两次截图、配置和退出标记一致。Apple Silicon ZIP 解压复验签名通过，SHA-256 为 d351eccc8c428979d776840a068b7d7b67b5a6fdf948ade9e44bacf73555f78b。本地签名，未做 Apple 公证。
- [Windows CI](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52095237045) 对 fa0dac9 运行 25 组离屏与 7 组 Windows 原生 Qt 检查，核对日志含两次衣橱、六段点播和轻扫测试。成品 EXE 通过启动、重复启动召回、强制中断后恢复等测试。[Windows x64](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52095237045/artifacts/17970431843) 共 57,037,524 字节，SHA-256 为 6ea029017de5285ab415b9754657809fba2d983abbdc295fb2abc63ed2335fc7。未做发行商签名。
- 下载副本已核对 SHA-256、逐文件 CRC 和根目录 YuanyuanPet.exe。对照本期目标验收通过。仅更新 GitHub 开发分支，未合并 main 或发布。

## 2026-12-27 · 桌面生活角

基线 43ddfce，功能提交 f3d7fe0，开发分支 codex/mac-daily。启动及复测沿用文首命令。默认奶油卷毛右键面板或托盘打开「生活角」。原有「回窝小睡」可立即使用。

- 桌宠旁的独立透明图层跟随当前屏幕可用区域和桌宠大小，使用 Qt 不接收输入、不接收焦点标志。默认按需显示，可以常驻或彻底收起。左下、右下两种位置，三套布艺、地毯和玩具可选。本地 living_corner.v1 单键提交，未知字段回退，取消和只读失败保留原状态。
- 约 70 秒未互动且饱食值足够时可主动找球，同一次闲置最多一次。使用已有步态、转身、追球、接球和睡姿，不扣手动互动次数，不发养成奖励，不推迟打盹。玩具离开时隐藏静态球，保留骨头。自由散步关闭时保留手动互动。作息中未设置时长的睡眠在适合移动时接入回窝。
- 修复召回后小窝把缘缘拉回角落的问题。第一轮多屏边界测试的旧替身缺少 corner 属性，补齐后新增取消行程和解除回窝两条断言。check_corner.py 验证预览、取消、只读重试、重开、负坐标、模拟闲置找球与入睡、拖动、专注暂停、静默、全屏信号和召回。check_fitting.py 覆盖真实托盘和面板入口、保存、隐藏和重新显示。
- 同会话复核。子助手负责生活角插画，主助手负责交互、集成、测试与成品核验。生活角演示由隔离的 Qt 窗口帧合成，快进空闲等待。未访问个人存档或调用模型，未增加后台计划任务。
- Mac 26 组离屏及 10 组 Cocoa 检查、启动和异常退出恢复通过。用隔离的左下角蜜桃粉常驻配置和旧穿搭连续启动成品两次，核对数据库、面板截图及退出标记。Apple Silicon 应用和 ZIP 解压副本均通过深度严格验签。ZIP SHA-256 为 40396f7fe2f01a119f2b4e19aafb3338e7c4d6c0153f740dabf95cdebd94542e。本地签名未做 Apple 公证。
- [Windows CI](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52096823030) 在 f3d7fe0 通过 26 组离屏、8 组原生检查，核对两轮生活角专项与 EXE 重复启动、异常中断恢复日志。[x64 附件](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52096823030/artifacts/17971031942) 57,057,138 字节。SHA-256 为 123e7b57b787ae23a461915043d00b95e37445cca6a36455225b9eb800cda288。未做 Windows 发行商签名。全屏使用模拟信号，未覆盖所有实体多屏和不同系统中跨应用点击穿透的实机体验。
- Windows 下载副本 SHA-256 与上传记录一致，ZIP 逐文件 CRC 通过，根目录含 YuanyuanPet.exe。验收通过。仅同步开发分支，没有合并主分支或发布。

## 2026-12-27 · 饭盆、水碗和家具摆放

在 codex/mac-daily 上从 3a372db 迭代。双击解压后的缘缘桌宠.app，Windows 请完整解压后启动 YuanyuanPet.exe。右键默认奶油卷毛缘缘，打开「生活角」→「自由摆放」，选家具点空白处或拖动、方向键微调，再点「使用此摆放」和「保存布置」。面板可直接喂水。

- 自主补给和家具均为本地功能。启用饭盆和水碗、自主吃喝与自由散步时，水分或饱食低于 30，优先补较低的一项，抵达碗边后补到 80。自动补给不占每日首喂、不给互动奖励。旧档补水分初值 80，保留原有离线衰减上限。写入失败不增加数值，两分钟后再尝试。水分与用户的喝水提醒独立。
- 位置按可用桌面比例保存。六件物品可独立摆放，左右切换镜像，可撤销当次摆放和恢复默认。桌面层保持穿透和不激活，专注、静默、全屏信号或关闭时停止自动行程。手动「喂水」原地完成。只使用隔离数据，未访问个人存档、连接模型或增加后台任务。
- 子助手分别完成养成数值及碗的绘制，主助手完成摆放、寻路、动画集成、双平台测试修复与核验。Mac 预览发现原开关对比不足，改成带勾选标记的按钮。使用测试数值从 Qt 窗口逐帧合成动作预览。
- Windows 首轮 52098137436 和本地附加流程复现喂水断言时序问题。冒烟模式每秒模拟一分钟，检查前数值已从 100 变为 99.9167。改为切换动作时同步检查内存与数据库均为 100，另测衰减。极小缩略图和高分屏附加测试发现固定点击偏移与床位相对屏幕中心的断言不适用，改为比例点击和核对实际床位高度。
- 真实 Cocoa 面板完成六件家具选取、确认和保存，另测寻水中途拖动、隐藏、全屏信号和专注均无提前补水。离屏 100%、125%、150%、200% 及 1920 × 1080 配置通过。固定种子 112 抽测 5000 个含负坐标的工作区，30000 个家具边界和 15000 个用餐、休息落点均在可用区域内。以上模拟未替代实体多屏混合缩放、全屏应用切换、Windows 跨应用点击穿透的人工验证。
- 最终验收代码 fe918bf。Mac 的 scripts/verify_mac.py 完成 28 组离屏、11 组 Cocoa、成品启动、异常退出恢复。另用隔离档案连续启动 Apple Silicon 成品两次，确认自定义饭盆、水碗和床位、水分、穿搭与退出标记。应用本体和 ZIP 解压副本通过 codesign 深度严格验签。仅本地签名，未做 Apple 公证。Mac ZIP SHA-256 为 25e2686e21b1dbe220b1fe2af7bca99c1f68c9dd3d7322c3ece465a88a5fba62。
- [Windows CI](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52098359845) 对 fe918bf 完成 28 组离屏和 9 组原生检查。核对日志中两次生活角专项、EXE 重复启动召回、强制中断、重启恢复与正常退出。[Windows x64 附件](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52098359845/artifacts/17971931168) 共 57,078,316 字节，SHA-256 为 133a58e86cdabdd2d65561a1224ce877f3c25110563d2519b5aaa3678e08f5c6。未做发行商签名。
- Windows 下载副本与上传记录 SHA-256 一致，ZIP 逐文件 CRC 完整，根目录存在 YuanyuanPet.exe。仅同步开发分支，未合并主分支或发布。

## 2026-12-27 · 空碗、补给与主动求助

从 981549b 更新到 0e5c3bb，保留旧包和养成存档。解压后在 Mac 打开缘缘桌宠.app，Windows 运行完整文件夹内的 YuanyuanPet.exe。右键奶油卷毛缘缘查看两只碗，也可以从「生活角」即时添粮、加水。

- 原来的无限饭水改为每碗一份，首次升级装满。到达后重新检查需求，在同一事务中扣一份、更新数值与时间。中途拖走不扣，写入失败不改变状态。空碗有碎屑和水滴，桌面、进食尾帧、布置预览、缩略图和补给按钮均区分空满。添满立即生效，不影响家具草稿和手动奖励。
- 先使用可用的饭水，缺少时才走到当前桌面下方中央求助。不会追踪全局鼠标或发送系统通知。点击缘缘回应，可单独关闭「空碗求助」。全局两小时限频，正常存档下跨重启有效。只读失败时仅保留本次运行的冷却。新增抬爪道谢、眯眼回味，支持自动回应、点播和试穿预览。
- 同会话自查。子助手负责饭水事务和空碗绘制，主助手负责行为、界面、动画、整合与核验。check_supplies 覆盖旧档、损坏字段、手动互动独立、空碗跳过、回滚和重启。check_care 驱动真实 Qt 面板，覆盖寻人、拖动中断、开关、点按、只读失败重试、添满、取消布置、空满转换、饭后动作及重新打开数据库后的冷却。另测离屏 125%、150%、200% 缩放通过。check_gestures 验证八段点播、逐帧及中断。仅用临时档案和模拟时钟，演示由 Qt 窗口帧合成，快进了闲置等待。
- Mac 完整执行 scripts/verify_mac.py，30 组离屏、12 组 Cocoa、成品启动、强制中断复原全部通过。附加测试覆盖缺水求助、求助中途进入专注和静默、只读时进程内限频。隔离档案预置空饭盆、满水碗和五分钟前的求助时间，连续启动 Apple Silicon 成品两次，核对库存、时间戳、家具位置、水分和穿搭保留，退出标记正常。应用与 ZIP 解压副本均通过 codesign 深度严格验签。仅本地签名，未做 Apple 公证。Mac ZIP SHA-256 为 53f5a6515f83d2e885abbccf560673f67c1da05e54bffb0b40686c5bbc725b78。
- [Windows 原生 CI](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52102698318) 在 0e5c3bb 完成 30 组离屏、10 组原生检查。日志核对两轮照料流程、八段点播、EXE 重复启动召回、强制中断、重启与正常退出。[Windows x64 附件](https://github.com/ZLX0071/yuanyuan-pet/actions/runs/52102698318/artifacts/17973865780) 共 57,089,474 字节，SHA-256 为 f0f4d16d09ceb0c867b1ecb6e33ed6816909ff3877e2c97ab8a87c6949e78b0c。未做发行商签名。Windows 使用原生 CI，未覆盖真实混合缩放多屏、全屏应用与长时间自然衰减的人工观察。
- 验收通过。Windows 分段下载遇到一次网络错误，自动重试后完整取得文件。校验与上传 SHA-256 一致，ZIP 逐项 CRC 通过，根目录存在 YuanyuanPet.exe。仅同步 codex/mac-daily，没有合并主分支或发布。
