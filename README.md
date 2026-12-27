# scientific-communication｜科研表达设计与审查

面向科研作者的独立 Codex Skill：从**读者应理解的科学问题**出发，梳理论文论证、图组与图注、正文与 SI、审稿回复和多媒体表达，直接起草可用的中英文段落，或给出有来源定位的修改建议。朴素的稿件或科研图如果已经合适，就保持原样。

与 [scientific-ppt-illustration](https://github.com/yangdzaaa-afk/scientific-ppt-illustration) 相互独立：这里负责表达、证据对齐和审查，绘图、Word 原生编辑、Origin 和数据分析仍由作者选择的工具承担。不强制联合安装。

## 从一个真实任务开始

在 Codex 中提供现有文档、图注或作者记录，然后直接描述你想让读者理解什么，或者希望检查哪些问题。例如：

> 这是我的正文、SI、审稿回复、修订前稿和图注。请做一次投稿前核对，按严重程度标出具体文件及段落位置；区分已核实的差异、需回查实验记录的问题和缺材料的部分，不修改原件。

Skill 依据输入按需调用检查工具，并回到原文做科学与表达判断，而不是先让作者手工制作一份 JSON 台账。输出应包含可操作的发现、证据位置、建议及不能确认的范围。

| 任务 | 可执行功能 | 交付 |
| --- | --- | --- |
| 从材料起草、轻改或重组段落 | 按读者问题与作者保留项决定先写哪组证据 | 可直接使用的中英文正文；简单改句不跑审查脚本 |
| 整套论文材料联合审查 | 选择性串联正文/SI 引用、审稿回复、图例核查 | 一份分级、可定位的核查清单；缺附件明确列为未核 |
| 论文主线与 Figure 组织 | 原稿逆向提纲、证据段落、读者路径及同章调序预览 | 题目、摘要、图组顺序或具体段落建议；保留科学限定 |
| 审稿回复与修订稿核对 | 引文、明确非引文声明、修订前后文本与目标章节定位 | 区分新增加、原有、错置、未找到及需人工回查 |
| 正文、SI 和图注联动 | 明文 Figure/Table 标识、S 命名空间、范围、重号、错引 | 文件及行段位置、候选冲突，不擅自重编号 |
| 图内图例与图注一致性 | 作者给出的书面符号/颜色/形状定义、图注及可选 SVG 文字 | 定位标记含义、面板范围与反向绑定；不猜测图像含义 |
| “图 3b 的带是 SD 还是 CI？”“这个数属于对照那一组吗？” | [直接核对两份原文中指定图、群组或条件的表述](scientific-communication/references/quantitative-pairs.md)，不必先跑整套联查 | 给出原句与差异；若条件和值分属对比句两侧则不直接比数 |
| “作图表里这行是否从原表照抄？” | [用原始 CSV 与作图 CSV 的同名带单位列、样本和条件键定位](scientific-communication/references/quantitative-pairs.md) | 只比较唯一匹配的指定观测；不拿原始行去验证均值、换算或模型输出 |
| 修订后保留作者的原文修改决定 | [重读有稳定标识的 SVG 图注及 CSV 工作表指定单元格](scientific-communication/references/caption-revision.md)，或[复核 Word 主文书签段落](scientific-communication/references/word-bookmark-revision.md) | 用现稿及原先绑定的证据复核原提案和对应决定；同稿多项分列可预览、暂缓或须复核，不自动改稿 |
| 证据与科学表述版本比较 | 显式证据台账的保护值与关联检查 | 针对已整理记录的变化清单 |

## 按需直接调用

命令在仓库根目录运行，文件名替换为自己的输入路径。均为只读 CLI，核心检查使用 Python 标准库；不必同时运行所有工具。

**整套稿件联查**（有多少材料给多少，别把缺失当通过）：

```sh
python scientific-communication/scripts/review_packet.py \
  --main revised.docx --previous-main submitted.docx \
  --si supplement.docx --captions captions.txt --reply response.docx
```

**论文论证主线**（只需现稿；确有作者笔记时再加 `--notes notes.md`）：

```sh
python scientific-communication/scripts/plan_storyline.py draft.docx
```

**专项检查**：

```sh
python scientific-communication/scripts/review_response.py reply.docx --main-after revised.docx --main-before submitted.docx --si-after revised-SI.docx --si-before submitted-SI.docx
python scientific-communication/scripts/audit_figure_anchors.py --main manuscript.md --si supplement.docx --captions captions.txt
python scientific-communication/scripts/check_figure_key.py --source source-excerpt.txt --caption delivered-caption.txt --legend-svg figure.svg
python scientific-communication/scripts/compare_measurements.py main.md si.docx --cohort "distinct held-out slates"
python scientific-communication/scripts/check_communication.py compare before.json after.json
```

可用 `--help` 查看各工具支持的参数；按需查阅 [联合审查](scientific-communication/references/packet-review.md)、[论证主线](scientific-communication/references/storyline.md)、[审稿回复](scientific-communication/references/reviewer-response.md)、[论文图表引用](scientific-communication/references/manuscript-anchors.md)、[图例语义](scientific-communication/references/figure-key-review.md) 、[选定定量比较](scientific-communication/references/quantitative-pairs.md) 或 [证据台账](scientific-communication/references/contract.md)。

## 实际验收示例（合成研究材料）

一份未知答案的完整稿件经独立代理阅读原稿和调用工具后，报告正文与 SI 的独立留出样本数不一致、同一图的区间定义不同、图例含义相反、正文实际引用与图表内容不吻合，以及回复宣称修改的位置不正确。它没有替作者选择真实人数或误将不同实验条件下的数值判作矛盾。缺少修订前版本或 SI 的对照稿也明确标作无法证实，而不是报告通过。

这些结果包含**自动文件定位**与**代理阅读原文后的科学判断**两类证据，不能互相替代。另有独立的论文题目/摘要/段落顺序编辑试用：对原稿已有合理结构的对照不重写，不强制所有稿件采用同一叙事模板。

## 安装与开发

- 将完整的 `scientific-communication/` 目录（包括 `SKILL.md`、references 和 scripts）复制到你使用的 Codex Skill 目录。
- 直接使用自然语言提出任务；专项脚本可供代理按需调用。这里未声称已在所有 Codex 客户端验证自动发现。
- `tests/` 包括自动测试及合成验收材料；外部调研源码和私人实验资料不随安装包分发。

```sh
python -m unittest discover -s tests -v
python scientific-communication/scripts/review_packet.py --help
```

## 能力边界

本 Skill 不从图像猜测缺失数据、因果关系或真实图例含义，不替作者决定科学结论，不改未经授权的文件，不以 AI 检测分数为目标。普通 DOCX 文本、Markdown 和明确书面图例具有可定位的检查边界；复杂 Word 对象、原始实验数据、图像阅读、统计充分性、期刊最新政策及真正的 Office/Origin 编辑行为仍需要相应工具或独立核查。实际渲染和代理盲读不等于人类阅读研究。
