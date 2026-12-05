# 强基座金融数值推理

**当前结论。** 历史全量回执中，四采样紧凑级联在 FinQA 达 867/1,147，在 TAT-QA 达 621/718，比后者最强固定双模型路径少 5 题。现行权重在独立 TRAIN Hard112 上，单答与四采样接管均为 98/112，单答少用 6.0% tokens；同调用数、同总用量上限的配对差异分别为 −1 和 +1 题。

**当前运行。** 四槽 v3 已验收 FinQA 64 题、TAT-QA 32 题。八臂用量齐全的 FinQA 60 题上，紧凑级联对 DeepSeek 直跑为 46 对 44、115,708 对 122,659 tokens、平均 35.46 对 144.85 秒／题。TAT-QA 紧凑级联为 31/32、33,318 tokens、5.52 秒／题。Qwen4 独立测试结束后，27B 恢复通过验收。一次性监听在 12 月 5 日 17:01 启动正式续跑，从 TAT-QA 偏移 32 领取 64 题，分两个 32 题块验收。运行命名空间为 GB10 `serving/official_k4_bounded_thermal_v3_qwen4_handoff_20261205/`，初次观察时处于预冷阶段。见[同条件计时](#对标提速与温控试跑)。

**Goal 接续。** 联合紧凑 8B 首答已达 FinQA 822/1,147、TAT-QA 605/718。历史统一级联已达 867/1,147 和 621/718。两库全量三轴对标仍需续采，四采样相对同成本 Risk 的独立增益仍需验证。[官方全量准确率与用量](#已有官方全量结果) · [同条件计时](#对标提速与温控试跑)

**对标取舍。** 公开准确率优先引用原文，注明测试范围、训练数据与评分差异。有公开逐题预测时优先重评分和配对。仅当一项关键比较缺少可复用结果，且会影响论文主张时，才补跑原法。已完成的强基线回执及在跑的正式计时用于同条件三轴比较，按验收事件更新。

**方法优先。** 下一次开发比较先检验独立 TRAIN 难题上能否增加正确候选，尤其是四次一致且换遍尺度仍错的题。若候选覆盖不增，避免靠重排或扩大教师预算掩盖。用同一教师池和用量上限对比 Risk，分别看净恢复、错改和成本。新来源臂已有困难组 51 对 53、候选覆盖 57 对 61 的结果；该臂与已测的八采样、等价尺度合票、同值结构分歧规则当前不重跑。

## 联合紧凑主力实验

2026-11-27 启动 3,000 题共享 LoRA。FinQA 1,200 题（单步 728、多步 472），TAT-QA 1,800 题（单步、多步各 900），其中 630 题经执行确认调整了尺度。冻结训练、校准 128 题和难例探针 112 题采用互斥来源，排除官方评测及已登记的 IJCNN 封存来源。训练只使用 GB10，目录为 `~/wzh/research_evidence/finance_frontier_joint_compact_20261127_v1/`，`data/summary.json` 和 `training/run/{PLAN,LIVE,RESULT}.json` 提供证据入口。

以官方 TRAIN 原始文件、训练载体和现役续训计划复核来源。3,000 条训练输入逐条与原始公开题面一致，四槽现役适配器追加的 256 条全部来自这批训练题。按题号、报告、规范表格签名及 FinQA 公司年份构造来源连接后，训练与两库官方共 1,865 题、校准 128 题、难例 112 题均无直接匹配或连通分组交集。见 GB10 `analysis/current_four_slot_training_source_separation_v1.json`。

评测用同一无思考提示、同一共享适配器和统一的「执行终值、尺度」投票规则，选择结果后再按各库官方口径评分。[单请求评测器](compact_consensus.py)记录 `n=1/4/8`、返回用量、隔离引擎的实际 Prefill 和墙时。[GB10 入口](run_joint_compact_gb10.sh)在已核对的单 GPU 租约下运行，退出时恢复原 27B 服务。

训练完成 750 步，用时 68.1 分钟，校内 API 调用为零。来源隔离校准结果见 `serving/calibration_v1/measurements/{summary.json,cases.jsonl}`。

| 校准集 | 贪心 | 四采样 | 八采样 | 实际 Prefill tokens（1 / 4 / 8） |
| --- | ---: | ---: | ---: | ---: |
| FinQA | 12/32 | 12/32 | 13/32 | 43,548 / 44,400 / 45,536 |
| TAT-QA | 80/96 | 79/96 | 80/96 | 75,780 / 78,384 / 81,856 |

384 次调用均有 API 用量和引擎计数。四采样的实际 Prefill 增幅为 2.0% 和 3.4%，两库单题中位耗时 2.1–2.4 秒。相对贪心，四采样在 FinQA 救回一题、错改一题，在 TAT-QA 救回一题、错改两题。四采样公开信号的错题排序 ROC-AUC 为 0.742 和 0.891。FinQA、TAT-QA 分别有 11、6 道一致但错误的题。

复用该 TRAIN 校准面板的同题回执，从四采样增至八采样，至少一个正确候选的覆盖分别从 13→15/32 和 84→87/96。用同一条冻结的最高最小置信度规则重排，正确题号逐题一致，分别为 12/32 和 82/96。TAT-QA 的实测 Prefill 从 78,384 升至 81,856 tokens，生成用量从 10,325 升至 20,568。沿用四采样。见 `analysis/compare_sample_counts_v1/report.json`。

| 官方全量 | 严格可执行正确（贪心 / 四采样） | API tokens（贪心 / 四采样） | 实际 Prefill tokens（贪心 / 四采样） | 单题墙时中位数（秒） |
| --- | ---: | ---: | ---: | ---: |
| FinQA 1,147 | 822 / 813 | 1,534,264 / 1,623,504 | 1,504,530 / 1,533,528 | 3.03 / 3.79 |
| TAT-QA 718 | 605 / 592 | 604,042 / 661,346 | 584,858 / 603,128 | 2.61 / 3.36 |

四客户端评测，所有本地结果均无教师调用。首轮并发初始化失败后按同一方案重跑，全量 3,730 份回执见 `serving/official_v2/measurements/`。贪心相对历史 DeepSeek 直跑，FinQA 增加 56 题（+4.88 pp，[2.07, 7.64]），TAT-QA 增加 7 题（+0.97 pp，[−2.38, 4.21]）。区间按报告簇配对重采样。

对 384 份逐请求校准回执与官方全量四组引擎计数复算，长度为 \(P\) 的同一提示在 \(n\) 条分支上的实际预填充为 \(P+(n-1)[1+(P-1)\bmod16]\)。增加量来自各额外分支重算末尾的 16-token 缓存块片段，既有计数逐组完全吻合。官方四采样在 FinQA 与 TAT-QA 额外计算 28,998、18,270 个输入 tokens，比单答多 1.93%、3.12%；相对每分支分别无缓存计算的 \(4P\) 计数上界，分别节省 74.52%、74.22%。独立请求的墙时由在线记录单独报告。见 `analysis/compare_sample_counts_v1/prefill_components.json`。

跨请求复用是另一项可独立检验的提速。用 GB10 原分词器复现全部 1,865 份请求的提示长度，按连续 32 题、16-token 缓存块、串行访问和无驱逐计算前缀复用上界。原问题在前的布局，FinQA／TAT-QA 可复用 17.40%／26.66% 的提示 tokens。报告字段置前得到 69.28%／28.72%，再按完全相同的公开报告内容相邻排题得到 69.28%／67.25%。这是缓存容量充足时的离线估计。正式计时保留原冻结协议。独立 TRAIN 面板已固定两库各 32 题，各包含 16 份相同表文各两题。分支 `57dd3b48` 提供原提示无跨请求缓存、原提示共享缓存和报告前置聚组的对照入口。候选布局保留原题随机种子，CPU 回归已通过，准确率和在线提速待实测。见 GB10 `analysis/compare_sample_counts_v1/official_cross_request_prefix_upper_v1.{py,json}` 与 `data/report_prefix_train_v1/manifest.json`。

在同一批四条随机候选内，多数投票将首条候选的得分分别从 789 提到 813、从 587 提到 592。贪心首答在两库仍更高。四条候选中至少一条正确的题目分别为 871 和 622 道。

两批原适配器 TRAIN 回执的「贪心／同次四采样首条／投票」分别为 92／90／91（128 题）和 97／87／92（112 题）。同一批 TRAIN194 上，普通续训为 137／133／135，DPO 为 133／132／132。四组均未超过各自的贪心。按组检查，贪心答对而投票错的 3、5、7、1 道里，未生成正确候选的分别为 0、1、1、0 道；无严格多数时回退到首个可执行答案的分别为 2、3、6、1 道。令不同算子／依赖结构各贡献一票的对照相对现有投票依次为 −1、−5、−1、0。共复核 1,256 份原生回执，普通续训和 DPO 共用评测题。复算用 GB10 仓库的 Python 3.12.3；3.11 在 2 份请求的表格平均数中出现浮点末位差异，选答及评分一致。见 `analysis/compare_sample_counts_v1/vote_operator_support_train.{py,json}`。

统一门控主点在 TRAIN 上冻结为四采样、20% 名义预算。官方触发 FinQA 249/1,147、TAT-QA 97/718。统一提示下的 346 份 DeepSeek 回执全部采完，用量完整。复用固定本地四候选，替换为可执行教师答案后，FinQA 得 **866/1,147**（R65/H12，2,211,234 tokens），TAT-QA 得 **618/718**（R30/H4，833,550 tokens）。其中教师用量 587,730 和 172,204 tokens。相同本地答案接历史教师会得到 852 和 615。新回执与配对结果见 `serving/stage2_fresh_v1/`。

**冻结级联。** 一次 vLLM 请求生成四个程序。只给可执行候选投票，票键保留换算后的终值和声明尺度。用最大票数除以总候选数得到一致率，未执行候选仍计入分母。先取严格多数的首条程序，缺少严格多数时取首条可执行程序，作为门控参照。门控按「是否有可执行候选、一致率、参照程序的最低生成 token 对数概率」升序排序。两库共用一个无标签 TRAIN 截点，在 20% 名义上限内接纳整组精确平局，一致率为 1 的题保留本地。实际选答在不足四票一致时改取最低 token 对数概率最高的可执行候选。被接管时，DeepSeek 收到同一公开题面，教师程序可执行时替换本地程序。四槽 v3 首块中，重排改变 2 道题的本地选答，冻结门控触发 3 次。固定原阈值、用重排后程序的置信度重放，该批三道接管均保留。门控与选答分别见 [compact_frontier.py](compact_frontier.py) 和 [live_policy_timing.py](live_policy_timing.py)。

编译器仍含兼容旧 FinQA 提示的缺尺度回退。移除此分支后复放同一批 346 个教师回答，249 道 FinQA 和 97 道 TAT-QA 的提交、表格投影与已采用的编译路径均逐题一致，教师正确数分别为 136、56。本地两库单答和四采样的 3,730 份请求、9,325 个候选也逐条复放，执行结果、选答及门控输入全部一致。现有主表对这条兼容分支的贡献为零。见 `analysis/fresh_vs_archives_v1/{compiler_scale_default_ablation,compact_scale_default_ablation}.json`。

独立分支 `research/finance-uniform-contract` 为紧凑模型和直属教师明确关闭旧 FinQA 尺度回退。用实际分支代码逐项复放上述全部回执以及 384 份 TRAIN 校准请求，所有决策一致，门控阈值从原 TRAIN 回执重算并绑定到新编译器指纹。历史对照及正在跑的首批计时仍使用各自冻结的代码。见 `analysis/fresh_vs_archives_v1/{uniform_contract_parity,uniform_train_gate}.json`。

对三种直跑模型的 5,595 条官方全量归档回执，固定原回复和账本，逐题比较「原解析／统一表示编译／另补旧提示缺省尺度／再加旧百分比换算」。FinQA 的严格可执行正确数依次为 ODA 284／284／325／634，校内 Qwen 398／398／399／751，DeepSeek 390／390／415／766（各 1,147 题）。仅补尺度分别净救 41、1、25 题，旧百分比换算再净救 309、352、351 题。TAT-QA 的原解析为 446／588／583，统一表示后为 505／590／598（各 718 题），两种旧 FinQA 兼容步骤均未改变结果。旧提示与编译契约一同构成历史直跑对照。同一回复的分数差用于归因编译步骤，正式在线对标继续保留历史强基线的既定口径。零新增模型请求，分层结果及复算见 GB10 `analysis/uniform_archived_direct_v1/{replay.py,RESULT.json}`。

同题在线计时两库各完成 24 对。FinQA 上，紧凑级联与 DeepSeek 直跑分别为 18/24、19/24，调用教师 6、24 次，墙时中位数为 2.93、27.03 秒。TAT-QA 的第一次采集因 502 在 10 对停止。相同题目重跑齐 24 对，分别为 20/24、17/24，调用教师 3、24 次，墙时中位数 2.16、7.51 秒，均值 7.33、10.79 秒。TAT-QA 小样本配对区间跨零。346 题教师归档用于全量分数和用量复算，端到端时延按同题在线执行记录。见 `serving/{live_cascade_v1,stage2_fresh_v1,live_tatqa_v3}/`。

尺度训练消融使用相同 3,000 题、模型和优化设置，只将 630 个 TAT-QA 监督尺度 token 从原标注 `percent` 改为执行对齐的 `none`。官方 TAT-QA 从 420 升至 605/718（R198/H13，+25.77 pp，95% 配对区间 [22.11, 29.42]），两臂用量 604,119 与 604,042 tokens。算式相同、尺度不同的 214 对贡献了 189 个恢复、4 个错改，覆盖全部净增。FinQA 从 813 到 822/1,147（R28/H19，+0.78 pp，[−0.35, 1.96]）。见 `scale_ablation_v1/paired_report.json`。

固定原始回执，按「算式来源 × 尺度来源」交换同题输出，顺序为原标注／原标注、原标注／执行对齐、执行对齐／原标注、执行对齐／执行对齐。TAT-QA 官方分数依次为 420、608、416、605/718，FinQA 为 813、814、821、822/1,147。两臂均有可执行候选的 717 道 TAT-QA、1,139 道 FinQA 交换尺度，其余沿用算式来源臂的原判定。固定 TAT-QA 原标注臂的程序，仅交换尺度就恢复 193 道、错改 5 道。结果说明该训练对照的主要增量经由尺度预测实现。608 是同题双回执离线归因分数。见 GB10 `scale_ablation_v1/generated_scale_factor_replay.{py,json}`。

固定各臂的算式和表格投影，遍历五种合法尺度并按参考答案判分。原标注臂与执行对齐臂的离线上界为 631／628，配对有 7 道只在执行对齐臂可通过、10 道只在原标注臂可通过。原标注臂的 211 道严格错题可通过换尺度修回，执行对齐臂剩 23 道。执行对齐臂严格救回的 198 道中，原标注臂有 192 道已生成某个尺度下可得分的算式。训练显著减少尺度交付错误；在冻结的单答程序上，仅改尺度仍达不到 640 题。见 GB10 `scale_ablation_v1/fixed_program_all_scales_replay_v1.{py,json}`。

同调用数 Risk 对照使用同一批四候选，按可执行性与最低生成 token 置信度排序。两臂分别各接管 FinQA 249、TAT-QA 97 道，重叠 182、72 道。补采的 92 份回执用量完整。多数选答下一致性门控与 Risk 分别为 FinQA 866 对 863、TAT-QA 618 对 618。两臂都应用同一本地重排后，分别为 867 对 864（R14/H11，+0.26 pp [−0.62, 1.14]）、621 对 621（R5/H5，[−0.84, 0.84] pp）。Risk 的总用量分别为 2,218,898 和 822,449 tokens。见 `serving/queued_matched_risk_v1/fresh/matched_risk.json`、`analysis/fresh_matched_risk_v1/report.json`。

按已实测教师用量回放等 token 上限，保留两条排序各自的最长前缀。FinQA 的一致性与 Risk 分别接管 249 和 245 题，得 867 对 864/1,147，总用量 2,211,234 对 2,208,035。TAT-QA 分别接管 90 和 97 题，得 622 对 621/718（R5/H4，+0.14 pp [−0.69, 0.98]），总用量 821,801 对 822,449。等用量回放用于对照门控排序，实际部署仍采用冻结接管规则。见 `analysis/fresh_matched_token_v1/report.json`。

隔离于拟合来源的 TRAIN240 对照使用统一编译口径。复用 18 条同提示教师回执，补采 31 条并核对账本，新增 61,206 tokens。两组均各接管 36 次时，一致性门控与 Risk 为 199/240、196/240，总用量为 330,964、316,129。按每组共同 token 上限截断，两者均为 196/240。独立 Hard112 中，TAT-QA 同为 86/96，FinQA 为 10/16、11/16。等调用数时，一致性门控独选的 13 题比 Risk 独选的 13 题多用 14,835 tokens，其中 10,356 来自教师输出。该对照针对接管决策，沿用冻结门控。见 `analysis/train_risk_union_v1/live/{report,exclusive_route_cost}.json`。

在独立 TRAIN Hard112 上，按 `train_full_teacher_v1/analyze.py` 重放固定本地选答及完整同题教师池。本地为 97/112，教师可救回 8 题、可错改 6 题。按参考答案事后只选救回题，8 次接管共用 13,162 教师 tokens，在 11 次调用或 22,117 教师 tokens 的预算内均可达 105/112。冻结一致性门控在这两个预算下均为 98/112，漏掉的 5 道可救回题全部四票一致。该上界用来量化固定教师池的剩余空间，实际门控沿用冻结配置。见 GB10 `analysis/train_full_teacher_v1/routing_budget_ceiling_v1.json`。

用现行权重在 TRAIN128 固定单答阈值，以同一教师池在独立 Hard112 比较。两条路径本地均为 97/112，接管后均为 98/112（逐题互有 1 胜，95% 配对区间 [−2.68, 2.68] pp）。单答／四采样分别接管 12／11 次，用 133,055／141,494 tokens。固定 11 次接管，单答／四采样为 97／98 题，用 131,281／141,494 tokens。按共同的 133,055 总 token 上限，沿各自排序取最长可支付前缀，单答／四采样接管 12／6 次，为 98／97 题，用 133,055／132,100 tokens（差值 +0.89 pp，95% 配对区间 [−1.79, 3.57]）。同预算诊断复用已发生的教师用量，覆盖本地与教师 tokens。两臂还缺同次端到端墙时对比。见 GB10 `serving/official_k4_bounded_thermal_v3/{greedy_gate_comparison,greedy_gate_matched_total_budget}.json`。

在相同 Hard112、11 次接管和教师池下交叉交换本地选答与接管名单。单答与四采样名单重合 10 题。无论以哪组为本地答案，使用单答／四采样名单均为 97／98 题，换本地选答时逐题正误均一致。该操作点的一题增量由接管名单解释。交叉组合是离线归因，四采样名单本身仍需四采样生成。见 GB10 `serving/official_k4_bounded_thermal_v3_overlap_thermal_hold_v1/greedy_gate_factorial.json`。

在同权重的 TRAIN240 回执上，只看四票一致的题，另一次贪心生成在 TRAIN128 的 99 题中仅有 1 道终值分歧，在 Hard112 的 95 题中终值和尺度全数相同。唯一分歧题的教师也答错。两组共有 8 道四票一致的错题可由同提示教师救回，贪心校验均未标出。如果逐题额外发起贪心请求，这些四票一致题分别还需 89,461 和 88,864 个逻辑 tokens（按归档的独立请求计）；预填充共享会改变物理计算量，分歧与救回计数仍为原回放结果。该对照退出统一门控候选。见 GB10 `analysis/train_full_teacher_v1/greedy_unanimous_recovery_v1.json`。

复用完整的 240 条同提示教师回执，在同一紧凑首答上对照作者 Cascade Routing。用 TRAIN128 中按来源分组的 96 题拟合、32 题选成本点，独立 Hard112 上，一致性门控为 98/112、11 次接管、141,494 tokens，作者 CodeMath 估计器为 98/112、10 次、143,869 tokens。分库同为 FinQA 11/16、TAT-QA 87/96，逐题各赢 2 道 TAT-QA；一致性门控在 FinQA 少用 3,634 tokens，在 TAT-QA 多用 1,259 tokens。两种门控的接管交集 2 题和并集 19 题事后回放均得 98/112。换用已实现的执行特征估计器时，作者路由为 97/112、22 次、157,661 tokens。两组作者路由改用共同的可执行采纳规则，正确数均不变。该对照强制使用相同本地首答，冻结后复用教师结果，未测墙时。见 GB10 `analysis/train_full_teacher_v1/matched_author_cascade_v1.{py,json}`。

128 道 TRAIN 校准题上，保留一致答案、分歧时选可执行候选中最低 token 置信度最高者，从四采样多数投票的 91 提至 94（R4/H1），贪心为 92。冻结规则后，在独立的 112 道 TRAIN 题上，FinQA 为 10/16，较多数投票持平，TAT-QA 从 82 提至 86/96（R4/H0），与贪心答对同一批题。复用官方四候选得到 FinQA 813→821（R28/H20）、TAT-QA 592→604（R17/H5）。全部正确性变化落在原定接管集合内。用同一批新教师回执，最终从 866→867、618→621（R3/H0）。实际调用数和 tokens 相同。见 `serving/confidence_recheck_v1/` 和 `analysis/confidence_official_replay_v1/`。

排除与项目探针、已登记表文及 ODA 公开后训练数据检出的重叠后，紧凑级联与各库事先记录的最强固定双模型路径分别为 FinQA 337 对 313/436、TAT-QA 118 对 118/145。报告簇配对 95% 区间分别为 [+1.64, +9.11] 与 [−6.16, +5.63] pp。共同计费组分别节省 11.9% 与 63.8% tokens。仅排除 ODA 公开后训练匹配时，TAT-QA 为 499 对 501/581。此项以原始全量答复作来源敏感性复算，墙时另由同条件计时取得。见 GB10 `analysis/confidence_official_replay_v1/overlap_sensitivity_v1.{py,json}`。

固定同一个本地结果及接管名单，使用同批全量直跑归档中的 DeepSeek 或 Qwen 替换教师答复。FinQA 分别为 853／854，TAT-QA 为 619／617，Qwen 的共同计费用量分别多 17.7%／20.4%。在同一份 97 题接管名单中，事后逐题从两位历史教师的最终结果中选正确者，TAT-QA 上界为 624/718，低于固定双强模型的 626。继续沿用统一 DeepSeek 接管。见 GB10 `analysis/confidence_official_replay_v1/fixed_route_teacher_choice_v1.{py,json}`。

同一原 3,000 题适配器与同一历史 DeepSeek 池的全量消融。两库共用 TRAIN 冻结的 20% 名义阈值，贪心单答按可执行性和置信度接管，得到 FinQA 852/1,147、TAT-QA 621/718，四采样一致性为 853、619。两库合并固定 346 次接管，按单答风险统一排序后，单答为 853、621，实际分配 254／92 次，四采样为 249／97 次。共同计费组单答少用 3.8%／8.2% tokens，两库的配对正确率差区间均跨零。该回放未测现行续训权重的端到端墙时，作为四采样独立贡献的强单答对照。见 GB10 `analysis/confidence_official_replay_v1/greedy_gate_control_v1.{py,json}`。

固定两库合计 346 次接管，交叉交换本地选答与接管名单。按「单答／单答门控、四答／单答门控、单答／四答门控、四答／四答门控」排序，FinQA 为 853／851／853／853，TAT-QA 为 621／622／618／619。TAT-QA 的单答门控在两种本地选答上均多答对 3 题，四采样选答在两种门控上均只多答对 1 题；所有比较的配对区间均含零。交叉格使用两份已采本地输出，单列机制复算。见 GB10 `analysis/confidence_official_replay_v1/sampling_routing_factor_replay_v1.{py,json}`。

使用同一 TRAIN 阈值，低置信单答再追加四采样，两道门控都触发才调用教师。相对固定单答门控，FinQA 为 852→849，TAT-QA 为 621→622，教师调用分别由 245→177 和 90→69。按两次独立本地请求的记录量计费，总 tokens 反而增加 10.0% 和 8.2%。未验证跨请求缓存，暂不部署二次本地生成。见 GB10 `analysis/confidence_official_replay_v1/greedy_then_consensus_v1.{py,json}`。

用当前普通续训适配器的同一批四候选，比较置信度重排、严格多数后取首个可执行、严格多数后用置信度补位。来源隔离的 TRAIN128、Hard112、TRAIN194 三个面板，本地严格正确数依次为 99／96／98、97／94／96、136／135／136。相对置信度重排，锁定严格多数改变 13 道选答，均为 3/4 多数，救回 0 道、错改 2 道。固定原门控与同一批教师回执，前两个面板的三种策略分别均得 103 和 98。教师调用 25／11 次、用量 52,151／22,850 tokens 相同。保留现行选答。见 GB10 `analysis/train_vote_priority_v1/{protocol.json,RESULT.json}`。

固定同一门控，在这 240 道 TRAIN 题上对比答案段 token 均值及去单个最低值后取均值。独立 112 题分别为 96、92，对照 max-min 为 96。未接管的 204 题中，175 题有正确候选，max-min 全部选中；两个均值规则净变化为 0、−2。沿用 max-min，后续配对训练检验正确候选覆盖。见 `analysis/compact_answer_confidence_train_v1/RESULT.json`。

按每个候选最低 token 对数概率的指数加权，把同一执行结果的票权相加。与现有 max-min 重排相比，原适配器的 TRAIN 校准 128 题为 94 对 94，独立 112 题为 94 对 96。普通续训适配器的校准 128 题为 98 对 99，独立 194 题为 134 对 136，两道错改均在 TAT-QA 困难组。复算逐候选复现原评分，零新增调用。沿用 max-min。见 GB10 `analysis/compare_sample_counts_v1/confidence_weighted_vote_train.{py,json}`。

冻结普通续训适配器和四采样选答，独立 TRAIN112 各以 0.60 和 0.30 实测 112 次本地请求。降至 0.30 时，FinQA／TAT-QA 正确数分别持平于 11/16、86/96（R0/H0）。正确候选覆盖从 12→11、89→87，四个候选一致且都错从 3→4、6→8。两档物理预填充均为 108,800 tokens，逻辑总用量为 118,644／118,464 tokens，校内调用为零。沿用 0.60。回执位于 `serving/compact_lower_temperature_train_pair_v1/`，判分复算见 GB10 `analysis/compare_sample_counts_v1/lower_temperature_train_pair_report.json` 和分支 `research/finance-fixed-update-serving`（`a82b2d5f`）。

保持四个候选，从上述两档各取两个，复放 36 种固定索引组合。FinQA／TAT-QA 的平均正确候选覆盖为 11.50/16、87.56/96，均低于原档的 12、89。原档九道四次一致的错题在另一档也没有正确候选。停止混温扩展，优先验证能带来新算式的生成改动。零新增推理，见 GB10 `analysis/compare_sample_counts_v1/mixed_temperature_train112.json`。

在 TRAIN194 上，把操作数限于表文和问句支持的值，另容许常量、正负变换及源文明确单位对应的倍率。放宽后的白名单拒绝了 32 道一致错题中的 2 道全部候选，却也拒绝了 7 道题上所有原本正确的候选。另在 TRAIN128、Hard112、TRAIN194 的现有四候选间做一步或单操作数拼接，保留算子、依赖引用、表投影和尺度。按原评分器验收，三组中没有一道原候选全错的题由拼接获得正确候选。白名单和已有候选拼接均不进入正式配置；后续开发优先扩充程序生成的候选覆盖。零新增推理，拼接复算见 GB10 `analysis/compare_sample_counts_v1/step_splice_train_v1.{py,json}`。

算式结构复放从原 3,000 道 TRAIN 题检索算子序列，在相同依赖与表操作布局下固定本地操作数、表投影和尺度。前三结构在 Hard112 无增量，在 TRAIN128、TRAIN194 各增加 1 道 TAT-QA 题的正确候选，与直接取最高频兼容结构持平，三组均未补回四次一致的错题。停止仅换算子的版本。零新增推理，见 GB10 `analysis/compare_sample_counts_v1/operator_retrieval_train_v1.{py,json}`。[相似案例检索的原论文](https://arxiv.org/abs/2405.13044)

在 TRAIN194 的 48 道原候选全错题上，用已验证参考程序做因子归因。只换算子未修回任何题。保持本地算子、依赖和尺度，仅换参考操作数可额外修回 4/10 道 FinQA 错题和 13/38 道 TAT-QA 错题，这 17 道均不能仅换尺度修回。四次一致仍错的切片分别可修回 3/6、9/26。该复算只定位操作数绑定的改进空间，参考操作数不进入部署。见 GB10 `analysis/compare_sample_counts_v1/reference_factor_train194_v1.{py,json}`。

直接复用冻结的证据排序器，把前三个被原四候选共同遗漏的公开数值用于同一步的一处或两处替换。TRAIN194 的 TAT-QA 正确候选覆盖从 124 增至 130/162，其中 5 道先前四次一致却答错；Hard112 两库覆盖均持平。按证据相关度直接选答在 TRAIN194 没有救回，TAT-QA 错改 75 道。另用相同的 174 个同报告对照组训练程序级配对判别，候选阈值在 TRAIN128 的最佳净变化仍为 −18，按预定选择规则保持原输出。这里的收益限于候选覆盖，停止自动换数及这版打分器。后续验证检索证据能否帮助紧凑模型生成新程序。零新增模型调用，见 GB10 `analysis/compare_sample_counts_v1/{direct_operand_evidence_train_v1,program_evidence_choice_train_v1}.{py,json}`。

证据提示配对入口已在本机与 GB10 通过 10 项 CPU 测试，已部署实验代码 `7eeb6664`。沿用 TRAIN194 原题与控制臂，原提示和最多三条公开表文证据在同一次模型加载中交替，分库平衡，固定 `n=4`、0.6 温度、80-token 上限、随机种子和评分输入，逐请求隔离缓存。用生产置信度规则复算正确率和候选覆盖。离线分词的平均输入增量为 FinQA 121.53、TAT-QA 100.01 tokens／题。对历史 FinQA 共同计费的 1,136 题，级联相对 DeepSeek 的用量余量约 41 tokens／题，假定其余用量相同则全题追加证据会吃掉该余量。配对试验先验收是否提升生成与选答，再评估按需加证据或训练时使用。GB10 入口等待可用独占窗口，预检和复算见 `analysis/compare_sample_counts_v1/public_operand_hints_train194_v1_preflight.json` 与 `score_public_operand_hints_train194_v1.py`。评分默认要求 388 条回执，热停后可用 `--allow-partial` 只复算完整同题配对，单独报告孤立回执和截断尾行。

逐题复算实际冻结的提示文本。在原四候选全错的 TAT-QA 38 题中，保持算式结构与尺度，只用提示数字替换某一步的操作数，事后可增加 5 道正确候选，其中 4 道原四票一致。此前按原候选遗漏值回填的 6 道里保留了这 5 道。FinQA 对应 10 题中同样的定向替换修回 0 道。另按参考程序验证，在单改操作数能救回的 TAT-QA 13 道、FinQA 4 道中，提示分别覆盖 5 道、2 道所需的全部替换数值。参考答案仅用于复算，实际两臂提示继续使用冻结的公开表文。该结果支持原定生成对照，分库报告新候选覆盖、净救回和输入开销。零新增推理，见 GB10 `analysis/compare_sample_counts_v1/{audit_public_operand_hints_train194_v1.py,public_operand_hints_train194_v1_coverage.json}`。

用普通续训的原生四采样回执检验提前停止。两条均可执行且终值及尺度相同就提前选答，否则保留原四采样。取原请求的前两条时，TRAIN128、Hard112、TRAIN194 可提前结束 106、99、169 道，候选数量分别少 41.4%、44.2%、43.6%，本地正确数从 99／97／136 变为 98／97／136。对六个两候选组合取平均，正确数为 98.33／96.67／135.17。历史记录尚无原生两采样或动态采样实测。该回放只估计候选数量与本地得分，实际生成、预填充和墙时需另测，正式接管仍用冻结四采样。见 GB10 `analysis/compare_sample_counts_v1/two_sample_budget_replay_train.json`。

接入固定教师池后，两条一致时提前结束会漏掉 TRAIN128 的 6 次及 Hard112 的 2 次接管，级联正确数分别从 103 降到 100、从 98 降到 97。用 TRAIN128 锁定保护条件（两条候选的最低 token 对数概率均至少为 −0.4848842），拟合组提前结束 92 题并保住 103 题。独立 Hard112 提前结束 95 题，保住 98/112 和全部 11 次接管。按归档的逐候选长度计算，若后两条在取消前尚未生成，可省 5,281 个 tokens，占本地生成量 42.0%、含教师总用量 3.7%。对两组均无来源重叠的 TRAIN194 沿用同一阈值，本地仍为 136/194，预计可省 8,599 tokens，占本地总量 4.3%。该组 30 个原接管位置中有 5 个被提前退出跳过，缺同提示教师回执复核级联得分。完整计算见 GB10 `analysis/compare_sample_counts_v1/two_sample_token_accounting_v1.json`。提前退出的实际收益取决于流式取消时后两条的生成进度。下个可用实验窗口优先验证证据提示能否增加正确候选。

在 TRAIN194 原生回执中，给相同的四个普通续训候选分别补一个同模型或 DPO 适配器的贪心候选。TAT-QA 困难组的正确候选覆盖三者均为 61/98，两种补选的输入与输出用量各自相同。全组覆盖为 146／147／146，唯一增量来自同模型补出的新 FinQA 算式。最低 token 置信度直接比较时，DPO 补选较四采样救回 1 题、错改 3 题。当前不增加这次调用。见 GB10 `analysis/semantic_joint_preference_run_v1/adapter_diversity_replay/`。

重排后剩余的独立 TRAIN 错题中，FinQA 6/6 和 TAT-QA 9/10 都没有正确候选。另用原适配器首答处理 380 道互斥来源的 TAT-QA TRAIN 题（300 道多步）。329 题正确，378 题可执行，得到 49 道可执行错题。加入两库各 49 道按步数匹配的回放后续训 37 步，训练用时 269 秒，校内调用为零。独立 112 题复测中，FinQA 贪心和四采样分别持平于 11/16 和 10/16。TAT-QA 贪心持平于 86/96，四个候选中至少一个正确的题从 87→89/96，增量全为单步题，多数投票从 82 降至 80/96（R1/H3）。沿用原适配器。见 `training/hard_adapt_v1/`、`serving/queued_hard_recheck_v1/paired_report.json`。

复用历史强基线逐题配对。FinQA 的重排级联较历史编译版 Cascade Routing 867 对 806，约 +5.32 pp [2.70, 7.79]，共同计费 1,138 题用量为 2.19M 对 6.36M。TAT-QA 较历史 DeepSeek 直跑 621 对 598，约 +3.20 pp [0.41, 5.89]，共同计费 717 题用量为 0.832M 对 0.988M。最强固定 Qwen→DeepSeek 为 626，TAT-QA 仍少 5 题 [−3.22, 1.91] pp，同题用量为 0.833M 对 2.04M。见 `analysis/fresh_vs_archives_v1/report.json`。这些逐题比较基于已完成的准确率与用量回执，统一在线墙时单独验收。 逐题拆分显示，TAT-QA 领先的固定 Qwen→DeepSeek 独对 39 道，紧凑级联独对 34 道。39 道中 33 道没有严格正确的本地候选，其中 11 道离线换尺度即可得分，另有 5 道未选中正确候选、1 道被教师改错。表文混合题为 181 对 186/205，单表题为 429 对 430/497，纯文本题为 11 对 10/16。单步和多步参考式的净差分别为 −3 和 −2 题。见 GB10 `analysis/confidence_official_replay_v1/tatqa_fixed_cascade_gap_v1.{py,json}`。 固定双模型独对的 12 道表文混合题中，10 道参考推导可以执行并通过官方评分。对照公开文字和表格中的字面数值，8 道的某个本地候选已包含全部可定位参考数值；3 道有只在段落中出现的参考操作数，本地均有候选包含这些数值。同值并不能确认引用坐标，后续训练优先检验如何把已有证据组装成正确算式。见 GB10 `analysis/confidence_official_replay_v1/tatqa_mixed_operand_gap_v1.{py,json}`。 进一步按操作数多重集和步骤结构复算，10 道经验证的表文混合参考中有 8 道的某个候选用到同一多重集。在其中能够仅换尺度通过的 7 道里，3 道原本已有严格正确的候选，4 道原四个候选均错。相同字面操作数也有换遍尺度仍错的个例。来源匹配对照分别报告候选覆盖和固定算式的尺度可修复部分。见 GB10 `analysis/confidence_official_replay_v1/tatqa_fixed_only_operand_roles_v1.{py,json}`。

#### 已有官方全量结果

正确数使用官方全集，tokens 仅计八条策略用量均完整的共同题集，FinQA 为 1,136 题，TAT-QA 为 715 题。成本按百万 tokens 展示。

| 策略 | FinQA /1,147 | FinQA tokens (M) | TAT-QA /718 | TAT-QA tokens (M) |
| --- | ---: | ---: | ---: | ---: |
| 紧凑级联 | 867 | 2.190 | 621 | 0.831 |
| DeepSeek 直跑 | 766 | 2.236 | 598 | 0.986 |
| CAR | 634 | 9.468 | 505 | 4.835 |
| BudgetVerify–GBM | 634 | 4.399 | 510 | 2.318 |
| BudgetVerify–TabFM | 634 | 4.399 | 517 | 2.489 |
| 作者版 Cascade Routing | 806 | 6.344 | 604 | 2.124 |
| Qwen→DeepSeek | 801 | 4.110 | 626 | 2.034 |
| DeepSeek→Qwen | 802 | 2.511 | 613 | 1.121 |

FinQA 对七条基线的配对准确率差区间均高于零，共同计费用量节省 2.08%–76.87%。TAT-QA 对最强固定 Qwen→DeepSeek 少对 5 题，差值区间为 [−3.22, 1.91] pp，共同计费用量少 59.16%。回放采用原 3,000 题适配器和原 TRAIN 门控，八臂成本及逐对区间见 GB10 `analysis/fresh_vs_archives_v1/all_matched_cost.json`。六槽前缀及四槽在线协议使用额外训练 256 道旧题的普通监督臂及其冻结 TRAIN 门控。同条件在线墙时按实际权重另表报告，已验收的首块见[对标提速与温控试跑](#对标提速与温控试跑)。

对八臂计费完整的同一批题，以报告为单位配对重采样 10,000 次，逐对给出准确率和每题 token 差的 95% 联合置信区域。FinQA 的 1,136 题来自 377 个报告，对七条基线中六条同时支持准确率提升和用量下降；对 DeepSeek 直跑的用量差区间为 [−132, 54] tokens／题。TAT-QA 的 715 题来自 277 个报告，对 CAR 和两条 BudgetVerify 同时支持两轴改善；对作者版 Cascade 的准确率差区间为 [−0.71, 5.29] pp。对固定 Qwen→DeepSeek，准确率差区间为 [−3.67, 2.27] pp，同时每题节省 1,521–1,857 tokens。此处采用原 3,000 题适配器回执。分析与结果见 GB10 `analysis/fresh_vs_archives_v1/joint_accuracy_token_ci_v1.{py,json}`（Python 3.12.3），同目录 `joint_accuracy_token_ci_v1_figure.{pdf,png}` 为英文论文图。

外部准确率参照 DCRC 的 DSA-7B 在 FinQA 测试集报告 84.66%，采用 FinQA 与 ConvFinQA 训练集及 1% 容差。原文给出了训练和评分描述，本次未找到可取得的作者权重、逐题预测或评分实现。本项目固定的 1,147 题级联输出在原尺度处理之上仅加 1% 相对容差时为 875/1,147（76.29%）。这一敏感性复算用于核对量级。正式同口径比较仍用上表的严格执行分和同题用量。[DCRC 原文 §4.1 与表 1](https://arxiv.org/html/2605.31064v1#S4.SS1)

TAT-QA 同样有更高的外部准确率参照。Phogat 等在官方 Dev 的 718 道算术题上，出版版表 2 报告微调 Phi-3-Medium 为 93.03%，预印本对应单元为 93.73%。采用出版版数值。其答案比较沿用 0.1% 相对容差与尺度归一的数值评分；Harsha 等在同一子集报告真实训练 93.03%、合成训练 90.80%，原文给出 Python 程序执行流程。尚未定位能把这些结果重评分到本项目严格执行口径的作者适配权重或逐题输出。三篇 PDF、全文及 RIS 已纳入 GB10 文献库。[Phogat 等，Findings 2024](https://aclanthology.org/2024.findings-emnlp.617/) · [数值评分 §4.1](https://arxiv.org/html/2311.14722v1#S4.SS1) · [Harsha 等，FinNLP 2025](https://aclanthology.org/2025.finnlp-1.7/)

Phogat 等的表 5 固定 1,500 道训练题，将其中 500 道 FinQA 换成 TAT-QA 后，Phi-3-Medium 的 TAT-QA 准确率由 85.79% 升至 88.16%，FinQA 由 74.71% 降至 72.44%。TAT-QA 单库 4,878 题的 93.03% 对应 **70.96% FinQA**。本项目比较共享主力时同时报告两库效果，来源对照匹配更新次数和操作链，以检验同数据量下的实际增量。[Phogat 等，表 5](https://aclanthology.org/2024.findings-emnlp.617.pdf#page=7)

固定本项目 718 个已执行的最终答案，按预测与参考各自声明的尺度转换，再用 0.1% 相对容差比较。官方 EM 得 621 题，数值比较得 598 题（相对官方 R7/H30）。两种口径任一通过的并集为 628/718，较官方增加 0.97 pp。该复算只替换评分，保留既有生成、选答和接管记录。GB10 `analysis/fresh_vs_archives_v1/tatqa_phogat_tolerance_replay_v1.{py,json}`。

固定现役全部 1,865 个最终程序，把各评分口径下的尺度乘数编入最后一步并提交空尺度。追加乘法分别触及 FinQA 100 题、TAT-QA 403 题，所有程序仍可执行。FinQA 持平于 867，TAT-QA 由 621 降至 604（R0/H17）；先将原终值按两位小数舍入再乘尺度系数的离线复算恢复全部 17 道。尺度声明承载的评分语义包括舍入顺序，当前方法保留显式尺度。见 `analysis/fresh_vs_archives_v1/base_unit_program_replay_v1.{py,json}`。

将同一 718 题的参考推导通过现有四则 DSL 转写器和评分器离线复放。688 题存在可通过的参考程序，其中 474 题可直接沿用原标注尺度。紧凑级联的 97 道错题中有 81 道可通过；其中四个本地候选全错的 82 道里有 67 道可通过，且有 56 道无需改原尺度。这为继续提高正确算式的候选覆盖提供了直接证据。其余题包含参考式转换失败或执行值不匹配，能否用等价 DSL 表达仍未判定。参考推导仅用于离线归因。见 GB10 `analysis/confidence_official_replay_v1/tatqa_reference_dsl_reachability_v1.{py,json}`。

在四个候选全错且参考式可执行的 67 题中，18 道可通过调整某个候选的尺度得分。其余 49 道中，12 道至少有一个候选写出了参考式的全部数值，5 道达到操作数多重集相同。剩下 37 道的所有候选均缺少至少一个参考数值，其中 1 道含隐式表格聚合。此处比较程序里明写的字面值，重值的来源坐标及等价公式的操作数不可由此推断。训练优先检查数值选择和绑定，其次是同值候选的算式组合。见 GB10 `analysis/confidence_official_replay_v1/tatqa_candidate_repair_taxonomy_v1.{py,json}`。

在这 37 道上，取缺失参考操作数最少的候选，在公开表文的非标签位置查找其缺失数字。19 道可唯一定位全部缺失数字，5 道可全部找到但有同值歧义，13 道至少一个缺失数字无法定位。表文混合的 10 道全部能找到，9 道可全部唯一定位。该复算定位证据可达性，保留参考式可能经隐式计算或采用不同形式的情形。见 `analysis/confidence_official_replay_v1/tatqa_missing_operand_public_evidence_v1.{py,json}`。

固定 346 个接管位置和教师回答，重排后的本地答案经接管由 FinQA 821→867（R62/H16）、TAT-QA 604→621（R24/H7）。在同一对本地答案和教师答案之间按标签作理想选择，上限分别是 883、628。TAT-QA 要超过 626，至少需要净挽回 6 题；教师答案在另外三个本地候选中出现时有 R9/H5，在本地候选之外时有 R15/H2。两类都包含真实恢复和错改，作为接管后的失效诊断。见 `analysis/fresh_vs_archives_v1/teacher_adoption_ceiling.json`。

在仅包含有同提示教师回执的 122 道 TAT-QA 题上，Risk 独选的 25 道有 3 道能救回、2 道会错改。保留 97 道现有接管的全部结果，即使额外补上这 3 道也只到 624/718，仍低于固定 Qwen→DeepSeek 的 626。冻结接管数为 97，在上述 122 道内依据评分事后换题，上界为 631/718，所选教师用量为 144,032 tokens（实际 172,204）。这个上界用于区分漏选和错改。两种门控均未覆盖的 596 道中，固定双模型独有的 33 道正确题里，30 道没有正确的本地候选。见 GB10 `analysis/fresh_vs_archives_v1/tatqa_observed_route_union_headroom.{py,json}`。

用 49 条同提示 TRAIN 教师回执检验通用的采纳约束：本地与教师均可执行且结果不同时，仅在教师引入新出现、能唯一定位且与题干显式冲突的数值时拒绝替换。32 道分歧题中触发 0 次，两种门控的正确数均不变，停止该规则。见 GB10 `analysis/train_risk_union_v1/adoption_grounding_replay.{py,json}`。

TAT-QA 逐题对固定双模型为 34 胜、39 负。接管的 97 题为 60 对 55，未接管的 621 题为 561 对 571。未接管落后 35 题中，31 道的四个候选一致，21 道即使给每个候选遍历合法尺度也无一正确。接管题中教师给出 86 个可执行程序，相对重排后的本地答案救回 24 题、错改 7 题。该分析使用已冻结的官方回执，规划版接管阈值只用 96 题 TRAIN 回执及 20% 名义预算锁定，实际选中 15 题。新旧模型使用相同的选答、门控排序和教师提示，教师回执缺失的题给出得分上下界。见 `analysis/operand_planning_official_v1/ROUTING_PROTOCOL.json`。

逐题核对这 31 道未接管且四路一致的 TAT-QA 差距题，历史直跑回执中两位教师均答对 22 道，仅 DeepSeek 答对 6 道，仅 Qwen 答对 3 道。FinQA 同组 33 道的对应计数为 21、8、4。TAT-QA 在这组题有 28 道已有 DeepSeek 解对的记录。直跑和现行接管的教师提示不同，这项零调用复算用于定位候选覆盖与接管遗漏，部署规则和阈值保持冻结。见 GB10 `analysis/fresh_vs_archives_v1/strong_direct_support_v1.json`。

用 TRAIN128 和独立 Hard112 的同提示教师回执检验一致答复的补充接管。盲采纳可执行教师答案分别为 R3/H5 和 R5/H4。按运算符、操作数和尺度的置信度排序，再与现有最低 token 置信度比较。Hard112 合并两库，补充接管 10 道时语义排序为 R1/H2，原置信度为 R2/H2；接管 19 道时两者同为 R3/H2。TAT-QA 独立组接管 17 道时分别为 R2/H3 和 R2/H2。保持冻结门控，停止扩大置信度读出。零调用复算见 GB10 `analysis/train_full_teacher_v1/semantic_confidence_replay_v1.{py,json}`。

正向数字证据补充以 174 组独立 TRAIN 取数对照拟合两库共享的词面关联排序，优先看与题干更匹配、被四个一致程序同时漏掉的数字。用 TRAIN128 拟合接管效用后，在独立 Hard112 的固定 22,117 教师 token 上限下，一致性、Risk、原效用、加入遗漏信号的效用分别答对 98／97／99／97 题。新增接管的 6 道一致题未带来恢复，且漏掉原效用救回的 2 道 TAT-QA 题。停止扩展本排序。全程复用同提示教师回执，取数排序拟合、效用拟合与独立复核无来源交集。见 GB10 `analysis/forward_evidence_omission_v1/{probe.py,RESULT.json}`。

固定历史教师接管回执，TAT-QA 的 86 份有效教师程序中有 7 份把本地对题改错。保持教师算式并事后枚举合法尺度，可挽回其中 2 份，另可修回双方原本都错的 4 题。尺度干预的理想上界为 627/718。直接把教师尺度换成本地尺度，31 个标签分歧中救回 4、错改 18。主方法保持冻结。见 GB10 `analysis/fresh_vs_archives_v1/teacher_scale_factor_replay_v1.{py,json}`。

复核原始教师回执，TAT-QA 的 11 次未执行均为正常传输。回退后仍错的 7 道包括 3 道生成到 4,096 tokens 后无可见答案、3 道无法定位表格行和 1 道结构无效。单独修复长度终止或 DSL 错误的离线上限分别为 624 和 625。同配置复跑只覆盖其中一道表格行定位失败，仍未修复。

在这 11 道 TAT-QA 题上，历史的不同提示 DeepSeek 直跑回执替代本地答案时救回 0 道、错改 1 道，Qwen 直跑救回与错改均为 0。FinQA 的 23 道对应题分别为 R4/H1 与 R3/H0。同用户提示的在线前缀中，接管失败后回退的题仅有 FinQA 2 道，复用独立直跑也未改变分数。现有回执未显示 TAT-QA 需要单设教师未执行重试，部署继续使用原回退。见 GB10 `analysis/fresh_vs_archives_v1/teacher_noexec_recovery_ceiling_v1.json`。

教师交接对照在真实执行分歧且所有可执行分支共享无歧义、无显式冲突的表格定位时，对比原提示与追加至多两条定位信息。校准 13 题、独立复核 5 题均为 TRAIN。固定本地先答为 10/18，原提示达到 13/18（R5/H2，37,665 tokens），追加定位为 12/18（R4/H2，38,902 tokens）。独立 5 题各得 4 题。36 次调用全部完成，沿用原教师提示。见 `analysis/teacher_binding_pair_v1/live/collection.json`。

在上述相同提示的 18 条教师回执上，若四个候选均可执行，且当前本地选答获三票，仅在教师恰好复现唯一异议票时保留本地答。规则只触发一次，放弃一道正确恢复，13→12/18（R0/H1），沿用原采纳方式。两库另有 288 条来源隔离的历史 TRAIN 教师回执，均使用旧提示。按现行统一编译重放，FinQA 96／48 题的正确数由 59／24 变为 28／12，TAT-QA 仍为 80／42。现行 TRAIN128 与独立 TRAIN112 的 20% 名义预算共选 36 题。其中 18 题已有同提示教师回执，补齐还需 18 次调用。见 `analysis/teacher_binding_pair_v1/live/outcomes.jsonl` 及外部基准目录 `campus_{fit,calibration}_deepseek-v4-flash_v1/`。

TAT-QA 未接管的 60 道错题中，57 道没有正确的四采样候选。固定原程序、遍历五种尺度可使其中 16 道通过官方评分，这给出尺度修复的离线上界。早已锁定的 25% 名义预算会额外接管 28 道三票一致的 TAT-QA 题，按历史教师推演只净增 2 题，FinQA 同一扩宽点净减 2 题。独立 380 道 TRAIN 首答中同程序可改尺度救回 13/49 道可执行错题，另一个 96 道 TAT-QA TRAIN 面板为 3/10。仅靠题干百分比提示或当前尺度置信度补全会误伤对题。八次答案一致仍出错的现象也已在同领域研究中观察到。[Confidently Wrong](https://arxiv.org/abs/2607.11414v2)

Novikova 等在 FinQA 与 TAT-QA TRAIN 上复查全票一致、却与参考不符的样本，人工复核区分模型错误、匹配差异、题意歧义与参考问题。人工样本包括文本查找和算术。本项目的难例筛选用冻结执行器逐个核对合法尺度，再统计教师带来的候选增量。参考答案用于训练信号和离线归因，部署门控只用公开题面与生成结果。原版 PDF 和全文已在 GB10 现有文献库入索引。[Novikova 等，2026 年 12 月预印本](https://arxiv.org/html/2612.04322v1#S4.SS4)

候选生成对照从同一 3,000 题适配器出发，两臂复用相同 384 道 TRAIN 题、题序、微批次与 96 次更新。规划臂只多生成一行至多两个公开证据位置，最终算式和尺度监督逐题一致，输出上限为 80 tokens。已锁定 64 道全新 TAT-QA TRAIN 来源及 32 道 FinQA 回归题。FinQA 中 30 道来源在历史实验中使用过，两库均与本次和原联合适配器训练来源隔离。对照见 `training/planning_v1/`。

两臂训练用时 613 秒和 638 秒，均无校内调用。96 道同题复测中，FinQA 单答同为 21/32（R1/H1），四采样从 22 降到 20/32（R0/H2），四个候选中存在正确答案的题均为 22。TAT-QA 单答和四采样均为 63/64，正确题与候选覆盖完全相同。规划臂 466/480 条输出符合规划行格式。TAT-QA 四采样的总请求用量从 57,042 增加到 62,390 tokens，单题墙时中位数从 3.12 升到 4.19 秒。见 `serving/queued_operand_planning_v1/paired_report.json`。

另用 49 道原 8B 可执行错题与 49 道步数逐对匹配的正确题，复核同一规划模型的四采样。TAT-QA 从 47 升至 55/98（R9/H1），其中原模型错题从 1 到 9（净增 6 道多步、2 道单步），原模型正确题均为 46/49。九个恢复中，三个第一次生成了正确候选，六个选中了对照臂已有的正确答案。只有三个恢复案例的规划坐标对应最终算式中任一操作数，用于评估规划监督与提示的联合效果。总用量从 93,894 增到 102,275 tokens，单题墙时中位数从 3.65 增到 4.86 秒。见 `analysis/operand_planning_challenge_v1/paired_report.json`。两库官方全量本地首答及四采样已排在隔离计时首块之后，候选复核期间沿用现有冻结级联成绩。

按现行置信度重排，TAT-QA 困难集上普通臂与规划臂为 51、54/98（R6/H3）。规划臂 66 道一致答案中有 65 道的最低 token 概率落在规划行。排除该前缀，只用最终程序和尺度计算置信度，规划臂达到 56/98（相对普通臂 R7/H2）。常规 96 题上，普通臂、规划全文置信度、规划答案段置信度分别为 85、82、83。两种置信度在 TRAIN 门控校准上均选中同样的 15 题。官方规划版已启动，原方案及答案段补充对照均在查看本轮官方结果前锁定。见 `analysis/operand_planning_challenge_v1/answer_only_probe_result.json` 与 `analysis/operand_planning_official_v1/ANSWER_ONLY_PROTOCOL.json`。

固定候选总数为四，遍历每道 TRAIN 题的两条普通候选加两条规划候选的全部 36 种组合。困难 98 题中，普通四采样、规划四采样和混采的正确候选覆盖为 58、63、61.47，置信度选答为 51、56、51.81。独立常规 96 题的覆盖均为 85，选答为 85、83、84.5。两条已有生成路径混采未显示出超过两种单路径的收益，无需为此另训一个混合输出模型。这是两种现成提示的等候选数回放，未新增推理。见 GB10 `analysis/operand_planning_challenge_v1/mixed_view_four_draws_v1.{py,json}`。

规划版官方全量现已完成 3,730 个本地请求。FinQA 贪心从 822 降至 789（R16/H49），四采样从 813 降至 784（R37/H66）。TAT-QA 分别从 605 降至 600（R11/H16）、从 592 降至 586（R22/H28）。两库四采样正确候选覆盖仍为 871 和 622 题。每题四采样墙时中位数分别增加 1.02 和 1.09 秒。用同一批历史教师回放，原紧凑版、规划全文版、规划答案段版分别为 FinQA 853、843、845 与 TAT-QA 619、613、620。答案段版发出更多接管请求，新教师覆盖不足以确定全量收益。保留原紧凑模型和冻结门控作为在线对标主力。见 `analysis/operand_planning_official_v1/{report,route_replay,answer_only_route_replay}.json`。

复放未接管且四票一致的官方题。TAT-QA 有 31 道紧凑级联错而固定 Qwen→DeepSeek 对的题，规划四候选覆盖 5 道，现行置信度选答命中 2 道。FinQA 对应 33 道，覆盖 6 道、命中 2 道。若将全部未接管且四票一致的答案换成规划选答，两库分别救回 FinQA 4、TAT-QA 3 道，错改 32/683、13/541 道原对题。该结果定位规划臂的额外候选覆盖与保持损失，继续沿用现行生成。两次复算均复用归档回执，新增模型调用为零。见 GB10 `analysis/operand_planning_official_v1/unrouted_unanimous_gap_v1.{py,json}`。

针对算式结构正确、操作数绑定错误的情况，使用 24 个独立 TAT-QA TRAIN 来源的同单位换值配对，18 道为多步。每对交换两个公开表格值，程序只替换一个绑定。原题与变体各自通过原生评分，交叉提交即使遍历合法尺度仍错。两臂各 208 条记录、52 次更新，编码量均为 213,932 tokens，其中监督 tokens 为 5,488。冻结的 194 道 TRAIN 验证题与新增配对、回放均无来源交集。见 `training/semantic_pair_extension_v1/TRAIN_PROTOCOL.json` 和 `analysis/semantic_pair_extension_v1/EVAL_PROTOCOL.json`。

两臂共收齐 776 条本地原生回执。TAT-QA 困难集上，成对臂的四采样多数票从 48→50/98，正确候选覆盖从 56→58/98，均为 R2/H0。贪心及当前部署的置信度选答均为 50/98，四候选一致且遍历合法尺度仍错均为 23 道。常规集两臂贪心及四采样置信度选答均为 84/96。沿用原紧凑模型，继续检验已排队的减法换序与尺度反例。见 `analysis/semantic_pair_extension_v1/EVAL_REPORT.json`。

用经核验的 TRAIN 参考算式做单一绑定替换，固定算式结构和尺度。困难集 47 道可执行错题中可直接修回的表格取数错误为 3 道。25 道四候选一致的错题中，有 2 道可如此修回、7 道仅需调整尺度、6 道同结构但有多处取数差异、9 道结构不同，另有 1 道单处差异仍未修回。常规集唯一可以直接替换修回的例子来自 FinQA 文本。训练探针同时观察完整候选覆盖与端到端严格正确率。见 `analysis/semantic_pair_extension_v1/OPERAND_HEADROOM.json`。

在单值和仅尺度可修复题以外，固定结构和尺度的两处表格操作数替换额外修回困难集 2/47、常规集 1/11。三道均需同时改同一步的两个数，32 组新配对覆盖这一结构。见 `analysis/semantic_pair_extension_v1/TWO_OPERAND_HEADROOM.json`。

为检验后续样本量效应，从原 3,000 题拟合集的 TAT-QA 来源中按固定哈希抽查 512 条，排除 160 条回放的来源后验证 185 个配对、172 个来源组。已锁定每来源一对的嵌套 64／128 组，两步加减再除分别有 48／70 组。两档与新 24 组、回放和现行评估题无来源交集；它们为原拟合来源增加换值监督。见 `training/semantic_pair_scale_v1/PROVENANCE.json`。

同一批原拟合来源中，另核验 79 个可以同时改变两个独立操作数的来源组，并冻结 32 组，其中 28 道为多步题。程序结构固定、两处同时更新时通过原生评分，漏更新任一处即使遍历尺度仍错。该组与 128 组单操作数数据共享 27 个来源，与首轮 24 组、回放和现行评估题的来源交集为零。见 `training/semantic_compound_scale_v1/PROVENANCE.json`。

为检验算式结构选择，从原始 TRAIN 找到 51 个来源组内的真实问题对。同组两题共享报告、表文及同一组数值证据，程序结构不同；交换两题的程序后遍历尺度仍错。冻结 32 对（TAT-QA 24、FinQA 8），其中主要对照为绝对差额与相对变化。数值证据集合固定，操作数重复次数可以不同。见 `training/semantic_operator_contrast_v1/PROVENANCE.json`。

用同一源分组再找真实取数对照，固定报告、表文、算式结构、常量位置和尺度，两道原题使用不同的唯一定位数值。原程序逐题通过，交叉提交遍历合法尺度仍错。原 3,000 道 TRAIN 中每来源保留一对，得到 FinQA 89 组、TAT-QA 85 组；其中只改变一处绑定的分别有 43 组和 3 组。样本与官方及 TRAIN194 来源隔离，可用于考察多处证据选择。此次只锁定已有样本。见 `training/semantic_grounded_operand_contrast_v1/{prepare.py,pairs.jsonl,PROVENANCE.json}`。

排除已用来源及在跑对照之后，TAT-QA 剩余来源中 46 道经过执行核验的 TRAIN 题覆盖 26 组；15 组有相同上下文的多题，只有 2 对能唯一定位双方操作数，最终满足同结构取数对照的为 0 组。174 组用于旧 TRAIN 上的构造，独立验证沿用来源隔离的 TRAIN194。见 `analysis/unused_tatqa_grounded_pair_feasibility_v1.json`。

另锁定 9 对没有进入原 3,000 题或已排队两臂的 TAT-QA 真实问题作开发验证。九对均为绝对差额与相对变化，交换程序的 18 次执行全部评分失败。来源曾用于未开训的数据准备，使用这些来源训练的模型须另选验证题。见 `analysis/semantic_operator_holdout_v1/panel/manifest.json`。

在原 3,000 题中，固定题目与操作数、交换绝对差额和相对变化，可从 860 道 TAT-QA 和 206 道 FinQA 构造可执行但在全部合法尺度下仍错的反例。按来源和方向锁定 256 条（TAT-QA 172、FinQA 84）。已将原适配器的 9 对真实题诊断排在换值配对实验之后，先量化明确运算混淆再决定是否训练。见 `training/semantic_operator_preferences_v1/PROVENANCE.json` 和 `serving/queued_operator_holdout_base_v1/`。

9 对开发题上，只读取题干中的百分比线索即可判断 18/18 个运算意图。该分数只测意图分类。冻结官方级联的 67 道 TAT-QA 本地保留错题中，只换差额／相对变化且维持原尺度可救 1 道，允许用参考评分选择尺度时可救 7 道。见 `analysis/semantic_operator_holdout_v1/question_only_control.json` 与 `analysis/fresh_vs_archives_v1/operator_swap_headroom.json`。

原 3,000 题适配器在这 18 道真实 TRAIN 题的贪心与四采样下均为 17/18，9 组中有 8 组两题均对，没有把两种运算互相用错。唯一错题选对了减法和单位，但把表中两笔负成本当作正数。该面板没有显示专门训练差额／相对变化选择的空间。见 `serving/operator_holdout_base_v1/measurements/`。

固定算式和尺度，仅将公开表文无同号证据、反号唯一落在无显式冲突单元格的操作数反号。该规则修回上述成本题，在独立 TRAIN112 四采样上从 96 降至 93（R0/H3），在换值两臂的 TRAIN194 上分别保持 134（各 R2/H2）。原 1,800 道 TAT-QA TRAIN 拟合题提供两个方向的执行反例。126 个单操作数变体错误地把表中负数当作正数，123 个错误地把原本正确的正幅度改成表中的负数。两方向的错误变体均在所有合法尺度下无法通过评分。这些计数按变体计。见 `analysis/semantic_pair_extension_v1/signed_operand_inventory.{py,json}` 及 `serving/{confidence_recheck_v1,semantic_control_eval_v1,semantic_pair_eval_v1}/measurements/`。

在当前来源隔离后可用的 133 道 TAT-QA TRAIN 新题中，59 道有经原生评分验证的原程序。只翻一处唯一绑定的符号即可导致所有尺度失败的真实参考，分别来自 2 个应保留负号的来源和 1 个应取正幅度的来源。该规模只支持病例分析，暂不另训符号专用模型。

固定原模型程序的尺度和其余步骤，只交换一步减法的两个操作数，可以离线救回两个来源不重叠的 TAT-QA TRAIN 面板中的 6/49 和 1/10 道可执行错题。五道由负转正，两道由正转负。原 3,000 题中已冻结 128 组对应反例（FinQA 42、TAT-QA 86，来源互异），交换后仍可执行且在全部合法尺度下仍错，其中 14 组的最终符号保持相同。见 `analysis/semantic_pair_extension_v1/train_formula_headroom.json` 与 `training/semantic_operand_order_preferences_v1/PROVENANCE.json`。

将同一组 TRAIN 定义的算式编辑用于冻结官方回执，TAT-QA 67 道本地保留错题中，固定原尺度并用参考答案挑选编辑，可离线救回 5 道，其中 3 道来自减法换序。只修尺度可救 16 道，允许换算式与尺度可在这 16 道之外再覆盖 11 道。本分析固定接管与已采纳教师答案，只用于诊断。见 `analysis/fresh_vs_archives_v1/train_defined_formula_ceiling.json`。

冻结接管名单并继续采纳所有可执行的教师答案，从四个已有本地候选中按金标挑选的上界为 FinQA 874/1,147、TAT-QA 624/718。TAT-QA 未接管的 60 道错题中，52 道四候选一致，只有 3 道已有正确候选。另有 12 道错误的教师答案覆盖了存在正确候选的本地尝试。该事后上界说明单改本地选答不足以超过冻结的 Qwen→DeepSeek（626/718）。见 `analysis/fresh_vs_archives_v1/local_selection_ceiling.json`。

已冻结一个 256 组联合 TRAIN 对照。保留 128 组减法换序，另配 128 组同算式、不同尺度的通过／失败反例。`percent` 与 `none` 两个方向各 41 组，每方向同为 27 道单步、14 道多步。另有 46 组千、百万或十亿尺度反例。256 组来源和报告均互异。见 `training/semantic_joint_balanced_preferences_v1/PROVENANCE.json`。

256 组联合反例的两臂训练均已完成。两臂从原 3,000 题适配器出发，使用完全相同的正例、顺序及 64 次更新。候选在原监督损失上增加 DPO 偏好项，用原适配器的固定参考分数比较两份包含结束符的完整程序。CPU 验证顺序与联合反传的梯度一致，实际分词的最大微批次为 3,602 tokens。普通监督臂和成对偏好臂训练用时 374.55、976.71 秒，校内调用均为零。随后为来源隔离的 TRAIN194 原生评估。评分端固定 `a16e5aa4` 的实际服务代码，290 条归档回执的判定和分数均复算一致。见 `training/semantic_joint_preference_run_v1/TRAIN_PROTOCOL.json`、`analysis/semantic_joint_preference_run_v1/EVAL_PROTOCOL.json` 和 `serving/queued_semantic_joint_preference_v1/`。 [DPO 原文](https://arxiv.org/abs/2305.18290)

当前全量使用的普通监督臂重复训练原 3,000 题中的 256 道（FinQA 42、TAT-QA 214），共有 1,460 个训练来源组。按题号、报告、规范化表格及 FinQA 公司／年份，对两库 13,659 条公开记录构造跨库来源连通组。原始 TRAIN 与官方评测共享 238 个组，实际训练使用的 1,460 个组全部与官方评测隔离。核验覆盖本项目的 LoRA 样本。见 `data/targets.jsonl`、`training/semantic_joint_balanced_preferences_v1/{PROVENANCE.json,pairs.jsonl}` 及 [来源分组代码](benchmark_panels.py)。

两臂的 TRAIN194 共收齐 776 条回执。四采样置信度选答由普通监督的 136/194 降至偏好臂的 133/194（R1/H4）。困难 TAT-QA 为 53→51/98，常规 TAT-QA 为 63→62/64，FinQA 常规题持平于 20/32。困难集正确候选覆盖从 61 降至 53，少的八题中四题变为一致算错。四候选一致且换遍尺度仍错的困难题由 17 增至 25，逐题累加的不同可执行投票结果数由 134 降至 112。见 `analysis/semantic_joint_preference_run_v1/TRAIN194_REPORT.json` 及 `serving/joint_preference_{control,pair}_eval_v1/measurements/`。

原 3,000 题适配器已按相同题序、种子及评分补齐 TRAIN194 的四采样原生回执。原模型／普通监督／DPO 在困难 TAT-QA 为 48／53／51（98 题），常规 TAT-QA 为 63／63／62（64 题），FinQA 为 21／20／20（32 题），合计为 132／136／133。普通监督在困难组恢复 5 题、错改 0 题（+5.10 pp，按报告簇配对的 95% 区间 [1.02, 10.20] pp），在 FinQA 错改 1 题。选择普通监督进入独立 TRAIN128 校准及全量实时对标。见 `serving/queued_semantic_joint_original_n4_v1/TRAIN194_ORIGINAL_N4_REPORT.json`。

用相同原生评分遍历困难组四个候选的全部合法尺度。普通监督恢复的 5 题中，原模型有 1 题已生成正确候选，另 4 题对既有候选换尺度即可通过。允许为任意候选选尺度的诊断上界，原模型、普通监督、DPO 分别为 70／71／65。在四候选一致且全部合法尺度都错的原模型 18 题上，本次普通监督恢复 0 题。此项复算限于 TRAIN194 回执。

备选扩容数据已从原训练来源中选择额外 1,000 个执行验证的 TRAIN 题，排除既有训练题、辅助训练及验证面板，原文件的 3,000 题和顺序逐字节保留。新增 FinQA 单步 80 题，TAT-QA 单步与多步各 460 题，其中 279 道 TAT-QA 的尺度经执行对齐。4,000 题中 FinQA／TAT-QA 为 1,280／2,720，FinQA 占比从 40% 到 32%。原训练器已完成离线分词与核验。训练计划沿用原基座与超参数，单轮为 1,000 次更新，当前仅完成准备。见 `data/joint_scale_4000_v1/manifest.json` 和 `training/scale_4000_v1/run/PLAN.json`。

新增 920 道 TAT-QA 中，915 道与旧训练题共享原表文，913 道在该表文中新增了程序或尺度。109 道与旧题使用相同的数值操作数集合，运行各自程序均正确，双向互换程序在所有合法尺度下均失败。109 道中有 102 道是绝对差额与相对变化，两边同时为多步程序的配对为零。扩容效果仍以独立 TRAIN194 原生评分评估。见 `data/joint_scale_4000_v1/{target_diversity,paired_target_diversity}.json`。

对新增 TAT-QA 监督按同来源复算。920 道中 915 道复用原表文；其中只有 2 道的标准化算式和尺度也曾在同表文出现。460 道新增多步题中，330 道引入该来源此前未见的完整算子序列（317 个来源组），其中 294 道含引用前序结果的除法。341 道新旧算式均有可唯一定位的数据单元格，其中 238 道的新旧定位坐标互不重叠。新增监督主要扩展同来源的算式组合和取数位置，尚未训练 4,000 题版。见 GB10 `data/joint_scale_4000_v1/source_conditioned_operator_replay.{py,json}`。

对新增 1,000 题与旧题回放配成 1,000 对。每对的数据集及步数类型一致，474 对同来源，且旧题无重复。两臂同从 3,000 题适配器暖启动，共用 250 次更新、509 个微批次和 885,448 个填充后 tokens；实际监督为 26,914 对 26,922 tokens。新增与回放分别覆盖 923 和 879 个来源组。该对照隔开新增监督与更新步数，比较的是这两组训练材料的整体效果。GB10 在臂间冷却时生成两份载体并逐字节复验。TRAIN194 的冻结输入与两臂训练计划均通过实际 CPU 校验，训练等待 GPU 空闲。见 `training/scale_4000_v1/fixed_update_extension_v1/manifest.json`，评测分支 `research/finance-fixed-update-serving`（`3944aaf1`）。

复核来源组后，新增 1,000 题的 923 个组均已在原 3,000 题的 1,460 个组中出现。这一轮检验同来源加题。另从旧 TAT-QA 380 题中按题号、报告和表格签名移出与现行 TRAIN194 重叠的 98 道。剩余 282 个独立来源均与原拟合组及四个冻结面板隔离，280 道已被旧模型贪心答对，适合检验训练来源多样性。用两侧一组一题、步数和归一化尺度完全一致的条件，已配成 281 对新来源与旧来源题。既有 240 道同提示教师回执仅给出 15 道本地四候选全错而教师答对的样本，其中 TAT-QA 为 9 道。零调用清点见 GB10 `analysis/source_diversity_matched_train_v1.json` 与 `analysis/train_full_teacher_v1/executed_positive_inventory_v1.json`。现役来源对照见[对标提速与温控试跑](#对标提速与温控试跑)。

对这 9 道 TAT-QA 题遍历本地四候选与五种合法尺度，其中 3 道可用已有算式换尺度修回，6 道需要生成不同的答案候选。在两个独立 TRAIN 面板的 TAT-QA 子集中，各为 3/96 道教师能补充、现有算式换遍尺度仍错的题。两面板继续用于验证。若需收集新监督，先用独立 TRAIN 的本地回执筛选这类错题再调用教师。见 GB10 `analysis/train_full_teacher_v1/tatqa_teacher_beyond_scale_v1.{py,json}`。

281 对 TAT-QA 题和两臂完全相同的 187 道 FinQA 回放题已在 GB10 分词。两臂各 468 题、117 次更新、240 个微批次，实际填充统一为每臂 502,504 tokens。两臂有效回答监督分别为 13,566 与 13,584 tokens。复用原训练编码和微批次实现，CPU 已逐批核对因果预测位置和共同填充宽度。暖启动指向当前普通续训适配器，载体见 `training/source_diversity_matched_v1/manifest.json`。本次仅准备载体，全量对标占用 GPU，旧 1,000 题启动器仍绑定旧清单。

在训练开始前，保留全部 281 个新来源和 187 道共同 FinQA 回放，从已核验的 920 道旧来源扩容题中重新匹配控制组。每来源至多一题，所有配对保持步数与尺度一致，算子序列完全一致的配对由 202 增至 279。控制题均未出现在原 3,000 题或当前暖启动续训的题目中。两臂各 117 次更新、240 个微批次、503,106 个等宽填充 tokens，有效监督 13,566／13,611 tokens。新输入与原配对分别保留，见 GB10 `analysis/source_diversity_operator_match_v1.json` 和 `training/source_diversity_operator_match_v1/manifest.json`。Hard380 剩余 150 个候选来源均已用于其后训练或开发面板，评测继续使用既有隔离划分。

从完整官方 TAT-QA TRAIN 按来源排除已登记的评测、原始拟合、辅助训练和待测配对后，仅余 33 个来源、64 道算术题。原目标编译器全部拒绝，其中 50 道的标注算式未能解析。仅在训练标注侧规范显式百分号、数量单位、括号、负号和空白后，46 道通过原生执行及官方评分，覆盖 26 个来源（28 道单步、18 道多步）。其中 31 道包含显式百分号。保留为后备监督样本，当前训练和部署配置照常。见 GB10 `analysis/unused_tatqa_train_source_inventory_v1.{py,json,targets.jsonl}`。

在 33 道含显式百分号的训练原题上，小数比例常量和显式逐项除以 100 均得到 31 个通过官方评分的目标，终值与尺度逐题一致，程序总步数分别为 39 和 99。仅删除百分号得到 27 个通过的目标，丢掉小数比例处理可通过的 5 道，另救回 1 道。另用 10 个尚未参与拟合的来源冻结 30 条诊断输入，每组仅修改一个唯一可定位的表格数值，分别保留原值、等价改写为小数和提高 2 个百分点。30 个参考程序均通过原生评分，值改变前后的答案互换后即使遍历尺度也无法得分。复算未调用模型，见 GB10 `analysis/tatqa_extra_percent_operand_replay_v1.{py,json}` 与 `analysis/tatqa_percent_triplets_v1/`。

独立入口 `research/finance-source-diversity-worker`（`679dbdd4`）已绑定新配对，并在 GB10 运行 `run_joint_compact_gb10.sh STUDY TRAIN194 LABEL --source-diversity-check` 通过核对。训练模式为 `--source-diversity-train new_source` 或 `--source-diversity-train seen_source`，与正式计时共用调度锁并沿用温控及内存保护。评测以 `--source-diversity-adapter ARM` 核对最终权重和冻结的 TRAIN194，每题 n=1、n=4 各一次，每臂对账 388 次本地请求。当前两臂均待 GPU 实测。

GB10 已登记一次性运行窗口。v3 首块验收且恢复 27B 后，先顺序完成两臂训练和 TRAIN194 实测，验证恢复后自动接回全量计时。调度分支为 `research/finance-k4-source-window`（`85c9e1e4`），本机模拟通过普通续跑、两臂完成、失败后恢复及热停四条路径。复用既有评分器重算 1,164 条历史回执，与原分数一致。新两臂结束后自动生成配对得分和正确候选覆盖，窗口及评分回执位于 `serving/official_k4_bounded_thermal_v3/`。首块保持运行，计时配置、权重、数据集和门控维持冻结。

12 月 4 日，新来源臂完成 117 步训练。TRAIN194 评测在 ACPI 达到 88.2°C 时热停，完整保留 382/388 条请求级回执。单答为 134 对现行 137/194。四采样共同 188 题为 128 对 130，六条未完成回执即使全对也至多 134/194，现行全板为 136。困难 TAT-QA 98 题四采样全部齐全，实际选答为 51 对 53（R2/H4），正确候选覆盖为 57 对 61（R2/H6）。这些是已收回执的准确率比较，未验收该臂完整计量；旧来源臂未开跑。保留半成品与温控回执于 GB10 `serving/{source_operator_new_source_eval_v1,official_k4_bounded_thermal_v3_source_eval_thermal_hold_v1}/`，逐题复算见 `analysis/source_diversity_operator_match_v1_new_partial_thermal.json`。27B 恢复后，原对标从 FinQA 偏移 0 接续，先处理已排队的单答对照及冷却重叠试跑。

12 月 3 日，从两库官方 TRAIN 重建来源分组，复核原 3,000 题和两份 1,000 题载体。TRAIN194 选模与 TRAIN128 定门控各有 194、128 个来源组，两者相互独立，且与三份训练载体均无来源交集。换权重沿用 `fixed_update_extension_v1/ADAPTER_SELECTION_PROTOCOL.json` 的预定要求，现用门控的 TRAIN128 定阈值不使用教师评分。完整教师池另有 128 条与现行四槽题面逐字匹配的已计费用量回执，可用来复算接管得失。

GB10 的 `fixed_update_extension_v1/selection_after_train194_v1/` 已用 388 条现役回执通过预检。两臂完成并各对账 388 次服务请求后，后台进程生成 `ADAPTER_SELECTION_RESULT.json`。从 `research/finance-fixed-update-selection`（`40646a5e`）另建隔离工作树，在原温控监督器下用 `run_joint_compact_gb10.sh STUDY STUDY/data/calibration LABEL --calibrate-selected-fixed-update SELECTION SELECTION_SHA TRAIN128_SUMMARY_SHA` 接续。选回现役权重则退出并沿用原门控。选中续训权重时先采集独立 TRAIN128，待 27B 恢复且 128 条原生回执及请求数对账后发布 `train_gate_handoff.json`。从其中取命名空间及门控摘要交给 `research/finance-k4-selected`（`60b4aca9`）的 `--selected-fixed-update` 入口，进行独立复算与正式计时。新入口已通过本机模拟，GB10 实跑等待选模和首块验收。

12 月 1 日，匹配续训通过 CPU 检查，原定在 FinQA 128／TAT-QA 96 的完整八臂边界开始。前一批在该边界到来前因温控中止，续训与 TRAIN194 的单答、四采样评估均未启动。见同目录 `matched_appointment_00005.log`，评测入口为 `research/finance-fixed-update-serving`（`61812b2e`）。

22:41 重新排入匹配续训。新入口等待无 LoRA v4 的 1,865 道完整配对、服务请求数对账和 27B 恢复，再单独执行两臂原定的 250 次更新及 TRAIN194 的 n=1/4。沿用原有温控、训练和评分约束。两个评测使用同一独立端口，完整验收各需 388 条模型回执与服务请求对齐。原六槽计时数据保持封存。见 `training/scale_4000_v1/fixed_update_extension_v1/matched_after_native_v1/` 和 `research/finance-fixed-update-serving`（`234590c3`）。交接等待调度锁释放，第二个评测臂先冷却再检查准入。四槽评测每组前后核对引擎是否排空及生成用量，最多等待 45 秒，等待单列。已通过 GB10 的 9 项测试和真实数据启动前核对。

12 月 2 日，两库无 LoRA 对照通过 1,865／1,865 个原生请求对账，原 27B 服务恢复。匹配续训首臂在第 21 次更新后因机内热点 88.4°C、90.1°C 连续两次超限终止，无适配器产出，失败时可用内存约 116 GiB。失败回执完整保留。恢复队列在零更新处沿用同一暖启动权重、数据、更新顺序与硬停界限。优化器步间先等待 GPU 排空，按原准入温度在进程内冷却，保留优化器状态，主动训练时间与冷却单列。`91a7e23e` 的 GB10 五项测试、CPU AdamW 对照及两臂真实数据预检均通过；恢复队列已运行，等待温度和 GPU 空闲。见 `fixed_update_extension_v1/thermal_attempt_00001/` 与 `matched_after_native_v1/recovery_protocol.json`。

4,000 题训前入口 `training/scale_4000_v1/run.sh --check` 已验收。`research/finance-scale-adapter`（`2965f58f`）的原生 `--scale-adapter` 已在 GB10 的隔离工作树就位，在获取 GPU 前核对扩容训练回执、固定数据与实际权重。`training/scale_4000_v1/compare_n4.py` 用历史回执验证了七个 TRAIN194 分组的原生评分。普通监督臂在困难 TAT-QA 上的提升已触发备选的退出条件，此轮未启动 4,000 题训练。见 `training/scale_4000_v1/handoff.status.json`。

同一旧门控用于早期难例续训适配器，在 112 道同题 TRAIN 复放中，FinQA 接管从 2/16 变为 6/16，TAT-QA 从 9/96 变为 17/96，两库本地各仅多答对 1 道。预留的 TRAIN128 与原 3,000 题、偏好 256 题和 TRAIN194 均无来源交集，可按名义 20% 为选定的适配器新定阈值。分支 `67ffe58e` 接通重新定阈值后的偏好适配器计时，并让实时和离线复算共用同一选答函数。用 1,865 道归档回执验证，默认选答复现 FinQA 866、TAT-QA 618，统一置信度选答复现 867、621，门控的逐题接管列表完全一致。见 `analysis/compact_answer_confidence_train_v1/gate_shift_replay.json` 和 `serving/queued_semantic_joint_preference_v1/calibrate_selected.sh`。

四候选分歧时改用逐步平均 logprob 的最低值重排，在两批共 240 道 TRAIN 题从 190 降至 187（R1/H4）。原门控未接管的 204 道题正误全部保持。沿用当前重排规则。见 `analysis/compact_answer_confidence_train_v1/STEP_MIN_RESULT.json`。

尺度读出的 CPU 对照使用 412 个独立 TRAIN 来源，五折分组交叉拟合。带置信度和去掉置信度的两种读出，在训练折外均无正净收益的阈值。两个读出按训练规则锁为全部 KEEP，独立 112 题均为 97/112。已有 C3 公开单位规则为 96/112（R0/H1）。独立面板有 3 道同程序、只改尺度可修题，两个读出的替代尺度排序首选分别覆盖其中 1、2 道。对现有四候选回放，合并精确等价的比例和百分数表示，在两批共 240 道 TRAIN 题均未改变票数或选择。见 `analysis/{scale_keep_set_v1/RESULT.json,ratio_vote_v1/report.json}`。

将同一条 TRAIN 定义的比例等价规则用于原 3,000 题权重的两库官方四采样回执。FinQA 1,147 题中有 5 题出现比例与百分数的精确等价值，仅 3 题的最大票数变化。TAT-QA 718 题未出现此类等价值对。两库的选答及严格分完整复现为 813、592，冻结 .2 门控的 249、97 道接管题也逐题一致。这一全量事后诊断使用已存回执，零新增推理。见 GB10 `analysis/ratio_vote_v1/official_replay.json`。

重放 1,800 个 TAT-QA TRAIN 参考程序并遍历合法尺度，630 个被修正的标注尺度全部无法通过官方评分，14 个具备多个通过尺度的程序结果均为零。复用两批共 240 道 TRAIN 题的首答与四采样，分歧时用贪心结果补位的两个规则均未增加正确数。在官方冻结级联保留的 67 道本地错题中，仅 1 道已有同值且严格正确的替代尺度候选，有 46 道遍历四候选及全部合法尺度均错。见 `analysis/{scale_keep_set_v1/train_target_equivalences,compare_sample_counts_v1/greedy_anchor_train}.json`。

同一 ODA 基座的 1,865 条官方思考版回执已逐题核对提示并重放。按上文四档编译口径，FinQA 得 284、284、325、634/1,147，TAT-QA 得 446、505、505、505/718。FinQA 的 325 含旧缺省尺度，634 另含旧百分比换算。思考版已知计费为 4,437,636（另有 1 条缺失）和 2,222,315 tokens。紧凑版相对历史完整编译版增加 188 和 100 题，提示、解码和调用入口均有差异，这组比较衡量完整系统差异。见 `analysis/thinking_compiler_v1/{report.json,cases.jsonl}` 及 `analysis/uniform_archived_direct_v1/RESULT.json`。

为单独估计紧凑训练收益，已排队补跑无 LoRA 的 BF16 ODA。与原 3,000 题紧凑适配器保持同一公开提示、贪心单采样、80-token 上限及评分。新版编译器已逐题复现存量适配器的 822/1,147 与 605/718。对照使用 GB10 现有服务链，在八臂全量计时退出并验收后运行，校内调用为零。见 `research/finance-native-base-control`（`89bcb3ee`）及 GB10 `serving/queued_native_base_control_v1/`。

在旧的同一套 OpenCode 设置和 TRAIN 校准题上，仅关闭思考使 FinQA 从 16/48 降至 8/48（R3/H11），TAT-QA 从 32/48 降至 26/48（R6/H12）。两库请求用量分别从 182,253 降至 88,497、从 152,812 降至 65,843 tokens。该对照用于解释关闭思考的独立效应，官方新旧系统对照另看上段。见 GB10 旧基准 `oda_short_calibration_comparison_v1.json`。

[作图入口](plot_frontiers.py)导出官方准确率—逻辑用量前沿、实测预填充和同题端到端计时。历史基线与本轮测量各自标注，缺失用量的点标作下界。当前预览位于 GB10 `analysis/joint_frontier_v1/`，可用新回执重绘。

[全量计时入口](live_policy_timing.py)的 `--joint-gate` 使用同一八臂配置覆盖官方 1,147/718 题。各题运行编译后 CAR、BudgetVerify 两种头、Cascade Routing、两个固定强模型顺序、DeepSeek 直跑及新级联。正式并发使用 `--joint-workers 4 --joint-isolated-actor-slots`，为各并发槽和运行角色预初始化独立 OpenCode 会话库。启动库锁导致的空回执触发本块未完成，保留费用和尝试记录。逐题墙时包括实际网关排队，末尾不足四题的块单列。分片只累计完整鲜采配对，答案评分在计时后。GB10 入口可用 `--next-joint-timing` 分隔两组参数，共用同一模型服务，结束后恢复一次 27B。实际全量结果待验收。

[三轴前沿导出](plot_frontiers.py)的 `--joint-pareto` 读取两库八臂计时命名空间。在所有策略均有完整用量的同一批题上比较原生正确率、总实测请求 tokens 和平均端到端墙时，并保留完整计时样本的分母、正确数与缺失用量请求数。默认要求完整官方结果。`--allow-partial` 会在图和表中标记已验收前缀。

FinQA 首个四题并发试采的八臂收集用时 1,368 秒，校内实际请求 20 次。TabFM 一次本地调用因并发 OpenCode 争用 SQLite 会话库，在 0.415 秒退出且无生成回执，旧采集器将其记为失败答题。计费齐全的同三题上，四采样级联对 DeepSeek 直跑为 2 对 3，平均端到端墙时 19.62 对 114.77 秒，合计 5,587 对 6,153 tokens。固定 DeepSeek→Qwen 也答对其中 2 题，在这三题的八臂对比中用量最低（4,426 tokens），墙时均值为 31.82 秒。旧批次保留用于诊断。后续正式计时在独立命名空间隔离各并发槽的会话库，用同题同配置从头采集。见 `finance_frontier_benchmark_20261120_v2/joint_full_timing_finqa_k4_v1/shards/00000/` 和 `analysis/joint_pareto_live_k4_v1/finqa_first_pareto.tsv`。

隔离会话库后，两库各验收前四题，每题八臂均有完整计费。FinQA 的四采样级联、DeepSeek 直跑与固定 DeepSeek→Qwen 分别得 3、4、3 题，平均墙时为 16.83、21.46、17.48 秒。TAT-QA 分别得 3、4、3 题，平均墙时为 7.00、19.08、19.85 秒。两库的 CAR 与两种 BudgetVerify 合计占首块计时的 69.2% 与 82.5%，主要耗时在本地长生成。前缀的三轴表与图已导出，范围标记为部分官方题。见 `analysis/joint_pareto_live_k4_v2/accepted_pareto.{tsv,pdf,png}` 与 `finance_frontier_benchmark_20261120_v2/joint_full_timing_{finqa,tatqa}_k4_v2/shards/00000/collection.json`。

原紧凑版的滚动四路计时使用独立分支 `research/finance-steady-timing`，沿用冻结门控和置信度重排。FinQA 首批 32 道题在八臂均有完整用量。紧凑级联为 24/32、52,044 tokens、平均 9.84 秒／题。DeepSeek 直跑为 25/32、57,310 tokens、29.57 秒／题。其余六臂均答对更少、用量更高且更慢，范围为 18–21 题、66,286–263,257 tokens、39.95–439.26 秒／题。首块采集 9,757 秒。

TAT-QA 首批 32 道题中，紧凑级联和 Qwen→DeepSeek 同为 30/32，分别用 33,740 和 76,709 tokens。一次 BudgetVerify–TabFM 的 OpenCode 进程在生成前崩溃，未留下用量。在八臂计费齐全的 31 题上，两者同为 29/31。紧凑级联用 33,140 tokens、平均 3.78 秒／题，Qwen→DeepSeek 用 73,460 tokens、平均 56.90 秒／题。同 31 题上，紧凑级联比其余六臂答对更多、用量更少且更快。首块采集 7,947 秒。两库合表、逐对比较和前沿图见 `analysis/joint_pareto_steady_k4_v1/both_first32_pareto{.tsv,_paired.tsv,.pdf,.png}`。

`research/finance-full-risk-replay`（`6aeac0f3`）用原生四候选与同提示的教师回执复算 Risk。先逐题复现实际一致性门控的分数和用量，再比较相同接管数及共同 token 上限。默认要求两库全量验收。旧协议两库各 32 题的诊断复算中，FinQA 在 52,044 tokens 上限下为一致性 24、Risk 22，实际用量为 52,044、50,112。TAT-QA 在 32,696 上限下均为 29，实际用量为 31,588、32,696。该共享回执对照提供正确率和用量，Risk 独立墙时尚无实测。见 `analysis/joint_pareto_steady_k4_v1/risk_replay_first32.json`。

逐题对齐上述 32 题与早前归档，紧凑级联的正误逐题一致，DeepSeek 直跑从 21 升至 25（R5/H1）。六道翻转题均改了输出尺度，五道恢复题中四道的程序计算值相同。两批使用不同用户提示，系统提示中的工作目录和日期字段也有变化。固定两批回复交叉编译，在通用编译器下为 11→25，在旧编译器下为 21→15。这组差异同时受采集和编译口径影响，全量结论采用同批在线回执。见 `analysis/joint_pareto_steady_k4_v1/finqa_first32_{archive_vs_steady,direct_cross_compiler}.json`。

统一编译版的全量计时使用独立命名空间。工作树为 `3e448f3e`，包含四／六槽与空回执崩溃识别。使用这版复放 384 条校准、3,730 条官方本地回执和 346 条教师回执，所有编译及执行判定一致，原紧凑适配器的 TRAIN 门控文件逐字节一致。普通监督臂的独立 TRAIN128 四采样已就绪，本地得 96/128（FinQA 14/32，TAT-QA 82/96），按两库合并的冻结阈值划入 25 题。已锁定适配器和门控，六槽全量运行于 11 月 28 日启动，写入两库的 `joint_full_timing_{finqa,tatqa}_uniform_steady_k6_control_v2` 独立目录。见 `analysis/fresh_vs_archives_v1/release_3e448f3e/` 和 `serving/queued_joint_timing_uniform_full_v2/`。

普通监督臂 TRAIN128 的引擎计数也吻合单次预填充后重算末块的公式。FinQA／TAT-QA 四采样实际预填充为 44,400／78,384 tokens，生成 3,361／10,363 tokens。见 `serving/joint_preference_control_calibration_v1/measurements/summary.json`。

复核同配置两次 FinQA 首块的 32 题调用回执。紧凑模型的四条原始候选在 31 题逐条一致，选出的终值及尺度在 32 题一致，接管两次均选中同样的 7 题。DeepSeek 直跑两次都正常返回 32 题，用户提示完全相同，线上的系统提示仅工作目录不同。可见文本完全相同 14 题，输入均为 41,741 tokens，输出为 13,564／13,867 tokens。两次 OpenCode 调用墙时中位数为 7.00／6.49 秒。该复核只使用调用回执。见 `joint_full_timing_finqa_uniform_steady_k6_control_v2/shards/{00000,00001}/calls/`。

11 月 28 日停止长时计时并记录降温。Dell GB10 机内热点／GPU／SSD 由 83.5／78.0／68.8°C 降至 50.8／48.0／48.9°C。GB10 的 `~/wzh/thermal/samples.jsonl` 每 15 秒采样，12 月 1 日启用用户服务 `gb10-thermal-monitor.service` 管理开机和异常退出后的恢复。受保护计时在策略之间按温度或约 45 分钟工作间隔进入至少 15 分钟冷却，连续 3 分钟满足 75／70／65°C 才放行。持续越过 88／85／80°C、出现 GPU 热降频或关键读数持续缺失时，停止本实验。冷却时间与逐题墙时分列。[温度守卫](../../scripts/graph/gb10_thermal_guard.py)另存原始读数。

当前队列为 `serving/queued_joint_timing_uniform_thermal_v4/`，官方结果写入 `joint_full_timing_{finqa,tatqa}_uniform_steady_k6_control_thermal_v4`。与停机前版本逐项核对官方题序、八臂、六槽并发、模型、门控及编译口径。FinQA 首块等待约 904 秒后放行。无 LoRA 原版 ODA 对照改由 `serving/queued_native_base_control_thermal_v2/` 等待两库完整验收和冷却后执行。

11 月 28 日，温控版 FinQA 首块 32 题八臂全部验收，用量齐全。紧凑级联为 24/32、56,567 tokens、平均 14.98 秒／题，DeepSeek 直跑为 25/32、55,634 tokens、46.69 秒／题，其余六臂均更慢、用量更多且答对更少。批次总采集 11,750.75 秒，其中温控等待 3,615.04 秒。FinQA 完成后，TAT-QA 加载本地基线权重期间机内最高两次为 91.2、91.8°C，触发硬停，当时 GPU 为 67、66°C，TAT-QA 尚未启动逐题执行。11 月 30 日从已验收的 FinQA 32／TAT-QA 0 接续。模型、编译、门控、六槽和评分均沿用，后续每次只准备一个数据集、至多 32 题，准备前冷却至少 15 分钟，作者级联仍按分片重置随机状态。独立冷却和缓存去重留在逐题计时之外。见该队列的 `attempts/{00001,00002}/` 和 `run_cooled_single_dataset.sh`。 首次冷机接续在首个请求前遇到上次热停遗留的网关锁。确认无研究进程持锁、无待结算请求后归档该锁，6,448 条账本记录字节一致。`attempts/00003/` 已重新放行至 TAT-QA 首块准备前冷却。

冷机接续通过后，模型与基线准备阶段每 15 秒采样观察到的机内最高 82.9°C，未触发热停。TAT-QA 正式计划绑定 718 题，与 FinQA 的槽数、八臂、门控、模型及代码指纹一致，首块于 20:09 放行并生成新回执。

FinQA 首块去重后，用正式三轴导出入口复放，得到八个计费完整的策略点和七组逐对差值。紧凑级联与 DeepSeek 直跑均在该批三轴前沿。图表标记为 32 题已验收前缀；准确率按报告簇配对，跨计时块的墙时区间待有足够的完整块再估计。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_finqa32_pareto{.tsv,_paired.tsv,.pdf,.png}`。

温控版 TAT-QA 首块也已验收 32 题，八臂用量齐全。紧凑级联和 DeepSeek 直跑均为 28/32（配对 R1/H1），用量为 33,281 对 39,521 tokens，逐题平均墙时 9.58 对 46.39 秒。Qwen→DeepSeek 为 30/32、80,543 tokens、96.52 秒，DeepSeek→Qwen 为 29/32、38,404 tokens、37.79 秒。两库的合并三轴图已复验，仍标记为各 32 道的前缀。首次计时后 Qwen 恢复，FinQA 从第 33 题继续准备。无 LoRA 等待入口已改为 `run_cooled_upstream.sh`，能识别冷机计时进程；匹配训练的 `run_arm.sh --check` 已用真实数据通过。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both32_pareto{.tsv,_paired.tsv,.pdf,.png}`。

首块同题回执的误差复算显示，四候选正确覆盖在 FinQA 与 TAT-QA 分别为 22、29 题，当前重排逐题选中。FinQA 的 8 道最终错题均缺正确候选，其中 7 道未接管、1 道接管后仍错。TAT-QA 的 4 道最终错题分别为缺候选且未接管 1 道、缺候选且教师仍答错 2 道、正确本地答被改错 1 道。复算只解释两块已验收前缀。原始分批记时显示，CAR 加两种 BudgetVerify 合计占去除冷却后的首块采集墙时 66.6%（FinQA）和 73.1%（TAT-QA）。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both32_error_path.py` 及两个首块的 `collection.json` 和 `outcomes.jsonl`。

从相同首块的 `collection.json` 区分入槽后逐题墙时和已记录调用窗口。紧凑级联的两项均值在 FinQA 为 14.98／11.98 秒，在 TAT-QA 为 9.58／9.53 秒。DeepSeek 直跑为 46.69／7.89 秒和 46.39／7.82 秒，已记录调用窗口外平均还有 38.80 和 38.56 秒。该差值包含校内请求串行等待及调用窗口外的准备、收尾等时长。原生本地请求与 OpenCode 子进程的计时边界不同，两项均值用于解释部署链路，模型计算量另行测量。

同批监督臂用正式 Risk 复算入口读取原始回执，逐题复现实际紧凑级联的分数、用量和接管数。等接管数时，FinQA 一致性门控和 Risk 同为 24/32（各 8 次），TAT-QA 为 28/32 对 29/32（各 3 次）。以两种策略实际计费的较小值为共同上限后，两库分别同为 24/32 和 29/32，逐题判分一致。一致性门控与 Risk 的实际计费分别为 54,581 对 56,462、31,540 对 32,785 tokens。这是共享教师回执的首块诊断，没有 Risk 的独立在线墙时。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both32_risk.json`。

已验收首块的 64 道题全部运行 CAR 诊断，但没有修订。诊断用量 262,060 tokens，占这批 CAR 用量的 53.3%。用正式 v4 编译器逐条重放同来源隔离的 288 道 TRAIN 拟合／校准回执。在严格正确且可执行的口径下，编译后固定修订对比编译后首答，FinQA 拟合与校准均无救回或错改（44/96、16/48 持平）；TAT-QA 拟合持平于 70/96，校准由 32→33/48（R1/H0）。两库拟合都没有正恢复事件，说明单用编译后标签重拟合不足以打开此 DSL 适配的修订门控。实验固定实际修订选择，沿用正式对标配置。见 GB10 `analysis/joint_pareto_thermal_v4/car_train_contract_sensitivity.{py,json}`。

12 月 1 日，FinQA 增至 64/1,147 题八臂验收，TAT-QA 为 32/718。FinQA 的紧凑级联与 DeepSeek 直跑分别为 51/64 与 49/64（R5/H3），122,861 与 120,611 tokens，平均 20.20 与 53.42 秒／题。作者级联的一次 Qwen 调用退出且未回传用量，最终选答来自本地 ODA。该题保留于计时及评分，八臂共同计费分母为 63，同题紧凑级联／DeepSeek 直跑为 51／49、121,162／119,905 tokens、19.02／53.65 秒。紧凑级联在该前缀比其余六个 FinQA 策略答对更多、用量更少且更快。当前仅有两块 FinQA、单块 TAT-QA，区间和前沿只描述已验收前缀。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_finqa64_tatqa32_pareto{.tsv,_paired.tsv,.pdf,.png}`。

保持每道题的首个 Qwen 请求及现有编译器，去掉后续 DeepSeek 回退后，当前 FinQA 前缀由 42/64 降至 38/64，TAT-QA 仍为 30/32。单模型已记录用量分别为 207,363 和 78,648 tokens，所有首调用用量齐全。该复算保留 Qwen→DeepSeek 原提示及首答，核对完整级联的逐题评分与已验收回执一致。纯 Qwen 没有独立端到端计时，复算只用于准确率与用量参照。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_finqa64_tatqa32_qwen_only.{py,json}`。

FinQA 增至 64 题后，复用正式 Risk 回放与相同教师回执。等接管 15 次时，一致性门控／Risk 为 51／52 题、122,861／118,532 tokens。在共同的 118,532-token 上限下，一致性门控接管 13 次、用 118,480 tokens，仍为 51 对 52（配对 −1.56 pp，95% 区间 [−4.84, 0]）。TAT-QA 首 32 题的等 token 上限结果仍为 29 对 29。未新增推理，比较限于已验收前缀的固定教师回执，Risk 无独立在线墙时。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_finqa64_tatqa32_risk.json`。等接管数时，FinQA 两种策略共同接管 10 题，救回 2 题、错改 1 题。各自独选的 5 题中，一致性门控没有改变正误，Risk 救回 1 道四个本地候选一致但低置信的错题。TAT-QA 的单题差距来自一致性门控独选的一道三票一致题被教师改错。见 `accepted_finqa64_tatqa32_risk_groups.{py,json}`。

TAT-QA 第二块验收后，两库均有 64 道八臂配对题。TAT-QA 紧凑级联为 53/64、67,971 tokens、9.17 秒／题，DeepSeek 直跑为 55/64、90,958 tokens、46.97 秒／题，最准确的固定 Qwen→DeepSeek 为 57/64、181,740 tokens、106.42 秒／题。紧凑级联在两库当前前缀上均位于三轴前沿。等接管 5 次时，TAT-QA 一致性门控／Risk 为 53／54，等 token 上限均为 54（66,230／67,475 tokens），与本地选答的 54 题一致。该回放未新增推理。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both64_pareto{.tsv,_paired.tsv,.pdf,.png}` 和 `accepted_both64_risk.json`。

逐题复验两库各 64 道已验收结果，FinQA 四候选覆盖 52 题，选答正确 50 题，15 次接管救回 2、错改 1，最终 51 题。TAT-QA 四候选覆盖 55 题，选答正确 54 题，5 次接管救回 0、错改 1，最终 53 题。两库各有 3 道相对 DeepSeek 直跑的配对负例，均为四候选无正确答案且未接管。TAT-QA 的 11 道最终错题中有 9 道缺正确候选，另有 1 道选答未选中正确候选、1 道正确本地答被教师改错。复放逐题核对原生请求、编译、执行和已接受的三条强模型结果，无新增推理。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both64_error_path.{py,json}`。对这 9 道 TAT-QA 候选全错题，保持四个程序固定并用参考答案遍历合法尺度，只有 2 道可修回。四个候选结果一致的 6 道里仅 1 道可用尺度修回。相对 DeepSeek 直跑漏接管的 3 道均无法仅换尺度修复。这个上界解释现有候选的误差构成，没有用来选参。见 `accepted_both64_tat_scale_headroom.{py,json}`。

对两库各 64 道已验收题的原生调用做耗时分解。FinQA／TAT-QA 的本地四采样请求平均为 8.56／8.21 秒；其后校验、编译执行和投票平均为 1.6／1.2 毫秒。按全部题计，校内教师 OpenCode 调用窗口平均为 3.53／0.92 秒，未单列的其余墙时为 8.11／0.04 秒。FinQA 接管 15 题、采纳 13 题，TAT-QA 接管并采纳 5 题。其余墙时合计包含等待校内调用串行锁、准备和收尾等开销，分别计时的记录不足以进一步归因。紧凑级联／DeepSeek 直跑两块并发批次的实际计时合计在 FinQA 为 267.38／601.04 秒，在 TAT-QA 为 138.34／540.13 秒。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both64_latency_breakdown.{py,json}`。

12 月 1 日，八臂正式验收增至 FinQA 96/1,147、TAT-QA 64/718，完整计费同题分别为 95、64 道。FinQA 同题中，紧凑级联／DeepSeek 直跑为 73／70 道正确可执行、174,878／183,451 tokens、16.33／59.81 秒每题。紧凑级联的三轴点估计优于其余七法。相对 DeepSeek 直跑为 R7/H4，边际 97.5% 配对区间为准确率差 [−4.40, 10.99] pp、每题用量差 [−347.99, 161.83] tokens、每题墙时差 [−60.91, −31.71] 秒。TAT-QA 紧凑级联仍是用量最少、平均耗时最低的点，准确率低于三种强模型策略。图表已更新，仍为部分官方题。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_finqa96_tatqa64_pareto{.tsv,_paired.tsv,.pdf,.png}`。

在 FinQA 96／TAT-QA 64 的已验收回执上，按相同接管数比较一致性门控／Risk，分别为 73／74 和 53／54 道正确。同 token 上限下分别为 73／74 和 54／54，一致性门控分别少用 5,126 和 1,245 tokens。复算先逐题复现原生执行的一致性门控，Risk 的准确率和用量复用教师回执。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_finqa96_tatqa64_risk.json`。

同日 TAT-QA 第三块冷却期间发现另一项 CUDA 作业，其 GPU SM 利用率约为 28%。本实验退出并恢复 27B 服务。未验收的 32 题保留原始回执，已验收分母保持 FinQA 96、TAT-QA 64。空闲 5 分钟并完成原定冷却后，接续任务于 11:52 在新分片 `00003` 从 TAT-QA 第 65 题开始计时，首条回执和用量已核对。外围进程监测按容器和进程归属区分本实验与外部 CUDA 作业，独立于冻结计时器。见原队列 `attempts/00003/external_compute_stop.json`、`attempts/00004/` 及 `foreign_cuda_a00004.jsonl`。

12 月 1 日 15:19，TAT-QA 第三块八臂通过验收，两库分别覆盖 FinQA 96/1,147、TAT-QA 96/718。第三块采集期间的 886 次归属检查未观测到外部 CUDA 计算。TAT-QA 96 道共同计费题上，紧凑级联与 DeepSeek 直跑分别为 82／84 道严格可执行正确、104,084／135,841 tokens、9.17／70.77 秒每题。准确率差为 −2.08 pp，边际 97.5% 配对区间为 [−8.16, 3.26] pp。最准确的 Qwen→DeepSeek 为 86 道、265,362 tokens、212.56 秒每题。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both96_pareto{.tsv,_paired.tsv,.pdf,.png}`。

在这两库各 96 道的已验收前缀上，保留现有接管与采纳，只在原未接管题中用参考答案选取已有 DeepSeek 直跑成功的替代答案。两库各有 4 道可补回，均为原四票一致题。TAT-QA 的事后上界为 86/96，追平固定 Qwen→DeepSeek；全采纳 85 道未接管一致题的可执行直跑答案则为 R4/H2。该复算用于区分漏接管和候选覆盖，未修改门控。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both96_unrouted_recovery_ceiling_v1.json`。

另一个 FinQA 全量参照是 MoCA-Agent v2，原文报告官方测试 1,147 题 78.29%。发布版默认评分要求执行成功，并允许 1% 相对误差和乘除 100 匹配。固定我们的现有执行与接管结果，严格计分为 867／1,147，仅加 1% 容差为 875，再允许乘除 100 为 899。该复算检验评分敏感性。MoCA-Agent 的逐题输出和同条件成本仍待核验。原文 PDF 与 RIS 已收入 GB10 全文库，复算见 `analysis/fresh_vs_archives_v1/finqa_moca_scoring_sensitivity_v1.{py,json}`。[原文 v2](https://arxiv.org/abs/2606.11537v2) · [评分代码](https://github.com/UBC-NLP/MoCA-Agent/blob/f8004486749f7061e4f426320f71283e66a649a2/mocafin/executor.py#L108-L147)。

2026-12-05 核对了 MoCA-Agent 的 [EMNLP 2026 正式出版记录](https://aclanthology.org/2026.emnlp-main.478/)及作者发布代码。原版加载器可读入官方 FinQA 的 1,147 个唯一题号，顺序与原始数据一致。零新增模型调用。发布仓库未找到原论文逐题预测，作者代码的 `execution_time` 只计程序执行；公开准确率可直接引用，推理用量和端到端延迟留空。

从同一六槽前缀的 Qwen→DeepSeek 回执提取 Qwen 首答，逐题复放固定编译器。FinQA 上，紧凑级联与 Qwen 首答为 73 对 60/96、176,577 对 311,882 tokens；TAT-QA 为 82 对 83/96、104,084 对 246,990 tokens。未接管题沿用实际观察到的 Qwen 路径墙时，需接管的 11 道和 7 道题使用首答调用耗时作下界，从级联墙时减去已知第二次调用耗时作上界。这样得到同批首段 Qwen 的平均时间区间 118.82–139.67、193.22–211.12 秒／题，紧凑级联实测分别为 17.15、9.17。墙时界限限定在当次并发和路径记录，单模型独立请求的计时仍单列。见 GB10 `analysis/joint_pareto_thermal_v4/qwen_direct_prefix_bounds_v1.{py,json}`。 在 Qwen 首答独对的 6 道 TAT-QA 题中，5 道的四个本地候选都没有正确结果，只有其中 1 道可以单改尺度救回。另一道本地已答对，接管后答错。四次采样一致放行了 4 道漏答，其中 3 道可由同批已经执行的 DeepSeek 直答救回。FinQA 的两道 Qwen 独对题也都四次一致但答错，同批 DeepSeek 均答对。见 GB10 `analysis/joint_pareto_thermal_v4/qwen_direct_gap_v1.{py,json}`。

用两库各 96 道已验收题复放一致性门控与 Risk。等接管数时，FinQA 正确数为 73／74（各接管 20 次），TAT-QA 为 82／83（各接管 8 次）。采用共同 token 上限后，TAT-QA 均为 83/96，一致性门控用 102,343 tokens、Risk 用 103,376 tokens。FinQA 结果仍为 73／74。Risk 复算共用实测教师回执，新增推理为零。逐题复算显示，两库各有 4 道相对 DeepSeek 直跑的负例，均为四个本地候选全错且未接管。TRAIN 温度对照结束后，正式队列 `attempts/00005` 从 96／96 沿原配置接续。见 GB10 `accepted_both96_risk.json`、`accepted_both96_error_path.json` 与 `attempts/00004/sampling_handoff.json`。

在同一 96／96 前缀上，改用每题的直跑教师回执作为两条门控的共同池。共同 token 上限下，一致性／Risk 在 FinQA 为 72／73、TAT-QA 为 83／83，与使用实际接管回执优先时的比较方向一致。FinQA 的 20 道原接管题有一条接管回复答对而同提示直跑答错，TAT-QA 的 8 道无正确性翻转。零新增推理，见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both96_risk_direct_pool.json`。两种回放均用真实用量核算。八个在线策略的端到端墙时另见正式计时表。

在上述 192 道已验收题里，固定本地答案及门控，将实际接管的教师回复替换为同一用户提示的 DeepSeek 直跑回复。覆盖 FinQA 20、TAT-QA 8 道接管，冻结级联分别为 73→72 与 82→82。等调用数时，一致性／Risk 在 FinQA 从 73／74 变为 72／73，TAT-QA 仍为 82／83；共同 token 上限下，两者相对排序也未反转。教师用量分别变化 −1,755、+2,798 tokens。该复算记录教师重复作答的变动，不估计端到端墙时。见 GB10 `analysis/joint_pareto_thermal_v4/accepted_both96_teacher_repeat.{py,json}`。

12 月 1 日 17:12，FinQA 第四块在 CAR 首轮运行时，机内热点从 48.8°C 的放行读数升至 88.2／88.7°C，温控停止任务。GPU 为 68.0°C，未读到热降频。该块未落盘逐题调用回执或完成结果，正式验收仍为 FinQA 96／TAT-QA 96。记录见 `attempts/00005/` 与 `thermal_hold.json`。另以独立命名空间通过四槽版本的 CPU 预检，待验证实际热表现。六槽、四槽的墙时各自报告。

原 27B 模型在冷却后恢复可用。无 LoRA 对照两次在共享 GPU 占用期间等待，21:30 连续空闲且温度就绪 181 秒后放行。用同题、同提示、贪心单采样、80-token 上限复算 FinQA 首批 32 题，原版／3,000 题执行对齐适配版为 2／26 道严格可执行正确（R24/H0），输入均为 41,939 tokens，输出为 2,465／747 tokens。原版 26 道因达到输出上限而未交付程序，这组贡献 20 道恢复；3 道已交付但未执行的题全部恢复，另恢复 1 道已执行的错题。适配版 32 道均可执行。该前缀的增量主要来自完成程序交付，待两库全量验证。见 `serving/{native_base_official_thermal_v2,official_v2}/measurements/` 与 `serving/queued_native_base_control_thermal_v2/shared_gpu_wait.jsonl`。四槽正式计时配置已冻结，尚未采集。

固定本机端口的两次运行各有 32 条评测回执，服务各记录 34 次成功生成请求。第二轮在评测请求结束后的 45 秒内仍有额外生成。22:00 独立本机端口的新批次放行，沿用相同温控和评测设置。首批 320 道 FinQA 的评测回执与服务请求数一致。逐题重放，原版／适配版为 5／231（R226/H0），用量为 431,892／414,947 tokens。单步为 5／133（169 题），多步为 0／98（151 题）。226 道恢复中，215 道原版未交付完整程序，8 道原版程序未执行，3 道原版程序执行结果错误。该前缀反映同一 80-token 输出上限的表现。旧思考版同题经通用／旧专用编译得 90／174，实际用量 1,237,289 tokens，提示和解码设置另列。整机计量与两库全量仍在采集。见 `serving/native_base_official_thermal_v{2,3,4}/` 及 `research/finance-thermal-base-control`（`1911c909`）。

同一独立服务批次的前 640 道 FinQA，按冻结题序逐题复核无 LoRA 与 3,000 题适配版的原生回执。同提示、贪心、80-token 上限下，严格可执行正确为 12／454（R442/H0），单步 11／274（351 题），多步 1／180（289 题）。442 个恢复中，418 个原版在上限内未交付，15 个原版交付但不可执行，9 个原版已执行但答错。将原版 595 条长度截断回执按正常结束送入同一编译器，0 条可执行。两臂输入均为 798,291 tokens，生成用量为 50,294／16,724 tokens。见 GB10 `analysis/native_base_delivery_v1/{protocol.json,compare.py,RESULT.json}`。

对同一 640 题联结历史 4,096-token 原版 ODA 回执，其编译后为 343 题，原生解析为 160 题。历史长答编译正确、短原版截断的 313 题中，短适配版答对 282 题。历史长答编译错误、两个短臂均可执行的 9 题中，短适配从 3 提至 7。历史长臂使用自己的提示与解码设置，作为能力参照。见 GB10 `analysis/joint_native_delivery_long_v1/RESULT.json`。

FinQA 全量 1,147 道无 LoRA／适配同题已逐条复核。同一基础权重、提示、80-token 上限和解码下，严格可执行正确为 15／822（R807/H0，+70.36 pp，380 个报告簇的 95% 配对区间 [67.30, 73.32]）。单步 13／515（654 题），多步 2／307（493 题）。807 个恢复中，770 个原版截断、21 个原版不可执行、16 个原版已执行但答错。直接把 1,080 条原版截断回复交给同一编译器，只得 4 条可执行、2 条正确。两臂共用 1,504,530 个输入 tokens，生成用量为 90,394／29,734。见 GB10 `analysis/native_base_finqa_full_v1/RESULT.json`。

12 月 2 日，TAT-QA 全量 718 道算术题收齐并逐条复算。两短臂在同基座、提示和 80-token 上限下为 46／605 道严格可执行正确（R559/H0，+77.86 pp，277 个报告簇的 95% 配对区间 [74.33, 81.16]）。原版 512 道截断、28 道不可执行、19 道已执行却答错后来恢复。固定适配版算式，遍历合法尺度可额外通过 23 道，因此 628/718 是尺度的离线上界。两臂生成用量为 54,754／19,184 tokens，输入均为 584,858。两库无 LoRA 全部 1,865 份原生回执齐全，FinQA／TAT-QA 的引擎实际预填充分别为 1,504,530／584,858 tokens，生成用量与回执计数一致，温控等待单列。见 GB10 `analysis/native_base_tatqa_full_v1/RESULT.json` 和 `serving/native_base_official_thermal_v4/measurements/summary.json`。

12 月 3 日，按官方题号及报告联结三臂的全部 1,865 条回执，并用各自冻结的编译器重评。FinQA 原版短答、历史 4,096-token 原版长答与适配短答分别为 15／634／822，TAT-QA 为 46／505／605。适配恢复的 1,282 道原版短答截断题中，954 道历史长答也正确。两短臂都已执行的题上，FinQA 从 15→31/41，TAT-QA 从 46→65/70，均无错改，其中共有 19 道是历史长答也做错的恢复。固定原版程序和表格投影，遍历合法尺度，FinQA 的 16 道恢复中有 15 道仍无法用原版程序答对，TAT-QA 的 19 道恢复中有 17 道可通过换尺度答对，其中 8 道实际只改了尺度。该分组依据两臂的执行结果，用于区分已执行错题的恢复机制。见 GB10 `analysis/joint_native_delivery_long_v1/executed_recovery_factor_v1.{py,json}`。原版到适配短答的逐题实测墙时中位数为 FinQA 6.893→3.027 秒、TAT-QA 6.383→2.611 秒。原版历史长答沿用存档提示、解码和运行链路，用于解释交付与解题能力的关系。同设置短臂是训练增量的主对照。见 GB10 `analysis/joint_native_delivery_long_v1/{compare_full.py,FULL_RESULT.json}`。

复核六个已验收的八臂计时块。FinQA 三块本地生成请求分别为 172、171、166 次，TAT-QA 为 177、178、172 次，合计 1,036 次，与六份服务 HTTP 200 访问日志逐块相符。两处尾部显示仍有运行请求的统计样本均早于已登记的最后一次本地调用结束。该复核以已保存的访问计数和时间戳为依据。

TRAIN240 收齐 49 份可复用回执和 191 份新增回执（263,641 tokens）。用来源隔离的 TRAIN128 拟合净收益／成本排序，在 Hard112 上比较相同本地答案。单跑本地为 97。实际接管数固定为 11 时，一致性门控／Risk／净收益排序为 98／97／99，教师用量为 22,850／22,117／25,345 tokens。用同一 22,117 教师 token 上限，各保留排序的最长可支付前缀，三者分别用 10／11／9 次调用，得分仍为 98／97／99。净收益排序较一致性为 R1/H0，95% 配对区间 [0.0, 2.68] pp。全量接管也得 99（R8/H6），使用 163,005 教师 tokens，低预算净收益排序使用 21,647。三种排序在 11 次预算均遗漏 5 道一致作答但教师能救回的错题，公开证据复算为纯尺度错误 2 道、期间顺序或基期错误 2 道、漏算分母项 1 道。沿用冻结门控进行官方计时。见 `analysis/train_full_teacher_v1/{utility_protocol.json,RESULT.json,live/report.json}`。

同一适配器与教师池的 TRAIN-only 复算检验四路同值时是否存在程序结构分歧。TRAIN128 的 99 道一致题中 12 道答错，3 道可由教师恢复。Hard112 的 95 道一致题中 9 道答错，5 道可恢复（FinQA 1、TAT-QA 4）。八道可恢复题的四路程序与有效输入在规范化前就完全一致。Hard112 仅一道有原始差异，规范化后相同且本地与教师均正确。此面板上的同值异构触发器最多新增 0 道恢复，后续仍以扩展正确候选覆盖为主。见 GB10 `analysis/train_full_teacher_v1/screen_unanimous_programs.py`。

仅用公开问题和表格在独立 TRAIN194 筛查期间方向信号。明确给出期间顺序、指标行和两年列均唯一、尺度可判定的题只有 TAT-QA 1 道，FinQA 0 道。期间方向保留为误差分析，本轮的模型增量通过匹配续训检验。

在同一 TRAIN194 面板上绑定三组四采样原生回执。现行、新例和回放权重分别在 146、147、147/194 题上至少产出一个正确可执行候选。查看全部 12 个候选的事后覆盖上界为 151/194。将四次采样固定拆为现行权重两条和任一续训权重两条，按所有等概率子集复算的期望覆盖分别为 145.25 和 145.14，低于现行权重四采样的 146。TAT-QA 常规 64 题三方逐题覆盖一致，均为 63。复算只用已有 TRAIN 回执。

旧规划配对中，仅用请求前可见的表格数值密度选择是否启用规划。用困难组的无标签中位数 17.5 定阈值，困难 98 题从 51 到 53，独立常规 96 题从 85 降至 83（R0/H2）。该规则不接入现行级联。

四槽隔离计时分支已通过预检。服务使用独立本机端口，基线与门控按原校准回执核对，实际端口和容器单列。新增请求数对账在结果写入前执行，用六个历史分片重放通过，并验证能拒绝额外请求。新命名空间尚未采集。原六槽六块平均实际执行 135 分钟、批内冷却 53 分钟。CAR 和两种 BudgetVerify 占执行墙时的 65.6%。四槽用于改善热稳定性，提速需实测。见 `serving/queued_joint_timing_uniform_thermal_v4_k4_isolated_control/` 与分支 `research/finance-k4-port-isolation`（`da0a4fc7`）。

### 对标提速与温控试跑

四槽正式对标的 Windows 监听器按文件事件记录两库八臂成套题数，重连时只补记最新已验收进度，完成和异常退出才弹窗。GB10 独占推理，本机并行用成套回执做统计和论文图表。

12 月 5 日 14:55，FinQA 第二块验收，前缀增至 64 题，TAT-QA 保持 32 题。FinQA 八臂共同计费的 60 题上，紧凑级联／DeepSeek 直跑为 46／44 道、115,708／122,659 tokens、35.46／144.85 秒每题；配对 R6/H4。边际 97.5% 区间为正确率差 [−8.33, 15.25] pp、每题用量差 [−461.32, 245.96] tokens、每题墙时差 [−157.19, −54.76] 秒。在全部 64 题上两臂正确数为 50／46，均有完整本臂计费。同调用数和共同 123,478-token 上限下，一致性门控／Risk 为 50／52（R0/H2），同量上限内实际用量为 122,191／123,478 tokens。两块时延区间只描述已验收前缀。事件自动导出及原生复算见 GB10 `analysis/joint_pareto_k4_bounded_v3/accepted_finqa64_tatqa32_event/`。

12 月 5 日 15:18，TAT-QA 偏移 32 的预约在本地服务启动后热停，机内 ACPI 连续两次为 88.1 和 88.4°C，GPU 和 NVMe 最后一读数为 65.0 和 56.85°C。该预约未新增验收分片，15:38 记录 27B 恢复和监督器退出码 75。16:38 确认旧校园网关占用标记无持有进程、账本无未结请求后将其归档，8,060 条账本记录逐字节不变。冻结 `f577bc05` 再次预检返回 `tatqa 32 64`。见 GB10 `serving/official_k4_bounded_thermal_v3/` 的热停回执和 `stale_gateway_owner_recovery_20261205.json`。后续等独立部署结束并冷却达标，再用新预约标签接续。

旧六槽已验收两库各 96 题，与现役四槽的重叠为 FinQA 64、TAT-QA 32 道，题序、臂序、模型、门控和评分一致。两轮并发、温控准入、运行器与传输配置存在差异。交叠题上，DeepSeek 直跑的平均墙时分别从 53.42 变为 145.72、从 46.39 变为 13.31 秒／题，紧凑级联从 20.20 变为 34.63、从 9.58 变为 5.52。历史六槽作为单独的运行条件对照，四槽主表继续接续已验收的 64／32 道。此处墙时按各臂全部同题计，两次运行八臂均完整计费的同题数为 59／32。见 GB10 `analysis/joint_pareto_k4_bounded_v3/match_k6_k4_prefix_operating_conditions_v1.json`。

复核上述回执的教师调用计时，FinQA 上送 15/64 道，单次续做平均 78.23 秒，摊到总前缀为 18.33 秒每题。TAT-QA 上送 3/32 道，对应 5.17 秒每次、0.49 秒每题。Qwen4-35B-A3B 可作为本地接管候选，先固定 8B、候选、上送名单和执行评分，比较同题净救回、单题时间、每批实耗与成本。8B 和新模型共驻时核对内存与温控；若采用两阶段批处理，单列切模与等待，只用实测端到端时间评价部署。正式八臂对标沿用各法冻结权重。新模型部署由独立对话维护。[Qwen4 模型卡](https://huggingface.co/Qwen/Qwen4-35B-A3B) · [单台 GB10 公开实测](https://github.com/tonyd2wild/Qwen4-35B-A3B-DGX-Spark#nvfp4-on-vllm-mtp1)

本地教师的小试已绑定 TRAIN 面板上的 36 道现行接管题（FinQA 14、TAT-QA 22）及其同提示 DeepSeek 原始回执。现行本地为 16/36，DeepSeek 接管后为 21/36（救回 9、错改 4），教师共用 75,001 tokens，逐请求 OpenCode 耗时中位数为 8.20 秒。直接重放入口保留原消息及采样参数，评分使用同一本地输出和执行合同，计时与旧教师的模型服务耗时配对。独立 Hard112 部分仅 11 道，其中 FinQA 2 道，本试用于决定是否扩大同题验证。入口已通过离线回执核验及模拟传输检查，新教师尚未调用。见 GB10 `analysis/train_full_teacher_v1/{local_takeover_train36_frozen_v1.json,replay_local_takeover_train36_v1.py}`。

用已部署 Qwen4 权重自带的分词器和聊天模板离线核对 36 条真实接管输入。长度中位 1,276、最长 2,068 tokens，计入约定的 4,096 输出上限后最长为 6,164 tokens，32K 配置可覆盖试测。GB10 合成负载中，512-token 输出的单路 MTP=2 为 58.93–63.07 tokens/s，MTP=1 为 51.26–56.28；512 输入、8 路各生成 128 时，MTP=1 聚合吞吐为 214.44、MTP=2 为 184.76 tokens/s。这些速度用于选择待测配置。金融题的输出长度、评分及整批墙时由同题试测单独记录。见 GB10 `gb10_qwen4_35b_a3b_20261205/runs/base32_mtp{1,2}/` 的原始测速回执。

12 月 5 日 05:52，FinQA 首块 32 题八臂验收。紧凑级联与 DeepSeek 直跑均答对 23 题，分别用 54,425／67,470 tokens，平均端到端墙时为 34.33／191.52 秒。墙时包含四槽运行中的等待，两路平均模型调用耗时之和分别为 24.13／75.16 秒。其余六臂最多答对 22 题。首块总采集 9 小时 20 分，分组温控等待约 3 小时 14 分，占 34.6%。两库同批三轴表和图见 GB10 `analysis/joint_pareto_k4_bounded_v3/accepted_both32_pareto{.tsv,_paired.tsv,.pdf,.png}`，每库单块墙时只报告点估计。

在两库同题同教师池的等用量上限下，FinQA 一致性门控／Risk 为 23／24，使用 52,731／54,099 tokens。TAT-QA 同为 31 题，使用 31,583／32,810 tokens。Risk 为已实测教师回执的复放，见 `analysis/joint_pareto_k4_bounded_v3/accepted_both32_risk.json`。

两库四槽 v3 首块中，BudgetVerify 两种头的初答请求逐题一致，但独立生成的可见答复分别只在 FinQA 14/32、TAT-QA 9/32 道题一致，最终正确性分别在 4、6 道题不同。直接共用初答会改变这批准确率与实测墙时；正式队列继续独立采集。若需单独比较路由头，可使用同一初答回放。依据为两库 v3 首块 `shards/00000/calls/` 和 `outcomes.jsonl`。

12 月 4 日，四槽 v3 的 TAT-QA 首批 32 题八臂全部收齐，每臂的 32 题均有完整用量。表中耗时按单题端到端计时取平均，批次间的温控等待单列。

| 策略 | 严格可执行正确数 | 推理 tokens | 平均秒／题 |
| --- | ---: | ---: | ---: |
| 紧凑级联 | 31 | 33,318 | 5.52 |
| DeepSeek 直跑 | 29 | 39,029 | 13.31 |
| CAR | 25 | 210,912 | 373.83 |
| BudgetVerify–GBM | 26 | 93,362 | 151.25 |
| BudgetVerify–TabFM | 24 | 92,776 | 159.88 |
| 作者版 Cascade Routing | 30 | 100,566 | 167.31 |
| Qwen→DeepSeek | 30 | 81,906 | 188.44 |
| DeepSeek→Qwen | 30 | 40,347 | 32.33 |

与 DeepSeek 直跑相比，紧凑级联少用 14.6% tokens，平均每题快 7.79 秒。首块配对重采样的 95% 同时区间为 [−6.45, 21.88] pp 与 [−14.81, −1.65] 秒，速度差区间排除零。对三条 30/32 基线，正确数的配对区间都跨零。整块采集 6 小时 15 分钟，其中分组温控等待 2 小时 33 分钟，占 40.7%，适合作为冷却重叠试跑的实测参照。收集器记录 136 次校内 POST、229,166 tokens；该用量是整次实验的网关计量。完整回执见 GB10 `joint_full_timing_tatqa_k4_bounded_thermal_v3/shards/00000/collection.json`。

从同目录的 `outcomes.jsonl` 和 `thermal_guard.jsonl` 配对复算。28 个本地常规冷却窗中，13 个在起点已满足云端组的准入条件，三个纯云臂共有 24 个四题组。按试跑预设队列，把这些窗口与依次提交的云端组配对，取每对两者墙时的较小值后求和，固定轨迹上的可重叠时间为 8.87 分钟。保持各云臂组内顺序，事后将耗时较长的 Qwen 首发臂排在前面，估计为 44.49 分钟。两数用于判断调度顺序的实验价值；改序可能改变温控和请求时长，真实节省由独立试跑测量。

独立试跑 `0860341d` 在合格冷却窗内优先安排 Qwen→DeepSeek，再安排 DeepSeek→Qwen 与 DeepSeek 直跑，保持各臂题序、每窗至多一组、校内请求单在途。12 月 4 日 19:48，试跑在机内 ACPI 89.4°C、GPU 71°C 时触发热停，八臂整块未验收，保留独立回执。20:12 恢复 27B，检查网关无未结算请求和活跃锁持有者后归档零字节遗留锁。20:13 正式 v3 从 FinQA 偏移 0 接续首 64 题。热停和恢复记录在 GB10 `serving/official_k4_bounded_thermal_v3_overlap_thermal_hold_v1/` 及 `serving/joint_timing_tatqa_k4_cloud_overlap_trial_v1/`。GB10 独占 GPU 执行，本机用已验收回执并行复算和写作，由事件监听器提醒完成或异常退出。

用同一 v3 首块的 32 道题统计限时严格可执行成功。紧凑级联在 5、10、30、60 秒内分别完成 25、28、30、31 道，DeepSeek 直跑为 5、14、29、29 道。10 秒处配对多完成 15 道、少完成 1 道。固定分母为 32，错答和超时均计为未完成。此描述性结果可与全量终分和 token 表合看，取数自 `shards/00000/outcomes.jsonl` 的逐题在线墙时与严格执行结果。

将相同时间点用于此前六槽已验收的两库各 96 题，紧凑级联在 30 秒内交付 FinQA 58 题、TAT-QA 78 题，DeepSeek 直跑为 7、9 题，配对分别为 R53/H2、R69/H0。其余六条基线在 30 秒内最多交付 FinQA 14 题、TAT-QA 14 题。放开时限，紧凑级联与 DeepSeek 直跑为 FinQA 73 对 70、TAT-QA 82 对 84。FinQA 有一道题计费不完整，因八臂墙时均可用，限时指标仍以 96 为分母。逐题来源为 `joint_full_timing_{finqa,tatqa}_uniform_steady_k6_control_thermal_v4/shards/` 下各三块已验收回执。两种并发配置分别报告。

首块退出码与图表导出退出码均为 0。来源匹配训练第一次预检误继承了正式计时的私有端口，训练尚未启动即退出。分支 `f577bc05` 修复这一处参数传递。旧回执保留在 `serving/official_k4_bounded_thermal_v3_failed_source_port_v1/`。原队列按验收前缀接续，首组已通过温控准入并开始更新参数，完成提醒正常。首批正式 FinQA 计划从偏移 0 开始。

来源对照在第 4 次更新后因机内温度 76.0°C 进入训练冷却，约 15 秒回到就绪范围，冻结训练入口继续等待 900 秒下限。此前两臂各 250 次更新的训练日志分别记录 41 和 53 次冷却，合计约 23 小时 40 分钟。回放臂第 203 步曾在冷却第 196 秒满足连续就绪 180 秒，随后于第 830 秒读到一次机内温度 94.2°C（同次 GPU 温度 55°C），第 1026 秒才重新满足准入条件。训练保留当前保护策略。原始记录见 GB10 `training/scale_4000_v1/fixed_update_extension_v1/{new,replay}/run/optimizer_thermal.jsonl`。

对上述 94 个完整冷却窗做静止轨迹回放。若将下限分别改为 300／450／600 秒并仍要求连续就绪 180 秒，理论少等 943／710／465 分钟，放行后分别仍有 3／3／1 个冷却窗出现非就绪读数。三档均会早于同一处 94.2°C 记录放行。热峰前后各约 15 秒的机内温度为 54.8／60.1°C，GPU 为 51／52°C。当前日志汇总多处 ACPI 测点的最高值，这次短峰缺少逐测点来源。真实恢复计算后的升温尚未测量，现役热控保留，下一个提速实测为冷却期间安排纯云端组。

**现役权重。** TRAIN194 选模保留普通续训权重。两组续训各使用 1,000 题、250 次更新和零教师请求，TRAIN194 每组 388 份原生回执均通过服务端请求对账。难例四采样为现行 53、新例续训 52、回放续训 54/98，总分均为 136/194，回放在普通 FinQA 从 20/32 降至 19/32。见 `ADAPTER_SELECTION_RESULT.json`。历史六槽八臂两库各验收 96 道，计费齐全的共同题分别为 95、96。首次四槽在 12 月 4 日 01:07 触发温控硬停，连续机内热点 89.1°C、88.6°C，GPU 为 72°C。该现场保留在原命名空间。

重放这三组共 1,164 份原生回执后，在 98 道 TAT-QA 难例上，现行、新例续训、回放续训分别有 37／36／34 道的四个候选全错，另有 8／10／10 道含正确候选但选错。新例和回放在整个 TRAIN194 上相对现行均为救回 3、错改 3。现行四路一致但答错的 25 道 TAT-QA 难题里，两组续训各提供正确候选的 3 道完全重合；直接使用分歧时的续训选答，两臂分别净增 0、1 道。保留单适配器。接下来的独立来源对照沿用同一面板，分别比较正确候选覆盖、实际选对数与配对救回／错改。复算入口为 `b1494cfd` 的 `compare_fixed_update.py`，原始回执与题序见 `ADAPTER_SELECTION_RESULT.json`。

复用 TRAIN194 七个模型或提示配置的 1,358 份四采样回执。98 道 TAT-QA 难题使用相同采样种子，现行模型有 37 道无正确候选，其余六组取并集只能补出 9 道。短规划单独补出 7 道，含 4 道原四路一致错题。保持四个候选总数，以现行两条、短规划两条遍历 36 种组合，难题平均答对 54.56 道（现行 53、纯短规划 56）。采样种子不同的常规 TAT-QA 64 题上为 62.5（现行 63）。普通续训、成对和偏好均未在难题混采中超过现行 53。短规划在难题上有局部互补性，混用两种提示的实际成本需单独测量。正式对照继续用冻结权重和门控，先检验独立训练来源能否改善生成。见 GB10 `analysis/semantic_pair_extension_v1/archived_checkpoint_complementarity.{py,json}`。

同样的四候选预算也在两库官方全集的原短程序与短规划适配器回执上复算。遍历固定取两条普通候选及两条短规划候选的 36 种索引组合，正确候选覆盖平均由 FinQA 871→880.14、TAT-QA 622→625.06。按原置信度规则选答，正确数平均由 821→820.33、604→598.56，TAT-QA 的所有组合均低于原始 604。候选略有互补，原选答规则无法兑现这部分增量，正式运行继续沿用单适配器。混采复算没有新增请求，也未测量混采预填充或墙时。见 GB10 `analysis/operand_planning_official_v1/mixed_four_candidates_replay_v1.{py,json}`。

恢复上下文先查已有回执。GB10 实验根目录为 `~/wzh/research_evidence/finance_frontier_joint_compact_20261127_v1/`。试跑查 `serving/queued_joint_timing_uniform_thermal_v4_k4_isolated_control/joint_timing_tatqa_k4_bounded_thermal_v3/{pid,status,exit.status}`，训练对照及全量接续查 `serving/official_k4_bounded_thermal_v3/`。运行中沿用原进程。队列异常退出时核对温控、27B 恢复和网关后，从已验收前缀接续。

1. **在单臂内排空后复查温度。** 原四槽首块在加载后冷却 302 秒至 48.7°C。Author Cascade 入场为 55.3°C，运行约 5 分 35 秒后触发热停。新版每臂至多四题一组，排空后再检查温度并按 300 或 900 秒冷却，仍需连续 180 秒达标。两库保持相同准入规则，冷却另计，每题计时从该题实际提交开始。下一次试跑验证效果。
2. **同库双块共用一次 GPU 预约。** 首块实测验收后执行。同库两个完整 32 题块各自保留独立引擎、角色会话、随机初态与八臂请求。首块验收并排空后，块间至少冷却 900 秒并连续 180 秒达标。两块结束后恢复 27B。入口已通过模拟，按历史换模耗时估算少恢复约 28 次、省约 2 小时 9 分钟。准备、换模和冷却单列，正式对标继续逐题实测各臂墙时。基线拟合产物仅在逐题选路一致时复用。
3. **复用计算和已验收结果。** 本地四采样走一次请求。两库全量实测预填充比单答多 1.93% 和 3.12%，共享效果及墙时见[主实验](#联合紧凑主力实验)。四槽续采按权重、门控、温控和题序核对前缀。验收后自动去重静态 npm 缓存，统计和原始回执保留。下面记录历史去重实测。

在三个 TRAIN 面板保留全表，使用紧凑模型实际分词器复算段落裁剪。BM25 保留八段时，FinQA 用户提示 tokens 可减 35.4%–40.8%，40 次有文本证据的题目出现中有 32 次保住全部标注段落。TAT-QA 可减 2.3%–3.5%，证据全部保留 97/102 次。已有 TF-IDF 前三段加首段邻居的规则分别保留 25/40、90/102。该离线筛查只测量段落覆盖和用户提示长度，现行正式计时继续使用完整表文。见 GB10 `analysis/compact_context_evidence_screen_v1.{py,json}`。

正式三轴对比以八臂用量完整的共同题集为分母，采用同一严格执行评分。紧凑级联与 DeepSeek 直跑共用关闭旧 FinQA 缺省尺度的教师编译路径，其他强基线沿用各自冻结的兼容路径。准确率和用量的配对区间按报告重采样，墙时按并发区块重采样。前沿标签按点估计给出，各区间均为逐对区间。等成本 Risk 另列同题分数与用量，独立在线墙时待采集。

12 月 4 日复查 BudgetVerify 是否能共用原生执行。在冻结的两库全量存量回执上，GBM 与 TabFM 的选档分别一致 1,147/1,147、676/718。六槽独立实跑则分别一致 96/96、90/96，其中同档题仍有 16、18 道严格可执行判定不同，且同档逐题墙时的平均绝对差为 68.49、67.48 秒。六块中的两个 BudgetVerify 臂总共消耗 4.39 小时，约占八臂采集总墙时的 23.4%。冻结规则可复用拟合产物，正式准确率与在线墙时继续来自各臂自己的回执。

两库全量按同一权重、端口、门控和温控指纹采集。双块入口只接受两个完整相邻块。从零开始时，FinQA 先做 17 对，再在偏移 1088 和 1120 分别单跑 32、27 题；TAT-QA 做 11 对，在 704 单跑 14 题。尾块仍传 `--cases 32`，由官方分母截短。已有试跑仅在指纹一致时续采。全量导出用同一工作树的 `plot_frontiers.py --joint-pareto FINQA_NAMESPACE TATQA_NAMESPACE --output OUTPUT`，由驱动核对两库完整分母。

v3 全量续采入口在 `research/finance-k4-source-window`。首块验收后，在该分支的 `research/finance_frontier_pilot/` 下以 `FINANCE_K4_BOUNDED_ADMISSION=1 FINANCE_K4_CLOUD_AWARE_ADMISSION=1 bash run_official_k4_gb10.sh --check STUDY LABEL FINQA_NAMESPACE TATQA_NAMESPACE` 查看下一块。两库命名空间为 `joint_full_timing_{finqa,tatqa}_k4_bounded_thermal_v3`。入口逐次核对权重、门控、题序、新容器回执、完整分片和 27B 恢复，再复用已验收回执。两库收齐后导出八臂三轴对比，以及等接管数和等成本 Risk。

12 月 4 日 01:53，分组温控 v1 试跑在首个计时请求之前因引擎日志多出一个成功生成请求而退出，现场无温控硬停，验收 0 题，27B 已恢复。v2 在冷却后从系统分配新的本机端口，要求引擎零生成入场并逐块对账。成功后，全量队列从该试跑回执读取同一端口。v2 准备冷却至少 300 秒，连续达标 180 秒，硬停规则沿用。两个命名空间为 `joint_full_timing_{finqa,tatqa}_k4_bounded_thermal_v2`。试跑回执在既有队列下的 `joint_timing_tatqa_k4_bounded_thermal_v2/`，验收后自动接续 `serving/official_k4_bounded_thermal_v2/`。v1 全部回执保留。

Windows 阶段提醒运行于 `research/finance-k4-source-window` 的 `scripts/research/watch_finance_milestones.ps1`（`2afba85c`）。启动参数为 `-BoundedAdmission -BoundedVersion 3`，监听首块验收、来源对照、单答对照、冷却重叠试跑和全量对照的阶段回执。日志在 `%LOCALAPPDATA%\JinRongResearch\finance-milestones-bounded-v3.log`。

12 月 4 日，v2 首两组 `deepseek-direct` 执行后，机内热点约 49°C、GPU 46°C，入场温度合格，仍完成了 301.62 秒间隔冷却。用两库各三个已验收块回放四题一组的调度，在温度采样均合格的假设下，只豁免纯云端组的间隔等待，FinQA 每块平均可省 30–50 分钟，TAT-QA 可省 35–55 分钟。两档用归档请求耗时和归档逐题耗时估算，线上净节省待实测。见 GB10 `analysis/joint_pareto_thermal_v4/cloud_only_interval_replay_v1.json`。 另用六个已验收块估算将一组纯云端四题放进一个本地 300 秒冷却窗口的重叠量。三个纯云端策略的原生回执均无本地模型调用。用归档的逐题墙时估算，FinQA 和 TAT-QA 每 32 题块平均可重叠约 47 和 49 分钟，59 块合计约 47 小时。这里只计算工作与等待可能重叠的上限。改动在独立批次验证云端调度与温控后再决定，当前 v3 照常。见 GB10 `analysis/joint_pareto_thermal_v4/cloud_during_cooldown_projection_v1.json`。

云端等待优化在 `research/finance-k4-cloud-aware`（`c45799ac`），本机 61 项测试通过。仅 DeepSeek 直跑和两个固定云端级联可以在温度达标时豁免间隔等待。本地组、首次冷却和硬停阈值沿用。v3 使用独立的实测命名空间。队列 `handoff_v2_to_v3.log` 记录切换，控制程序在云端请求排空且没有已验收题的冷却窗口保存原回执，待 v2 退出并核对账本后再启动 v3。阶段提醒参数为 `-BoundedAdmission -BoundedVersion 3`。

12 月 4 日 02:27，v2 在云端请求排空后以状态 143 退出，紧凑引擎停止，27B 恢复就绪。v2 保留 32 个已结算的校内请求，共 40,534 tokens，八臂配对题验收数为 0。交接前后核对账本的 7,520 条记录字节相同。v3 通过 GB10 预检，开始 `joint_full_timing_tatqa_k4_bounded_thermal_v3` 首块准备冷却。v3 的阶段回执和提醒为当前入口。

v3 已保留首个 `deepseek-direct` 臂的 32 条完成回执。首组冷却后 194.22 秒，最后一个云端组以 READY 状态放行，省去一次原配置要求的 300 秒间隔等待。紧接着的 `joint-compact` 臂仍通过原冷却门。两项检查来自该分片的 `thermal_guard.jsonl`、`run.json` 和逐次回执，八臂整块仍待验收。

同题同提示的 TabFM Low 32 次调用在 12 月 4 日完成。四槽 v3 与归档六槽的模型步骤跨度分别为 66.14、18.99 分钟，实际步骤时间区间的并集分别为 34.91、18.99 分钟，输出 61,933、63,711 tokens。四槽步骤间的 31.23 分钟空档中，30.17 分钟落在冷却记录内。按同一条温度轨迹回放，六次冷却首次连续达标 180 秒时理论上可少等 11.56 分钟，提前点的机内温度为 50.8–55.8°C，继续冷却最多下降 4.0°C。差异同时涉及并发和冷却，提前放行仍需负载实测。本段仅覆盖 Low 调用，正式三轴结果等八臂验收。见 GB10 `analysis/joint_pareto_thermal_v4/tabfm_first32_{slot_replay_v1,thermal_gap_v1}.json`。

全量排期暂按六个旧计时块的活跃用时和 v3 冷却回放估算。59 块约需 2,365 万校内 tokens，单机基础排期约 12 天。该估算计入块间冷却，四槽实际执行、装载及异常重试另待测量。试跑结束回执与桌面提醒用于判断是否接续，温控继续由 GB10 自动执行。

截至 12 月 4 日 03:10，v3 已结束的 3 次普通冷却均在约 181 秒达到连续就绪，机内为 48.7–48.8°C。相较约 302 秒的实际放行点，固定等待尾段共约 362 秒。此前四槽热停的机内温度超过 80°C 后约 197 秒首次超过 88°C，因此保留分组排空和超温处置。若测试更短等待，优先只比较普通冷却达到连续稳定后的尾段。现有 v3 配置继续运行，离线记录见 GB10 `analysis/joint_pareto_thermal_v4/early_stable_v3_replay.json`。

04:01 的现役回执中已结束 7 次普通冷却，实测共 2,111.6 秒，其中连续达标后至放行的固定尾段共 844.5 秒。各段首次连续达标时机内最高 50.8°C，之后额外降温最多 1.1°C。实际负载期间机内峰值为 83.7°C。复算界定了短冷却可试验的部分，现役批次仍使用冻结准入设置。

约 06:54 的现役回执中，从首条到最新进程监督样本观测 262.0 分钟。已放行的 22 次冷却共 112.4 分钟，约占 43%，其中 15 次在开始时已读到温度就绪。独立试跑 `joint_full_timing_tatqa_k4_cloud_overlap_trial_v1` 仅在符合条件的本地普通冷却窗口内执行纯云端四题组，按原阈值控制放行。以原 v3 同一批 32 题为参照，核对整块墙时、实际重叠时间、温控和用量后再决定是否切换。试跑与对照的原始回执分别保留。

12 月 4 日 02:51，v3 首个本地 `joint-compact` 臂已执行完 32 题，随后开始纯云端 `ds-first`。监督器持续读到温度合格。该进展仅覆盖已排空的前两个臂，配对结果统一在整块结束后验收。

对首块已落盘的同题回执做只读复算。本地四采样选答和 DeepSeek 直跑同为 29/32，紧凑级联触发 3 次，救回本地 2 题、错改 0 题，得到 31/32。相对直跑为 R3/H1，用量为 33,318 对 39,029 tokens。固定 DeepSeek→Qwen 为 30/32、40,347 tokens，32 题的 DeepSeek 程序均可执行，因而无 Qwen 回退。紧凑级联对固定策略为 R2/H1、少用 17.4% tokens。作者版 Cascade 的同批请求计量齐全，本地 ODA、DeepSeek 和 Qwen 分别调用 13、20、16 次，合计 100,566 tokens，紧凑级联少用 66.9%。复算按冻结门控和固定回退规则重放获选程序，逐条核对随机种子、请求、执行得分和校内账本。其余准确率和端到端计时仍随完整八臂块统一验收。回执见 `joint_full_timing_tatqa_k4_bounded_thermal_v3/shards/00000/calls/`。

同一 v3 首批中，CAR 与 BudgetVerify–TabFM 的已完成回执复算为 25／32 和 24／32 道严格可执行正确，用量为 210,912 和 92,776 tokens。紧凑级联为 31／32、33,318 tokens，相对两者分别 R7/H1 和 R8/H1。两组胜例各有 5 道来自基线未交付可执行程序，其余 2／3 道是基线已执行的错题。CAR 的修复门均关闭，TabFM 按实际留档的 Low 路径复放。正式整块墙时与其他策略随八臂一起验收。见 GB10 `analysis/joint_pareto_thermal_v4/v3_tatqa32_car_tabfm_readback.{py,json}`。

逐题配对四个命名空间中同配置、同提示的 32 道题。DeepSeek 直跑四次分别为 28／30／29／29，27 道输出程序存在变化，执行值或尺度有变化的只有 2 道。28 道四次均正确、2 道四次均错误、各有 1 道正确 1 次及 3 次。三份完整的紧凑级联回执里，本地程序与接管名单完全相同，本地均为 29/32，均只接管同 3 道题。不同教师回复使最终得分分别为 28／29／31，救回／错改分别为 R0/H1、R1/H1、R2/H0。全量计时继续按已冻结的并发和墙时口径验收。复算见 GB10 `analysis/joint_pareto_thermal_v4/repeated_teacher_tatqa32_v1.json`。

FinQA 也有三次同配置、同提示的首批 32 题原始回执。DeepSeek 直跑分别为 23／25／25，25 道有程序变化、8 道有执行值或尺度变化、5 道有成败变化。紧凑级联的本地首答三次均为 22/32，1 道改变了选中的程序、1 道改变了是否接管。接管后分别为 23／22／24。样本以题为单位，重复请求不增加题量，未完成的八臂批次只用于此次得分复算。见 GB10 `analysis/joint_pareto_thermal_v4/repeated_teacher_finqa32_v1.json`。

对 TAT-QA 重复接管中成败变化的 3 道题再复算。它们的成功与失败程序均可执行，且各题的算子序列一致。固定算式遍历合法尺度可救回其中 1 道的错误回复，另外 2 道换遍尺度仍错。DeepSeek 直跑成败变化的 2 道题中也只有 1 道可通过补尺度修复。该分析使用官方评分判断失败原因，未参与路由或训练。

复用这 3 道题各三份同提示教师回执，固定接管题，仅在至少两份可执行输出的终值和尺度完全一致时采纳教师。三道均满足票数条件，最终 R1/H1、仍为 29/32。计入全部九次教师调用则需 42,581 tokens，单次教师方案约为 33,150–33,318 tokens。该离线对照检验重复调用的代价，继续沿用单次教师接管。

FinQA 的 5 道直跑成败变化题中，3 道在正常生成结束后出现可执行性翻转，涉及 2 道表格操作数范围和 1 道算术操作数绑定。另外 2 道各轮均可执行，差异来自算式结构。两道紧凑级联成败变化中，一道在固定接管时因教师操作数变化而改判，另有一道只在一轮触发接管并获救。两库的重复回放提示需要分别看执行成功、取数和接管决定。

对原六槽已验收的共同计费题，按官方参考程序步数做事后分解。FinQA 单步题紧凑级联对 DeepSeek 直跑为 44／40（55 题），两步为 26／27（34 题），三步及以上同为 3（6 题）。TAT-QA 按能通过原生执行和官方评分的参考程序分组，紧凑级联对固定 Qwen→DeepSeek 在单步为 41／44（46 题）、多步为 39／37（45 题），未能验证参考程序的 5 题为 2／5。此分层使用参考信息解释归档结果，正式门控保持冻结。

六槽封存路由按每题实测墙时和已计量调用耗时拆分。TAT-QA 96 题中，紧凑级联为 9.17／8.98 秒，DeepSeek 直跑为 70.77／12.68 秒。FinQA 96 题分别为 17.15／10.70 秒和 59.59／10.78 秒。云端调用在该环境共用串行网关，差额还含转发器启停、会话及回执处理。回执未单列网关锁等待，无法量化排队本身占多少。作者 Cascade 还涉及独立路由进程。上述墙时衡量实际部署链的并发服务体验，原生本地 HTTP 与托管 OpenCode 的调用计时分别列出。四槽现役 TAT-QA 首批 32 题已落盘的本地生成与教师调用合计平均 5.48 秒，DeepSeek 直跑调用平均 6.44 秒，整块端到端墙时仍待验收。

滚动并发扩展位于 `research/finance-rolling-slots`（`ea4bf3f4`）。保持每块 32 题逐臂运行，允许每臂六或八个隔离槽。以归档序列估算缓存峰值，八槽下 CAR 和 BudgetVerify 的最长序列组合各在 FinQA 36/36、TAT-QA 22/23 个块可能超过 36,400 tokens。六槽下两种方法各在 FinQA 1/36 个块超过上限，对应两个不同的块，TAT-QA 均为 0/23。该估计未计入真实调度或缓存复用。见 `analysis/joint_pareto_steady_k4_v1/cache_envelope.json`。

六槽 FinQA 首个同题 32 题已完成一次八臂配对，全部用量已知。整块采集由旧四槽试跑的 9,757.09 秒缩短至 7,396.69 秒（24.2%）。两次是独立计时，六槽采用统一编译口径。六槽同批紧凑级联与 DeepSeek 直跑均为 24/32，分别使用 49,810／57,743 tokens，平均每题墙时 13.31／40.42 秒。紧凑级联在该批准确率、用量和墙时同时优于另六臂。原六槽协议用于两库早期采集。见 `finance_frontier_benchmark_20261120_v2/joint_full_timing_finqa_uniform_steady_k6_v1/shards/00000/collection.json`。

历史六槽首块中，CAR 和两种 BudgetVerify 合计占采集时间的 68.0%，140 次本地调用的模型步骤占调用墙时的 98.6%。[缓存去重工具](compact_timing_caches.py)将该块的磁盘占用从 24,676 降至 8,220 MiB，32 道配对题的八臂分数及墙时复算一致。另两个关闭分片实测释放 30.09 GiB，评分、计时及配置一致。多分片入口 `compact_timing_caches.py --namespace PATH --from-offset N` 默认预览，`--apply` 只处理已验收且无计时写入的字节相同的 npm 缓存。

复核两库各 96 道归档中 CAR 与两种 BudgetVerify 的 784 次本地调用。所有用量回执的 reasoning token 字段为零，但原始 OpenCode 流均有 reasoning 事件。使用同一 ODA 分词器分别重算推理与可见输出，与原始计费输出相比每次相差至多 7 tokens；CAR 和 BudgetVerify 首答约 98.4%–98.6% 的输出来自推理段，计费总量已包含这部分。按原始时间戳，首答推理约占单步总时长 98.5%，CAR 诊断约占 96.3%–96.6%。636 次可见输出结束到生成完成合计仅 19.78 秒，单次最多 73 毫秒。按已交付答案截尾没有实质提速空间。见 GB10 `analysis/joint_pareto_thermal_v4/verified_baseline_output_phases_v1.{py,json}`。

12 月 3 日复查两库六个已验收块，去重后单块 6.10–9.24 GiB。按中位数和最大块外推，59 块约需 447 或 545 GiB，检查时可用约 983 GiB。四槽续采在每次预约验收和 27B 恢复后处理重复缓存，失败分片和新权重占用另计。

三轴导出分支 `research/finance-paired-frontier` 加入七组逐对比较，在八臂计费齐全的同题上给出恢复、错改、准确率差、每题请求用量差与实测墙时差。当前两库各四题的已验收早期回执已成功导出 14 行，保留部分覆盖标识。全量入口已接入该导出版本 `d344c8c9`。

## 续做强基线比较

> 2026-11-27 · 两库验收完成，待外部专家评审。实验协议、逐题配对和原始回执均已冻结。

FinQA 的固定路径为 DeepSeek→Qwen，两次均无法执行时才运行本地短程序。TAT-QA 优先执行来源唯一、尺度明确的公开算式。规则弃权时按 Qwen→DeepSeek 执行，仅在聚合题两次均未执行时再调用本地短程序。

| 同编译器策略 | FinQA 全量 / 共同集 / 共同集 Token | TAT-QA 全量 / 共同集 / 共同集 Token |
| --- | ---: | ---: |
| 冻结方案 | **812 / 803 / 2,542,919** | **633 / 626 / 1,960,896** |
| CAR | 634 / 626 / 9,433,874 | 505 / 500 / 4,808,590 |
| BudgetVerify · GBM | 634 / 626 / 4,385,493 | 510 / 505 / 2,303,816 |
| BudgetVerify · TabFM | 634 / 626 / 4,385,493 | 517 / 512 / 2,474,606 |
| Cascade Routing | 806 / 795 / 6,325,501 | 604 / 599 / 2,112,522 |
| 固定 DeepSeek→Qwen | 802 / 793 / 2,504,759 | 613 / 606 / 1,107,478 |
| 固定 Qwen→DeepSeek | 801 / 791 / 4,099,990 | 626 / 619 / 2,023,682 |

表内计数均为严格正确且可执行。官方全量分母为 1,147 / 718。实际 Token 只比较计量完整的冻结共同集，分母为 1,132 / 711。两库均通过预定门槛，FinQA 为 807 / 796 / ≤6,325,501，TAT-QA 为 627 / 620 / ≤2,023,682。BudgetVerify 使用各库冻结的校准点，FinQA 两臂 λ=0.8，TAT-QA 的 GBM λ=0.65、TabFM λ=0。

FinQA 相对 Cascade 全量为 +0.52 个百分点，95% 配对区间 [−0.77, 1.82]，支持点估计领先。TAT-QA 相对固定 Qwen→DeepSeek 全量为 +0.97 个百分点，95% 配对区间 [0.28, 1.83]，救回 7 题、错改 0 题。

### 专家复核入口

- **先核对比较协议。** 以上为同编译器、同公开输入及严格执行评分下的适配对照。门控以来源隔离的 TRAIN 证据冻结；官方题集此前已有项目实验，官方复核重采新补救分支，沿用已冻结的强模型回执。论文原协议及成绩见[近邻全文与对照口径](../agent_frontier_portfolio_20261029/IJCNN_RELATED_WORK_REFRESH_20261030.md#全文复核与强基线)。
- **再看失败机制与延迟。** 已执行答案上的同值复解收益未在新 FinQA TRAIN 复查中重现。TAT-QA 公开算式旁路单独节省 78,093 tokens、正确数持平。全链路测量每库从历史触发题固定抽取 6 题，实测有 3 / 4 题再次触发第三步，其中位数为 113.18 / 128.22 秒。下文另列本地补救调用自身的时延。
- **按需复算。** GitHub 提供本表、协议说明及[共享编译器](table_scope_replay.py)、[配对统计](paired_tradeoff.py)。GB10 私有证据根为 `~/wzh/research_evidence/finance_frontier_benchmark_20261120_v2/`。在 `finqa_double_failure_official_frozen_v1/` 和 `tatqa_aggregate_compact_official_frozen_v1/` 中先读 `protocol.json`、`report.json`、`paired_cases.jsonl` 和 `live_latency_v1/{summary.json,audit.json}`。两份 `study.py compare` 均已使用冻结回执离线复算通过。

下一步是评估这组执行门控与公开证据机制的独立研究贡献、代价与适用边界，再据此决定补充验证。[外部专家讨论议题](../agent_frontier_portfolio_20261029/STAGE2_AGENT_RESEARCH_PLAN_20261102.md#competitive-research-agenda)

### 开发与复核记录

首轮只复用已审计的 TRAIN 回执。以 DeepSeek 首答和未执行时转 Qwen 为起点，拟合公开信号驱动的复解排序，再用两个已执行答案的溯源特征差判断替换。两库的 96 道拟合题仅有 4/5 道可用于学习答案偏好的分歧。48 道独立校准题各追加 12 次复解后，FinQA 维持 25/48（救一、错改一，105,120→143,251 tokens），TAT-QA 从 43→45/48（救二、错改零，已知用量 80,416→107,762 tokens，各含一次未知用量）。该小样本增量留作开发证据。脚本与复算日志位于 GB10 `train_managed_disagreement_selector_v1/`，官方评测未参与本轮选择。

复核两库 576 份 TRAIN 托管回执，55 次编译后未执行，其中 41 次耗尽输出额度且最终文本为空，11 次返回了无法执行的程序，3 次交付失败。复用原有嵌套编译和可见算式工具均未产生校准增量。短程序放在两次强模型之间，FinQA 校准维持 25/48 且少用 7,833 tokens，TAT-QA 拟合和校准各损失一个正确答案。复算脚本和明细见 `train_managed_delivery_diagnostics_v1/`。

TAT-QA 的 32 个独立 TRAIN 表来源上，用相同 Qwen 档位交替实测原提示和只交付两行的精简提示。严格正确且可执行由 28 降至 23，救回 0、错改 5，截断由 2 增至 6，32 对完整计费用量由 81,813 增至 106,383 tokens。报告簇配对 95% 区间为正确率差 [−31.25, −3.13] 个百分点、每题 Token 差 [315, 1,259]。该提示方案结束。见 `train_qwen_compact_output_v1/{run,summary,audit}.json` 和 64 次原始计费回执。

FinQA 新的 48 个独立 TRAIN 来源上，DeepSeek 首答有 3 次未执行，进入 Qwen 后全部恢复执行。两级合计 32/48 严格正确且可执行，51 次请求计 108,924 tokens。短程序第三步的触发数为 0，本批对第三步的准确率增量没有直接证据。见 `train_finqa_managed_failure_witness_v1/audit.json`。

TAT-QA 的精确百分比模板从题干提取两个年份，要求唯一定位同一指标行和两个年份列、正基期、末期未下降且两次舍入一致。在来源隔离的 TRAIN 校准组命中 10/1,881，10 题均通过。原 48 道同题回执上命中 1 题，复算保持 45/48，少调用一次并少用 2,399 tokens。这是窄覆盖的成本证据，尚需准确率增量。见 `tatqa_train_explicit_percentage_rule_v1.py` 与对应的 `_calibration_narrow.json`。

FinQA 新批覆盖此前未用的 23 个 TRAIN 来源组、59 道单步题。DeepSeek→Qwen 得 43/59，64 次请求用 136,981 tokens。两次强模型均未执行的 2 道题由既有短程序模型全部救回，增用 2,859 tokens，得到 45/59（R2/H0）。据此冻结仅在双未执行时运行本地短程序的策略，官方复核重采第三步回执。另一个同值确认策略在原 48 道 TRAIN 回执上要求本地短程序与 Qwen 均执行且答案完全一致才替换已执行的 DeepSeek 答案，从 25 提到 26/48（R1/H0，105,120→230,925 tokens）。在新 59 题上需要 54 次短程序复解及 10 次额外 Qwen 调用，总用量升至 248,048 tokens，仍为 43/59。停止该同值确认策略。见 GB10 `train_finqa_fresh_failure_witness_v2/` 和 `train_finqa_consensus_calibration_v1/`。

冻结规则在 FinQA 官方全集触发第三步 28 次，重采后救回 10 题，新增 39,659 tokens。全量为 812/1,147，Cascade 为 806/1,147（R32/H26，配对差 +0.52 个百分点，95% 区间 [−0.77, 1.82]）。共同计费的 1,132 题上为 803 对 795，实际用量 2,542,919 对 6,325,501 tokens。新路径通过 FinQA 的计数与费用门槛，配对准确率区间跨零。28 次第三步的本地请求到执行墙时中位数为 3.15 秒。另从 28 道历史触发题中按固定哈希选 6 道实测完整路径，6 道中位数 57.08 秒，重新触发第三步的 3 道中位数 113.18 秒。方法用独立 TRAIN 锁定，早期官方探索性回放另存，复核使用新第三步回执。同编译器基线配对、逐题结果及实测计时见 GB10 `finqa_double_failure_official_frozen_v1/{report.json,paired_cases.jsonl,live_latency_v1/summary.json}`。

TAT-QA 将规则扩展至可唯一定位年份和指标的变化率、单位明确的均值和同年指标比。FIT 锁定后，来源隔离的 TRAIN 校准命中 74/1,881，全部通过官方评分。原校准 48 道匹配回执上保持 45/48，少用 4,021 tokens。另实测 32 个此前未采集同条件回复的命中来源，模板与 Qwen 均为 32/32，模板省下全部 70,484 tokens。此批按规则命中抽样，覆盖率来自 1,881 题校准组。复用短程序作为两次强模型均未执行后的第三步，在 FIT 和校准的 5 个现场中救回 0 道。见 GB10 `train_tatqa_template_witness_v1/audit.json` 和 `tatqa_train_combined_rule_compact_v1.json`。

在相同的五个 TAT-QA 双未执行现场，改用仅含数值操作数的 DeepSeek 独立复解，FIT 救回 1/4，校准救回 0/1，合计 12,398 tokens。另核对两道新缓存的 Qwen 截断题，原 DeepSeek 回退均已执行。固定原提示与模型，只在 Qwen 因长度截断未执行时将 DeepSeek 第二步的输出上限由 4,096 调至 8,192。拟合子集从 3→4/7；独立 TRAIN 校准从 3→2/5，少用 1,649 tokens，救回 0、错改 1。正式对标继续沿用原输出上限。见 GB10 `train_tatqa_literal_rescue_v1/` 和 `train_tatqa_conditional_headroom_v1/summary.json`。

新增可唯一定位指标行、连续年份和尺度的区间均值规则后，合并规则在独立 TRAIN 校准命中 85/1,881，85 题均正确。九个此前未采集匹配模型回复的区间均值来源上，规则相对 Qwen→DeepSeek 从 8→9/9（R1/H0），少用 31,775 tokens。冻结后全量复算，官方 718 题命中 39 道，39 道均正确，和固定 Qwen→DeepSeek 逐题持平，仍为 626/718。共同计费集保持 619/711，用量从 2,023,682 降至 1,945,589（少 78,093 tokens）。命中路径在 GB10 的公开输入到原生执行中位数为 0.094 毫秒。逐题结果、配对区间及计时见 GB10 `tatqa_public_rule_official_frozen_v1/`。

TAT-QA 只对公开规则弃权且两次强模型均未执行的聚合题调用本地短程序。独立 TRAIN 的 22 道候选题上仅触发一次，从 20→21/22，新增 805 tokens。冻结后在官方全集触发第三步 17 次，重采后全部执行，救回 7 题、错改 0 题。最终全量为 633/718，超过同编译器 Cascade 的 604 和固定 Qwen→DeepSeek 的 626。共同计费集为 626/711，对照为 619/711。实际用量 1,960,896 对 2,023,682 tokens（少 62,786）。相对最强固定级联的配对准确率差为全量 +0.97 个百分点 [0.28, 1.83]、共同集 +0.98 [0.28, 1.88]。17 次本地请求到执行的中位耗时为 3.38 秒。按固定哈希取 6 道历史触发题重跑完整路径，6 道中位数 102.43 秒，重新触发第三步的 4 道中位数 128.22 秒。独立 TRAIN 对照见 `train_tatqa_cached_compact_aggregate_v1/audit.json`，官方逐题对照和计时见 `tatqa_aggregate_compact_official_frozen_v1/{report.json,paired_cases.jsonl,live_latency_v1/summary.json}`。

## 阶段验收（2026-11-26）

> 历史阶段快照。下表记录早期短程序和分层计时，当前强基线试验请参考页首。

| 验收项 | 已核实结果 |
|---|---|
| 零训练诊断 | FinQA、TAT-QA 各 200 题完成同题自由推理、可执行 DSL 和三种计分复算。操作数回映、表示分歧及旧 Risk/Value 分数均已比较。恢复排序 AUC 的有效样本与正例较少。剩余失分同时包含语义错误、提取失败和未交付。见[路线裁决](#路线裁决)。 |
| 路线选择与实现 | 按冻结规则，FinQA 的契约差为 30.5 个百分点，达到路线 A 门槛。后续提出的百分比规则将同批差缩至 5.0 个百分点。编译器和短程序适配器已完成官方全量对标。 |
| 全量准确率与用量 | 使用 FinQA Test 1,147 题和 TAT-QA Dev 718 道算术题，成本前沿按各策略计费齐全的 1,132 和 711 题计算。两库的短程序策略均进入低成本前沿。Cascade Routing 在两库的全量可执行正确数更高，TAT-QA 的同编译器 CAR 和 BudgetVerify TabFM 也有更高正确数。见[全量结果](#两套官方全量结果2026-11-24)和同阶段的短程序结果。 |
| 端到端延迟 | 两库各 24 题 × 11 策略的计时已齐，六项预定同题比较的 95% 配对区间均支持短程序回退节省时间，本批均走本地路径。见[分层计时](#分层计时结果)。 |

GitHub 保留本页的可分享摘要、实验代码和复算入口。全量对照总表 `official_accuracy_token_comparison.tsv` 与延迟图表同存于 GB10 `finance_frontier_benchmark_20261120_v2/official_frontiers_v1/`。逐题原始回执按下文定位。

## 零训练诊断

第一批对同一题分别运行自由推理和可执行 DSL。使用 `ODA-Fin-RL-8B` BF16 固定版本 `948c22ea48f9bf93e5747f4211657fcad9cb0295`，两臂均经 OpenCode 1.18.3。固定题干、报告输入与生成设置。27B FP8 在同一 DSL 合同下对首答错题独立作答。旧 Risk/Value 权重只读出分，首答同时作为两个状态，供分布迁移下比较。

- FinQA 官方 test 抽 200 题，114 道单步、86 道多步。与官方 TRAIN 表内容重复的 15 题排除。TAT-QA 官方 dev 抽 200 道算术题，来自 147 个表上下文，排除旧 C3 确认的 64 个表上下文。抽样以固定哈希排序，确认表只核对事先记录的成员标识。
- `M_strict` 两臂同用官方答案计分，DSL 可执行率另报。`M_norm` 是限定倍数下用参考答案复算的诊断。`M_rule` 在 TAT-QA DSL 臂使用已有公开尺度规则，其余沿用原答案。统计逐题救回与错改。自由臂剩余错误包含未能提取最终答案的情况。
- 表示分差包含输出截断、答案提取、显示精度和程序执行的影响。倍率归一的命中量与自由臂的剩余失分分别作为诊断指标，单独核对错误类型与覆盖率。
- 来源复核从可执行程序回映公开坐标。同值歧义未唯一消除时不传入白名单。报告错误检测 AUC、27B 能恢复的错题 AUC，以及两者的覆盖数和共同样本对照。
- GB10 私有目录为 `~/wzh/research_evidence/finance_frontier_pilot_20261119_v1`。`panel/manifest.json` 固定题号，`calls/` 保留原始 OpenCode 回执，`generation_scores.json` 保存配对生成分数，`summary.json` 保存全批分数、AUC 和推理成本。模型按既有显存租约串行切换。费用按本地与校内分别核算。

路线 A 的开发门槛为规则后差距 ≥6 pp 或格式差 ≥8 pp。若差距较小且排序 AUC ≥0.72，进入路线 B 的交接对照。路线 C 还要求严格成绩高、教师恢复有限且排序 AUC <0.62。开放测试的 200 题用于选方向，后续全量比较记录经过探索的题号。

### 路线裁决

400 题和 220 次教师尝试均已收齐。**按预设门槛选择路线 A。** FinQA 的归一减原规则分为 +30.5 pp，报告簇配对区间为 [23.9, 37.2] pp。TAT-QA 对应差值为 0 pp。自由减 DSL 的归一分差分别为 −32 和 −3 pp。FinQA 的事后公开比例规则把 +30.5 pp 降到 5.0 pp，配对区间为 [1.89, 8.87] pp。归一分依赖参考答案，只用于定位开发方向。可部署的编译和回退增量在独立来源上用同回执及官方评分衡量。自由臂严格失分还包含提取失败及截断。

| 数据集 | 自由严格／归一／规则 | DSL 严格／归一／规则 | 27B 原答救回 DSL 错题 | 溯源／分歧预测教师救回 AUC |
|---|---:|---:|---:|---|
| FinQA | 49／53／49 | 56／117／56 | 15/144，4 次超时 | 0.601（89 题、2 正例）／0.566（78 题、2 正例） |
| TAT-QA | 118／118／118 | 124／124／124 | 34/76，1 次超时 | 0.167（13 题、3 正例）／0.214（8 题、1 正例） |

各生成臂分母为 200 题。旧 Risk／Value 在全覆盖教师尝试上的恢复 AUC 分别为 FinQA 0.675／0.749、TAT-QA 0.634／0.509。共同覆盖样本的比较、正常交付敏感性和报告簇区间见 GB10 `analysis/final_diagnosis.json`。本批四类生成共记录 3,179,888 tokens，另有 5 次教师用量未知。

复核原始回执后，自由答归一后的剩余失分在 FinQA／TAT-QA 为 147／82 题，其中 102／32 题已给出可评分数值，另 45／50 题未提取到数值或未交付。在两臂均有可评分数值的题中，归一分为自由 32 对 DSL 92（FinQA 113 题），以及 84 对 100（TAT-QA 108 题）。四个排序信号共同覆盖的检测样本为 115／108 题，其中 DSL 答错 78／8 题，后续教师实际仅救回 2／1 题。自由与 DSL 的生成分差在可评分子组依然存在，接管排序证据则受正例数限制。

`diagnose.py --root <运行目录> --receipts-only` 可直接核对回执。全批结束后省略该参数，按报告或表上下文计算同题分差区间。它也用同一批操作数回映复算纯规则 AUC，量化 8B 反查的增量，并分别报告全部教师尝试、正常交付及程序可执行时的恢复排序。

## FinQA 首答结果

2026-11-20 已收齐 FinQA 200 题的两臂回执。自由／DSL 的严格分为 49／56，诊断倍率归一后为 53／117。DSL 有 145 个可执行程序，倍率归一救回 61 题，其中 60 题对应除以 100。两臂分别有 18／32 次触及输出上限且没有最终答案。跨表示分歧的检测 AUC 为 0.765，覆盖 116 题。逐题复算见 GB10 `finqa_generation_audit.json`。

- 公开规则的事后同批回放限定为显式问百分比、倒数第二步为除法、且最后一步将该除法结果乘以 100。保留倒数第二步的结果，66 题触发，修回 53 题、错改 2 题，严格分达 107／200。原定评分结果保留，规则离线回执见 `finqa_ratio_rule_posthoc.json`。
- 另一项离线复核对 166 个已提交程序执行固定版本的官方评分器，严格分逐题一致。自由臂解析若接纳重复百分比标记、数量单位后缀等明确写法，可多得 9 个严格匹配。自由臂表现对答案提取与显示精度敏感，后续比较保留单列。
- FinQA 教师的 144 次尝试已全部返回，其中 140 次正常交付，4 次超时。严格救回 15 题，使用同一公开百分比规则后救回 57 题。其中 37 题已被本地规则救回。对本地规则后仍错且已有教师尝试的 91 题，教师原答救 15、规则后救 20。本地规则另引入两道错题，原协议未对其调用教师。GB10 复算见 `finqa_teacher_complete_replay.json`。
- 按原始严格救回来排序，首答未执行的 AUC 为 0.771（144 题、15 个救回）。跨表示分歧的错误检测 AUC 为 0.765，其救回排序只覆盖 78 题和 2 个救回。
- 在独立认证的 153 个 FinQA TRAIN 来源中，79 道题显式询问百分比，67 道的金标程序以除法结尾，4 道金标程序以除法后乘 100 结尾。同一种题干提示允许两种标注方式，适合作为尺度修复的保持对照。统计在 `finqa_training_scale_contract.json`。
- 对 200 题按可观测的首答未执行状态回放接管。首答加公开尺度规则得 107/200，记录 730,779 tokens。55 道未执行题走 8B 自由回答得 123/200，合计 902,591 tokens。走 27B 独立重解得 120/200，教师也采用同一规则后得 126/200，合计已知 846,870 tokens、4 次用量未知。与自由回答相比，教师加规则救回 12 题、错改 9 题，分差为 +1.5 pp，报告簇配对区间为 [−3.1, 6.0] pp。同一份教师答复的加规则结果相对原始输出提高 3.0 pp，区间为 [1.0, 5.6] pp。先走自由回答，仅其未提取到数值时再调用 27B 得 127/200，合计已知 935,616 tokens、3 次用量未知。该事后回放只用首答状态调度，成本和配对结果见 GB10 `finqa_budget_fallback_posthoc.json`。

## TAT-QA 首答结果

2026-11-20 已收齐 TAT-QA 200 题两臂。自由／DSL 严格分为 118／124，倍率归一及公开尺度规则均未改变分数。DSL 有 137 个可执行程序，其中 13 个未通过答案评分。63 次未执行中，25 次达到输出上限仍无最终答案，余下主要为程序结构与表行定位问题。自由臂有 20 次截断，另有 30 次已回复但未提取出答案。事后仅修复重复百分比标记和明确的币种、单位后缀，自由臂多得 23 个严格匹配。原定结果另报，自由减 DSL 的严格分差为 −3.0 pp，报告簇配对区间为 [−12.2, 6.0] pp。

两数据集 800 次首轮生成累计记录 2,388,421 tokens，生成墙时 4 小时 31 分。TAT-QA 分解与回执核对见 GB10 `tatqa_generation_audit.json`。

### 无需学习的两臂回退

复用 800 份回执，按原解析器和严格评分事后复算。DSL 未执行才采用自由回答，FinQA 得 72/200（255 次调用，902,591 tokens），TAT-QA 得 158/200（263 次，773,969 tokens）。直接 DSL 分别为 56/200（730,779 tokens）和 124/200（600,265 tokens）。反向策略在自由臂无数值时才用 DSL，分别为 67/200（762,763 tokens）及 142/200（651,543 tokens）。该复算逐次计费，实际串行延迟仍需同条件测量。全量对标将这两条简单策略纳入基线。GB10 回执汇总见 `representation_fallback_posthoc.json`。

TAT-QA 的 `surface_replay.py` 仅对自然停止且 DSL 未执行的回复修整标签、引号及分隔符。200 题的执行数从 137 到 155，严格分从 124 到 139（救回 15、错改 0），新增模型调用为 0。再接原来的自由臂回退，得 159/200（新增回退 45 次，合计 744,483 tokens），对照为 158/200（63 次，773,969 tokens）。其中两道题由格式修复救回，另有一道是自由臂原可答对、结构化程序执行后仍答错。以上使用同批结果事后复算，见 GB10 `tatqa_surface_replay.json`。

`table_scope_replay.py` 对余下 19 道完整回复但未执行的题，只有行列或列范围唯一匹配时才编译，保留原表坐标。相比纯格式修复，再有 13 道可执行、11 道通过官方评分，直接得 150/200。继续接同一自由回答回退，得 162/200（32 次回退、715,715 tokens），比纯格式回退多 3 题、少 28,768 tokens。配对救回 5 题、损失 2 题，表簇区间为 [−1.0, 4.1] pp。新增模型调用为 0，见 GB10 `tatqa_table_scope_replay_20261120T103739+0800.json`。坐标唯一和程序可执行仍可能保留错误推理，作为新题验证时需继续观察。

Encore 已使用表头行列定位数值并拆解公式来构造监督。后续若选择编译路线，单独检验对同一已生成程序做确定性编译，是否能在保持证据指向的前提下减少再次推理，并与上述纯格式回退比较。[Encore 方法](https://arxiv.org/html/2402.10654#S3.SS1)

对标采集器现可通过 `contract_compile` 给同一首答同时记录原始和编译结果。编译只读取公开题面、程序和回执，之后才调用官方评分。FinQA 允许按其提示补齐省略的空尺度槽，格式及行列编译配合既有比例规则使直接分从 107 到 116/200；再接自由回答回退，得 126/200（40 次回退、864,072 tokens），比仅比例规则加回退多 3 题、少 15 次调用及 38,519 tokens。使用这一采集入口在 GB10 复算两批 400 题，TAT-QA 重现 150/200 及含回退的 162/200，未新增模型调用。检查中替换题目答案不影响程序选择及坐标记录。汇总见 `contract_action_replay.json`。

单变量对照用 `nested_compile` 检验模型能否省去手写步骤引用。固定题面、运算符、尺度和生成设置，模型写一棵嵌套算式，编译器按操作数顺序转为平铺 DSL，走同一公开规则和官方评分。在 FinQA 的 96 个官方 TRAIN 拟合来源上，`oda_nested_fit_finqa_v1` 与 `oda_fit_v1` 的 `contract_compile` 和 `low` 逐题配对。嵌套臂在同一 ODA 服务上用 2 个 worker，原拟合用 8 个。两批并发采集的墙时保留为运行记录。

同一面板收齐后，以 `diagnose.py --root <panel/fit> --compare-nested <平铺结果> <嵌套结果> --dataset finqa` 核对冻结配置、题号、提示和原始回复，复算原生分、报告簇配对区间与逐请求用量。首批平铺与嵌套分别遇到 6 次与 1 次 OpenCode SQLite 初始化错误，均无模型事件。之后的并发批在启动前串行初始化会话库。`oda_startup_repair_v1` 已完成平铺 5 题及嵌套 1 题的 21 次定向调用，补跑共 68,642 tokens。`publish_reconciled.py --check-records` 已核验全部替换行。原回执保留，已实付的旧派生请求共 46,199 已知 tokens，单列为实验开销。收齐后在 `reconciled_fit_v1` 发布合并结果，再进入对照拟合。

正式交接预检已核验拟合、校准、全量评测与汇总的入口和依赖。合并回执入口接收基准目录和官方执行器目录。恢复 27B 服务前释放继承的实验批次锁。GB10 已用 6 条替换记录复验合并入口，并在隔离进程中确认恢复进程存活期间下一阶段可取得入口锁。

固定前 32 个 FinQA TRAIN 拟合来源的 ODA 同回执复算中，平铺首答为 7/32，公开编译为 13/32，编译加自由答回退为 17/32，分别耗用 132,788、132,788、164,711 tokens。嵌套编译为 7/32、126,185 tokens。Mid 复查和原 High 决策均为 7/32。读取 High 的显式 `<answer>` 判定后，原有执行和来源准入下救回 3 题、错改 0 题，得 10/32；再用同一公开编译器得 17/32，High 各次复算均为 354,318 tokens。CAR 的 32 次诊断中，22 次可从原文复原五项明确判定，另外 10 次达到输出上限时仍无完整诊断。复算见 GB10 `oda_finqa32_answer_decoder_replay.json`。这一前缀用于诊断格式失分和成本，正式比较等待冻结全量。

96 道 FinQA TRAIN 拟合题的匹配单调用复算已完成。平铺原答 17/96，平铺编译 44/96，嵌套编译 36/96。嵌套相对平铺原答净增 19.8 pp，报告簇区间为 [8.3, 31.3] pp；相对平铺编译净差 −8.3 pp，区间为 [−19.8, 3.1] pp。平铺编译答对而嵌套失去的 20 题均未执行，其中 8 题被拒且达到输出上限，4 题被拒但未达到上限，8 题通过表达式处理后仍未执行。原始平铺和嵌套调用分别计 404,948 和 386,286 tokens。平铺采集器尚有后续动作运行时，4 道题由已完结的首答回执直接复算，与 92 道完整采集行一起纳入；补跑也按原冻结提示核验。见 GB10 `oda_finqa96_single_call_comparison.json`。前 80 题的原始回执分类见 `oda_finqa80_nested_rejection_autopsy.json`。

同 96 题的回退复算显示，平铺编译后接自由答得 58 个严格正确，其中 44 个同时可执行，共 511,213 tokens；平铺编译后接嵌套得 54 个严格正确且可执行，共 541,373 tokens；嵌套后接平铺编译得 56 个严格正确且可执行，共 556,920 tokens。三臂仅在首答未执行时回退。正式总表分列严格正确、可执行、严格正确且可执行，避免把两种应用目标混在同一分数中。见 GB10 `oda_finqa96_conditional_representation_replay.json`。

`visible_formula.py` 检验自由答能否保留已有算式。默认解析最终回复中的四则表达式，要求执行结果与原答按同尺度严格一致。排除表头、同值歧义及已知冲突，多条合格算式并存时弃权，允许使用算术常量 1、2、100。96 道 FinQA TRAIN 拟合题中，31 题进入自由答回退，14 题答对，其中 5 题可复原唯一程序。补上程序后，严格正确且可执行从 44 到 49，严格正确仍为 58，沿用 127 次调用及 511,213 tokens。该检查验证数值与可定位来源，不能确认算式语义符合题意。见 GB10 `oda_finqa96_visible_formula_certificates_v1.json`。另在独立 TRAIN 校准回执上复算，正式主协议保持冻结。

同一批复算额外读取 ODA 已记录的原生推理事件。在最终回复未能恢复唯一程序时，以原最终数值和尺度核验推理中的算式，严格正确且可执行从 49 到 52，严格正确与用量保持原值。31 次回退的推理事件中，7 次出现合格程序，其中 2 次有多个候选而弃权。此增量适用于可访问这类事件的部署，作为独立校准的补充。见 GB10 `oda_finqa96_recorded_trace_formula_diagnostic_v1.json`。

48 道独立 FinQA 多步校准题复用同一复原流程，主级联的 6 个正确自由答均未补出可接受程序。4 个有算式重现原终值但未通过来源检查，1 个有多个通过来源检查的程序，1 个无可提取算式。4 个来源检查失败现场均含无法在原表文回映的操作数。用更早明确写出等式且通过来源核验的计算作中间值，在这 4 题均未找到唯一见证。严格正确且可执行仍为 17/48。见 GB10 `oda_cal_finqa_fixed_cascade_preflight_v1.json` 的 `visible_formula_completion`。

用两库各 96 道拟合题和 48 道校准题复算自由答的停止条件。把「得到数值即停止」改为「仍无可执行程序就接 Qwen→DeepSeek」，FinQA 严格可执行正确数由 51→65（拟合）和 17→22（校准），TAT-QA 由 74→81 和 34→41。直接跳过自由答的对照在四组逐题得到相同的最终正确性和执行状态，校准两库分别少用 52,236 和 32,618 tokens，校内接管次数同为 18 和 14。在校准组从原停止条件改为继续接管时，纯严格正确数分别由 23→22 和 41→41。在这条固定级联中，自由答只有复原出程序才可能增加可执行正确率。复算用 `read_oda_fallbacks` 核对原有自由答回执，并复用三模型首答。正式比较保留「数值即停」和「跳过自由答」两个对照。

将同一复原流程应用到 96 道 TAT-QA TRAIN 拟合题。保留原尺度，要求候选程序的执行终值与原自由答送入官方评分器的数字文本完全一致。19 次自由答回退有 6 次答对，最终回复未提供可接受程序，原生推理事件使其中 4 次可复原。严格正确且可执行从 70 到 74，严格正确仍为 76，沿用原 115 次调用和 346,536 tokens。这是冻结回退路径上的补充复算，正式主对照沿用原策略。见 GB10 `oda_tatqa96_recorded_trace_formula_diagnostic_v1.json`。

另一项复算针对 25 次达到上限且没有最终回复的 FinQA TRAIN 首答。25 份原生推理事件均无明确最终答案声明。当前解析范围内，12 份有可执行且能定位来源的等式，按参考答案挑选最多可救回 6 题。固定采用最后一个通过检查的等式会接纳 11 份，仅 3 份答对。用其提前结束完整级联会省 31,016 tokens，正确数从 17 降到 11，6 题错改且无额外救回。继续以已交付数值为前提复原程序。详见 GB10 `oda_finqa25_capped_trace_recovery_v1.json` 和 `oda_finqa25_capped_trace_handoff_tradeoff_v1.json`。

同 96 题也已完成对 BudgetVerify 三个固定档的同编译器复算。未追加编译时，Low、Mid、解包后的 High 为 17、17、24/96；对各档已经选中的回复应用同一公开编译器后为 44、44、54/96。三个编译后档位的正确答案均可执行，各自沿用 404,948、735,615、1,085,725 tokens。这是固定动作结果，另有正式路由拟合与校准。见 GB10 `oda_finqa96_budget_tiers_matched_compiler.json`。

`budget_policy.py --compile-route-report` 接受已完成的 BudgetVerify 原始路由报告，逐题核对分档、回执与调用计费，再给选中的原始回复使用同一公开编译器。固定档和校准选出的路由分别给出原生分、可执行分及救回与错改，另存为补充报告。已用上段 96 题绑定回执复验固定三档，分数和调用费用逐档一致，记录为 GB10 `oda_finqa96_budget_compiler_control_verified_v1.json`。教师及本地模型请求增量均为零。

采集器的 `free`、`dsl_fallback` 和 `compiled_fallback` 分别记录直接自由回答、原始 DSL 未执行后回退、编译仍未执行后回退。两条回退共用同一份首答和同一份所需自由回答，逐策略只计入其经路由选择的调用。GB10 用 400 个已完成配对验证全量模式与各自独立运行模式的分数、调用选择和计费一致，见 `matched_fallback_action_replay.json`。

在编译加自由回答后，仅无最终数值时再接同样编译的 27B。FinQA 从 126 到 128/200，13 次接管，合计已知 891,515 tokens，3 次用量未知。TAT-QA 从 162 到 167/200，15 次接管，合计已知 740,435 tokens，1 次用量未知。对剩余错题，教师回执覆盖 FinQA 72/74、TAT-QA 38/38，编译后的教师答案可分别救回 11、13 题。该可观测门控只找到 2、5 题，恢复排序 AUC 为 0.501、0.492。FinQA 两道未覆盖题保留未知。该事后回放不估计在线串行墙时。GB10 见 `analysis/final_compiled_teacher_replay.json`。

## 来源核验的错误检测

400 题均生成诊断记录。其中 249 题调用 8B，95 次产生可解析判定，152 次达到 1,024 token 上限且未交付判定，2 次回复无法解析。FinQA／TAT-QA 的规则加 8B 检测 AUC 为 0.659／0.571，覆盖 144／137 题。对相同题目去掉 8B 判词时，确定性规则 AUC 为 0.654／0.610。跨表示分歧的检测 AUC 为 0.765／0.665，覆盖 116／108 题。两信号共同覆盖的样本及类别数量见 GB10 `detection_audit.json`。

## 全量对标的样本来源

以官方全集为比较分母，同时保留分组结果。FinQA 的 1,147 题包括 200 道探针题、337 道同报告或同表题、155 道同公司同年题、15 道与官方训练集同表题，余 440 道未检出上述重叠。TAT-QA 的 718 道算术题包括 200 道探针题、186 道同表题、64 道旧 C3 原题、101 道同 C3 表的其他题，余 167 道未检出上述重叠。用户已授权在独立实验中重测官方副本，旧 IJCNN 档案和结果继续封存。GB10 `finance_frontier_benchmark_20261120_v2/panel/eval/exposure.json` 通过公开的 64 张表成员清单和原定题号哈希重建分组，仅用于分组报告。两个拟合、校准面板和全量题目保持与 v1 字节一致。

另用规范化题干与至少两个八词报告片段核对 ODA 发布的 318,599 条 SFT 及 12,187 条 RL 训练数据，两个文件均校验发布方 SHA-256。FinQA 找到 11 道题干和上下文匹配候选（SFT 10、RL 2，重合 1），其中 1 道的 MultiHiertt 来源 RL 答案通过官方评分。TAT-QA 找到 137 道匹配候选，均来自 SFT 的 Agentar-DeepFinance-100K；其中 20 道的公开最终答复通过官方评分。137 道中有 22 道落在原项目未检出重叠的 167 题内。该组名称只对应项目已列出的探针、报告、表及 C3 来源。核查覆盖当前公开后训练文件。[ODA SFT 训练文件](https://huggingface.co/datasets/OpenDataArena/ODA-Fin-SFT-318k/blob/4986d04ddb9bc70c2b84f8ce144760d9dfb2779f/train.json) · [ODA RL 训练文件](https://huggingface.co/datasets/OpenDataArena/ODA-Fin-RL-12k/blob/91d92388623efd63a37cb2b616335415e8b46cfd/train.parquet)

筛除全部题干与上下文匹配候选，FinQA 的 ODA 编译首答、冻结级联、DeepSeek→Qwen 和作者高预算级联依次为 627、690、794、798/1,136，排序保持一致。TAT-QA 的 ODA／Qwen／DeepSeek 编译首答为 408／474／479，固定 DeepSeek→Qwen 和 Qwen→DeepSeek 为 491／501，分母 581。把项目未检出的 TAT-QA 组进一步筛除上述公开候选后，两固定顺序为 116／118，分母 145。这是复用原回执的敏感性核对。官方主结果、评分与策略均沿用冻结协议。见 GB10 `oda_published_sft_rl_visible_sensitivity_v1.json`。

旧探针 400 题的 800 份平铺和自由回执已逐题匹配题号、报告、公开提示和原始计费事件。存留的服务镜像、参数、挂载与 OpenCode actor 配置均与当前配置一致。旧回执缺逐请求运行指纹，且题目已用于选路线。正式主结果使用冻结协议下的新采集，旧回执用于诊断与复算。核对见 GB10 `pilot_receipt_eligibility.json`。

## 同预算对标准备

以下按当时的拟合、校准与正式采集顺序记录。当前结论见[两套官方全量结果](#两套官方全量结果2026-11-24)。

- CAR 按论文适配。每题计入一次五类诊断，使用官方训练集拟合遗漏率并校准恢复与错改。门控后用相近校准题的错误亚型选检查，再按公开证据指针作有界修订。 [CAR 方法与附录](https://arxiv.org/html/2611.05166v1#S4)
- BudgetVerify 按论文适配。保留首答、局部复查、独立解答后再比较三个固定动作。在官方训练集取得三个动作的成败与实付成本，再训练分档路由器。 [BudgetVerify 方法](https://arxiv.org/html/2609.33052v1#S3)
- Cascade Routing 复用作者代码。在官方训练集上以同版 8B、27B 和 DeepSeek 的真实匹配结果拟合质量、费用与协方差。作者路由可选择起始模型和跳过级别，固定从 8B 开始的级联另列。无 token logprobs 的模型端使用已记录的公开执行与回答一致性特征，并标明特征适配。 [Cascade Routing 作者实现](https://github.com/eth-sri/cascade-routing/tree/9da6cf7da39c42148eae0178635e9211e5b67742)

共享相同设置的首答、证据和评分。探针的 27B 独立重解只覆盖首答错题。端到端比较另行记录正确首答上的保持和错改，以及本地生成、核验和教师的实际 tokens 与墙时。

`benchmark_panels.py` 固定官方 TRAIN 中独立来源的拟合与校准面板，各数据集预备 96/48 个来源。FinQA 从以往证实与封存组分离的 153 个 TRAIN 来源取样。按题号、报告、公司年份和表内容排除与官方评测的重叠，独立保存公开题面和答案。完整评测索引的既有暴露标记仅用于分组报告。

`benchmark_actions.py` 复用 OpenCode 和官方评分器。它采集固定三档动作、同提示独立解答与 CAR 的逐题五类诊断。High 档的盲解和比较分开计费。缓存要求同一面板、权重、推理配置和确切提示。CAR 后续修订、各策略拟合及完整评测还需实测。

`run_gb10.sh` 复用已实测的 ODA 服务与研究 GPU 租约。给定全量对标目录后，第五项参数可选 `fit`、`calibration` 或 `eval`，每个面板以独立空间 `oda_<split>_v1` 使用同一权重和生成配置。已启动两数据集各 96 个拟合来源的 `oda_fit_v1`，校准排在原拟合、嵌套和定向补跑齐全后。首答和复核均设 4,096 输出上限，成本按真实请求计。结束后释放 ODA 并恢复原 27B。CAR 修订采集从各阶段对应的首答和五类检查回执出发，并发前先初始化其 OpenCode 会话库。

- `budget_policy.py` 按每个成本权重从三个实测动作生成路由监督。保留 GBM，并用 BudgetVerify 原文表现最强的 TabFM 分支做同面板对标。GB10 的隔离依赖目录 `~/wzh/external_research_sources/finance_frontier/budgetverify-tabfm-deps-v1` 固定 TabFM 1.0.1，复用现有 1.0.0 PyTorch 分类权重完成了 CPU 三分类试跑。权重载入 54.1 s，3 个合成输入预测 1.58 s，峰值常驻内存约 12.8 GiB，见 `budgetverify_tabfm_cpu_smoke.json`。正式对标以拟合集构造监督、校准集选参，计入整个所选档的模型成本并单报路由时长。[BudgetVerify 分类器比较](https://arxiv.org/html/2609.33052v1#S4.SS2.SSS2) · [TabFM 1.0.1](https://github.com/google-research/tabfm/releases/tag/v1.0.1)
- `car_adapter.py` 用首答和五类诊断拟合错答风险，分别估计有界修复的恢复与错改，再用校准集冻结修订门槛。重读原请求和计费回执可恢复五类显式判定，运行结果记录恢复数和缺失数。GB10 的 `compare_car.enabled` 将两数据集的 CAR 拟合、校准和正式修订接入同一 ODA 服务调度。校准阶段先发布已核验的补跑合并视图，再完成两份 CAR 策略冻结；正式采集使用冻结策略。BudgetVerify 可用 `--decode-verifier-answer` 复算 High 的最终判定，沿用原有请求、成本和准入规则。本任务使用官方数值正确性、DSL 检查与公开证据位置，保留适配名。
- CAR 已在一条有完整诊断的 FinQA TRAIN 拟合题上实测修订接口。原生 Omission 检查收到可解析的保留动作，首答和最终答均未通过。一条新修订调用计 3,104 tokens，连同复用的首答和诊断共 10,622 tokens。GB10 原始回执在 `car_oda_pipeline_smoke_v1`。
- 全量报告并列原生 CAR 与 CAR 最终提交的同编译器复算。CAR 保留草稿时沿用同回复的编译结果，采纳修订时对已可执行程序应用相同的终值规则。两臂沿用冻结门控、已选答案及全部调用计费，用于衡量给 CAR 加入公共编译步骤后的对照结果。
- CAR 拟合两库共 192 次修订均无救回或错改，五类检查的拟合期望收益均为零。校准中 FinQA 的 48 次尝试未采纳编辑，TAT-QA 采纳 2 次、救回 1 次。冻结策略要求正的期望收益，因此两库全量均走保留首答分支，并计入五类检查。拟合及校准共 288 份回执中，按已有编辑范围规范化类型字段和可证明的末步追加，仅多采纳 1 次 TAT-QA 编辑，救回与错改均为零。原论文使用自然语言草稿，FinQA 的校准规模为 6,251 题，三个基座的修订门开启率为 40.2%–47.8%。本比较记录的是当前 DSL 适配的冻结行为。 [CAR 原文和附录 D](https://arxiv.org/html/2611.05166v1#A4)

原论文草稿、诊断、修订的生成上限分别为 512、256、384 tokens，使用固定非思考基座，成本单报首答后的操作。在两库各 96 道已验收的六槽计时回执中，现行 ODA DSL 适配的首答各有 95/96 次超过 512 tokens，诊断各有 96/96 次超过 256 tokens，且均未进入修订。相应速度与成本倍数仅描述该适配和实际生成预算。原生 Qwen3-8B 的 48 题文本编辑控制另报。见 GB10 `analysis/joint_pareto_thermal_v4/car_paper_budget_scope_v1.{py,json}`。 [CAR 生成配置与成本定义](https://arxiv.org/html/2611.05166v1#A5.SS1)
- 核验后的两套 96 题拟合集均能复算 BudgetVerify 三档，全部题有完整三档计费。解包现有 High 复核回复的显式判定后，FinQA 由 17 到 24，TAT-QA 由 61 到 69，无新增错改。给三个档位最终选中的程序应用同一编译器后，FinQA 三档为 44、44、54，TAT-QA 为 70、70、73。GBM 和 TabFM 均用拟合集内的 64/32 划分完成一次 CPU 拟合、预测检查，作者 Cascade 的三个估计器也在两套完整拟合集上核对了有限且随题变化的质量和成本输出。正式校准另行进行。同一批 CAR 诊断明确交付五项判断的分别为 60/96、71/96，未交付完整判断的 61 次中有 58 次到达输出上限。GB10 证据见 `train_gbm_car_fitted_input_preflight_v1.json`、`train_tabfm_fitted_input_preflight_v1.json`、`train_budgetverify_shared_compiler_preflight_v1.json` 和 `train_car_probe_delivery_preflight_v1.json`。
- 在两库拟合及校准共 288 道同题上，`replay_actions` 与比较前的 `high_solve` 回执使用同一编译器。对比编译首答，Mid 未救回题，强制 CAR 修订救回 1 题，独立重解救回 35 题、错改 17 题，其中 29 道救回题的首答未执行。High 的最终比较保住了独立重解丢掉的 15 题，也挡掉 16 道独立重解救回题，新增比较用量 769,759 tokens。16 次拦截中，10 次来自来源检查，2 次来自编译前未执行，4 次来自显式 KEEP。仅对未执行首答先调本地独立重解，再按相同顺序转 Qwen→DeepSeek，对比直接转校内模型，FinQA 拟合、TAT-QA 拟合、FinQA 校准、TAT-QA 校准的可执行正确数净差为 +1、−1、+1、0。四个面板分别多用 82,842、38,057、58,606、36,155 个配对 tokens，计费完整分母为 96、95、48、48。正式评测沿用已冻结的策略。
- 固定原比较器判定，仅把编译移到公开执行和来源检查之前，同样四个面板的 High 可执行正确数分别从 54→57、73→73、17→18、35→36。16 道曾被挡下的正确重解中恢复 5 道，无新增错改。BudgetVerify 正式报告以 `high_compiler_order` 单列这一回放，沿用原调用与计费。该对照隔离公开检查的先后顺序，比较器看到的仍是原候选。
- `cascade_benchmark.py` 调用已固定原版 `CascadeRouter`，使用公开程序执行、证据定位与相互分歧作为质量特征。GB10 隔离依赖目录使用作者发布的 NumPy、SciPy、scikit-learn 版本。对照用同一组已完成回执和同一只读校园账本快照，分别指定 `--representation raw` 和 `--representation compiled`。Cascade Routing 与 BudgetVerify 在评测数据加载前完成拟合、预算校准和策略选择。TAT-QA 用投影表执行，公开定位继续读取原表。
- 已用正式九策略入口在每个数据集的 96 道拟合题和 48 道校准题上预检作者路由。FinQA 的 1.5 倍校准预算为 5,695.41 tokens/题，48 道校准题首步选择 Qwen 42 道、ODA 6 道。TAT-QA 有 47 道校准题计费完整，预算为 4,764.10 tokens/题，48 道题的公开首步为 Qwen 25、DeepSeek 13、ODA 10。两组均零模型调用。见 GB10 `train_author_cascade_live_preflight_v1.json`。
- BudgetVerify 的 26 个 λ 在两套数据上各产生 5 组有序拟合标签。相同标签的固定种子候选共用一次拟合及校准预测，各 λ 仍单独按原公式选配置和确定前沿。同一预测器的正式评测也共用一次预测批次，其耗时在对应 λ 下引用该次实测。GB10 的 GBM 同数据复算逐项核对了全部 26 个校准结果、配额下选点和校准路线。实际预检中，FinQA 的 GBM 和 TabFM 均选 48 道 Low，得 6/48。TAT-QA 的 47 道计费完整校准题上，GBM 选 1 道 High，得 29/47，费用为 Low 的 1.026 倍。TabFM 选 3 道 High，得 30/47，费用为 1.112 倍。两套 TabFM CPU 预检分别用时约 152 和 149 秒。见 GB10 `train_local_baselines_live_cached_preflight_v1.json`。
- 编译级联保留可执行的 8B 程序。程序仍未执行时，尝试 8B 自由回答；仅未得到最终数值时尝试校内 27B、DeepSeek 的编译程序。只计选中路径上的请求，单报最终程序可执行数和自由答覆盖。固定前 32 道 FinQA 拟合题上，本地回退为 17/32、164,711 tokens，编译级联为 19/32、176,460 tokens，校内 27B 接管 3 次并救回 2 题，无错改。省略自由答、在未执行时直接按 8B、27B、DeepSeek 接管的对照得 20/32、169,926 tokens。DeepSeek 起步的未执行回退得 19/32、65,190 tokens。复算见 GB10 `oda_finqa32_contract_three_model_replay.json`。全量比较保留上述对照。
- 对拟合集第 33 至 64 题独立复算，编译级联为 20/32、171,430 tokens，直接转校内模型为 18/32、160,106 tokens。合并前 64 题，编译级联 39/64 对直接接管 38/64，区间为 [−4.7, 7.8] pp。DeepSeek 起步为 37/64、133,502 tokens，低于编译级联的 347,890 tokens。三条路径均保留至独立校准，复算见 GB10 `oda_finqa64_contract_three_model_replay.json`。
- 级联成本复算报告实付 tokens、未知用量与逐题串行调用耗时的中位数及 p90。并发采集的总墙时单列。`benchmark_actions.py --measure-wall` 在新命名空间仅执行一个预先选定的动作，单 worker 记录从请求构造到公开执行的墙时，官方评分在计时之外。该入口适用 ODA 固定动作，包含校内接管的完整策略需另测。
- GB10 已完成一条真实 ODA 计时试跑。固定哈希选取的 FinQA TRAIN 校准题，在拟合采集并行的服务上用一次调用完成编译路径，端到端 159.786 s、OpenCode 回执 159.775 s、2,904 tokens，严格评分通过。原始回执在 `oda_timing_smoke_v1`。这是计时入口的实测，策略延迟比较需要同负载的配对批次。
- `live_policy_timing.py` 在固定 TRAIN 校准题上交错运行本地回退、完整编译级联和 DeepSeek 起步三条路径。各臂使用新的原生调用与共享账本，记录完整路径墙时和计费，评分在计时之后。完整配对与未完成尝试的用量分别保存。
- 官方直跑和 CAR 采集结束后，用相同的独占 GPU 租约和冻结 ODA 服务配置做九臂同题端到端计时。首块每个数据集固定哈希取 18 题，平衡策略在序列中的位置和先后相邻关系。九臂包括本方法、CAR 冻结门控、BudgetVerify TabFM 校准前沿上的不超过 2 倍 Low 档费用点、作者编译级联的 1.5 倍校准预算点、三模型各自编译直跑，以及 Qwen 和 DeepSeek 各自起步、未执行时转交对方。TabFM 和作者 Cascade 分进程运行，沿用各自依赖。每题只发送所选策略实际要求的请求，计时涵盖分派、推理、校验和最终选择。完整配对批单列严格正确及严格正确且可执行的墙时前沿，未完配对实付用量计入实验账本。
- 计时汇总还用完整同题配对，报告本方法与各策略的实际墙时差、两种正确率差及其报告或表簇两轴联合区间。计费缺失不影响已完成的墙时配对。该区间与全量回执中的调用时长区间分别呈现，推断范围限于在线计时批次。
- `frontier_report.py` 汇总完整同题对照，核对 ODA、CAR、BudgetVerify 和原始／编译级联的评测行、已选调用和计费。两种 BudgetVerify 路由器须使用相同的拟合、校准和评测回执，以及相同的复核判定。JSON 保留全量与暴露分组，TSV 同时列出两种联合前沿的分母、可执行正确数、成本和前沿成员。报告本方法对各对照的救回、错改及净变化，为两条固定接管、本地回退和 CAR 四个预定对照提供聚类配对区间。计费缺失时，已知 tokens 标为下界。严格正确且可执行的串行调用时长前沿只要求所有策略的执行状态已知，词元前沿还要求同一批题的用量完整。
- 同一模型的首答经公开编译前后逐题配对，核对模型调用费用一致，分报严格正确及严格正确且可执行的救回、错改和报告簇区间。按全量与未检出重叠组分别汇总，联合指标另报执行状态已知的配对分母。
- 全量主表和前沿图同时纳入原 BudgetVerify 及同编译器对照。后者固定原校准得到的档位选择和实际模型调用，只将同一公开编译器应用到已选程序，逐题对齐评分与计费。独立对照表继续提供各档救回、错改及总用量。九臂在线墙时图将 CAR 和 BudgetVerify 标为原生选答版本，各点的准确率和墙时均来自该策略的同次执行。两者加同一编译器后的对照见全量主表。
- 用三档编译后的正确标签重训 GBM 和 TabFM，保留原始 Low 特征、费用和校准选点规则，并让两种训练方式都按编译后的标签计分。FinQA 的两种训练方式均选 48 道 Low，同为 16/48、182,253 tokens。FinQA 96 道拟合题中，有 91 道的三个档位得分变化相同，其中 28 道三档一起由错变对。同题各档加上相同得分时，效用差及费用排序保持一致。TAT-QA 计费齐全的 47 道校准题上，GBM 从 31→32 题、154,823→170,132 tokens，TabFM 从 32→31 题、167,738→150,841 tokens。结果是 TRAIN 拟合与校准的标签敏感性复算，未新增任何模型请求。以 v4 原始回执复算 GBM 后，编译前仅将标签改为严格正确且可执行，两库选档逐题一致。再固定评分指标、只增加编译，FinQA 仍不变，TAT-QA 改变 4 道题的选档，救回 1 题、错改 0 题。见 GB10 `analysis/joint_pareto_thermal_v4/budgetverify_gbm_train_target_sensitivity.{py,json}`。
- 预选对照另报告同一批报告簇的准确率和费用联合区间。包括 CAR、各模型编译直跑、四种固定接管顺序、本地回退、BudgetVerify TabFM 与 GBM 各自校准选出的不超过 2 倍 Low 档费用点，以及原始和编译版作者 Cascade 的 1.5 倍校准预算点。BudgetVerify 原始及同编译器结果沿用相同分档。同步报告严格正确和严格正确且可执行两种指标，后者只用双方均有执行状态的题，token 区间另要求双方计费完整。95% 同时覆盖限于每项比较的两个轴，正式评测得分不用于选点。
- `plot_frontiers.py` 从全量汇总导出严格正确率的词元和串行调用时长图。两类联合前沿均有共同样本时，还导出带 `_executable` 后缀的 PDF 和 PNG，纵轴为严格正确且可执行率，图头标明各自分母。`--online-timing` 读取两个数据集同目录的 `run.json` 和 `collection.json`，核对九策略的完整同题配对，另生成真实端到端墙时与两种正确率的四格前沿图。图中圈出点估计前沿，统计判断使用报告中的配对区间。
- 校内 Qwen 独立求解的 `online_wall` 已覆盖全部 1,865 题，计时包含请求构造、转发器、OpenCode、回执绑定和公开执行，官方评分在计时之外。FinQA 1,147 题的端到端墙时均值和中位数为 25.221 和 19.793 秒，TAT-QA 718 题为 21.556 和 16.420 秒。端到端时间减去同题调用耗时，平均增加 0.269 和 0.279 秒。DeepSeek 早一批采集的 1,865 条回执均无此墙时字段，调用耗时留作该批次的描述统计。跨模型同条件端到端延迟由独立批次测量。来源为 GB10 两模型的官方 `outcomes.jsonl`。
- `school_benchmark.py` 通过既有校内网关记录 `deepseek-v4-flash` 和 `qwen3.8-27b` 的独立解答。GB10 的 `finance_frontier_benchmark_20261120_v2/managed_profiles/` 保存两个独立运行配置，均使用 16,384 上下文和 4,096 输出的实验设置。两者在同一道合成算术题上各发 1 次请求，HTTP 200、模型标签一致且执行答案正确，分别计 899 与 525 tokens。路线锁定后已启动相同 192 题拟合集的校内采集，每模型最多 192 次 POST、3M tokens。校准已排入同一计费队列，在两模型拟合回执齐全后，使用相同设置采集两数据集各 48 个新来源，每模型最多 96 次 POST、2M tokens。本批期初扣款为 60,404,610。重放时延为逐题调用时长之和，正式墙时比较另计路由与服务开销。

DeepSeek 的首次正式交接沿用了两个合成请求之后建立的批次起点。Qwen 完成后该旧批次已达到共享请求计数上限，产出 0 条正式回执。保留旧 `fit_v1` 记录，用共享账本第 194 条之后的新 `fit_v2` 起点继续同一模型、面板与命名空间。新批已返回正式 HTTP 200 回执，后续串行采集在每阶段完整行数校验后继续。当时的校内续跑日志为 GB10 `campus_fit_v2.resume.log`。

对校内 Qwen 的全部 96 个 FinQA 拟合来源做同调用复算。原答 27/96，公开编译后 59/96，救回 34、错改 2，报告簇配对区间为 [22.9, 43.8] pp。两臂共用原有 96 次请求、316,947 tokens，可执行均为 84/96。已载入回复后的 GB10 CPU 编译逐题中位 0.084 ms。41 题触发比例规则，两个错改的官方参考程序也以乘 100 结尾。复算证据为 GB10 `campus_qwen_finqa96_compile_replay.json`，这些题用于拟合和诊断。

两校内模型各 192 道拟合题和各 96 道独立校准题均已完成。TAT-QA 的全部 96 个拟合来源，Qwen 原答与公开编译均为 77/96，DeepSeek 从 78 到 80/96，新增的两次命中来自回复格式修复。各模型已知用量分别为 231,894 与 124,072 tokens，各有 1 次未知。复算见 GB10 `campus_tatqa96_compiler_cross_model_replay.json`。

两校内模型共同的 96 个 FinQA 拟合来源上，Qwen 从 27 到 59/96，DeepSeek 从 28 到 59/96。两者错改的是同 2 题。编译后共同答对 51 题，各自独有 8 题。逐模型复用原请求，完整计费分别为 316,947、191,204 tokens，逐请求时长之和分别为 2,269.0、1,047.0 s。保留单模型直跑和预定顺序级联，以正式成本曲线比较。复算见 GB10 `campus_finqa96_compiler_cross_model_replay.json`。

校内 DeepSeek 与 Qwen 均按同一协议采齐 FinQA 1,147 与 TAT-QA 718 题。每个模型最多 1,865 次请求与 15M tokens。ODA 的 96 道校准题和 1,865 道官方首答已完整落盘，两套 CAR 策略已冻结。官方二次动作在同一冻结批次中从已有回执续跑。路由拟合与选参只使用拟合和校准分区。

ODA 正式评测先采齐两数据集 1,865 题的首答，同次调用给出原始与编译结果，写入 `direct_outcomes.jsonl`。随后按原定动作收齐复查、重解、自由答和 CAR 探针，复用同一命名空间下的首答回执。首答阶段沿用冻结题目、提示、服务、输出上限与 8 个 worker。全量联合比较仍读取全部动作收齐后的 `outcomes.jsonl`。

三模型全量首答齐全后，由独立 CPU 队列调用 `frontier_report.py --direct-runs ODA QWEN DEEPSEEK`，逐题绑定原始回执、官方分与账本，先发布各数据集的直跑 JSON 和 TSV。FinQA 1,147 条首答完整落盘后，独立队列按同一评分器提前发布 FinQA 直跑结果，校验冻结题序与回执。每种模型同时列原答和编译答案，以及共同计费样本的准确率与成本。CAR、BudgetVerify、Cascade 和端到端配对计时仍进入后续正式比较。

两套官方全集的三模型首答核对已完成。FinQA 上，ODA 由 284 提至 634/1,147，救回 360 题、错改 10 题，净增 30.51 pp，报告簇配对 95% 区间为 [27.38, 33.74] pp。未检出所列重叠的 440 题上由 121 提至 245。TAT-QA 上，ODA 由 446 提至 505/718，救回 59 题、错改 0 题，净增 8.22 pp，表簇区间为 [6.19, 10.36] pp。未检出所列重叠的 167 题中净增 15 题。校内 Qwen 和 DeepSeek 的编译首答在 FinQA 上分别答对 751 和 766 题，在 TAT-QA 上分别答对 590 和 598 题。三模型均使用同一编译器，编译复用全部首答。见 GB10 `official_direct_comparison_v1/{finqa,tatqa}_direct.json`。

FinQA 的 1,147 道官方题已收齐二次动作，并在 GB10 `official_finqa_early_v1/finqa_frontier.json` 发布全量复算，包含 CAR、BudgetVerify 两种路由器及作者 Cascade Routing。在 1,132 道具有完整用量和执行记录的共同题上，冻结级联有 690 道严格正确且可执行，耗用 6.10M tokens。保持 ODA 首答及 Qwen→DeepSeek 顺序、跳过自由答提前停止时有 779 道，耗用 5.72M。直接调用 DeepSeek 并编译有 762 道、2.23M，以未执行为条件续接 Qwen 有 793 道、2.50M，作者 Cascade Routing 共享编译器后有 795 道、6.33M。这后三种组成记录成本下的前沿。

配对齐全的 1,146 道题上，冻结级联相对同起点跳过自由答的策略低 7.85 pp，报告簇联合 95% 区间为 [−9.65, −6.17] pp，并额外用 330 tokens/题 [203, 462]。用时前沿按所选调用的实测时长串行相加。TAT-QA 二次动作已纳入[全量结果](#两套官方全量结果2026-11-24)，同条件端到端计时仍单列。

在共同的 1,132 题上直接比较前沿上的两条级联。共享编译器的作者 Cascade Routing（λ=1.5、2、3 的逐题选择一致）相对固定 DeepSeek→Qwen 救回 25 题、错改 23 题，可执行正确率差为 +0.18 pp，报告簇联合 95% 区间 [−1.07, 1.45]。作者级联多用 3,375 tokens/题 [3,230, 3,525]。固定策略节省 60.4% tokens，两条策略的正确率差尚未分辨。BudgetVerify 的 GBM 与 TabFM 在校准集均选出 λ=0.8，正式评测均退到固定 Low。两者同编译器均答对且可执行 626 题，记录 4.39M tokens。

自由答的后置编译也在完整 FinQA 回执上复算。原级联的 164 个数值提前停止现场中，50 个终值正确。仅看最终回复可复原 3 个合格程序，加入已保存的推理轨迹后有 18 个，其中 13 个严格答对。复算让已复原程序留用、其余题按同样的 Qwen→DeepSeek 顺序接管。相对直接跳过自由答，在 1,147 题上仅增加 1 次严格正确且可执行（789→790，救回 1、错改 0），共多计 994,932 个已知 tokens。配对齐全的 1,146 题上每题多用 865 tokens [742, 990]。该追加诊断复用全部已有调用，正式策略保持冻结。见 GB10 `official_finqa_early_v1/finqa_certified_free_gate_diagnostic.json`。

在 GB10 为这 5,595 份绑定首答测量本地处理开销。执行器预热后，对每份已载入的回复交错执行原始解析与公开编译，两臂各做三次，并均计入终值执行。按题取三次平均墙时差后，三模型的新增中位耗时在 FinQA 为 0.064–0.069 ms，在 TAT-QA 为 0.031–0.033 ms，p90 分别为 0.111–0.134 和 0.040–0.075 ms。六组原始与编译分数均与全量首答报告一致。此计时从已有回复开始，读取回执、模型请求与官方评分在区间外。

ODA 的同回复消融显示两套任务的收益来源不同。FinQA 上，格式解析救回 31 题，表范围绑定救回 10 题，未引入错改，原始 284 题增至 325 题。比例终值规则再救回 319 题、错改 10 题，增至 634 题，增量 26.94 pp，报告簇区间 [23.88, 30.10] pp。TAT-QA 的 59 题增益来自格式解析 37 题和表范围绑定 22 题，均无错改。所有官方分数与已发布首答回执逐题核对。见 GB10 `oda_official_compiler_components_v1.json`。

用 FinQA 全量首答分开检查数值精度与尺度。只允许 1% 相对容差时，ODA、校内 Qwen、DeepSeek 原答各新增 7、7、8 题。再允许参照金标的乘 100 或除 100，另有 360、428、432 题通过。公开编译器分别将其中 309、363、356 题转成严格正确且可执行的答案。尺度差异远大于小数精度差异，在三个模型中均可观察。宽松分数仅用于诊断，同预算主表沿用统一的官方严格评分。见 GB10 `official_finqa_direct_scale_tolerance_diagnostic_v1.json`。

按 CAR 附录 F.3 的描述做一项计分敏感性复算。以同一批 1,147 题为分母，在程序执行成功且得到数值时先处理显式百分比声明，再用绝对误差 ≤10⁻⁴ 匹配 `exe_ans`。仅这一步时，三模型的原答→编译答为 284→636、398→753、390→769。对题干或提交明确标注百分比的样本，再按参考尺度允许 ×100 或 ÷100 匹配，三组为 606→651、774→768、757→781，未检出所列重叠的 440 题为 241→251、316→312、300→308。这是对同一执行结果的归一化敏感性，主表继续使用严格执行分。 [CAR 附录 F.3](https://arxiv.org/html/2611.05166v1#A6.SS3)

按题对齐三个模型的首答，FinQA 中编译救回 0、1、2、3 个模型的题数分别为 706、70、72、299。三个原答均错的 675 题中，385 题至少有一个模型经编译答对。未检出所列重叠的 440 题中，111 题在三个模型上均由错变对。TAT-QA 的四档分别为 649、62、7、0，单模型救回的 62 题中有 53 题只在 ODA 上救回。FinQA 的收益集中在同一批题上，TAT-QA 的格式修复更多取决于模型。直跑和全量报告均可在 `paired_compiler_effect.strict_rescue_overlap_by_stratum` 复算，沿用官方严格评分和原始回执。

将同题变化定位到格式编译和比例终值两步。FinQA 的 299 道三模型共同救回题中，298 道在三个模型上都由比例终值规则完成救回。全部 32 次错改集中在 11 道题，10 道涉及三个模型，另 1 道涉及 Qwen 和 DeepSeek。逐题执行参考程序，11 道错改题的参考程序都以乘 100 结束并通过严格评分，删去该步全部失分。299 道共同救回题的参考程序均通过严格评分，均无末步乘 100。这组事后诊断使用参考程序说明比例约定的题目间差异，正式编译器继续从公开输入判定。

同一批 FinQA 首答按参考程序步数分层。654 道单步题上，ODA、Qwen、DeepSeek 的严格可执行正确数分别为 206→410、294→485、281→485，均无错改。493 道多步题上分别为 78→224、104→266、109→281，三模型全部 32 次错改均落在多步组。单步和多步的净增均超过 29 个百分点。参考步数仅用于报告，直跑和全量入口均在 `reference_depth/single` 与 `reference_depth/multi` 输出同题结果。

固定同一编译器、校内模型顺序和未执行接管规则，逐题复算前置 ODA 的效果。DeepSeek→Qwen 加前置 ODA 后，FinQA 从 802 降至 789，救回 25、错改 38，已知用量从 2.55M 增至 5.27M tokens。TAT-QA 从 613 降至 596，救回 15、错改 32，已知用量从 1.13M 增至 2.58M tokens。Qwen→DeepSeek 加前置 ODA 后，两库由 801→789 和 626→597，已知用量由 4.15M→5.78M 和 2.04M→2.80M。共同计费样本上，两种顺序、两个数据集均确认前置 ODA 增加用量。TAT-QA 上两种校内起步路径在可执行正确率和用量的联合区间下均占优，FinQA 全量的正确率差区间含零。以上复用独立首答回执，隔离了增加前置模型的影响。见 GB10 `official_fixed_oda_prepend_first_replies_v1.json`。

同批经编译首答的候选覆盖显示，DeepSeek 答错而 Qwen 答对的题有 65／32 道（FinQA／TAT-QA），其中 36／15 道符合未执行接管门槛，另 29／17 道的 DeepSeek 程序能执行但答错。三模型正确候选并集为 846／640 题，其中 15／10 题只有 ODA 答对。该事后覆盖上界使用参考评分，说明仅按执行失败接管会漏掉哪些可恢复题。

前置能省 tokens 的条件是省下的接管用量超过所有 8B 首答的用量。FinQA 在 DeepSeek→Qwen 的 1,138 道共同计费题上，8B 首答用了 4.41M tokens，避免的校内用量为 1.70M。接管节省不足以抵消普遍前置的费用。该结论针对固定接管规则，实时墙时由单独配对批次测量。

单独考察校内配额。以 DeepSeek→Qwen 为参照，前置 ODA 将 FinQA 的校内调用从 1,221 降到 322，TAT-QA 从 756 降到 162。若分别给本地和校内 token 赋固定单位成本，在共同计费题上，本地／校内的单位成本比低于 0.385 和 0.347 时，对应数据集的加权成本下降。反向顺序的持平比分别为 0.631 和 0.661。持平比由节省的校内 tokens 除以前置的本地 tokens 得出。正确率差继续使用同一配对回执，墙时另行测量。

固定接管路径和已知输入费用，用同题回执求前置 ODA 的用量持平点。以 DeepSeek→Qwen 为参照，FinQA 的前置输入为 1.61M tokens，省下的校内用量为 1.70M，留给 1,138 道 ODA 首答的输出共 87,256 tokens。TAT-QA 的 717 道配对题对应 72,975 个输出 tokens。两库分别要求原输出减少 96.9% 和 95.2%。以 Qwen→DeepSeek 为参照，要求分别减少 58.3% 和 49.4%。这些数值是保持原接管集合与输入成本的算术界限。见 GB10 `official_fixed_oda_output_break_even_v1.json`。

缓存敏感性复算中，ODA 的 1,864 份有计费首答和 DeepSeek 的 1,856 份有计费首答均明确记录零缓存读取，Qwen 账本未返回缓存读取字段。保持既有回复和接管不变，即使免去前置 ODA 的全部输入 token，单计它的输出，相对 DeepSeek→Qwen 仍多用 1,097,722（FinQA）和 751,575（TAT-QA）tokens。此界限以校内用量原值计入，说明需要减少前置生成成本才能让当前路径持平。

用同题回执区分接管选择的上限和新增模型的独有覆盖。FinQA 的 DeepSeek→Qwen 答对 802 题，按参考答案在两校内回复间逐题选择可达 831 题，再纳入 ODA 可达 846 题。TAT-QA 两校内模型中较强的固定路径 Qwen→DeepSeek 为 626，校内并集为 630，三模型并集为 640。ODA 独有的严格可执行正确分别为 15 和 10 题，其中两库未检出重叠组各占 3 题。并集仅量化已生成候选的上限。见 GB10 `official_matched_model_unique_contribution_v1.json`。

在上述完整 DeepSeek 直跑回执上逐题复算，FinQA 原答、仅格式与表范围编译、再加比例终值规则分别为 390、415、766/1,147。加比例规则救回 362、错改 11。最终相对原答净增 32.78 pp，报告簇 95% 区间为 [29.56, 36.04]，未检出重叠的 440 题上净增 31.36 pp。TAT-QA 三档为 583、598、598/718，无错改。两套共记录 3,229,829 已知 tokens，9 次用量未知，编译复用原调用。该批完整保留调用耗时，启动时尚无 `online_wall` 字段。端到端同条件计时另行采集。GB10 证据见 `official_deepseek_direct_compiler_v1.json`。

校内 Qwen 和 DeepSeek 的 FinQA 1,147 道官方题已完成首答配对复算。校内 Qwen 原答、仅格式与表范围、完整编译三档为 398、399、751/1,147，完整编译救回 364、错改 11，净增 30.78 pp，报告簇配对 95% 区间为 [27.45, 34.10] pp。DeepSeek 三档为 390、415、766。完整编译后 Qwen 相对 DeepSeek 低 1.31 pp，区间为 [−3.55, 0.95] pp。未检出重叠的 440 题上两者分别答对 306 和 303 题。Qwen 记录 3,769,235 已知 tokens、两次未知，DeepSeek 记录 2,241,636 已知 tokens、八次未知。2,294 次首答均已核对冻结题面、原始事件和账本，零新增调用。Qwen 的 FinQA 数据取自同批次完整前缀。见 GB10 `official_finqa_managed_direct_comparison_preflight_v1.json`。

在这 1,147 道 FinQA 官方题上复算两个固定顺序，以首答编译后仍未执行为接管条件。DeepSeek→Qwen 接管 74 题、救回 36、错改 0，从 766 到 802/1,147，计 2,546,320 已知 tokens，另有八次用量未知。Qwen→DeepSeek 接管 142 题、救回 50、错改 0，从 751 到 801/1,147，计 4,146,954 已知 tokens，另有三次用量未知。在 1,137 道计费完整的共同题上，Qwen 起步相对 DeepSeek 起步的可执行正确率差为 −0.09 pp，报告簇配对联合 95% 区间为 [−1.61, 1.49] pp，每题额外用量区间为 [1,283, 1,530] tokens。DeepSeek 起步仍有 29 道已执行错题可由 Qwen 的既有回复答对。该计数仅表示可恢复空间，两种顺序均沿用已有回执。见 GB10 `official_finqa_managed_fixed_cascades_preflight_v1.json`。

用相同回执分开核对编译对答案和接管的影响。DeepSeek→Qwen 从原答的 431/1,147、116 次接管，经格式与表范围编译到 434/1,147、74 次接管，少计 142,894 已知 tokens。固定新答案，仅把接管判定从原答切换到格式编译后，救回 3 题、错改 1 题，省去 42 次接管。再加终值比例规则救回净 368 题，接管集合不变。Qwen→DeepSeek 对应三档为 437、438、801/1,147，接管 145→142→142。该复算分开识别了格式编译节省接管与比例规则提高正确率的作用，并展示节省量依赖起步模型。见 GB10 `official_finqa_managed_compiler_handoff_ablation_v1.json`。

TAT-QA 718 道官方 Dev 算术题的校内首答配对复算已收齐。Qwen 的原答和编译分为 588→590，DeepSeek 为 583→598，均无错改。两模型分别记录 1,854,881 和 988,193 个已知 tokens，各有一次用量未知。TAT-QA 的完整编译和仅格式与表范围编译逐题一致。编译后 Qwen 相对 DeepSeek 低 1.11 pp，表簇配对 95% 区间为 [−3.25, 0.97] pp。两模型的 1,436 次首答均已核对原始回执和账本。见 GB10 `official_tatqa_managed_direct_comparison_preflight_v1.json`。

在同一批 TAT-QA 回执上，DeepSeek→Qwen 接管 38 次，救回 15 题、错改 0，得 613/718，计 1,125,852 个已知 tokens。Qwen→DeepSeek 接管 86 次，救回 36、错改 0，得 626/718，计 2,040,493 个已知 tokens。两条路径各有一次未知用量。在共同计费完整的 716 题上，Qwen 起步的联合正确率高 1.82 pp，表簇联合 95% 区间为 [0.42, 3.28] pp，每题多用 [1,153, 1,414] tokens。未检出所列重叠的 167 题上两条路径均得 137。DeepSeek 起步的原答级联也得 613/718，接管 56 次。两条路径均零新增调用。见 GB10 `official_tatqa_managed_fixed_cascades_preflight_v1.json`。

接管规则不变，检验仅凭公开题面选择两模型起步顺序。用 TRAIN 拟合题按报告五折估计正确增量和用量差，选择保持固定臂最高正确数的最低成本规则。FinQA 拟合选择了固定 Qwen 起步，独立 48 题上却为 22 对 DeepSeek 起步的 25；即使逐题知道两臂结局，保持 25 题时最高也只能省 7.8% tokens。TAT-QA 拟合集选中岭回归规则，在独立校准 47 道完整计费题上达到 44 道可执行正确，与固定 Qwen 起步相同，用量从 145,320 降至 121,268（−16.6%）。见 GB10 `train_managed_order_selection_v1.json`。

用该 TRAIN 规则复算 TAT-QA 官方首答。在共同计费的 716 道题上，规则、固定 Qwen 起步、固定 DeepSeek 起步分别为 621、624、611 道可执行正确，用量 1.669M、2.037M、1.122M tokens。规则相对固定 Qwen 节省 18.0%，正确率差 −0.42 pp，表簇联合 95% 区间 [−1.39, 0.43]。未检出所列重叠的 167 题上为 139、137、137。保持 436 次 Qwen 起步而均匀分配，随机期望为 618.9 题，达到至少 621 题的精确概率为 0.240。规则提供中间成本点，其相对随机分配的有效选择优势仍待验证。该补充复算零新增调用，正式路线保持冻结。见 GB10 `official_tatqa_managed_order_selection_replay_v1.json`。

按 FinQA 相同的接管消融复算 TAT-QA。DeepSeek→Qwen 固定原答接管集合时，格式编译从 613 提到 614。按编译后的可执行状态重新判定接管，少调用 18 次，少计 43,196 个已知 tokens，总分回到 613。18 道省去接管的题中，DeepSeek 恢复执行且答对 15 道，这 15 道均可由编译后的 Qwen 回复答对。另有一道恢复了执行却仍答错，原本接管可答对。反向顺序少调用 2 次，答对数从 625 到 626。见 GB10 `official_tatqa_managed_compiler_handoff_ablation_v1.json`。

同一批回执的剩余错误中，FinQA 有 307 题已执行但答错，其中 82 题命中四个预定倍率之一，225 题均未命中。TAT-QA 有 82 题已执行但答错，其中 28 题仅换合法尺度标签可命中官方评分，54 题穷举合法尺度后仍错。两数据集另有 36 与 11 题达到输出上限且没有最终答复。倍率和尺度枚举使用参考答案，量化这组改动的可修复空间。已冻结的正式策略继续沿用，逐项计数见同一 GB10 报告的 `residual_diagnosis`。

两校内模型的已配对拟合集上，仅在首答编译后仍未执行时接管。FinQA 从 DeepSeek 的 59 到 64/96，接管 9 次；从 Qwen 的 59 到 66/96，接管 12 次。TAT-QA 从 DeepSeek 的 80 到 80/96，接管 5 次；从 Qwen 的 77 到 83/96，接管 11 次。四个方向均无错改。加入显式来源冲突与未匹配数值会额外调用 7、6、5、5 次，其中只有 TAT-QA 的 Qwen 起步多救回 1 题。这些是已收齐的同调用拟合复算，见 `campus_{finqa,tatqa}96_grounded_handoff_replay.json`。正式曲线加入固定顺序和 DeepSeek 起步的未执行回退对照。

独立校准复算中，DeepSeek 起步的未执行回退将 FinQA 从 24 提到 25/48，接管 4 次、共 105,120 tokens；扩大到显式冲突触发多调用 7 次并错改 1 题。Qwen 起步的同一回退将 TAT-QA 从 41 提到 45/48，接管 6 次、共 148,997 tokens，继续扩大触发未增加成功数。两处未执行回退无错改。所有方向与已知用量见 GB10 `campus_{finqa,tatqa}48_calibration_grounded_handoff_replay.json`。保留两个起步方向进入正式评测。

把「可执行但存在未定位数值」从显式冲突中单独拆出。两库共 288 道拟合及校准题中，编译后的 DeepSeek 只有 7 道可执行题命中此规则，原答 6 对 1 错。用相同编译器处理的 Qwen 可执行回复接管，救回和错改均为 0，预计增加原回执中记录的 20,177 tokens。相比之下，20 道未执行题接管后救回 7 道。复算仅使用 `campus_{fit,calibration}_*` 的绑定回执，定位沿用 `benchmark_actions.observable` 的 `match_count`，正式策略不加该触发规则。

用相同校内回复测剩余接管空间。独立校准的 FinQA 中，DeepSeek 有 20 道已执行错题，Qwen 仅能救回其中 1 道。若在全部 44 道 DeepSeek 已执行题上也调用 Qwen，要多计 143,038 tokens；即使用参考答案从这两份既有回复中挑选，正确数上限也只是 25→26/48。TAT-QA 对应 4 道已执行错题可救回 2 道，全部 46 道已执行题的附加用量为 121,886 tokens，上限为 43→45/48。拟合及反向顺序的对应结果见 GB10 `campus_train_after_execution_headroom_v1.json`。

在同一校准回执上分解编译器。FinQA 上 Qwen 的原始、仅格式与表范围编译、再加比例约定三档为 9、9、19/48；DeepSeek 为 12、13、24/48。全编译分别救回 12 与 14 题，两个模型均错改同样两题。两模型的 TAT-QA 三档分别为 41、41、41/48 和 40、42、42/48。每一模型的三档共用同一份调用回执。见 GB10 `campus_{finqa,tatqa}48_calibration_compile_components.json`。

48 道独立 FinQA 多步校准题的 ODA 首答已收齐，按冻结请求与原始回执复算，编译后由 6 提升到 16/48，救回 12、错改 2，报告簇配对增量为 20.8 pp [6.3, 35.4]，沿用 182,253 tokens。同题校内 Qwen 为 9→19、155,622 tokens，DeepSeek 为 12→24、92,536 tokens。此处只核对首答阶段，ODA 校准的其余动作及 CAR 冻结继续采集。见 GB10 `oda_cal_finqa_direct_compiler_preflight_v1.json`。

在 48 道独立 TAT-QA TRAIN 校准题上，复用各模型的首答回执。编译前后 ODA 为 29→32、校内 Qwen 为 41→41、DeepSeek 为 40→42，三组均无错改。ODA 增量为 6.25 pp，表簇配对 95% 区间为 [0, 14.58] pp。三组分别记录 152,812、131,722 和 70,580 个已知 tokens，DeepSeek 另有一次用量未知。ODA 有 8 次首答达到输出上限。该对照核对首答编译效果，各级联按冻结条件等所需回执齐全后复算。见 GB10 `oda_cal_tatqa_direct_compiler_preflight_v1.json`。

同一批 48 道 FinQA 校准题的 15 条必需自由答也已齐。主编译级联严格分 23、严格正确且可执行 17，共 252,893 tokens。DeepSeek→Qwen 为 25、25，共 105,120 tokens。主级联相对它的可执行正确率差为 −16.7 pp，准确率与用量两轴配对区间分别为 [−31.3, −4.2] pp 和每题多 [1,897, 4,444] tokens。跳过自由答的 ODA→DeepSeek→Qwen 得 23 个可执行正确，仍耗 220,994 tokens。所有路径均绑定已有回执，零新调用。GB10 见 `oda_cal_finqa_fixed_cascade_preflight_v1.json`。冻结的全量主对比与在线计时仍照常推进。

TAT-QA 的 48 道独立校准题按相同方式复算。主级联得 41 个严格正确、34 个严格正确且可执行，计 194,364 tokens。跳过自由答的 ODA→Qwen→DeepSeek 与 ODA→DeepSeek→Qwen 均得 41 个可执行正确，分别计 205,540 与 182,284 tokens。DeepSeek→Qwen 得 43/48、80,416 个已知 tokens，另有一次用量未知。Qwen→DeepSeek 得 45/48、148,997 tokens。在 47 道计费完整的配对题上，主级联相对 DeepSeek→Qwen 的可执行正确率低 19.15 pp，表簇配对 95% 区间为 [−36.17, −4.26] pp，并且每题多用 [1,535, 3,493] tokens。见 GB10 `oda_cal_tatqa_fixed_cascade_preflight_v1.json`。

拟合集事后检查发现，两模型共同错改的两题都是两个裸数字相除再乘 100 的两步程序。对已触发比例规则的程序，按这一形状保留末步，在两个 96 题拟合集上均从 59 提到 61/96。固定同一条件在独立校准组复算，Qwen 从 19 提到 20/48，DeepSeek 从 24 提到 25/48，两个模型均保住同一题且无新增错改。校准只涉及一道独立题。见 GB10 `campus_finqa48_calibration_literal_divide_veto.json`，主比较继续使用原冻结编译器。

DeepSeek 全量同回执复算推翻了这条护栏的泛化。在原规则改写的 450 道 FinQA 官方题上，护栏拦下 192 次，救回 2 题、错改 176 题，正确数从 766 降至 592/1,147（−15.17 pp，报告簇 95% 区间 [−17.87, −12.51]）。未检出重叠的 440 题也从 303 降至 235。拟合和校准组的同代码核对分别只拦下 2/39 和 1/21 次原规则改写。护栏依据 TRAIN 结果选定，冻结时 DeepSeek 官方直跑已开始，完整官方汇总随后发布。主结果保留原规则，护栏作为固定选择的补充复算。GB10 见 `official_deepseek_direct_compiler_v1.json` 的 `literal_ratio_sensitivity`。

按参考程序步数追溯，拟合 96 题和校准 48 题均为多步，官方集含 654 道单步和 493 道多步。护栏在单步题拦下 184/213 次改写，错改 173 题、无救回。多步题拦下 8/237 次，救回 2 题、错改 3 题。这两组进入全量报告的事后分层。全部 6,251 个 FinQA TRAIN 参考程序均能严格执行，其中 2,691 题命中同一公开百分比提示。原比例改写会使 64 个本来正确的参考程序失分，窄护栏保住其中 18 个。参考程序的步数与答案仅用于复算和报告。GB10 见 `finqa_reference_scale_and_guard_by_depth_v1.json`。[FinQA 原文与数据](https://aclanthology.org/2021.emnlp-main.300/)

仅用题干预测参考程序是否保留末尾 `×100`。按题号、报告、公司年份和表格内容整组排除官方公开题面的重叠来源，对 1,313 道两种终步形状的 TRAIN 题做五折来源留出。词和字符 TF-IDF 加平衡逻辑回归的平均精度为 0.240（类别比例 0.028）。固定每折前 5% 提议保留，70 次中只有 14 次符合参考，净少 42 题。限于 605 道多步题时平均精度为 0.485（类别比例 0.061）。在另行整组留出的 144 道多步题上，按固定 0.5 阈值复算两模型已有回复，只对原编译器会移除末步的候选保留 `×100`。Qwen 从 78 到 79，DeepSeek 为 83 到 83。该信号暂留作诊断。GB10 见 `finqa_train_scale_text_grouped_v1.json`。

正式 FinQA 编译级联另报 `literal_ratio_sensitivity`。按上述条件复算三个直跑与三条固定接管路径，检查题目、模型、可执行性和计费一致，报告预测值变化、救回与错改。规则只改变已选可执行程序的数值，自由回答与原有接管顺序照常。最终 JSON 单列这一结果，覆盖全量和未检出重叠组。

GB10 用新入口复算前 80 道 FinQA TRAIN 拟合题。护栏使 ODA 直跑由 37 到 38/80，Qwen 由 50 到 52/80，DeepSeek 由 48 到 50/80，三者都没有新增错改。完整编译级联由 54 到 55/80，DeepSeek 起步由 53 到 55/80；两条路径各自保持原有调用，共 435,164 与 173,957 tokens。此结果仍属拟合集，见 `oda_finqa80_literal_ratio_fixed_sensitivity.json`。

全 96 道匹配拟合题上，8B 直接接管与先自由回退的完整级联同为 65 个严格正确。直接接管的 65 个正确均可执行，计 525,454 tokens；完整级联有 51 个正确且可执行，计 559,434 tokens。DeepSeek 起步有 64 个正确且可执行，计 226,836 tokens。护栏复算使这三条路径均达 66/96。见 GB10 `oda_finqa96_fixed_policy_fit_summary.json`。三条路径均进入独立校准与正式比较。

同一批 96 题上的两轴配对区间显示，完整级联相对 DeepSeek 起步为 +1.04 pp [−6.25, 9.38]，每题多花 3,465 tokens [2,589, 4,394]。相对 8B 直接接管准确率差为 0 pp [−6.25, 6.25]，每题多花 354 tokens [−69, 800]。拟合证据支持继续保留 DeepSeek 起步作为强成本对照。见 GB10 `oda_finqa96_paired_frontier_uncertainty_v1.json`。

复用 192 道 TRAIN 拟合题的首答和回退回执检验联合指标。FinQA 的完整级联与 8B 直接接管严格答对均为 65/96，严格正确且可执行为 51 对 65，差 −14.6 pp，准确率与调用时间的两轴联合区间中，准确率差区间为 [−22.9, −7.3] pp。TAT-QA 对应严格分 80 对 81，严格正确且可执行为 74 对 81，差 −7.3 pp [−13.5, −2.1]。这 14、6 个正确但不可执行的数值答复来自自由回答回退。正式对比沿用预定策略及两项指标。见 GB10 `train_full_fit_pair_effect_v1.json` 的 `two_metrics_tradeoff_replay`。

沿同一批回执只接受能复原程序的自由答，其余依次接 Qwen 和 DeepSeek。对比未执行就直接接管，FinQA 严格正确且可执行由 65 到 68/96，救回 3、错改 0，净增 81,661 tokens。31 次自由答多用 106,265 tokens，避免 8 次接管、省 24,604 tokens。TAT-QA 同为 81/96，多用至少 48,848 已知 tokens，两臂共用 1 次计费未知调用。放宽为任意数值可结束时，对应联合分是 51 与 74。复算仅读取公开结果选择路径，结果表在 `train_full_fit_pair_effect_v1.json` 的 `formula_gate_routing_replay`。保留直接接管作为正式的成本对照。

仅用同一 DSL 首答做公式复原时，FinQA 的 31 次未执行中有 25 次达到输出上限，TAT-QA 的 19 次中有 16 次达到上限。正常交付的其余 9 次没有可锚定的终值，复原未触发，严格正确且可执行仍为 65/96 与 81/96，所选调用和用量与直接接管相同。按已交付数值复原的适用性取决于首答是否给出明确数值。见 `train_full_fit_pair_effect_v1.json` 的 `first_reply_formula_gate`。

纳入四种固定接管顺序后，96 题的 token 和串行调用时间点估计前沿都由三条纯校内路径构成。DeepSeek 直跑、DeepSeek 未执行时转 Qwen、Qwen 未执行时转 DeepSeek 分别为 59、64、66 题，费用为 191,204、226,836、345,781 tokens。完整级联为 65 题、559,434 tokens。更新的同题作图数据见 GB10 `oda_finqa96_frontier_plot_input_train_v2.json`。

复算两数据集各 96 道拟合题的绑定首答。固定 DeepSeek 优先，只增减前置 8B，FinQA 严格分从 64 到 65，TAT-QA 从 80 到 81。完整计费配对分别净增 258,318 tokens（96 题）和 185,911 tokens（95 题），单题净省费用的分别为 5、1 题。即使在 8B 已执行并避免校内调用的分组，8B 总费用仍比省下的费用分别多 100,962、96,291 tokens。Qwen 优先时，前置 8B 分别少对 1、2 题，净增 179,673、96,539 tokens（96、94 个完整计费配对）。TAT-QA 的同回复编译使 ODA 由 61 到 70、Qwen 为 77 到 77、DeepSeek 由 78 到 80，三臂均无错改。复算使用原有调用，详见 GB10 `train_full_fit_pair_effect_v1.json`。正式全量汇总沿用这两项拆分。

对同一批 96 道 FinQA 拟合题的绑定回执分解首答用量。8B、校内 Qwen、DeepSeek 的严格编译分为 44、59、59，首答总用量为 404,948、316,947、191,204 tokens，其中输出分别为 277,349、181,491、72,015。达到同一生成上限仍无答案分别有 25、12、6 题，分别占各自首答总用量的 33.1%、20.9%、16.3%。8B 编译后未执行的 31 题中，至少一个校内模型可救回 22 题。能执行却答错的 21 题中，只有 3 题可救回。这将长生成无交付列为成本来源，并量化了未执行接管能覆盖的错误。不同提供方按各自口径记录 tokens，同条件墙时由独立批次测量。见 GB10 `train_compile_residual_cost_and_recovery_v1.json`。

官方两库的 5,595 份首答回执复算了这一成本分解。共同计费题上，ODA 相对 DeepSeek 分别多用 2.17M 和 1.23M tokens，输出占差额的 95.4% 和 97.3%。ODA 达到输出上限仍无最终文本的题分别为 229/1,147 和 98/718，消耗各库 ODA 已知总用量的 28.5% 和 22.7%。在 ODA 已编译可执行的题上，仍产生相对 DeepSeek 净额外费用的 62.6% 和 68.8%。缩短未交付路径只能覆盖部分开销，已交付并可执行的长生成也是主要成本来源。见 GB10 `official_first_reply_cost_diagnostic_v1.json`。

固定首答中能执行的结果，理想地修对所有未执行题，ODA 的联合正确数上限在 FinQA 为 75/96，在 TAT-QA 为 89/96。若进一步把未执行首答的输出 token 全部免去，仍按原值计输入与已执行首答，FinQA 的 ODA 开销下界为 286,276 tokens，高于 DeepSeek→Qwen 的 226,836。在 TAT-QA 的 95 道完整计费配对题上，下界为 206,332，对照为 141,898。若要与该强模型起步策略等 token，ODA 首答总开销至少要降 44.0% 与 48.9%。这两个界限针对固定先跑 ODA 和现有首答开销，提示成本改进还需触及首答选择或已执行回答的长度。见 `train_full_fit_pair_effect_v1.json` 的 `oda_first_call_cost_floor`。

同一界限在两套官方全集上也成立。保留 ODA 所有已执行首答，允许接管把其余题全部答对，FinQA 上限 921/1,147，仍有 226 道已执行错题；TAT-QA 上限 642/718，仍有 76 道已执行错题。在三模型首答用量完整的 1,136／716 题上，即使后续接管完全免费，ODA 首答本身已耗用 4.40M／2.21M tokens，超过完整 DeepSeek→Qwen 的 2.51M／1.12M。两库至少需减少首答用量 42.9%／49.3%，才有机会在该成本点竞争。这是冻结首答的反事实界限，复算未新增调用。见 GB10 `official_oda_first_terminal_ceiling_v1.json`。

ODA 首答账本的 `reasoning` 字段均为零。用冻结权重配套的 tokenizer 重计所有 1,864 份已知用量首答中的原生事件，两库约 98.5% 的生成 tokens 对应推理段。事件重计总量与输出账本的逐题绝对差中位数、p90 均为 3 tokens，正式成本继续采用原账本。若固定首答结果和未执行接管集合，单靠缩短推理段，要让 ODA→DeepSeek→Qwen 与 DeepSeek→Qwen 等总用量，FinQA 需减去估计推理量的 98.4%，TAT-QA 需减去 96.6%。此时固定的正确数仍分别为 781 对 794、594 对 611。这是基于已保存事件的压缩界限。见 GB10 `official_oda_reasoning_event_token_decomposition_v1.json`。

短程序首答可以只改变一个请求字段。冻结的 ODA 模板在 `enable_thinking=false` 时预填空推理段。GB10 用相同版本的 OpenCode 向本机模拟端点发送两份请求，实测模型 `options` 中的 `chat_template_kwargs.enable_thinking=false` 会转发到请求体。模板和传参已验证，短程序的生成成本及准确率尚未测量。后续可先在 TRAIN 上比较同一 DSL 提示下的两个模式，并以编译 DeepSeek→Qwen 的联合正确率和总用量为参照。见 GB10 `oda_thinking_opencode_request_preflight_v1.json`。

检验首答前的题面、表格与上下文大小能否发现值得先调用 ODA 的题。两批各 96 道 TRAIN 题分别按来源五折留出，以同题联合正确和 token 增量拟合岭回归，固定 24 题改用 ODA→DeepSeek→Qwen。FinQA 联合分为 64/96，与 DeepSeek→Qwen 持平，增加 80,916 tokens。TAT-QA 从 80 降到 79/96，在 95 道完整计费配对题上增加 43,786 tokens。均匀随机固定 24 题的期望为 64.25 和 80.25。仅按上下文短优先得 63 和 81，成本也高于直接强模型起步。全部先用 ODA 仅改变 3 和 7 题的联合成败，分别为救回 2、错改 1 与救回 4、错改 3。复算见 `train_full_fit_pair_effect_v1.json` 的 `public_start_model_replay`。

反向使用 ODA 接管同一批题。以 ODA 替换 DeepSeek→Qwen 的末级，FinQA 联合分 64→63，增加 4,282 tokens；TAT-QA 仍为 80，在 95 道完整计费配对题上增加 3,161 tokens。以 ODA 替换 Qwen→DeepSeek 的末级，联合分分别为 66→64、83→81，两组增费。仅在两个校内模型均未执行时征询 ODA，FinQA 两种起步顺序均多救同一题，各多用 10,126 tokens。TAT-QA 额外调用 4 次且无增益。复算复用原回执，见 `train_full_fit_pair_effect_v1.json` 的 `oda_after_managed_replay`。

同一批 96 题对 8B 首答做 512–4,096 tokens 的截断回放，保留原输入费用，仅接纳原输出量在上限内且可执行的结果。512 档没有可执行首答，给只用校内模型的两条路径分别增加 176,751 tokens 而未改变正确数。4096 档的 8B 起步将 DeepSeek 放在 Qwen 前时仍答对 65 题，费用从 525,454 降到 485,154 tokens。此处使用已有回执估算截断账单。见 GB10 `oda_finqa96_fixed_prefix_budget_replay_v1.json`。

全量对比增加 Qwen 起步转 DeepSeek 与 8B 起步先转 DeepSeek 两条固定对照。相同未执行门控下，FinQA 拟合集 Qwen 起步 66/96、345,781 tokens，DeepSeek 起步 64/96、226,836 tokens。在独立 FinQA 校准集，起步先后对应 22/48 和 25/48，在 TAT-QA 校准集对应 45/48 和 43/48。四个固定顺序沿用已有同题回执和计费，逐点报告原始答与编译答。

TAT-QA 对两个校内模型的 96 题拟合集和 48 题校准集复算固定公开尺度规则。四组各改动 1 题，均将原本正确的答案改错，无救回。288 个模型与题目组合中共有 48 个编译后错误，其中 24 个未执行，16 个已执行但没有任何合法尺度能使原程序得分，8 个可通过使用参考答案枚举尺度得到严格匹配。后者只描述潜在尺度空间。对未执行题，另一模型能答对其中 11/24，分别是 Qwen 首答失败时的 10/17 和 DeepSeek 首答失败时的 1/7。TAT-QA 继续使用冻结的尺度处理、格式与表范围编译，并保留两个起步方向。见 GB10 `campus_tatqa_fit_cal_scale_error_replay.json`。

再检验题目明确要求输出单位、且程序提供相符证据时才改尺度。金额要求加减操作数均能唯一定位且单位一致；百分比要求问句和末尾除法后乘 100 一致。在 ODA、Qwen、DeepSeek 的 432 份已绑定 TRAIN 首答上，参考答案枚举最多可救回 13 个原错答案（拟合 8、校准 5），新条件一次也未触发。当前证据不足以支持部署该修改。复算保持算式不变，使用官方评分，零新增调用。见 GB10 `tatqa_train_grounded_explicit_scale_v1.json`。

原 FinQA DSL 提示给出语法，百分比终值约定由编译器执行。`finqa_ratio_prompt` 只在原提示追加显式小数比例约定，仍以原生执行器评分。预先用题目公开措辞和固定哈希，从已有前 64 道 TRAIN 拟合题中选 16 道显式百分比题。逐题对比原提示原答、原提示编译答和新提示原答，衡量显式提示能替代多少后置编译。正式面板原运行保持固定协议。

16 题已全部完成。原提示原答 2/16，同一回复经编译 7/16；显式约定原答 9/16，同一批新回复经编译 10/16。显式约定相对旧提示加编译净增 12.5 pp，报告簇区间为 [−12.5, 37.5] pp。新回复没有触发比例修复，编译另救回 1 题；两批模型调用分别计 70,069 与 64,998 tokens。结果将提示中声明约定列为强对照，作用范围限于这批预选百分比拟合题。见 GB10 `oda_ratio_prompt_v1_matched_compiler_replay.json`。

独立复核纳入 48 道 FinQA TRAIN 校准题中所有含公开百分比措辞的 25 题。原提示原答 2/25、编译后 11/25，显式约定原答和编译答均为 12/25。显式约定相对原编译救回 2、错改 1，净增 4 pp，报告簇配对 95% 区间为 [−8, 16] pp。两组各 25 次调用，计 90,997 与 98,291 tokens，均无未知用量。显式提示补足了这批题的大部分原答约定失分，是否能超越直接编译仍待验证。两臂使用同一模型配置和评分，采集时段及并发调度不同。见 GB10 `oda_cal_finqa_ratio_prompt_v2_paired_replay.json`。

本机在作者公开的 6,251 道 FinQA TRAIN 题上检验无需模型的编译入口。规则只接受明确询问某指标从一指定年份到另一指定年份的百分比变化，并要求唯一匹配表行、两个精确年份表头与可用的同一行数值。297 道命中问句语法，16 道生成了可执行程序，覆盖 12 份报告，严格答对 12 道。四个错例中，两道参考程序颠倒了所选年份数值的顺序，一道有同年但口径不同的列，一道参考程序输出乘 100 的百分数。覆盖和精度都没有达到预定的 30 份报告与 95% 准确率，结果保留为开发诊断。正式级联沿用冻结策略。本机 `tmp/finance_frontier_yoy_train_probe.{py,json}` 保存脚本和结果。[作者公开训练集固定版本](https://github.com/czyssrs/FinQA/blob/0f16e2867befa6840783e58be38c9efb9229d742/dataset/train.json)

ODA 论文的 FinQA 和 TAT-QA 报分使用 CompassVerifier，当前实验对照以自己的统一官方评分为准。[ODA 原文](https://arxiv.org/html/2603.07223v1#S4) · [固定版本](https://huggingface.co/OpenDataArena/ODA-Fin-RL-8B/tree/948c22ea48f9bf93e5747f4211657fcad9cb0295)

### 两套官方全量结果（2026-11-24）

FinQA test 1,147 题与 TAT-QA dev 算术 718 题均已收齐。GB10 `official_frontiers_v1/` 保存逐策略 TSV、配对区间 JSON 和准确率—成本图。下表按官方严格正确且可执行计分。准确数使用全量分母，token 列统一使用所有策略用量与执行状态均已知的共同子集（FinQA 1,132 题，TAT-QA 711 题）。

| 策略 | FinQA / 1,147 | FinQA tokens | TAT-QA / 718 | TAT-QA tokens |
| --- | ---: | ---: | ---: | ---: |
| ODA 首答加编译 | 634 | 4.386M | 505 | 2.198M |
| 当前 ODA 自由答回退级联 | 698 | 6.100M | 541 | 2.822M |
| 跳过自由答，ODA → Qwen → DeepSeek | 789 | 5.719M | 597 | 2.766M |
| DeepSeek 直跑加编译 | 766 | 2.230M | 598 | 0.977M |
| DeepSeek → Qwen | 802 | 2.505M | 613 | 1.107M |
| Qwen → DeepSeek | 801 | 4.100M | 626 | 2.024M |
| Cascade Routing 适配（成本因子 1.5） | 806 | 6.326M | 604 | 2.113M |
| CAR 适配加编译 | 634 | 9.434M | 505 | 4.809M |
| BudgetVerify GBM（校准选点）加编译 | 634 | 4.386M | 510 | 2.304M |
| BudgetVerify TabFM（校准选点）加编译 | 634 | 4.386M | 517 | 2.475M |

同一回执只加编译，ODA 从 284 提到 634、从 446 提到 505。自由答回退却在两库分别产生 50 和 56 道严格答对但不可执行的结果。相对跳过自由答，当前级联的可执行正确率在配对计费子集上分别低 7.85 pp [−9.65, −6.17] 和 7.68 pp [−10.06, −5.47]。DeepSeek → Qwen 在两库同时提高可执行正确率并降低用量。TAT-QA 的 Qwen → DeepSeek 以额外用量换取更高正确数。现有证据支持保留编译器，停止把自由答回退级联当作优于强基线的候选。

报告的延迟轴来自逐题已记录调用耗时之和。九策略同条件端到端实测仍待校内授权凭证恢复，当前未将串行调用和当作实测部署墙时。

在同条件计时的固定首块上，用 FinQA 18 题与 TAT-QA 18 题回放原回执。共核对 324 个策略与题目组合，提示、所选动作、分数和用量均与冻结对标一致。回放覆盖的校内调用分别为 107 与 94 次，保存用量分别为 260,408 与 179,659 tokens。未产生新调用。见 GB10 `matched_nine_policy_block_receipt_dispatch_v1.json`。

`timing-compact` 增加短程序直跑与未执行时的 DeepSeek→Qwen 回退，九条原策略保留。每库按同一哈希顺序选前 22 题，以平衡十一条策略的位置和相邻顺序。本地推理共用一台挂载两种固定适配器的 BF16 ODA 服务，逐题实际请求，评分在计时区间外。FinQA 使用混合监督适配器，TAT-QA 使用尺度对齐适配器。每库最多 264 个校内请求，沿用 2M tokens 批次上限及项目总账本。十一策略结果写入独立的 v3 命名空间，`plot_frontiers.py --online-timing` 读取实测前沿。

全量计时入口 `timing-compact-full` 对全部 FinQA 1,147 题和 TAT-QA 718 题交错比较 11 条路径。FinQA 挂载已测混合监督适配器，TAT-QA 挂载已在 718 题执行的扩容尺度对齐适配器。CAR 与 BudgetVerify 计时沿用各自的原生选答，公共编译复算另见准确率—token 表。两个数据集可分别启动，结果写入 `matched_live_policy_{finqa,tatqa}_v4/`。逐题旋转策略顺序，按每题上限 12 次校内请求及 80,000 个计提 tokens 设批次安全上限，仍受项目总账本约束。当前账面计提含历史 60,404,610 和本阶段 14,102,106，共 74,506,716／10 亿 tokens，其中本阶段有 15 次用量未知。全量鲜活计时依赖启动进程中的校内凭证。

2026-11-25，校内网关验证通过，GB10 启动 v4 全量计时。11 月 26 日确认切换到分层延迟测量后，v4 在 FinQA 完成八题配对，随后有序退出，TAT-QA 尚未启动。原始回执和 `live_timing_launch_v4/latest` 保留供核查。

v4 的 `--fresh-comparison` 复算入口要求两库全量实测回执，输出墙时图、Token 图和合并 TSV。v4 实际产物为上述八题历史配对。

### 分层计时结果

现行口径保留 FinQA 1,147 题和 TAT-QA 718 题的完整准确率与 Token 比较。延迟使用 `timing-compact-stratified` 在两库各固定 24 题，每题独立串行执行全部 11 条策略。以参考推理步数和可见输入长度分层，题目选择只依赖固定种子和官方数据，参考程序和推导仅用于分层与评分。结果写入独立的 `matched_live_policy_{finqa,tatqa}_stratified_v1/`，报告该样本内的配对延迟差和区间。

主比较为短程序回退相对 CAR、BudgetVerify 和 Cascade Routing 的每题平均耗时差。若某组配对区间同时容许比基线快 20% 和慢 20%，该比较记为精度不足，后续可从同一分层框架再独立取 24 题复核，分批报告。首批样本不会依据实测结果增删。

用 `plot_frontiers.py --online-timing <FinQA collection.json> <TAT-QA collection.json> --output <输出名>` 复算延迟图及 `_latency.tsv`。图上准确率及延迟使用同一未加权的分层样本，官方全量准确率与 Token 前沿使用上文口径。

与现行计时相配的官方准确率取 GB10 `compact_program_development_v1/finqa_depth_control/official_finqa_summary.json` 和 `compact_program_development_v1/tatqa_aligned/source_expansion_v1/official_tatqa_summary.json`。短程序未执行时回退分别取得 756/1,147 和 499/718，实测总用量为 1,718,076 和 726,013 tokens。统一策略成本前沿使用各策略均有用量的 1,132 和 711 题，见同一 `source_expansion_v1/` 下的 `official_compact_tradeoffs.pdf`。全量基线明细位于 `official_frontiers_v1/`。延迟图上 CAR 和 BudgetVerify 的正确率使用各自同次计时的原生选答。

两库各 24 题、每题 11 条策略均已完成，汇总覆盖 528 次策略实测和 637 次模型调用。校内 281 次请求共用 627,530 tokens，所有调用用量均已记录。下表为同题耗时差（短程序回退减基线）及报告簇配对 95% 区间，单位为秒/题。

| 数据集 | 短程序回退平均 | CAR 差值 [95% 区间] | BudgetVerify TabFM 差值 [95% 区间] | Cascade Routing 差值 [95% 区间] |
|---|---:|---:|---:|---:|
| FinQA | 4.56 | −402.36 [−463.34, −339.59] | −165.76 [−206.52, −127.96] | −45.82 [−65.66, −29.06] |
| TAT-QA | 3.47 | −331.99 [−388.58, −278.88] | −178.66 [−249.19, −124.99] | −62.91 [−120.44, −16.25] |

六项比较均达到预定的区间精度要求。48 道计时题的短程序均通过执行，因此所测回退策略均走本地路径。短程序回退相对 Cascade Routing 的严格且可执行正确数分别为 FinQA 16 对 16、TAT-QA 14 对 19，同题准确率差的区间均跨零或触及零。全量计费前沿另见上文。回执存于 GB10 `matched_live_policy_{finqa,tatqa}_stratified_v1/`，图表存于 `official_frontiers_v1/official_stratified_latency_v1.{pdf,png}` 与 `official_stratified_latency_v1_latency.tsv`。

离线从同一 ODA 自由答回执中复原可执行公式。仅用可见回答时，FinQA 的联合正确数从 634 增到 636，TAT-QA 从 505 增到 508。允许使用已记录的推理段后，分别增到 647 和 520。复原须保持原终值与尺度，严格数值正确数仍为 690 和 561。该补充零新增推理，记录在 GB10 的 `official_oda_{finqa,tatqa}_formula_replay_v1.json`。

### ODA 关闭思考的配对校准（2026-11-24）

在两库各 48 道独立 TRAIN 校准题上，保持 ODA 权重、OpenCode、DSL 提示、编译器及 4,096 输出上限，只在新批请求中关闭思考。新旧两批共 192 份首答均逐题复核提示、原始事件及编译评分。新批 96 份回执均无推理段且有最终文本，均已知用量。下表的耗时是 OpenCode 单次调用中位数，两个批次分开采集。

| 校准集 | 可执行正确，默认 → 关闭 | 救回 / 错改 | 首答 tokens，默认 → 关闭 | 调用中位秒数 |
| --- | ---: | ---: | ---: | ---: |
| FinQA | 16 → 8 | 3 / 11 | 182,253 → 88,497 | 210.0 → 33.0 |
| TAT-QA | 32 → 26 | 6 / 12 | 152,812 → 65,843 | 164.3 → 22.4 |

复用同题的校内回执，仅在 ODA 未执行时走 DeepSeek → Qwen。FinQA 关闭思考的级联得到 25/48，追平直接接管组合，成本为 147,728 对 105,120 tokens。TAT-QA 得 36 对 43，成本为 82,273 个已知 tokens 对 80,416 个已知 tokens（直接组合另有一次用量未知）。在 TAT-QA，接受可执行的 ODA 首答导致 9 道原可由强模型组合答对的题失分，另有 2 道新增正确。

已知参考答案时，可以在 ODA 可执行且保住强模型组合逐题正确结果的条件下尽可能早停。这一事后计算在完整计费的 48 和 47 题上各新增 2 个正确结果，但仍需 150,814 对 105,120 和 92,910 对 76,739 tokens。首答减费 51.4% 和 56.9%。固定两份回执、每题先调用 ODA 的策略若要同时保住强模型组合的逐题收益并降本，仍需进一步降低首答成本或改变首答内容。停止全量扩跑这个开关方案。GB10 的 `oda_short_calibration_comparison_v1.json` 是回执复算结果。

### 首答短程序监督的开发对照（2026-11-24）

在 576 份校内 TRAIN 首答中，55 份编译后未执行，其中 41 份达到输出上限。51 份的推理段含算式，按现有格式没有能绑定这些算式的交付终值。沿用现有公式复原无法处理这批失败，转向直接生成可执行程序。逐组回执复算见 GB10 `train_campus_nonexecution_trace_v1.json`。

FinQA 冻结 67 道报告互异的拟合题，每题都有同表执行正确的官方程序和至少一个校内首答编译程序，保留最短的有效教师程序。两种监督的 43 个标签相同，余下 24 个中教师程序有 5 个更短、13 个更长，两臂目标中位数均为 28 tokens。用真实 OpenCode 采集的无思考请求构造训练前缀，只监督 `Final program` 与终止符。两臂在同一 ODA BF16 上用相同题序和单轮 67 次更新，比较官方程序与执行验证的教师程序。独立 FinQA TRAIN 校准 48 题继续用原生执行和合同编译，报告可执行正确、实付用量、错改和接管成本。源数据、编码和计划在 GB10 `compact_program_development_v1/`。

三臂在同一 vLLM 实例上各新跑 48 次 OpenCode 首答，所有用量已知。LoRA 两臂的基座与初始化相同，均完成 67 次更新。校内组合及接管结果由同题旧回执复算，未新增校内调用。

| FinQA TRAIN 校准 48 题 | 可执行正确 | 可执行 | 总 tokens | 输出 tokens | OpenCode 单次调用中位秒数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 新采集 ODA 关闭思考 | 4 | 13 | 93,792 | 29,200 | 35.17 |
| 官方短程序监督 | 23 | 47 | 65,927 | 1,479 | 6.81 |
| 教师短程序监督 | 22 | 45 | 65,839 | 1,439 | 6.13 |
| DeepSeek → Qwen，同题已有回执 | 25 | 47 | 105,120 | — | — |

官方监督相对新采集基座净增 19 题（救回 21、错改 2），可执行正确率 +39.6 pp，报告簇配对联合 95% 区间 [20.8, 58.3]，输出用量减少 94.9%。教师相对官方监督少 1 题，正确率差区间 [−14.6, 10.4] pp。官方监督首答比 DeepSeek→Qwen 少 2 题（差区间 [−20.8, 12.5] pp），少用 37.3% tokens。按未执行回退时，官方监督为 23/48、76,299 tokens，教师监督为 24/48、82,395 tokens。训练使可执行率大幅提高，单凭执行成败触发接管的覆盖随之缩小。该低成本点需要新面板复核。GB10 `compact_program_development_v1/calibration_summary.json` 保存已核对的 144 次新回执汇总。

在同一 FinQA 校准集，官方监督首答与 DeepSeek→Qwen 共有 17 题答对，分别独有 6 和 8 题正确。对官方监督首答沿用现有确定性溯源，只在未执行或已绑定操作数出现显式年份、口径冲突时接管。该预备复算接管 10 道，救回 4、错改 0，得到 27/48、95,155 tokens。若再接管无法定位的操作数，仍为 27/48，用量增至 100,946。根据校准结果冻结前一条规则，与首答直跑及仅未执行接管一并进入 FinQA 官方 1,147 道题的新命名空间。官方监督适配器、提示、接管规则和评分在该实验中固定。

FinQA 官方全量已收齐 1,147 次短程序首答，均有用量。首答为 509 道可执行正确、1.681M tokens。仅未执行接管为 522 道、1.730M，启用显式冲突门控后为 541 道、1.920M。冲突门控比仅未执行多送 90 道，救回 31、错改 12，净增 1.66 pp，报告簇联合 95% 区间 [0.34, 3.00] pp。三条路径都进入共同计费的 1,132 题低预算前沿。全量的 DeepSeek→Qwen 为 802 道正确、2.546M 个已知 tokens，另有八次未知用量。接管为原回执复算。完整结果见 GB10 `compact_program_development_v1/official_finqa_summary.json`。

训练的 67 题均为多步。在全量的 493 道多步题上，短程序首答相对默认 ODA 加编译从 224 增至 258。在 654 道单步题上从 410 降至 251。冻结两套已有回答，在共同计费题上用参考答案只接管 358 道可救回题，事后上限为 861/1,132、2.420M tokens。DeepSeek→Qwen 为 793/1,132、2.505M。该上限刻画后续接管选择的空间，实际固定门控为 535/1,132。见 GB10 `compact_program_development_v1/official_finqa_depth_and_routing_headroom.json`。

TAT-QA 的 96 道 TRAIN 拟合题里，官方推导原文均无法按当前 DSL 直接执行。有限算术展开使 91 道可执行，其中 61 道按原尺度通过官方评估。另有 27 道保持同一算式，将输出尺度从 `percent` 改为 `none` 后唯一通过。尺度匹配后的官方程序与已验证教师程序形成 78 道同题配对，含 37 道同目标。训练来源与官方 Dev 的题号、报告、表均不重叠。见 GB10 `compact_program_development_v1/tatqa_aligned_matched_targets.json`。

TAT-QA 同一 vLLM 实例三臂各采集 48 次 OpenCode 首答。关闭思考基座、尺度对齐的官方程序监督、教师程序监督分别得到 27、30、27 道可执行正确，记录 66,727、50,119、50,190 tokens。官方监督相对基座救回 12、错改 9，正确率差的报告簇联合 95% 区间为 [−14.6, 27.1] pp，输出 tokens 从 17,688 降到 1,224。官方监督 48 道全部可执行，现行显式冲突规则也未触发。18 道已执行错题中，参考答案枚举只在 3 道找到有效的替代尺度。DeepSeek→Qwen 同题为 43/48，记录 80,416 个已知 tokens、一次用量未知。已有回执未显示能在 TAT-QA 兑现该低成本模型的接管优势。见 GB10 `compact_program_development_v1/tatqa_aligned/{calibration_summary,calibration_diagnostics}.json`。

冻结尺度对齐的官方程序监督适配器，进入 TAT-QA 官方 Dev 的 718 道算术题。模型、提示和执行器沿用校准配置。首答采集和两条固定接管的计分使用独立的官方副本，复用冻结的强模型回执。与既有单模型及 CAR、BudgetVerify、Cascade Routing 适配结果共同计费比较。

718 道 TAT-QA 算术题的新首答均绑定 OpenCode 原生回执与用量。短程序首答得 473/718，耗用 721,762 tokens，8 并发收集墙时为 500.1 秒。仅未执行时接管得 476/718、747,341 tokens，加入显式冲突后得 483/718、771,852 tokens。后者多接管 12 道，救回 7 道、错改 0 道，表簇配对正确率净增 0.97 pp，95% 区间为 [0.28, 1.84] pp。两条接管策略的成本来自已有强模型回执。全量短程序首答相对默认 ODA 加编译（505/718、2,222,315 tokens）的正确率差为 −4.46 pp，表簇配对 95% 区间为 [−9.41, 0.70] pp。

711 道共同计费题上，短程序首答、未执行接管和冲突接管分别得到 467、470、477 道正确，耗用 714,278、739,857、764,368 tokens，形成三个低成本前沿点。同一批题上，默认 ODA 加编译为 500/711、2,197,938 tokens，DeepSeek 单模型为 593/711、977,424 tokens，DeepSeek→Qwen 为 606/711、1,107,478 tokens。完整策略见 GB10 `compact_program_development_v1/tatqa_aligned/official_tatqa_summary.json`。

短程序有 238 道已执行错题。固定算式枚举合法尺度时，68 道有唯一可通过的替代标签，170 道换任一合法尺度仍无法通过，另有 7 道首答未执行。已有 DeepSeek 回执在共同计费题上可补救 166 道。按参考答案事后挑选这 166 道接管，可得 633/711、938,127 tokens，给出该候选池的条件上限。见 GB10 `compact_program_development_v1/tatqa_aligned/official_tatqa_error_and_routing_headroom.json`。

既有公开尺度规则只修改输出尺度。复用短程序的官方 718 题回执时，规则修改 11 道，救回 4 道、错改 0 道，分数从 473 提至 477。4 道救回均是补百分比标签。原 TRAIN 校准 48 题应用同一规则后，得分从 30 降至 29，唯一修改为补百万标签。新增推理调用为零。见 GB10 `compact_program_development_v1/tatqa_aligned/public_joint_scale_rule_replay_v1.json`。

为检验 FinQA 的单步覆盖假设，两组均保留原 67 道多步训练题，从 67 个新增报告和表来源分别补入单步或同表多步题，共 134 题一组。用同一报告和表上的 48 对新单步、多步题对照，并保留最初的 48 道多步校准题测保持。训练材料筛选、参考程序验收及子集配对见 GB10 `compact_program_development_v1/finqa_depth_control/summary.json`。官方 FinQA 仅用公开来源键排重。

两组训练各完成 134 次更新，随后采集 288 次 OpenCode 首答。加入单步题的组相对同表多步对照，在新单步集从 17→29/48（救回 12、错改 0，+25.0 pp，联合 95% 区间 [12.5, 39.6] pp），新多步集从 30→25/48（救回 0、错改 5），原多步校准集均为 25/48。同一来源上的单步相对多步的增量差为 +35.4 pp，配对报告簇 95% 区间 [20.8, 50.0] pp。新单步共用量为 69,766 对 70,137 tokens。包括单步题的组在新多步集有一次用量未知，相关成本区间按 47 道完整题计算。见 `finqa_depth_control/calibration_summary.json`。

用与三个评测面板及官方测试来源隔离的 2,087 道 TRAIN 题拟合题面 TF-IDF 加逻辑回归，预测单步时选混合监督适配器。用原回执复算，新单步得 27/48、新多步得 27/48，合计 54/96，与固定混合监督模型持平。原多步校准集为 26/48。该事后开发对照未显示题面预测能保住两种模型各自的收益，保留为简单基线。见 `finqa_depth_control/question_depth_gate_replay_v1.json`。

冻结混合监督适配器进入完整 FinQA 官方测试，在独立命名空间采集首答，保留校准阶段的模型服务和提示。比较首答、仅未执行接管以及未执行或显式冲突时接管。接管顺序沿用 DeepSeek→Qwen，复用已绑定回执。旧短程序策略和完整官方基线逐题复算后与新策略使用共同计费样本。

FinQA 1,147 次新首答均已绑定原生回执与实际用量。混合监督首答为 745 道可执行正确、1.664M tokens，相对原 67 题适配器的 509 道、1.681M 增加 236 道，正确率差 +20.6 pp、配对联合 95% 区间 [17.2, 23.9] pp。按参考程序步数拆分，新旧适配器在单步为 472 与 251/654，在多步为 273 与 258/493。这次全量同时改变了训练构成和训练题数，构成效应由前述等量同表对照支持。

在共同计费的 1,132 题上，混合监督首答为 737 道、1.640M，未执行时接管为 748 道、1.694M，均进入低成本前沿。DeepSeek 直跑为 762 道、2.230M，DeepSeek→Qwen 为 793 道、2.505M。混合监督加未执行接管比 DeepSeek 直跑少用 24.0% tokens，配对正确率差 −1.23 pp [−4.52, 2.07]。在新适配器上启用显式冲突会额外接管 67 道，救回 9、错改 14。比仅未执行接管多用约 0.135M tokens、少答对 5 道。按参考答案只选择可救回的 151 道时，同回执的事后上限为 888/1,132、2.005M tokens。完整记录与图见 GB10 `finqa_depth_control/official_finqa_summary.json`、`official_finqa_depth_and_routing_headroom.json` 和 `official_finqa_compact_frontier.pdf`。

全量 1,147 题上的事后复算固定了接管题目和调用。67 道显式冲突接管中，14 次错改的教师程序均能执行。只有一份教师程序未执行，该题的原首答也错。要求教师的显式操作数冲突更少时，保住 14 道错改中的 13 道，同时放弃 9 道救回中的 5 道。严格正确且可执行从直接替换的 751 提至 759/1,147，同为 1,852,609 tokens，配对差 +0.70 pp，95% 区间 [−0.18, 1.73] pp。只接管未执行题为 756/1,147、1,718,076 tokens。旧 TRAIN 校准 48 题上，冲突接管后直接替换和要求冲突更少分别为 26 和 25，后者放弃唯一一道救回。见 GB10 `finqa_depth_control/post_handoff_preservation_replay_v1.json`。

### 两库的接管预算要求

两库的共同计费前沿使用 FinQA 1,132 题和 TAT-QA 711 题。将排除题目纳回准确率统计后，短程序加未执行时的 DeepSeek→Qwen 接管与 DeepSeek 直跑分别得到 FinQA 756 对 766/1,147、TAT-QA 476 对 598/718。短程序加接管用量完整。以 DeepSeek 的已知用量为下界，两库的全量节省分别至少为 23.4% 和 24.4%。恢复全量分母后，共同计费前沿上的点均未出现由用量完整策略可证的支配。见 GB10 `compact_program_development_v1/official_missing_usage_sensitivity_v1.json` 及两库同轴图 `official_compact_tradeoffs.pdf`。

在官方共同计费题上，两库都先运行短程序，仅在未执行时调用 DeepSeek。以全量 DeepSeek 直跑的总用量为上限，FinQA 剩余 555,247 tokens，TAT-QA 剩余 248,249。按可执行题的平均接管用量，两库分别可随机接管 281 和 181 道。下表的随机正确数为同一批回执的数学期望，预算约束也在期望用量上计算。

| 数据集 | 短程序加未执行接管 | DeepSeek 直跑 | 随机接管期望正确数 | 追平所需净救回／每百次接管 |
|---|---:|---:|---:|---:|
| FinQA 1,132 | 745 | 762 | 749.3 | 6.0 |
| TAT-QA 711 | 470 | 593 | 501.6 | 68.0 |

FinQA 有 131 道可执行错题能由 DeepSeek 救回，直接替换也可能破坏 114 道已正确首答。TAT-QA 对应为 163 和 40 道，追平需要净增 123 道。结果支持在 FinQA 优先比较接管选题，在 TAT-QA 优先提高首答。两种教师顺序的完整预算复算见 GB10 `compact_program_development_v1/official_recovery_budget_requirements_v1.json`。

### TAT-QA 首答监督扩展

排除与前序拟合、校准及官方 Dev 连通的表来源后，官方 TRAIN 有 5,190 道候选，其中 4,885 道可用现有编译器形成通过官方执行评分的目标。单步为 2,608 道，多步为 2,277 道。其中 359 道单步和 1,218 道多步保留原算式，仅将标注尺度换成唯一能通过评分的尺度。另有 1,315 个独立来源同时含可用单步、多步题。统计见 GB10 `compact_program_development_v1/tatqa_aligned/train_source_coverage_v1.json`。

按固定哈希锁定 96 道新 TRAIN 校准题，并从不同来源各取 128 道单步、多步训练题。两臂共享题面和程序，分别监督原标注尺度及执行对齐尺度，实际有 89 道尺度不同。训练输入逐序列复现了原适配器的 78 道编码，两臂均为 6,979 个监督 tokens。校准时用同一个 BF16 服务分别采集两个新适配器及原 78 题适配器的 OpenCode 首答。目标、训练计划、公开输入和评分依据见 GB10 `compact_program_development_v1/tatqa_aligned/source_expansion_v1/`。训练与校准入口为 `compact-tatqa-expansion-train` 和 `compact-tatqa-expansion-calibration`。

两组均已完成 256 次更新并保存权重。每组处理 246,865 个序列 tokens 和 6,979 个监督 tokens，校内调用为零。完成记录分别位于训练目录下的 `annotated_scale/RESULT.json` 与 `execution_aligned/RESULT.json`。

96 道独立 TRAIN 校准题上，原 78 题适配器、扩容原标注尺度及扩容执行对齐尺度分别为 67、47、71 题严格正确且可执行。总计费分别为 91,323、91,891、91,535 tokens。对齐相对同数据原标注救回 31、错改 7，净增 25.0 pp，95% 配对区间 [11.46, 38.54] pp。相比原适配器则救回 13、错改 9，净增 4.17 pp，区间 [−6.25, 15.63] pp。见 GB10 训练目录下的 `calibration_summary.json`。根据同数据优势，冻结扩容执行对齐适配器，在独立命名空间用官方 718 道算术题复核相对原适配器的增量。接管对照复用已采集的同题校内回执。

对两组校准回执逐题交换输出程序与尺度，保留程序原有的表投影。两者均来自原标注组为 47/96，仅换入执行对齐尺度为 68/96，仅换入执行对齐程序为 49/96，两者均来自执行对齐组为 71/96。31 道救回里 23 道只改变尺度，7 道错改里该类有 3 道。该复算说明这批收益主要体现于生成尺度，交换尺度的复算使用同题另一臂输出。

官方 718 题复核已完成。扩容对齐首答从原适配器的 473 提至 498，救回 96、错改 71，计费从 721,762 到 724,987 tokens。相对原适配器加公开尺度规则的 477/718，新首答净增 21 题（R96/H75），配对差 +2.92 pp，95% 区间 [−1.54, 7.64] pp。仅在未执行时接管为 499/718、726,013 tokens，纳入显式冲突为 500/718、738,348 tokens。两条接管复用对应的托管模型回执，分别选 1 与 8 次既有 DeepSeek 请求。

共同计费的 711 题上，新首答、未执行接管、再加冲突接管分别答对 493、494、495 题，分别用 717,472、718,498、730,833 tokens。三点进入低成本前沿。在相同题目上，同编译器 CAR、BudgetVerify TabFM、作者 Cascade 分别答对 500、512、599 题，分别用 4,808,590、2,474,606、2,112,522 tokens。新首答相对 CAR 和 TabFM 的正确率差区间跨零，相对 Cascade 低 14.91 pp，95% 区间 [−19.60, −10.09] pp。全量原始回执见 GB10 `oda_compact_tatqa_expansion_execution_aligned_dev_v1/`，前沿和配对结果见 `source_expansion_v1/official_tatqa_summary.json`。

官方同题交换程序与尺度得到 473、491（仅换尺度）、477（仅换程序）、498（两者均换）。新首答的 220 道错题中，54 道在参考辅助枚举合法尺度时可达正确，165 道换尺度仍错，1 道程序未执行。即使有完美尺度选择，上界也为 552/718。此诊断固定算式，使用参考答案仅在评分侧判定尺度上界。

分组复算中，百分比题从 174→190/261，无尺度题从 64→76/102，million 题从 113→104/163。未检出项目探针或保留表重叠的 167 题上从 111→118。进一步筛掉已检出的 ODA 公布后训练匹配，余下 145 题从 100→105（R15/H10）。分组用于定位本次增量的来源和退化。

按 711 道共同计费题复算，在新首答加未执行接管的 494 题和 718,498 tokens 基础上，用 DeepSeek 直跑的 977,424 tokens 作限额，余量可按平均实际费用随机接管 188 道可执行题，期望达到 520.21/711。要追平 DeepSeek 的 593，需每百次接管净救回 52.7 题。根据已知正确性作离线上界时，145 道可救题均可纳入余量，正确数上界为 639。这个差距衡量选题所需的区分力。

下一批补齐扩容适配器在已有教师回执的 96 道 TRAIN 拟合题和 48 道 TRAIN 校准题上的首答。按题号、报告、标准化表内容和来源连通组核对，144 题与扩容训练、扩容校准、官方评测和旧封存来源均分离。两教师回执覆盖 144 题，接管复用原试验费用。校准面板和规模与扩容后的 718 题评测分开。

在 96 道拟合题上，以公开题面、算式、尺度和溯源的固定 16 个特征拟合净收益分数 `C(DeepSeek)−C(local)`。标准化后用岭回归 `α=4`。错误风险使用同特征和模型，以 `1−C(local)` 为目标。在 48 道校准题中，未执行时按原流程回退，额外只接管排名前 12 道可执行题。与同预算错误风险、显式冲突优先和均匀随机期望比较。至少净救回 7 题才达到官方回放所需的单位调用收益，费用另按所选真实回执核对。入口为 `compact-tatqa-expansion-managed-recovery`。

144 道首答均完成，未发新校内请求。48 道校准题的首答为 28/48、50,279 tokens。固定增加 12 次接管后，净收益选题为 31（R4/H1，65,816 tokens），错误风险为 32（R5/H1，64,632 tokens），显式冲突优先为 31（R3/H0，67,107 tokens），均匀随机期望为 31.5。DeepSeek 直跑为 42，已知 70,580 tokens，另有一次未知用量。净收益选题的成本满足门槛，净救回 3 题低于预设的 7 题。该选择器在此停止，官方前沿保留扩容直跑和固定回退。见 GB10 `source_expansion_v1/managed_train_rescue_summary.json`。

### FinQA 可执行答案的接管试验

从官方 TRAIN 冻结 96 道开发题和 48 道校准题，各半为单步、多步。按报告、表和公司年份排除前序拟合、校准和官方测试来源。两批的成员及配对协议见 GB10 `compact_program_development_v1/finqa_recovery_pairs/manifest.json`。比较操作数同值歧义、显式冲突和同预算随机接管。每题配对使用混合监督短程序与本地 Qwen3.8-27B FP8 独立复解，以官方执行正确数、救回、错改和实测用量计算收益。先采集 96 道开发题。混合监督首答通过 `compact-depth-recovery-fit` 使用原校准模型和 OpenCode。

96 题的两路独立首答均单 worker 采集，逐题记录从请求发出前到公开执行的时间。两路分别占用同一台 GB10 的 GPU；接管策略的回放另按其所选调用计费。

开发集实测中，8B 短程序首答为 57/96，139,776 tokens，逐题执行中位耗时 3.00 秒。27B FP8 独立复解经同一编译器评分为 48/96，已知用量为 191,889 tokens（两次用量缺失），中位耗时 56.60 秒。固定 27B 的回复，编译前为 20/96，编译救回 29 题、错改 1 题。

按同题回执回放，未执行时接管得到 58/96，只加显式冲突得到 59/96。额外调用预算均为 17 时，同值歧义规则为 57/96（相对未执行接管救回 2 题、错改 3 题），显式冲突优先后按固定哈希补齐为 61/96，均匀随机期望为 56.17/96。同值歧义相对同预算显式冲突优先的配对差为 −4.21 pp，95% 区间 [−10.53, 1.05] pp，计费用量完整分母为 95。此结果结束同值歧义规则的拟合试验，48 题独立校准保留。见 GB10 `compact_program_development_v1/finqa_recovery_pairs/fit_summary.json`。

### 对标权重与推理精度

- CAR 使用 Qwen3-8B BF16、官方模板和 32,768 上下文，关闭 Qwen 思考。GB10 已有通过静态验收的 `~/wzh/models/hf/Qwen3-8B`，固定版本 `b968826d`。原生文本控制单列严格终值正确率。[CAR 实验配置与评分](https://arxiv.org/html/2611.05166v1#A5.SS1) · [模型版本](https://huggingface.co/Qwen/Qwen3-8B/tree/b968826d9c46dd6066d109eabc6255188de91218)
- `car-prose-control` 在 FinQA 的 48 个独立 TRAIN 来源上共享 Qwen3-8B 草稿和诊断。比较有界文本修订与同提示重写，二者共享证据位置与 384 个输出 tokens。按同一严格终值规则记录正确数、救回、错改和实际费用。这组控制冻结样本与编辑范围，复用本项目诊断并强制尝试修订。正式全量表继续使用原同基座 DSL 适配。[CAR 文本编辑协议](https://arxiv.org/html/2611.05166v1#A5.SS4)
- 文本对照已完成 192 次本地调用。保留草稿、有界修订、同证据重写均为 11/48，逐题均无救回或错改。三条路径分别用 68,584、223,780、221,574 tokens。有界修订收到 17 个通过合同的编辑，分布于 11 题，合并后的文本逐题与草稿相同。重写有 7 题文本改变，48 题的解析终值和单位均保持原状。去掉一份回复的 Markdown 围栏可多通过一题的编辑合同，终值仍保持。原始回执与汇总见 GB10 `car_qwen_prose_calibration_v1/`。 同一批 48 题上，关闭思考的 Qwen3-8B 文本控制中，草稿、草稿加诊断、再加有界修订的调用耗时之和平均为 20.43、24.81、43.42 秒／题。旧 ODA 同基座 DSL 适配每题三次调用合计平均 722.71 秒。模型、提示和生成上限同时改变，这些耗时描述记录中的两种运行配置。两库同条件端到端计时仍由正式对标报告。见 GB10 `analysis/joint_pareto_thermal_v4/car_backbone_timing_readback_v1.{py,json}`。
- BudgetVerify 对标补 Qwen3.5-9B 原版 `c2022362`，在同一权重上比较首答、局部复查和独立重解。论文公开了模型家族，未给出量化精度或权重版本。[BudgetVerify 实验](https://arxiv.org/html/2609.33052v1#S4.SS1) · [模型版本](https://huggingface.co/Qwen/Qwen3.5-9B/tree/c202236235762e1c871ad0ccb60c8ee5ba337b9a)
- 当前 220 题教师批次使用本地 Qwen3.8-27B FP8。后续对照使用账号可调用的校内托管 `qwen3.8-27b`，配对固定题目、提示及生成预算。网关目录提供模型 ID，权重精度记为托管未知。[FP8 模型卡](https://huggingface.co/Qwen/Qwen3.8-27B-FP8) · [北邮 LLM 网关](https://llm-gw.bupt.edu.cn/)

2026-11-20，9B 已通过下载验收。本地 27B BF16 下载已停止，部分文件留在原目录。校内端到端连通性回执在 `school_connectivity_qwen3.8-27b_v1` 和 `school_connectivity_deepseek-v4-flash_v1` 两个独立目录。
