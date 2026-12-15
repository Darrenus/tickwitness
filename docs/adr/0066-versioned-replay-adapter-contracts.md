# ADR 0066：版本化回放适配器契约与显式协商

日期：2026-12-15，Asia/Singapore。状态：S17-01设计冻结；实现／自身远端验证／owner接受分别以实际PR结果记录。

## 背景

Owner接受PR138并明确选择既有#49／S17-01原12h，先冻结范围再实现。S16的原campaign停止不被改写，beta、真人和安全依赖仍未满足；此明确技术选择允许限定的S17插件契约工作，不代表整阶段依赖自动通过。详见[范围](../planning/s17-adapter-contracts-2026-12-15.md)与[合同](../contracts/replay-adapter-plugin-v1.md)。

现有ReplayPort仅run。Nautilus1.231.0及其监督传输声明capabilities，却没有运行路径调用require；泛型声明并非插件运行时准入。旧application只核输入三项身份，公开extension需要同时核engine三元组。旧result exact schema及评价器都依赖固定engine／semantic，不能插入当前plugin版本改变旧报告解释。

## 决定

domain增加不可变descriptor、requirements、纯协商与结果契约；application用独立DescribedReplayPort和ContractReplayAdapter包住显式trusted factory，保留旧ReplayPort。未知能力／合同版本／pin mismatch在factory前拒绝，真实provider descriptor在run前核对。返回canonical bytes经旧loader重载，核输入、engine和真实事件前缀；不改写报告字节或完成状态。

只接现有replay-dataset资格composition和原Nautilus native资格调用。Native/Subprocess共用固定adapter_id/version，但不是两个引擎。原research reserve／deadline路径、Bounded、worker IPC及SDK不改。没有entry-point扫描、任意module/path导入、SemVer兼容猜测、插件下载或新注册服务；显式provider足够满足本切片的真实扩展点。

公开suite的纯断言可由core包导入，fixture负例与真实Nautilus业务oracle分开；沿原native测试调用接入，不增加重复研究执行。#50指南／参考实现和#51第二适配器决策未选择，后续需要各自用户价值和门槛。

## 后果

契约声明不等于软件供应链、安全或行为资格。支持范围限五类trace；checkpoint／queue需不同合同，不能靠枚举声明“自动支持”。Plugin版本独立精确pin，不写进旧v1结果或environment；旧bytes、reader/comparator/evaluator与已提交历史继续按原义解释。

S17原32h仅12selected＋20UNCOMMITTED，不借用S16／S15／#131容量，actual effort UNMEASURED。原协议共同预算、17jobs/caps与SDK32／同一180s保持；测试／构建／安装／native仅远端CPU。模型暂停，原47166999241 A1 FAIL／1of16和未知用量保留，无新dispatch/probe/reset/refund。M1 DISABLED，真人0/0 PENDING，独立安全NOT_PERFORMED，ALPHA-HOLD；无AWS、原24／ACK重跑、发行或自动下一故事。
