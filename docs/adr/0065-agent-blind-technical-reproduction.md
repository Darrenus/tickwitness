# ADR 0065：独立沙盒中的动态 Agent 技术复验

日期：2026-12-03，Asia/Singapore。状态：记录用户明确要求的新技术方向；框架实现及其自身远端验收／owner接受仍PENDING，实际动态campaign为NOT_RUN。

## 背景

原PR94复验将干净环境中的安装、执行、原始结果与真人参与分开。此前的[交接收尾范围](../planning/s16-fixed-candidate-handoff-2026-12-03.md)规定，没有真实回传或新缺陷时不再扩展工程。用户现在明确要求由执行Agent在独立远端沙盒中按说明书实际操作，以不同初态和完整终端Trace进行盲测；并选择使用已有的其他模型API或远端Agent入口，具体URL／model／协议或SSH入口尚待确认。

这是一项新的前瞻技术验收决定，覆盖旧的“无真人则不选择该技术工作”限制；不修改旧冻结文件或封存证据，也不把原来缺失的真人记录变成已发生。

## 决定

采用已先实际推送、精确读回的[Agent blind reproduction v1合同](../contracts/agent-blind-reproduction-v1.md)：commit `48ed95087a134298b692df54d5f118a094028955`，9694bytes，SHA-256 `e3efd3988e0dbb5f775814e40be6582c607380a79d06adea1ed0e4c2bb54f426`。本ADR记录其理由与边界，不更改合同。

从原[#48](https://github.com/Darrenus/tickwitness/issues/48)余5h选择S16-03b动态技术可行性spike，以[子项#134](https://github.com/Darrenus/tickwitness/issues/134)跟踪，不新增父故事。S16原32h变为15accepted＋5selected＋12UNCOMMITTED（#46原12h）；S15原34h仍20accepted＋14UNCOMMITTED。#131原4h质量维护及交接已闭合，不再借用或重复计账；所有估算均不是实际工时。

技术对象固定为原PR94 core-only kit及其原archive／kit／wheel pins。两个新模型会话分别进入非root Docker容器，使用分离的可写文件系统，无subject网络、共享可写cache、host checkout、token、grader或另一会话Trace。可以共用一台远端VM，但必须记录共享host/kernel，不能称独立机器或统计IID样本。

受测Agent只得到公开说明、任务、可信pins、自己的路径与终端历史，在真实输出返回后选择下一步终端行动。完整归档与损坏副本随机分配给不透露条件的session ID；分配和判定材料留在actor之外。公开文档和模型训练可能含预期结果；“盲”仅指本次隐藏初态、判定材料及另一Agent结果，不保证模型未见过公开案例。

外部判定者独立核验实际安装身份、automation submission、scorecard、发布证据和前后库存。完整条件须使用core CLI可信重验；损坏条件须在原pin不符后阻止安装／解压／提交。只凭Agent说PASS、重写scorecard或事后补Trace不能通过。新观察为`agent_blind_reproduction_observation_v1`、role`AUTOMATION`、scope`AGENT_BLIND_TECHNICAL`；不改变旧`alpha_scorecard_v1`固定external0/PENDING。

## 分阶段的资格

| 阶段 | 能证明的事实 | 不能据此声称 |
| --- | --- | --- |
| 框架／控制回归 | 确定性driver、fake API、实际Docker控制的真实结果；一律标CONTROL_FIXTURE_ONLY | 已有执行模型、动态Agent盲测PASS或两Agent已完成 |
| 实际动态campaign | 明确配置的模型入口、真实新会话、两容器行动／终端原始流和独立grader证据；严格按合同判定 | 外部真人、市场采用、独立安全审阅或M1产品资格 |
| 人类采用与安全 | 依既有人类合同单独取得的真实参与／研究决定／复用／安全评审证据 | 不能从Agent次数、Trace体积或CI绿色推算 |

当前具体入口、model、协议、fresh-session语义和实际image digest尚未绑定，实际campaign保持NOT_RUN，transport尚未达到实际执行DoR。框架可以在等待时实现和远端回归。若实际准入发现入口或隔离不可用，按合同记录INFRA_UNAVAILABLE；不能猜provider、协议、localhost可达性或凭证，也不通过fixture补成真实运行。

## 后果与保留约束

动态技术结果可前瞻承接原技术复验任务；#24旧真人0/0/PENDING、#46的3/2真实激活、非作者人类可用性、参与者研究决定和30天复用仍分别未完成。独立安全仍NOT_PERFORMED，M1 DISABLED/not integrated、M2unsupported。若未来需要改变人类发布前提，须另作明确产品政策决定，不能把automation改名为human；本spike本身不授权beta或自动S17。

campaign的2subjects、16model requests／12terminal commands总额、1200s共同deadline及全部Docker、流量、存储、cleanup限额以合同为准；不得自动重试、加会话或退款补额。终端原始流、所有失败及不完整前缀必须由controller在actor之外保存，缺件／超限不能PASS。这里只要求可审计的行动与输入输出，不将模型私有思维链当作必须交付的Trace。

原5/8/11、golden、PR94、reference24+21=45、600/10/2及已提交历史不变；无native、confirmation、新研究attempt／reservation、refund或reset。原SDK32／同一180s和原17 Engineering jobs/caps不变。所有项目执行／测试／安装／构建仅远端GitHub Actions CPU；不启动AWS、原24项／旧ACK、外联、listener或发行。它是可信测试基础设施，不是产品沙箱或恶意host／provider认证。
