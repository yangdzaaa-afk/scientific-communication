# scientific-communication｜科研表达设计与审查

**Independent Codex Skill.** 科研表达规划、图文证据对齐、科学语言修订、论文/汇报/网页的读者体验审查。它不依赖某一个绘图引擎或文件编辑工具，也不会把科研作品统一变成某种 AI 风格。另一个绘图、Word、Origin Skill 可按需接收它的设计交付清单，二者源码和运行独立。

## Development status

Initial working implementation; the structured record checker and deterministic regression tests are in place. Independent forward task evaluation is ongoing. No claim of a human reading study, arbitrary semantic extraction, native Office editability, or journal compliance certification.

- `scientific-communication/SKILL.md`: the discoverable skill entrypoint. Copy the complete skill directory (including references/scripts) into the intended Codex skills location when you decide to install it.
- `scientific-communication/references/`: conditional guidance and documented research basis; do not load all references for routine tasks.
- `scientific-communication/scripts/check_communication.py`: optional dependency-free explicit plan/claim comparison CLI. It checks record structure and differences, not correctness of arbitrary manuscripts or data.
- `tests/`: automated contract tests and self-contained synthetic forward-task inputs. Raw local research collection and third-party code are deliberately excluded from this repository.

```sh
python -m unittest discover -s tests -v
python scientific-communication/scripts/check_communication.py --help
```

The skill supports only explicitly authorized review/design/editing scopes. It does not attempt to evade AI detection, change scientific claims without supporting evidence, or replace the user's preferred plotting or editing workflow.
