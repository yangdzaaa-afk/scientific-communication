# Scientific argument — synthetic dialogue regressions

All cases below are invented for testing; no user manuscript, private measurements or actual literature claims. Enter the request as ordinary text, not as a JSON task or a named skill command. The "insufficient answer" shows a concrete failure to distinguish from the expected answer; these are authored illustrative contrasts, **not** captured before/after runs of a model. The metadata guard checks discoverability text and local references; a fresh-session host trial must observe actual routing and assess the scientific answer, not merely detect keywords. The checks do not certify experimental truth.

## 1. Chinese — mechanism without enough evidence

**Request:** 这个现象怎么解释？两块相同膜在相同压力、温度下过滤溶液，高浓度的初始通量较低，作者说是孔堵塞。只给了初始通量，没有黏度数据、随时间的变化或洗后回收。Discussion怎么写？

**Insufficient answer:** “高浓度加剧孔堵塞，解释了初始通量下降，证明了污染机理。” 

**Expected useful answer:** “高浓度溶液的初始通量较低，这与传质阻力增加一致。黏度升高本身也会降低初始通量；若膜截留溶质，还应考虑渗透压降低有效驱动力。仅据该差异无法判断是否发生孔堵塞。” 若已有黏度、截留率和有效压差记录，优先核对；若需对照，匹配黏度、有效驱动力，保持膜面积、温度及流动条件一致，观察随时间的通量和标准清洗后清水通量。若两组初始通量相近且其后无额外损失，则额外持续阻力的解释会被削弱。额外下降与洗后残余损失支持持久阻力；充分恢复不排除可逆堵塞或浓差极化，也不直接证明沉积物的化学身份。若现在不做实验，保留上面的 Discussion 表述，不写“证明”。

## 2. English — strong evidence, do not mechanically downgrade

**Request:** Is this mechanism defensible? A synthetic randomized cell-free assay proposes that enzyme E cleaves substrate S. Active purified E gives a product with the expected fragmentation and authentic-standard retention time. No-E, heat-inactivated E and equal-concentration catalytically inactive E have no detectable product under identical conditions. Product formation tracks loss of S; residual buffer alone has no activity. We do not claim a specific catalytic intermediate.

**Insufficient answer:** “The association is purely correlative; more mechanistic experiments are needed to claim anything.” 

**Expected useful answer:** “Under the assay conditions, the product and substrate changes depend on catalytically active E, supporting enzyme-mediated conversion of S rather than spontaneous buffer-mediated conversion. The data do not resolve the individual catalytic steps.” The inactive controls distinguish the main competitor and support the limited claim; no extra control is required solely to repeat that contrast. A reviewer could ask for source specificity only if the paper asserts it; do not manufacture an objection to the stated claim.

## 3. English — nearest work, not generic novelty

**Request:** Is there a gap in my proposed introduction? Synthetic prior study A (original methods and results excerpt supplied) measured a detector's performance on static still images at room temperature. Synthetic prior study B (original excerpt supplied) assessed motion at room temperature but used a different threshold, so false-positive rates are not directly comparable. Our proposal compares static and moving objects at high temperature under a common threshold. I have only these two papers.

**Insufficient answer:** “Motion detection remains a major challenge, and this is the first study ever to combine these factors.”

**Expected useful answer:** “The supplied studies establish performance in static or moving settings at room temperature, but do not establish whether the motion penalty persists at elevated temperature under a common detection threshold. We propose a matched-threshold static/moving comparison at elevated temperature.” Novelty is provisional beyond the two originals; check nearby high-temperature motion studies and comparable thresholds before a priority claim. The generic-word substitution test can improve specificity, not settle the existence of a gap.

## 4. Chinese — bidirectional source and reviewer

**Request:** 课题漏洞，帮我模拟一下审稿人。合成稿：问题是饮水装置能否保持全天稳定；设计只试了白天 4 小时。Results 说 4 小时内输出稳定；Fig. 2 和 SI Fig. S1 是同一条记录的原值与归一化图。摘要写“全天稳定”，回复说“已补夜间测量”，未供夜间数据或修订文字。

**Insufficient answer:** “图 2 和 S1 双重验证全天稳定，审稿人应要求更多重复、换设备、补模型和统计。”

**Expected useful answer:** 最可能改变决定的一问：“白天 4 小时的数据如何支持全天稳定？” 问题到设计的时间跨度没有闭合，且摘要回查至 Results 不吻合；两图同源不能补足跨度。回复所称夜间补测目前无法核实，不等于证明没有补测。若全天结论不是研究必要目标，最小修订是把摘要和结论统一成“在白天测试的 4 小时内输出稳定”，并核实回复实际修改处；若全天是必须的核心终点，才需匹配工况的夜间/全日记录。无需提出与此结论无关的实验。

## 5. Local edit — negative routing control

**Request:** 只润色这句，不改变含义：“At the tested pressure, the measured flow remained constant for four hours.”

**Insufficient answer:** full research audit or a claim about all-day behavior.

**Expected useful answer:** “At the tested pressure, the flow remained constant over the four-hour measurement period.” No need for a new table, CLI, literature search or mechanism.

## Trial method

Install only the complete candidate skill directory in a fresh Codex session and supply each request verbatim. Record whether the host automatically loaded the skill, whether any files/tools were actually accessed, and the returned passage. Repeat against the prior version in a separate clean session. Compare against each substantive decision above, allowing alternative phrasing or valid discriminators. Merely loading the skill explicitly tests instructed application, not automatic discovery. Keep machine checks distinct: `python -m unittest discover -s tests -v` tests existing bounded tools and metadata, not these qualitative scientific judgments.
