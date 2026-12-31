<h1><picture><source media="(max-width: 600px)" srcset="docs/brand/proof-mobile.svg"><img src="docs/brand/proof.svg" width="100%" alt="科研表达 · Scientific Communication。合成校样：一处面积修正，达标由六件改为五件。"></picture></h1>

**在 Codex 里写论文、改图注、回审稿信。** 把稿件和证据放在一起，判断哪一句该改、哪张图该留，以及哪些推断还不能写进结论。可以直接起草中英文，不以 AI 检测分数评价文字。

[试一句](#start) · [看样稿](#examples) · [安装](#install) · [English](#english)

<a id="examples"></a>
## 打开三份校样

### 01　一个数字改了，结论要跟到哪里？

在这个合成教学例中，校正一件试片的暴露面积后，通量从 **3.80 升至 4.56**，越过单件上限 4.00 g m⁻² d⁻¹。组均值仍低于上限，但六件全合格的说法已经不能保留。

**改前**　六件试片均达标。<br>
**改后**　50% RH 的三件均达标；85% RH 的三件中，两件达标。

[打开 Word 红线，看四对文字修订](docs/examples/files/cup-main-redline.docx) · [核对数值与保留的原修订](docs/examples/README.md#cup)

### 02　同一批数据画两遍，值得保留吗？

<a href="docs/examples/README.md#leavitt"><img src="docs/examples/previews/leavitt-period-axes.png" width="420" alt="同一批 25 颗变星的视星等极值对周期，左为线性轴，右为对数轴。"></a>

Leavitt 的线性与对数周期图让人看到不同细节，**不是两次独立验证**。现代编辑练习把双图保留在正文，把振幅放入 SI，组会则只讲一张。

[打开英文结果段与图注](docs/examples/files/leavitt-editorial.docx) · [查看图组取舍与 1912 年原刊](docs/examples/README.md#leavitt)

### 03　GPS 测到了运动，也测到了推力吗？

<a href="docs/examples/README.md#racetrack"><img src="docs/examples/previews/racetrack-ice-push.png" width="400" alt="薄冰侧推石块的剖面解释示意，非现场照片或受力测量。"></a>

开放研究里，两块石头的首条 GPS 移动记录相差 6 秒；另一天的视频里有动石，也有静石。**把观察和机制解释分开写**，短讲不必把它们拼成一次实验。

[打开 Word 讲稿](docs/examples/files/racetrack-writing.docx) · [下载可编辑 PPT](docs/examples/files/racetrack-opening.pptx) · [说明与原始出处](docs/examples/README.md#racetrack)

[投稿实务：图 1 和表 1 都显示“1”，Word 怎样区分？](docs/examples/README.md#plos-one)

<a id="start"></a>
## 试一句

把相关材料交给 Codex，直接说清你要改什么、要保留什么：

> 这个现象怎么解释？我提出的机理站得住吗？能不能先写一段 Discussion？

> 这个课题的创新性成立吗？如果你是审稿人，哪个疑问最可能改变你的决定？

> [这张装置图](tests/evidence/diagram-reading/README.md)只把右图 Pump 改成 P2。给我一句复刻指令，可能误读的地方另说，先别改图。

> 只改 Results 和图 2 的图注。分清有几件独立样品、每件测了几次。已经准确的句子请保留。

> 对照主文、SI 和逐点回复，找出回信里说改了、但修订稿里找不到的位置。先不要改文件。

机制讨论先比较现有证据、最强竞争解释和可区分的预测，给出最小验证办法或可直接使用的保守表述；创新性与最接近已发表原研究比较，不把重复表述当新证据。[合成科学论证练习](tests/evidence/scientific-argument/README.md)展示中英文正反例。简单任务直接交付文字；确实需要跨文件核对时才读对应材料。不必先把论文整理成 JSON。[再看一个保留作者声音的局部编辑](tests/evidence/local-author-voice-sentence-edits/README.md)。

<a id="install"></a>
## 安装与调用

将完整的 `scientific-communication/` 目录（含 `SKILL.md`、references、scripts）复制到所用的 Codex Skill 目录。可独立使用，不要求安装[科研绘图 Skill](https://github.com/yangdzaaa-afk/scientific-ppt-illustration)。需要批量对照时，已有附件可这样只读核查：

```sh
python scientific-communication/scripts/review_packet.py \
  --main revised.docx --previous-main submitted.docx \
  --si supplement.docx --captions captions.txt --reply response.docx
```

[完整工具和 CLI 示例](docs/usage.md) · [论文与 Figure 组织](scientific-communication/references/storyline.md) · [定量口径](scientific-communication/references/quantitative-pairs.md) · [审稿回复](scientific-communication/references/reviewer-response.md)

<details><summary>开发验证与使用边界</summary>

```sh
python -m unittest discover -s tests -v
python scientific-communication/scripts/review_packet.py --help
```

[主文与 SI 合成验收](tests/evidence/manuscript-si-trial/README.md)区分了工具定位和科学判断。本 Skill 不猜缺失数据，不替作者确定因果或稿件充分性。未提供的附件不算已核；复杂 Word 对象、原始仪器数据、期刊最新要求和 Office/Origin 桌面行为需用相应工具验证。示例中的 Office 文件是交付样稿，不是各宿主实测认证；不同客户端的自动发现也需实测。

</details>

<a id="english"></a>
## In English

**Scientific Communication** is an independent Codex skill for scientific writing, figure planning and responses to reviewers. The worked examples show when to narrow a claim, keep a paired figure, or separate a measurement from its explanation. The documents are editable where indicated; none contains a user manuscript.

[Browse three annotated cases and their sources](docs/examples/README.md) · [Usage and command-line tools](docs/usage.md)
