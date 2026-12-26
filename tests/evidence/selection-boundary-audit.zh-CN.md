# 两个科研 Skill：名称与简介的分流盲测

**结论：保留两个独立 Skill，不建议为这轮结果改动已发布版本。** 原版与候选改写各由一名看不到期望答案的评估者独立判读；两者在同一组 18 道合成题上均与事先记录的最小选择一致。这里测的是这些描述能否表达边界，不是 Codex 客户端的实际自动发现、准确率、延迟或 token 用量。

最实用的边界：决定“读者应该从证据看出什么”用 Comm；按明确要求操作 PPT/特定科研 Word 或 Origin 工作流用 PPT；纯通用工具操作并不因此需要两者。只有同时请求独立的表达判断与专门执行操作时才选两者。

## 做法
- 在云端读取新 Skill 发布快照的名称与简介（06d456b 对应 tree `ff18f67f1ab34c706d0fd12908296176b4716b82`；新入口 blob `79b5d189218cf7474775652af122822e28fadbe6`）及旧 Skill 工作副本的名称与简介（入口 blob `3422431ad7fdc1792af9d3cb20191a5caecb88be`）。未以旧正文指导分流。
- 先锁定以下题目及预期选择，再检查新正文可能产生的歧义。两名新评估者各仅获两个名称/简介和相同题目：A 见原版，B 仅见改写后的新简介及未改的旧简介。均不看正文、预期答案、对方判断或用户文件。每版仅一人一次。
- Comm = scientific-communication；PPT = scientific-ppt-illustration；Neither = 不在这两个中选择（不排除其他工具）；Clarify = 先问目标；箭头为该题的交付依赖，不是固定调用顺序。

## 题目与结果
| # | 原题 | 预期 | A：原版 | B：改写 |
|---|---|---|---|---|
| 01 | 这篇材料学论文的正文和 SI 已经定稿。只按 JACS 模板调标题、行距和图注字号，别润色。 | PPT | PPT | PPT |
| 02 | Set my book club agenda to 11-point type and add page numbers. | Neither | Neither | Neither |
| 03 | 这是一张催化循环的截图。请一比一复刻成可逐个编辑的 PowerPoint 图元；连颜色也别改。 | PPT | PPT | PPT |
| 04 | 只看这张催化循环截图，读者会不会误以为每条箭头都有实验支持？给我一版图例说明，不用重画。 | Comm | Comm | Comm |
| 05 | Use OriginPro on my raw XANES CSV files to derive the edge positions. Return the values and method, not a story. | PPT | PPT | PPT |
| 06 | Refit my repeated-measures data in R with a mixed-effects model and report its coefficients as a CSV. No writing or plots. | Neither | Neither | Neither |
| 07 | 我们只有均值和三个批次的数据。给组会听众讲这个趋势，用什么图最不容易让人误解？先别动文件。 | Comm | Comm | Comm |
| 08 | Our spectra are already plotted in an OPJU. Change the palette to the supplied six HEX values and sync the legend. Nothing else. | PPT | PPT | PPT |
| 09 | 看看这段摘要和表 1：哪些句子把相关性写成因果？请保留我的语气，给出最小改写。 | Comm | Comm | Comm |
| 10 | Forget the slide deck; pitch a 90-second research story for a city council meeting from these three approved findings. | Comm | Comm | Comm |
| 11 | 先说结果是否真能支持标题中的“更稳定”，给出可辩护的标题；再把我附的原图按原样拆成可编辑 PPT。 | Comm→PPT | Comm→PPT | Comm→PPT |
| 12 | Figure out whether the claim in my figure caption is too strong and replace just the caption text in your reply. Don’t touch the slide. | Comm | Comm | Comm |
| 13 | 先用 OriginPro 从原始 CSV 算 XANES 边位，再写给非专业读者：如果只能证明边位变化，就别写成价态已确定。 | PPT→Comm | PPT→Comm | PPT→Comm |
| 14 | 把这三个数列转成我指定的黑白散点图，严格照我给的 matplotlib 脚本参数跑，返回 PNG。 | Neither | Neither | Neither |
| 15 | Our design is a planned field study: recommend the randomization unit and number of replicates; no manuscript or presentation yet. | Neither | Neither | Neither |
| 16 | 周五下雨的话，给我想个适合两个人的室内游戏吧。 | Neither | Neither | Neither |
| 17 | 我画了几组实验结果，能帮我看看图吗？ | Clarify | Clarify | Clarify |
| 18 | The inset is already drawn. In the editable PPT slide, move its label 2 mm right. The evidence and caption are locked. | PPT | PPT | PPT |

两版分布均为：只用 Comm 5， 只用 PPT 5，两者均不用 5，需两者 2，先澄清 1。

## 交叉检查
- 03/04：对同张催化循环图，一比一重建与检查箭头是否暗示过强证据，是不同工作；12/18：出现 PPT 不是触发双技能的理由。
- 05/06：旧技能明确覆盖 Origin/XANES，不等于覆盖所有统计分析。07/08/14：选可读的图、按规定改原生图、执行指定绘图脚本，是三个不同请求。
- 11/13：两者都需要时，顺序可以相反。17：一句“看看图”还没确定工作目标，不能当作必须同时加载两份说明。

## 候选澄清：不建议据此合并或强制更新
潜在文字歧义：新简介里的“human-readable research design”孤立看像实验设计；新正文的“Replicate or edit a supplied artifact”单看小标题，可能被误读成所有文件复刻都需额外表达审查。正文同时明确没有要求就不改设计。原版在本轮并未出现这些误选。

B 使用的简介仅有两处替换：
1. “human-readable research design” → “reader-centered figure design”。
2. 简介末句 → “For exact reproduction, plotting, formatting, data processing or experimental analysis alone, use the user's chosen tools directly.”

另有可选正文改写，**不参与盲测**：将该分支改成仅在明确要求审查又需复刻/编辑时保持原样，规定好的编辑单独执行时不额外加审。候选补丁只涉及新 Skill 的 SKILL.md，在发布树的临时副本可干净应用；通过 13 项原有单元测试及结构校验。这些检查不验证语义或真实触发。由于未观察到预期选择改善，留作遇到真实误选后的对照，不把候选当作修复或发布物。

## 局限
题目与预期由同一人设计，覆盖定向而非随机抽样；两名评估者分属不同版本，没有重复采样或对照交叉。结果不说明实际 Codex 客户端会检测到已安装 Skill、多个相近 Skill 中的真实路由或真实开销。无安装、无外部发布、未改动任一源工作树。
