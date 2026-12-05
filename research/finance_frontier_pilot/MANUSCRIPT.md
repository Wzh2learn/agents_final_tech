# Execution-Aligned Compact Programs for Budgeted Financial Reasoning

## Abstract

Financial numerical reasoning requires selecting evidence, computing a result, and delivering that result in the unit the question asks for. We train a single 8B model to emit a short executable program and a scale declaration, then use agreement among four programs from one request to decide when to invoke a larger model. We construct training targets by executing reference programs and verifying their scale against the benchmark scorer. On TAT-QA arithmetic, replacing 630 scale labels in an otherwise matched 3,000-example training run increases strict executable accuracy from 420 to 605 of 718 questions. The same model answers 822 of 1,147 FinQA questions correctly without escalation. Four samples add 1.93% and 3.12% to measured prompt-prefill work on the two benchmarks, while increasing local batch time by 19.9% and 26.0%. Against fixed Qwen-to-DeepSeek escalation, the compact cascade answers 66 more questions on FinQA and five fewer on TAT-QA. Its TAT-QA token use is 59.2% lower on the common metered set. Matched-budget controls show that agreement adds little to a confidence-based gate when several programs repeat the same error. Candidate generation and scale supervision account for distinct parts of the trade-off.

## 1. Introduction

A numerical answer can be incorrect even when its calculation is executable. A program may read the adjacent year's value, or attach a percent label to a fractional ratio. The first error changes the computation. The second can leave the computation intact while changing the meaning of the reported result. Financial question answering provides a direct way to investigate these mechanisms because the final program can be executed and the output scale can be checked independently. [FinQA](https://arxiv.org/abs/2109.00122) · [TAT-QA](https://aclanthology.org/2021.acl-long.254/)

The research question is whether explicit execution supervision lets a small model handle most requests, with escalation reserved for cases that benefit from a second solver. We investigate three pieces of that system. First, we learn short programs whose scalar outputs and scale labels agree under execution. Second, we measure the physical prefill cost of sampling several programs from the same request. Third, we isolate the value and limits of agreement as a routing signal at a matched teacher budget.

## 2. Method

### 2.1 Execution-aligned compact supervision

Each input contains a question, a table and surrounding report text. The target contains a flat arithmetic program \(p\) and a scale \(s\) chosen from none, thousand, million, billion and percent. Execution yields a scalar \(E_x(p)\) for input \(x\). For a reference answer \(y\), let \(C_d(E_x(p),s,y)\) be the native correctness predicate on dataset \(d\). FinQA training targets use the none scale and require a reference program that passes the scorer. On TAT-QA, we keep the annotated scale when it passes. If it fails, we use the replacement scale when exactly one allowed alternative passes. The program stays fixed during scale assignment. This procedure defines training labels. Inference uses the scale emitted with the program.

We use 1,200 FinQA and 1,800 TAT-QA TRAIN examples to adapt ODA-Fin-RL-8B with a shared rank-eight LoRA. We group sources using question identity, report identity, normalized table signatures, and company-year for FinQA before separating training, development and evaluation. Training takes 750 optimizer updates. The model receives assistant-only supervision on the compact answer, including the native end-of-sequence token. Generation uses an 80-token output cap with the model's thinking mode disabled. [ODA-Fin-RL-8B](https://arxiv.org/abs/2603.07223) · [Training and source separation](README.md#联合紧凑主力实验)

### 2.2 Execution agreement and escalation

One vLLM request samples four responses to the same prompt. Each executable candidate votes for its scaled terminal value rounded to four decimal places, together with its declared scale. Failed executions still count in the denominator. A strict majority supplies the reference candidate for the gate. If the votes lack a strict majority, the first executable candidate provides that reference. We rank requests lexicographically by the existence of an executable program, the largest vote share, and the minimum generated-token log probability of the reference candidate. We select a single cutoff on pooled TRAIN examples under a nominal 20% budget, keeping equal risk scores together and leaving unanimous decisions local.

For local submission, a unanimous executable vote preserves its representative program. Otherwise, the selector takes the executable program with the highest minimum token log probability. On escalation, DeepSeek receives the same public question and report. A completed, executable teacher program replaces the local result. If the teacher call fails or its output does not execute, the policy retains the local result. Both datasets use this gate and adoption policy. The evaluator applies the appropriate native scoring function after selection. [Implementation](compact_frontier.py) · [Online evaluation](live_policy_timing.py)

![Execution-aligned training and selective escalation](figures/method_overview.png)

**Figure 1. Execution-aligned training and selective escalation.** The native scorer verifies reference scales during training. At inference, four responses share one request and their execution agreement informs the gate. Local answer selection uses unanimity or the highest minimum token confidence among executable candidates. The teacher receives the same public input. [Vector PDF](figures/method_overview.pdf)

### 2.3 Baselines and comparisons

Financial program synthesis has used supervised language models to generate and execute Python solutions. Our comparison focuses on the training-time scale contract and the deployment-time resource allocation of compact programs. CAR estimates whether editing an answer will help. BudgetVerify assigns a generated answer to a verification tier. Cascade Routing chooses among candidate model paths under a cost constraint. We compare financial adaptations of those methods under shared evaluation inputs, alongside direct DeepSeek and both fixed orders of Qwen and DeepSeek. We preserve each adaptation's prompt and generation settings in the comparison record. [Phogat et al.](https://aclanthology.org/2024.findings-emnlp.617/) · [CAR](https://arxiv.org/abs/2611.05166) · [BudgetVerify](https://arxiv.org/abs/2609.33052) · [Cascade Routing](https://proceedings.mlr.press/v267/dekoninck25a.html)

## 3. Results

### 3.1 Scale alignment changes which executable programs score correctly

We use the official FinQA Test set of 1,147 questions and all 718 arithmetic questions from TAT-QA Dev. Strict success requires both program execution and acceptance by the native scorer. The matched training comparison keeps inputs, programs, base model and optimizer fixed. Changing the 630 TAT-QA scale labels raises TAT-QA from 420 to 605 correct, a 25.77-percentage-point increase with a paired 95% interval of [22.11, 29.42]. FinQA changes from 813 to 822 correct.

We crossed the emitted programs and scale labels from the two trained adapters for the same questions. On TAT-QA, applying the aligned model's scales to the original model's programs increases strict accuracy from 420 to 608 correct, a gain of 26.18 percentage points with a family-adjusted interval of [21.49, 30.88]. With the aligned model's programs held fixed, the corresponding gain is 26.32 points [21.59, 31.06]. Changing the program while holding scale fixed gives intervals spanning zero under both scale sources. These hybrids require both archived outputs, and their intervals describe variation across reports for the two trained adapters. [Program and scale replay](README.md#联合紧凑主力实验)

A fixed inference-time rule that drops all predicted percent labels raises the original-label arm to 578 on TAT-QA. Learned scale assignment scores 27 additional questions above that rule, with a paired 95% interval of [1.25, 6.58] percentage points. Applying the same rule to the learned model changes 36 of its correct answers to wrong ones. The scale intervention improves selective unit assignment on executable predictions. Allowing the evaluator to choose a legal scale with reference access gives 631 and 628 correct for the two arms, indicating similar coverage among the emitted programs under this diagnostic. [Scale training ablations](README.md#联合紧凑主力实验)

### 3.2 Shared prefill makes four samples affordable, while voting leaves a coverage gap

On four-worker local inference, four samples increase prompt-prefill work from 1,504,530 to 1,533,528 tokens on FinQA and from 584,858 to 603,128 on TAT-QA. These are engine counters for executed requests. Batch wall time increases by 19.9% and 26.0%, respectively. The four branches share most prompt-prefill work, and about three-quarters of additional engine tokens come from generation.

Within the same four draws, majority voting improves on the first draw from 789 to 813 correct on FinQA and from 587 to 592 on TAT-QA. A separate greedy run yields 822 and 605. The four draws contain a correct executable program for 871 and 622 questions. An offline replay holds the candidates and teacher pool fixed and applies a common token cap. Agreement-based routing scores 867 versus 864 for confidence-based routing on FinQA and 622 versus 621 on TAT-QA. Both differences have intervals spanning zero. Four identical wrong outputs are a persistent blind spot, consistent with prior observations about agreement-based reliability in financial QA. [Sampling and routing controls](README.md#联合紧凑主力实验) · [Zhang et al.](https://arxiv.org/abs/2610.21128) · [Novikova et al.](https://arxiv.org/html/2612.04322v1#A8)

The choice between one and four samples also changes how much of the budget is available for the teacher. On TAT-QA, the single-sample system can refer 92 questions under a cap of 760,927 tokens, and the four-sample system can refer 53. Their scores are 625 and 616. With 92 referrals in both systems, the difference narrows to 625 versus 622 and the paired interval spans zero. Over all 119 cost breakpoints from 661,346 to 763,243 tokens, single sampling scores 7–12 more correct answers. A simultaneous 95% band from paired report resampling excludes zero only for caps from 661,346 to 666,625 tokens. The comparison uses the original shared adapter, frozen routing orders and metered same-prompt teacher responses. The observed low-budget advantage comes from using the saved local tokens to refer more questions. [Matched sample-count controls](README.md#联合紧凑主力实验)

### 3.3 Full-panel accuracy and token use

Table 1 reports the original 3,000-example adapter and corresponding frozen gate. Accuracy uses all official questions. Token totals sum the reported local and hosted usage on the intersection with known usage for every method, comprising 1,136 FinQA and 715 TAT-QA examples. Physical prefill work is reported separately in Section 3.2.

| Method | FinQA correct / 1,147 | FinQA tokens (M) | TAT-QA correct / 718 | TAT-QA tokens (M) |
| --- | ---: | ---: | ---: | ---: |
| Compact cascade | **867** | **2.190** | 621 | **0.831** |
| DeepSeek direct | 766 | 2.236 | 598 | 0.986 |
| CAR | 634 | 9.468 | 505 | 4.835 |
| BudgetVerify–GBM | 634 | 4.399 | 510 | 2.318 |
| BudgetVerify–TabFM | 634 | 4.399 | 517 | 2.489 |
| Cascade Routing | 806 | 6.344 | 604 | 2.124 |
| Qwen → DeepSeek | 801 | 4.110 | **626** | 2.034 |
| DeepSeek → Qwen | 802 | 2.511 | 613 | 1.121 |

Figure 2 evaluates both axes on the same questions with complete token records. Paired report-level resampling with simultaneous adjustment across the comparison family supports joint gains in accuracy and token use over six baselines on FinQA and over CAR and both BudgetVerify variants on TAT-QA. On FinQA, the comparison with direct DeepSeek supports an accuracy gain of 4.62 to 12.28 percentage points, with a token-savings interval of −81 to 163 tokens per question. On TAT-QA, the compact cascade answers five fewer questions than Qwen-to-DeepSeek and uses 59.2% fewer tokens. The adjusted accuracy difference ranges from −4.69 to 3.29 percentage points, and the same-question token savings range from 1,455 to 1,910 tokens per question. Scores from published DCRC and Phi-3-Medium experiments provide additional accuracy references under their own training and scoring protocols. [Full paired evidence](README.md#已有官方全量结果) · [DCRC](https://arxiv.org/html/2605.31064v1#S4.SS1) · [Phi-3-Medium evaluation](https://aclanthology.org/2024.findings-emnlp.617/)

![Matched strict accuracy and inference token use](figures/accuracy_cost.png)

**Figure 2. Matched accuracy and inference token use.** Both axes use the common subset with known token use for all eight policies. Diamonds mark the point-estimate Pareto frontier. FinQA's two BudgetVerify variants overlap. The full official accuracy counts appear in Table 1. [Vector PDF](figures/accuracy_cost.pdf) · [Plot script](figures/accuracy_cost.py)

We also compared token use after removing the CAR diagnosis calls that could not affect the calibrated policy's answer. With the fitted recovery and damage rates both zero for every repair action, the gate never authorized a repair in the two official archives. Scoring the retained compiled drafts reproduces CAR's 634 and 505 correct answers. Charging only those draft calls reduces CAR's matched token totals to 4.399M and 2.209M. The compact cascade still uses 50.2% and 62.4% fewer tokens, respectively. [CAR cost sensitivity](README.md#已有官方全量结果)

Excluding questions matched to ODA's published post-training data preserves the number of baselines with simultaneous gains in accuracy and token use, six on FinQA and three on TAT-QA. Further excluding logged project overlap leaves 429 and 145 commonly metered questions, respectively. On this narrower screen, three FinQA comparisons still support gains on both axes. On TAT-QA, all seven comparisons support lower token use, while their accuracy intervals span zero. The screening procedure covers published ODA data and the project's recorded exposures. [Overlap sensitivity](README.md#已有官方全量结果)

### 3.4 Online latency

The online timing study uses a follow-up 256-example supervised continuation drawn from the original fit and a cutoff recalibrated on TRAIN. Its current table covers two complete FinQA blocks and one TAT-QA block under the four-worker acquisition protocol. On the 60 FinQA examples metered for all eight arms, the compact cascade averages 35.46 seconds per question and DeepSeek direct averages 144.85 seconds. On the complete 32-question TAT-QA block, the corresponding means are 5.52 and 13.31 seconds. These figures include service delivery on those measured questions. Separate acquisition-time measurements cover group cooling and runtime transitions. The latency estimates apply to the accepted prefix under this follow-up configuration. [Accepted online measurements](README.md#对标提速与温控试跑)

Across all 64 FinQA and 32 TAT-QA questions in these blocks, questions handled locally account for 96.6% and 95.2% of the respective sums of paired latency savings versus direct DeepSeek. On the 15 FinQA and three TAT-QA questions sent to DeepSeek by both policies, the median differences in upstream service time are within 1.40 seconds. The deployed gateway serializes hosted requests, and we estimate that direct DeepSeek spends 88.28 seconds per FinQA question and 6.54 seconds per TAT-QA question waiting within a four-question group. If we charge direct DeepSeek only for the recorded interval inside the gateway lock and retain the compact cascade's full wall time, the remaining mean savings are 22.80 seconds on FinQA (paired group 95% interval [2.10, 40.57]) and 1.24 on TAT-QA ([−4.80, 7.71]). This sensitivity holds recorded service times fixed. [Paired latency decomposition](README.md#对标提速与温控试跑)

The archived BudgetVerify comparison supplies both routing heads with the same generated draft. We time the heads as separately deployed systems with the same Low prompt. On questions where both heads selected Low, correctness differed between the two independent generations on 9 of 64 FinQA questions and 6 of 31 TAT-QA questions. The two measurements answer distinct questions about classifier decisions and deployed system performance. [BudgetVerify evaluation protocol](https://arxiv.org/html/2609.33052v1#S4.SS1) · [Paired Low draft replay](README.md#对标提速与温控试跑)

## 4. Discussion

Execution provides a reliable place to enforce what a program and its declared scale mean. It also exposes why consensus has limited corrective power. If several executions use the same wrong operands, the resulting votes support each other. The matched-scale intervention isolates a large delivery problem, and the fixed-rule comparison shows that some of its remaining benefit comes from learning when a percent label should be retained. The routing results place a different limit on the system. A low-cost disagreement signal alone leaves little room above a matched confidence gate. Improving the pool of correct programs, especially on unanimous arithmetic errors, is the main remaining opportunity for this compact cascade.

Figure 3 breaks down the remaining errors. On TAT-QA, of the 39 questions solved only by Qwen-to-DeepSeek, 32 had no correct compact candidate and received no teacher call. The four candidates agreed on 31 of those 32 questions. Independent direct DeepSeek responses solved 29, but confidence-only routing at the same 97-call budget selected just two of the 32. With the original teacher calls and adoption decisions held fixed, even a perfect local selector would add at most three correct answers across all 718 questions. This diagnosis points to candidate generation and the signals used to detect shared errors. [Error breakdown](README.md#已有官方全量结果)

Four candidates agreed on 593 of the 718 TAT-QA questions. A policy that keeps unanimous answers local can therefore refer at most 125 questions (17.4%), even with a larger nominal budget. Expanding the original 97 referrals to all 125 sends 28 additional questions, of which eight were locally incorrect. If the teacher corrected all eight and preserved the other 20, the cascade would reach 629/718. Its paired accuracy difference from Qwen-to-DeepSeek would still have a report-cluster 95% interval spanning zero. This bound applies to expanding the frozen ranking through all nonunanimous questions and uses the archived local predictions and original teacher outcomes. [Budget and candidate-coverage diagnostics](README.md#已有官方全量结果)

![Final error paths in the four-sample compact cascade](figures/error_paths.png)

**Figure 3. Final error paths on the official sets.** Each bar ends with its question count. The right panel retains errors solved by the most accurate baseline on each dataset, Cascade Routing on FinQA and fixed Qwen-to-DeepSeek on TAT-QA. Assignments use the original adapter's archived four draws and observed teacher actions. [Vector PDF](figures/error_paths.pdf) · [Plot script](figures/error_paths.py)

**Working status.** Full accuracy and token evidence in Table 1 is available. The online timing section describes the accepted prefix with explicit denominators. The planned natural-operand contrast is an experiment in preparation and has no result in this draft.
