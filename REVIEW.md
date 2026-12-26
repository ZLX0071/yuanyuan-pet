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
