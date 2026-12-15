# 多代理动态技术复验

本流程按[合同](contracts/agent-blind-reproduction-v1.md)和
[S16-03b spike](planning/s16-agent-blind-spike-2026-12-03.md)开发。
框架已随[PR135](https://github.com/Darrenus/tickwitness/pull/135)合并。
首个[真实运行47166999241](https://github.com/Darrenus/tickwitness/actions/runs/47166999241)
请求BigModel的`glm-4-flash-250414`，收到一次HTTPS响应后在action校验停止，
结果 **FAIL**：1次请求、0个有效action、0条主体命令、0个完成判定。
双条件资格没有完成，原模型wire未保存，具体错误及usage不能追溯恢复。
失败诊断已随PR136接受；当前按[暂停合同](contracts/agent-model-execution-hold-v1.md)完成验收与模型入口停止收口，不重跑模型。
首个transport只支持显式确认的HTTPS OpenAI-compatible协议。

## 当前暂停与已接受维护：2026-12-15

[PR136](https://github.com/Darrenus/tickwitness/pull/136)已由Darrenus于2026-12-04T04:19:03Z实际合并为`606dc46a1b9c1d35588e1e08cb736e5bab50dfa1`。其source `bf7c4cfe65eba2b563fac794160618e360550995`、实际CI `fea98c4e19abf259db367d8e5fc81284808a08fc`与merge同tree `f2f0a4ababb701302ef7295945367a6cf99f0f6e`；自身21项检查通过，Engineering为14保留A1＋3实际A2，73项诊断控制与完整包／原日志已核验，原失败和CLOSED证据保留。

[PR137](https://github.com/Darrenus/tickwitness/pull/137)已由Darrenus于2026-12-15T02:08:31Z实际合并为`21bb189336f1eca5b09b1ad6a7dc09b774628eb9`，author／committer均Darrenus。其source `2ae17e3cac68ae4f182d2c71f3278673351ef952`、实际CI `14f9360bfcf23a340b07800e000523ffc25ee2ad`与merge同tree `f0419e44147765278f958d7518488878538885a5`；21项检查通过，8套runtime各实际collected6766、87项无Key控制、4配置G01--G06与两份实际包的4payload相等均已核验。原始日志、平台0执行取消和早期真实失败保留，CLOSED原件不改。

[停止决定](planning/s16-agent-blind-stop-decision-2026-12-15.md)记录对原已终止campaign追加执行为NO_GO；只约束当前准入，不增加observation枚举或否定整个Agent方向。原实际FAIL、维护接受与真人／安全门分别记录。本次文档收口候选仍需自己的远端验证和owner接受。

用户继续要求模型暂停。手动模型workflow已可逆停用为`disabled_manually`；本候选在CLI与`run_campaign`的campaign入口、以及workflow第一步明确拒绝，位于配置／Key读取、Budget／Evidence、网络和容器之前。仅返回`NOT_RUN / PREFLIGHT_REFUSAL / blind_campaign_paused`，不创建输出根或新campaign时钟。没有解锁参数或环境变量旁路；这部分已随PR137取得自身远端资格并接受，controls照常运行。

该拒绝属于调用准入前的停止记录，不是新campaign观察；原47166999241仍FAIL／1请求，15未使用不转为新额度。缺transport的旧campaign反例现也先触发暂停，故不再生成INFRA_UNAVAILABLE observation目录。未来实际推理政策未选择，重新启用workflow本身也不授权推理。M1关闭、真人PENDING、原#134/#48与预算保持。

## 三类结果

| 结果 | 能说明什么 | 不能换算成什么 |
| --- | --- | --- |
| 框架unit与真实Docker控制fixture | 解析、共享预算、超时留证、隔离参数与失败边界 | 没有真实模型行动就不是Agent盲测 |
| 实际两会话AGENT_BLIND_TECHNICAL | 本轮指定初态、实际包和操作的技术观察 | 更广环境支持、真人或统计独立样本 |
| 真人研究与采用 | 人的任务理解、研究决定、3/2激活及复用 | 不能由AI/CI、persona数量或终端日志补数 |

旧alpha_scorecard_v1、kit和真人0/0/PENDING保持原字节。M1产品隔离仍关闭，
测试容器不构成M1或独立安全资格；新方向允许没有真人时继续技术验证。

## 被测对象与盲测范围

首轮使用[原PR94 core-only kit](../research/agent-blind/fixtures/pr94/README.md)，
不是重建wheel或CURRENT132 SDK候选。原件只读；协调器另做损坏副本，两者都
沿用原可信archive pin。Agent只取得公开指南、可信pin、路径和自己的终端历史，
不知道本轮分配初态、隐藏判定材料或另一会话结果。

两会话的容器和可写目录分开，主体无网络，不挂载checkout、token、评估器、
对方trace或共享可写缓存。同VM/内核、同模型的关联性要记录，不能称为两台独立
机器或两名用户。公开示例可能已在训练中出现，不宣称模型从未见过答案。
首轮两个条件也不是依赖冲突的全面矩阵，覆盖范围必须由实际案例证明。

完整包应实际安装、以automation角色操作并提交原scorecard与publication证据，
由主体之外的评估器重验。损坏包应发现原pin不符后正确停止，不能换pin、修包
或伪造成功。仅一句PASS或预写脚本输出不合格；终端trace不被称为对恶意宿主
或模型提供方的密码学执行证明。

首spike只授予可审计命令形态的技术结果：先独立观察原archive的computed digest，
随后按指南完成解压、venv、离线pip和原runner的已识别阶段。损坏条件只对单独的
checksum观察及正确停止可判定；复杂脚本、未识别shell语义或无法绑定的安装顺序
仍保存trace，但归INCOMPLETE，而不是把最终文件布局当成“确实安装／从未执行”。
真实subject执行前也按这套公开阶段做准入：未识别命令不执行，pin未通过不准入
解压／安装；保留Agent的真实请求与拒绝原因。这是本轮有界行动范围，不声称自由
shell或所有开发习惯均已测试。
这限制了首轮可授资格的范围；额外依赖、更多初态和不同开发习惯需后续真实案例
扩展，不能用首轮两个条件提前宣称广覆盖。

## 远端控制与真实运行

[控制工作流](../.github/workflows/agent-blind-controls.yml)在GitHub Actions
Ubuntu24.04 CPU运行unit和真实Docker控制，不传模型secret、不调用模型。
结果明确为CONTROL_FIXTURE_ONLY。保存实际镜像身份、JUnit和可用控制证据；
其成功不能替代动态campaign。原17个Engineering job与SDK32/SAME180s保持原样。

首次运行已完成下列接入步骤。它不是再次执行的操作授权：

1. 确认服务base、model ID和协议；地址不含凭据，桌面localhost不视为runner可达。
2. 将密钥放入Actions secret `BLIND_AGENT_API_KEY`，不要写进聊天、workflow输入、
   prompt或报告。secret只给可信controller，不给主体容器。
3. 从实际控制记录选择可拉取的`repository@sha256:...`，冻结镜像、架构和模型；
   不使用浮动tag或后来同名版本自动代换。
4. 框架PR接受后，首次手动运行[动态工作流](../.github/workflows/agent-blind-campaign.yml)，
   输入已确认base/model/镜像digest并确认fresh-session语义；保存唯一run ID。

缺secret、入口不可达、不支持的协议或隔离不可核验，记录INFRA_UNAVAILABLE／
未执行。未提供入口时不调用任意替代模型，也不以fixture冒充实际Agent。

现在原16次请求已用1次；其余15次是停止后未使用的计数，不是新run的配额。
controller每次invocation新建Budget，未实现跨run持久余额导入；invalid action
按合同立即停止。不得点Re-run、再dispatch、另发推理探针或换模型补为成功。
PR136诊断修复与PR137暂停维护的无模型控制证据均已接受，不更改旧FAIL或原预算。本次停止决定收口不调用真实模型。

共享上限是16模型请求、12主体命令和同一1200s期限；每会话最多8请求、6命令。
模型等待最多45s、命令最多90s，均受剩余总时间约束；cleanup另限180s。实际token
usage缺失记UNKNOWN，不把请求上限说成硬性账单保证。原5/8/11、golden、PR94、
reference24+21=45及600/10/2不变；不跑native、不读confirmation、不耗新研究attempt。

## 留证与回收

finally回收成功、失败和超时容器，证据保留在主体外。下载整个artifact后核对
输入、模型、镜像、命令、raw stdout/stderr、退出状态、完整性、资源入场、前后
库存及独立grader，不只看Agent自述。输出溢出只存有界前缀并标不完整，不能PASS。

PASS只表示合同中两个条件完成。漏trace、预算耗尽或binder不全是INCOMPLETE／
FAIL，基础设施缺失是INFRA_UNAVAILABLE。真人采用、安全、beta和30天复用各自
列出，不随这份技术报告自动改变。

## 失败诊断与安全回复记录

[诊断合同](contracts/agent-model-diagnostics-v1.md)先以
`f7a0cc64a5d41516436d0594e409a6ccd689aec5`实际推送并精确读回，再实施修复。
它不改原动作语法、停止规则或预算；新增修复的远端资格须由当前source取得。

| 记录 | 内容与边界 |
| --- | --- |
| `model/NN-response.redacted.json` | 观测wire的长度、SHA及完整性；不是原始正文，prefix不冒充完整响应 |
| `model/NN-diagnostic.json` | 版本化结构投影：字段presence/type、已知action/verdict枚举、fence标记、长度／指纹，以及validation和安全metadata |
| `model_metadata`事件 | 完整strict envelope解析后、action校验前持久化；usage仅接受声明字段的非负有界精确整数及cached/reasoning明细，不接纳bool／float |
| `model_diagnostic`事件 | 绑定诊断文件路径、SHA与固定stage/code；ACCEPTED只指单个action校验通过 |

阶段分开为transport、response、envelope_json、envelope_shape、credential、
action_json、action_schema和accepted；错误码区分语法、重复字段、非有限数、
编码、缺字段、错误类型、未知字段、越界和凭据回显。JSON位置注明解析scope及
character_offset/line/column，是字符位置，不是原wire的字节位置。

诊断不保存正文preview、command、summary、未知字段名、provider错误prose或
异常原文。返回model仅在安全地等于请求model时原样记录，任意request/response ID
只留指纹或UNKNOWN。已声明的常见凭据编码在action返回前也要拒绝；这不是对
任意covert encoding或恶意provider的通用安全证明，M1仍关闭。

缺失或拒绝的usage不补零。非法／重复键／非有限数／不完整envelope不宽松重解析
来猜usage，明确保留UNKNOWN；安全整数也是provider报告值，不是账单证明。
围栏JSON和无效action仍拒绝，不剥围栏、不执行prose、不推断修正答案或重试。
诊断最多16KiB，计入原32MiB evidence；留证额度／I/O失败保持不完整或其原错误。

远端单元测试用synthetic opener产生固定fixture，诊断文件随control产物保留，
标CONTROL_FIXTURE_ONLY／实际模型调用0。它们不重建首次819B回复，不回填旧usage，
也不使原真实FAIL变成PASS；旧CLOSED证据按其原字节继续保留。
