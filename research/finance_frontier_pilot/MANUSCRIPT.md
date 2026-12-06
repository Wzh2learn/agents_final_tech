# Execution-Aligned Compact Programs for Budgeted Financial Reasoning

## Abstract

Financial numerical reasoning requires choosing evidence, executing a calculation, and reporting the result at the correct scale. We train a shared 8B adapter to emit short executable programs and compare two policies for invoking a larger solver selectively. With training programs and optimization held fixed, correcting 630 scale labels raises TAT-QA arithmetic accuracy from 420 to 605 of 718 questions. A training-selected output rule reaches 592, leaving a 13-question difference whose paired interval spans zero. The compact model alone answers 822 of 1,147 FinQA questions and 605 of 718 TAT-QA questions, compared with 766 and 598 for direct DeepSeek under our execution protocol. Four samples in one request add 1.93% and 3.12% to measured prefill work. The four-draw cascade reaches 867 and 621 correct. At low matched token budgets, a greedy confidence gate can refer more questions. In an original-adapter online comparison on FinQA96 and TAT-QA64, four draws lower mean wall time by 7.83 and 0.47 seconds, while the paired median differences are +0.04 and +0.03 seconds. Greedy answers three more questions on FinQA, and both policies answer 53 on TAT-QA. The relative value of additional samples depends on the budget and latency statistic.

## 1. Introduction

An executable calculation can still answer the wrong question. A model may read a neighboring year's sales even though every operation is valid, or compute the right ratio and then report it at the wrong scale. Long free-form reasoning can address some of these errors, but it also increases the cost of every request and can crowd out the program when an output cap is tight. FinQA and TAT-QA provide a common setting in which to study this trade-off. Their financial reports specify the information available to the model, and execution permits an independent check of the reported result [@finqa; @tatqa].

We ask how far a compact solver can get when its training targets satisfy the evaluation contract, and when a second solver is worth its additional cost. Our method uses short executable programs for the first answer and admits two deployment policies. A single greedy draw uses executability and program confidence to decide whether to escalate. Four short draws share one request and add execution agreement to the gate. This comparison matters because an extra local sample can reveal a better candidate or a disagreement, but the same computation could instead buy an additional teacher referral.

Our experiments make three contributions. First, a matched training intervention isolates the effect of repairing broken target scales while preserving reference programs and inputs. Second, an engine-level control measures how much prefill is shared and separates this saving from generation and service latency. Third, paired budget comparisons explain when greedy confidence is sufficient and why agreement can miss errors that persist across generated programs. We evaluate both policies with the same local adapter and fixed hosted solver. We score all official questions, report baseline token totals on the common metered sets of 1,136 FinQA and 715 TAT-QA questions, and collect paired wall-clock measurements on defined subsets.

## 2. Method

### 2.1 Execution-aligned compact supervision

Let \(x\) be a question and its publicly available table and report text. A supervised answer is \((p,s)\), where \(p\) is a flat arithmetic program and \(s\) is an element of \(\{\mathrm{none},\mathrm{thousand},\mathrm{million},\mathrm{billion},\mathrm{percent}\}\). The executor returns \(E_x(p)\). Given a gold answer \(y\), \(C_d(E_x(p),s,y)\) indicates acceptance by the strict, dataset-specific scorer. Strict success requires execution and an accepted answer. The program and scale are both part of the submission.

For each retained FinQA training example, the reference program passes the scorer with scale *none*. For TAT-QA, we keep the annotated scale \(s_{\mathrm{ann}}\) when it passes. Otherwise we use the unique scale that passes, when such a scale exists. Programs without a usable assignment do not become aligned examples. The training intervention changes the scale field while preserving each reference program. Inference uses the model's declared scale and the same executable interface.

We fit an assistant-only rank-eight LoRA on ODA-Fin-RL-8B for 750 optimizer updates, using 1,200 FinQA and 1,800 TAT-QA examples from TRAIN [@oda]. Question IDs, report identities, and normalized table signatures separate the training and evaluation sources. We also group FinQA company-years. Both decoding policies use the same prompts, a maximum of 80 generated tokens, and thinking disabled. The matched original-label adapter uses the same base model, training examples, reference programs, and optimization. Exposure screening and the comparison to a rule tuned on TRAIN appear in the Results and Appendix.

### 2.2 Confidence and agreement as deployment choices

A single greedy draw yields the local program directly. If execution succeeds, the gate uses its minimum generated-token log probability \(c\) as the confidence statistic. The greedy risk key is \(r_1=(e,c)\), where \(e\) indicates executability and lower values receive priority.

For four draws, all candidates share a request and each executable program votes for its rounded, scaled terminal value together with the declared scale. Let \(m\) be the largest vote count over all such keys. Failed executions contribute to the denominator of \(m/4\). The gate uses \(r_4=(e,m/4,c)\), with \(c\) from the representative of a strict majority or the first executable candidate if there is no strict majority. An unavailable confidence is recorded with the fixed implementation sentinel. The four-draw selector preserves the representative of a unanimous executable vote. Otherwise it submits the executable candidate with the highest minimum token log probability when available. This separates the confidence used for local selection from agreement used for referral.

For each policy, the risk key is compared with an arm-specific threshold fitted once on pooled, source-separated TRAIN responses at a nominal 20% referral budget. The rule preserves score ties. Four-draw unanimous cases stay local. The frozen rule is shared across datasets within each policy. We also compare frozen priority orders under common token and referral budgets, using the same question-matched teacher replies. These budget comparisons preserve the observations used to rank questions and vary the allowed number or cost of referrals.

A teacher invocation sees the same public question and report as the first-stage solver. A finished, executable teacher program replaces the local answer. In the event of a failed request or an unexecutable teacher response, the cascade keeps the local result. The deployed policy uses executability for this decision, and the native scorer applies the reference only after submission.

For interpreting the comparison, define \(L_i\) as local correctness, \(T_i\) as teacher correctness (zero if unavailable), and \(J_i\) as the indicator of teacher adoption on question \(i\). The cascade's correctness is \(L_i+J_i(T_i-L_i)\). Moving from one to four draws can change local answers and the distribution of teacher recoveries and regressions. A matched referral count fixes the number of requests sent to the teacher. A common total token cap measures how much teacher work remains affordable after local generation. We report both controls and separate measured local work from billed teacher usage.

![Execution-aligned training and selective escalation](figures/method_overview.png)

**Figure 1. Execution-aligned supervision and selective escalation.** The greedy policy generates one program and uses executability and confidence. The four-draw policy samples four programs in one request and adds execution agreement. Both policies either submit the selected local program or ask DeepSeek to solve the same public input. [Vector PDF](figures/method_overview.pdf)

### 2.3 Baselines, scoring, and cost

We run the official FinQA Test set of 1,147 questions and the 718 arithmetic questions in TAT-QA Dev. We adapt CAR, BudgetVerify with GBM and TabFM heads, and Cascade Routing to the shared financial evaluation interface [@car; @budgetverify; @cascaderouting]. The adapted methods retain their decision procedures and have recorded prompts and generation settings. Strong-model controls use direct DeepSeek and both orders of a fixed Qwen–DeepSeek cascade. We report native executable correctness on the official panels and total local and hosted request tokens on the common set with complete metering. We report locally computed prefill and generation separately. This distinction matters when a server can share cached prompt work across samples.

Precision changes can alter financial scores. The primary scorer applies the declared scale and the evaluation's public table transformation before comparison with the reference. We use additional program-only and value-tolerance replays to check robustness. Resampling pairs results by question and clusters questions by report. Figure 2 plots point estimates, and the reported baseline comparison intervals are adjusted simultaneously across methods. For end-to-end latency, we pair questions on the acquired subset and resample by the 32-question timing blocks. The setup includes the deployed queue, model calls, and client processing.

## 3. Results

### 3.1 Compact supervision and scale alignment

Under the fixed 80-token generation cap, compact supervision raises greedy strict accuracy from 15 to 822 on FinQA and from 46 to 605 on TAT-QA. The base model reaches the output limit on 770 of the 807 FinQA recoveries and on 512 of the 559 TAT-QA recoveries. An earlier long-generation configuration recovers many of these questions. A separate same-cap development control also favors compact training, with 4 versus 23 correct answers and 29,200 versus 1,479 generated tokens. These controls locate an important part of the gain in dependable program delivery under a tight output budget.

Changing 630 TAT-QA labels from `percent` to `none` raises strict accuracy from 420 to 605. The increase is 25.77 percentage points (paired 95% interval [22.11, 29.42]). FinQA moves from 813 to 822. We cross the two models' predicted programs and scales to locate this effect. With the original-label model's programs held fixed, using the aligned model's scales yields 608 correct on TAT-QA, up 26.18 percentage points [21.49, 30.88]. Holding the scales fixed and exchanging only the programs produces intervals that span zero.

A strong rule explains much of the improvement. On separate TRAIN responses, we select a rule that drops a predicted percent label after a terminal division. It raises the original-label model to 592/718. The aligned model corrects 27 and loses 14 questions relative to that rule, a net gain of 13 with a paired interval of [−0.28, 4.09] percentage points. In 21 of the 27 recoveries, the original program already passes once given the aligned model's scale. On the 145-question source-screened subset, the aligned policy gains eight and loses one against the rule. This points to improved scale choice on already usable programs. Appendix A provides the program–scale factorial comparisons and the numerical-tolerance replay.

### 3.2 Full-panel accuracy and token use

**Table 1. Strict accuracy and metered token use on the official panels.** Counts use all 1,147 FinQA and 718 TAT-QA questions. Tokens use the common, fully metered 1,136 and 715 questions, respectively. CAR, BudgetVerify, and Cascade Routing are matched-model adaptations to the shared DSL. The compact cascade uses the original 3,000-example adapter.

| Method | FinQA correct | FinQA tokens (M) | TAT-QA correct | TAT-QA tokens (M) |
| --- | ---: | ---: | ---: | ---: |
| Compact four-draw cascade | **867** | **2.190** | 621 | **0.831** |
| DeepSeek direct | 766 | 2.236 | 598 | 0.986 |
| CAR (DSL adaptation) | 634 | 9.468 | 505 | 4.835 |
| BudgetVerify–GBM | 634 | 4.399 | 510 | 2.318 |
| BudgetVerify–TabFM | 634 | 4.399 | 517 | 2.489 |
| Cascade Routing | 806 | 6.344 | 604 | 2.124 |
| Qwen → DeepSeek | 801 | 4.110 | **626** | 2.034 |
| DeepSeek → Qwen | 802 | 2.511 | 613 | 1.121 |

The 8B greedy solver alone answers more questions than direct DeepSeek under this evaluation protocol, by 56 on FinQA and seven on TAT-QA. With selective referral, the four-draw policy improves on the greedy solver's totals by 45 and 16 answers, against the cost of generating three additional local programs and invoking the teacher on selected questions. The simulated greedy confidence operating points in Table 2 use a different budget and teacher-coverage denominator from the common metering in Table 1.

The paired report analysis supports joint accuracy and token gains over six baselines on FinQA and over CAR and both BudgetVerify variants on TAT-QA. Against direct DeepSeek on FinQA, the adjusted accuracy improvement is 4.62 to 12.28 percentage points and the token-savings interval is −81 to 163 tokens per question. On TAT-QA, the compact cascade solves five fewer questions than Qwen-to-DeepSeek while using 59.2% fewer tokens. The adjusted intervals are [−4.69, 3.29] percentage points for accuracy and [1,455, 1,910] tokens per question for savings. In the top panels of Figure 2, both axes use the same commonly metered questions.

![Matched strict accuracy and inference token use](figures/accuracy_cost.png)

**Figure 2. Accuracy and inference budgets.** Top: Accuracy and metered token use on the shared 1,136 FinQA and 715 TAT-QA questions. Diamonds indicate the point-estimate frontier. Bottom: Full-panel accuracy of greedy confidence and four-draw agreement at common total-token budget caps, replaying fixed local outputs and teacher replies. The two curves cover 299 FinQA and 119 TAT-QA cost breakpoints. [Vector PDF](figures/accuracy_cost.pdf)

### 3.3 Shared prefill and the choice of referral policy

On the pinned vLLM server, a single four-draw request raises locally computed prompt positions from 1,504,530 to 1,533,528 on FinQA and from 584,858 to 603,128 on TAT-QA. These rises are 1.93% and 3.12%. If \(P\) is the prompt length, the observed count on \(n\) branches is \(P+(n-1)[1+(P-1)\bmod16]\). Additional branches recompute only the last cache block in this setup. Including output, engine token counts rise 7.7% and 12.5%. Four-worker local batch wall time is 948.04 versus 1,136.47 seconds on FinQA and 485.85 versus 612.41 seconds on TAT-QA for one versus four draws. These differences correspond to 19.9% and 26.0% more batch time, with a 0.60-second median per-question increase on both datasets. The comparison uses greedy decoding for one draw and temperature 0.6 for four draws.

Majority voting improves on the first sample within the four-draw request, from 789 to 813 on FinQA and from 587 to 592 on TAT-QA. The separately generated greedy answer reaches 822 and 605. The four candidates nonetheless contain a correct program for 871 and 622 questions, leaving some headroom for better selection. With the same four candidates, teacher pool and total budget, agreement-based routing scores 867 versus 864 with confidence-only routing on FinQA and 622 versus 621 on TAT-QA. The paired intervals span zero on both datasets. This isolates the routing signal from the number of candidate draws.

**Table 2. Greedy confidence versus four-draw agreement under matched budgets.** Each row uses the original shared adapter and a matched teacher archive. Token caps specify different cost axes.

| Dataset | Common cap (tokens) | Budget axis | Greedy confidence | Four-draw agreement |
| --- | ---: | :--- | ---: | ---: |
| FinQA | 1,993,322 | Total | 851 | 854 |
| FinQA | 459,058 | Hosted teacher | 851 | 857 |
| TAT-QA | 760,927 | Total | 625 | 616 |
| TAT-QA | 156,885 | Hosted teacher | 625 | 622 |

On TAT-QA, the 760,927-token cap buys 92 referrals with one draw versus 53 with four. At 92 referrals each, the gap is three answers (625 versus 622), with a paired interval spanning zero. Across 119 fully metered TAT-QA budget breakpoints, the greedy policy leads by 7–12 correct answers, with a simultaneous confidence band excluding zero only at caps from 661,346 to 666,625 tokens. On FinQA, the ordering reverses as the budget grows. Across 299 fully metered breakpoints, the greedy policy ranges from four fewer to fifteen more correct answers. The simultaneous confidence band spans zero throughout. The two policies therefore provide different operating points. Program diversity can help at a larger budget, while fewer local samples can free enough tokens to refer more cases at a smaller budget. Appendix B reports the request-shape control and the decomposition of these differences.

### 3.4 Online latency

We measured both compact policies on the same 96 FinQA and 64 TAT-QA questions, using the original 3,000-example adapter from Table 1 and the frozen TRAIN gates. The acquisition alternates arm order across 32-question blocks. Each route is timed from admission to one of four worker slots through final execution, including the hosted queue and OpenCode processing. Cooldown before admission is outside this interval. The first FinQA pair retains the 180-second elapsed work limit before cooling. The other blocks use 2,700 seconds with the same temperature thresholds and route timer. All 320 routes have complete token metering.

**Table 3. Original-adapter accuracy, usage, and end-to-end route latency on the paired online subsets.** Mean and median are per-question times within each arm.

| Dataset | Policy | Correct | Referrals | Tokens | Mean (s) | Median (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| FinQA | Greedy confidence | 75/96 | 21 | 175,131 | 20.02 | 3.26 |
| FinQA | Four-draw agreement | 72/96 | 15 | 165,306 | 12.19 | 3.82 |
| TAT-QA | Greedy confidence | 53/64 | 6 | 67,580 | 6.57 | 2.57 |
| TAT-QA | Four-draw agreement | 53/64 | 7 | 73,562 | 6.10 | 2.84 |

On FinQA, four questions are correct only under greedy confidence and one only under four-draw agreement. On TAT-QA, each policy has two unique successes. Four draws lower mean wall time by 7.83 seconds on FinQA and 0.47 seconds on TAT-QA. The median of the paired differences (four draws minus greedy) is +0.04 and +0.03 seconds, respectively. Thus the mean differences reflect latency tails, with very small paired differences for a typical question. Mean local call times are 4.60 versus 4.93 seconds on FinQA and 2.69 versus 3.10 seconds on TAT-QA for greedy versus four draws. The two policies also refer different questions, so the route-time differences combine local generation, referrals, and hosted service conditions. [Paired timing receipt](submission_timing_receipt.json)

The separate eight-arm archive uses a continued adapter and a TRAIN-recalibrated cutoff for its compact arm. In that archive, the compact and Cascade Routing methods average 28.21 and 408.38 seconds on 92 commonly metered FinQA questions. On the 37 commonly metered TAT-QA questions, each solves 34, with mean compact savings of 182.82 seconds and 2,312 tokens per question. Appendix Figure D1 reports the archived comparison, including the three-axis intervals and timing-block denominators.

Direct DeepSeek scored 34/64 in the archived TAT-QA run, which included 26 HTTP 502 responses. A later reattempt of those 26 inputs returned complete metering and 22 correct answers. Combining the 38 original delivered replies with the 26 later replies gives 56/64 correct and 84,040 known tokens, with the failed original attempts excluded from this token total. The headline latency comparators use their measured session times. We report timing for the 26 retries separately in Appendix D because the 64 successful responses span two acquisition sessions. The appendix also separates provider time, queueing, and client processing. When direct DeepSeek is charged only its provider service time, the estimated savings intervals include zero. The deployment timings capture the advantage of avoiding hosted requests as well as model execution.

## 4. Discussion

**Agreement can preserve a repeated error.** In TAT-QA, Qwen-to-DeepSeek answers 39 questions that the compact cascade misses. On 32 of these questions, the compact system generates no correct candidate and makes no teacher referral. Four candidates agree on 31 of the 32. Independent DeepSeek responses solve 29. Confidence-only routing at the same 97-call budget reaches only two of these 32 questions. The error paths explain why improving the candidate pool can matter more than changing the gate. Across all remaining TAT-QA errors, 61 questions have no local program that passes under any legal scale. Among the 32 misses without a correct candidate or teacher referral, changing a scale label repairs 11. The others require changes to the program or the quantities it uses.

Two reference-guided controls bound improvements to local answer reuse while freezing the original teacher calls and adoption decisions. Perfect selection among already generated candidates raises TAT-QA from 621 to at most 624 correct. An oracle reassignment of the selected candidate's scale raises it to 637, and allowing both changes raises it to 642. These limits quantify the opportunity for local selection and scale assignment under a fixed referral roster. Appendix E examines whether correct teacher programs use missing operands or combine already available quantities into a different calculation.

![Final error paths in the four-sample compact cascade](figures/error_paths.png)

**Figure 3. Final error paths on the official panels.** The right panel retains errors solved by the strongest baseline on each dataset, Cascade Routing on FinQA and Qwen-to-DeepSeek on TAT-QA. Assignments use the original adapter's archived four draws and observed teacher actions. [Vector PDF](figures/error_paths.pdf)

**A separate scale field makes teacher adoption consequential.** Swapping the teacher and local program and scale after a referral identifies five TAT-QA recoveries from changing the scale alone, thirteen from changing the program alone, and six requiring both. Four of seven regressions are attributable to the scale alone. Trusting every local scale would discard valid scale-only fixes as well as prevent some regressions. The Appendix traces these outcomes and distinguishes corrected scaling from binding a different cell, using an example in which the same number appears in two neighboring periods.

**Scope.** The compact model's accuracy comparison applies to the designated financial arithmetic panels and executable scoring rules. Published systems using different training sources, solver languages, and numerical matchers answer different experimental questions [@dcrc; @phogat]. The overlap screen measures matches found in published post-training data and available project records. The deployment latency depends on hardware, teacher availability, scheduling and the client. Table 3 compares the original-adapter policies on acquired subsets. Figure D1 describes the earlier continued-adapter baseline run. Results after removing gateway and client time describe a separate cost boundary.

## 5. Related Work

**Program supervision.** TAT-LLM and earlier executable Python systems extract evidence and generate formulas for an external executor [@tatllm; @phogat]. ENCORE uses evidence positions for operand supervision, and SemiBonsai divides planning, grounding, and execution among agents [@encore; @semibonsai]. TaNOS synthesizes programs before generating questions, while execution verification and training rationales improve the quality of generated targets in related approaches [@tanos; @birla; @dong]. Our matched training comparison keeps the programs and questions fixed and changes only scales that fail execution-based correctness. Thokal's analysis shows that fixed factor-of-100 rules can have opposite effects across FinQA and TAT-QA [@thokal]. We measure the residual gain over a conditional rule selected on TRAIN.

**Budgeted inference.** CAR predicts repair utility, BudgetVerify learns to allocate verification effort, and Cascade Routing chooses a sequence of models and routers for a cost budget [@car; @budgetverify; @cascaderouting]. These mechanisms motivate matched-cost reference points. Our experiment separates a short program that can be executed from signals that decide when to defer it. Paired analyses of repeated financial reasoning failures also motivate treating agreement as an incomplete indicator of correctness [@zhang; @novikova].

## 6. Conclusion

A small program generator can handle much of financial arithmetic when its targets agree with executable scoring. Greedy confidence and shared-prefill execution agreement offer different operating points under fixed budgets. In our paired original-adapter runs, four draws lower mean end-to-end latency despite slightly longer typical paired times, and greedy matches or exceeds its strict accuracy. Program supervision, compact first answers, and selective assistance each have a distinct role. Repeated wrong computations remain the main limit of agreement-based routing on these panels.
