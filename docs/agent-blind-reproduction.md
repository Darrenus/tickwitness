# 多代理动态技术复验

本流程按[合同](contracts/agent-blind-reproduction-v1.md)和
[S16-03b spike](planning/s16-agent-blind-spike-2026-12-03.md)开发。
**实际 Agent campaign 尚未运行**。owner已选择现有其他模型API或远端入口，
具体地址、模型、协议或SSH入口仍待提供。首个transport只支持显式确认的
HTTPS OpenAI-compatible协议；其它入口不得静默当成兼容。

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

真正执行前需要：

1. 确认服务base、model ID和协议；地址不含凭据，桌面localhost不视为runner可达。
2. 将密钥放入Actions secret `BLIND_AGENT_API_KEY`，不要写进聊天、workflow输入、
   prompt或报告。secret只给可信controller，不给主体容器。
3. 从实际控制记录选择可拉取的`repository@sha256:...`，冻结镜像、架构和模型；
   不使用浮动tag或后来同名版本自动代换。
4. 框架PR接受后手动运行[动态工作流](../.github/workflows/agent-blind-campaign.yml)，
   输入已确认base/model/镜像digest并确认fresh-session语义。

缺secret、入口不可达、不支持的协议或隔离不可核验，记录INFRA_UNAVAILABLE／
未执行。未提供入口时不调用任意替代模型，也不以fixture冒充实际Agent。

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
