# scientific-communication｜科研表达设计与审查

面向科研作者的独立 Codex Skill：从**读者应理解的科学问题**出发，梳理论文论证、图组与图注、正文与 SI、审稿回复和多媒体表达，直接起草可用的中英文段落，或给出有来源定位的修改建议。朴素的稿件或科研图如果已经合适，就保持原样。

与 [scientific-ppt-illustration](https://github.com/yangdzaaa-afk/scientific-ppt-illustration) 相互独立：这里负责表达、证据对齐和审查，绘图、Word 原生编辑、Origin 和数据分析仍由作者选择的工具承担。不强制联合安装。

**English:** Draft scientific prose and decide what belongs in a figure, the SI or a response letter. The examples below show which evidence changed the wording—and when the original argument was worth keeping.

## 从一个真实任务开始

把现有稿件和相关证据给 Codex，再用自己的话说明范围。例如：

> 只改 Results 和图 2 的图注。先分清有几件独立样品、每件测了几次；原来已经准确的句子请保留。

> 对照主文、SI 和逐点回复，标出我声称改了、但在修订稿里找不到的地方。先不要改文件。

简单修改直接交付文字；确实需要跨文件核对时，再调用对应的只读工具。不必先把整篇论文整理成 JSON。

## 看三项被证据改变的编辑选择｜Worked examples

<table>
<tr><td width="37%"><a href="docs/examples/README.md#cup"><img src="docs/examples/previews/cup-threshold.png" width="100%" alt="合成 H3 校正前 3.80、校正后 4.56，高于单件上限 4.00"></a></td>
<td><b>均值没超线，是否每件都合格？</b><br>合成干杯例只校正一项面积，逐件达标从 6/6 变成 5/6。摘要、结果、图注、SI 和回信随证据收窄；没有把未测的溶胀写成结论。<br><a href="docs/examples/files/cup-main-redline.docx">可编辑 Word 红线主稿</a> · <a href="docs/examples/README.md#cup">改前／改后</a></td></tr>
<tr><td width="37%"><a href="docs/examples/README.md#leavitt"><img src="docs/examples/previews/leavitt-period-axes.png" width="100%" alt="同一批 25 颗变星的亮暗极值，分别按线性与对数周期绘制"></a></td>
<td><b>为什么正文值得保留两张相近的图？</b><br>用 Leavitt 的 1912 年公有领域史料做现代编辑练习：正文保留同一批变星在线性、对数周期下的相邻比较；振幅和历史残差移入 SI，组会只讲对数图。不是把两幅图当两次验证。<br><a href="docs/examples/files/leavitt-editorial.docx">可编辑结果段与图注</a> · <a href="docs/examples/README.md#leavitt">图组如何取舍</a></td></tr>
<tr><td width="37%"><a href="docs/examples/README.md#racetrack"><img src="docs/examples/previews/racetrack-ice-push.png" width="100%" alt="作者所提薄冰推石解释的原创剖面示意，非现场照片"></a></td>
<td><b>GPS 记录了运动，能否说它测到了推力？</b><br>两块石头的首条移动记录相差 6 秒；另一天的录像里，有石头移动，也有邻石静止。把现场观察与薄冰推石解释分开写。开放研究的二次表达（原文 CC BY 4.0）。<br><a href="docs/examples/files/racetrack-writing.docx">短讲与英文结果</a> · <a href="docs/examples/files/racetrack-opening.pptx">原生可编辑 PPT</a> · <a href="docs/examples/README.md#racetrack">来源</a></td></tr>
</table>

主文之外，也可以只改一句：[两篇合成文稿的作者声音试验](tests/evidence/local-author-voice-sentence-edits/README.md)只改获准的四句，保留其他文字。上面的配图与可编辑文件展示编辑选择，不是全稿自动审核或桌面宿主认证。

## 按需直接调用

整套审稿材料可从一条只读命令开始；没有的附件不要假装已核：

```sh
python scientific-communication/scripts/review_packet.py \
  --main revised.docx --previous-main submitted.docx \
  --si supplement.docx --captions captions.txt --reply response.docx
```

[按任务选择工具／完整 CLI 示例](docs/usage.md) · [论文主线与 Figure 组织](scientific-communication/references/storyline.md) · [定量口径](scientific-communication/references/quantitative-pairs.md) · [审稿回复](scientific-communication/references/reviewer-response.md)

## 实际验收示例（合成研究材料）

[主文与 SI 试验](tests/evidence/manuscript-si-trial/README.md)区分了工具定位与回到原稿后作出的科学判断。即便样本数相同，也要核对它描述的群组、终点和条件；资料不足时标出缺口，而不是替作者挑选答案。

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
