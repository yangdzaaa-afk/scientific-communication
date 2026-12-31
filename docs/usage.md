# 任务索引与只读命令

[返回首页](../README.md)

| 任务 | 可执行功能 | 交付 |
| --- | --- | --- |
| 从材料起草、轻改或重组段落 | 按读者问题与作者保留项决定先写哪组证据 | 可直接使用的中英文正文；简单改句不跑审查脚本 |
| “这个现象怎么解释？”“这个机理站得住吗？”“缺什么对照？”“Discussion怎么写？” | [科学论证](../scientific-communication/references/writing-and-evidence.md#scientific-argument)：比较最强竞争解释与相反预测，不把可能性当观察 | 中英文可用段落、证据边界、必要时最小区分对照；已有证据充分不降格 |
| 课题漏洞、创新性、引言、模拟审稿人 | [问题、缺口与双向证据链](../scientific-communication/references/storyline.md#establish-the-question-gap-and-evidence-chain)：核最接近原研究条件、从问题到结果及反向核来源 | 有条件的创新性表述、决定性审稿质疑和最小修补；不盲目补实验 |
| 整套论文材料联合审查 | 选择性串联正文/SI 引用、审稿回复、图例核查 | 一份分级、可定位的核查清单；缺附件明确列为未核 |
| 论文主线与 Figure 组织 | 原稿逆向提纲、证据段落、读者路径及同章调序预览 | 题目、摘要、图组顺序或具体段落建议；保留科学限定 |
| 审稿回复与修订稿核对 | 引文、明确非引文声明、修订前后文本与目标章节定位 | 区分新增加、原有、错置、未找到及需人工回查 |
| 正文、SI 和图注联动 | 明文 Figure/Table 标识、S 命名空间、范围、重号、错引 | 文件及行段位置、候选冲突，不擅自重编号 |
| 图内图例与图注一致性 | 作者给出的书面符号/颜色/形状定义、图注及可选 SVG 文字 | 定位标记含义、面板范围与反向绑定；不猜测图像含义 |
| “图 3b 的带是 SD 还是 CI？”“这个数属于对照那一组吗？” | [直接核对两份原文中指定图、群组或条件的表述](../scientific-communication/references/quantitative-pairs.md)，不必先跑整套联查 | 给出原句与差异；若条件和值分属对比句两侧则不直接比数 |
| “作图表里这行是否从原表照抄？” | [用原始 CSV 与作图 CSV 的同名带单位列、样本和条件键定位](../scientific-communication/references/quantitative-pairs.md) | 只比较唯一匹配的指定观测；不拿原始行去验证均值、换算或模型输出 |
| 修订后保留作者的原文修改决定 | [重读有稳定标识的 SVG 图注及 CSV 工作表指定单元格](../scientific-communication/references/caption-revision.md)，或[复核 Word 主文书签段落](../scientific-communication/references/word-bookmark-revision.md) | 用现稿及原先绑定的证据复核原提案和对应决定；同稿多项分列可预览、暂缓或须复核，不自动改稿 |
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

可用 `--help` 查看各工具支持的参数；按需查阅 [联合审查](../scientific-communication/references/packet-review.md)、[论证主线](../scientific-communication/references/storyline.md)、[审稿回复](../scientific-communication/references/reviewer-response.md)、[论文图表引用](../scientific-communication/references/manuscript-anchors.md)、[图例语义](../scientific-communication/references/figure-key-review.md) 、[选定定量比较](../scientific-communication/references/quantitative-pairs.md) 或 [证据台账](../scientific-communication/references/contract.md)。
