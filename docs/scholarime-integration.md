# Scholarime 工具集成说明

本文件记录 `scholarime/`（同目录下的独立项目）与本项目的关系，以及已经完成的 AGPL 重许可和后续边界。

## 当前状态（v1.0）

已完成：

- 经版权人确认，把 Scholarime 的以下原创模块重新许可为 **AGPL-3.0-only**，复制到 `examsaver/scholar_tools/`：
  - `symbolic_derive.py`（SymPy 推导、等价检查、Lean/Coq 验证）
  - `scholarly_chart.py`（柱/线/饼/散点、CJK 字体、学术配色）
- 增加安全适配层 `examsaver/scholar_tools/service.py`：子进程超时、输入大小限制、CSV 选项归一化。
- 增加后端接口：
  - `POST /api/tools/symbolic`：运行 recipe，或检查两个表达式是否等价。
  - `POST /api/tools/chart`：从 CSV 生成本地 PNG 图表，写入本地图片资产。
- 增加前端“本地工具”面板：符号验算、数据图表。
- 来源和重许可记录见 `examsaver/scholar_tools/PROVENANCE.md`。
- `THIRD_PARTY_NOTICES.md` 记录依赖和来源。

原项目 `scholarime/` 仍保持 **CC BY-NC-SA 4.0**，被 `.gitignore` 排除。`examsaver/scholar_tools/` 是独立维护的 AGPL 副本，不要反过来把 AGPL 代码导入 NC 项目。

## 未复制的内容

以下 Scholarime 材料**没有**复制：

- `scholarly_screening.py` + `vendor/academic_research_skills/`：CC BY-NC 4.0
- `references/less-ai-tone/`：CC BY-NC 4.0
- `assets/citation-styles/`：CC BY-SA 3.0
- `vendor/nature_skills/`：Apache-2.0，当前两个模块不需要
- `vendor/citeverify/`：MIT，当前两个模块不需要
- `academic_search.py` / `scholarly_verify.py` / `scholarly_data.py` / `scholarly_stats.py` / `scholarly_manuscript.py`：暂未搬入，后续按需处理

## 集成注意

- `symbolic_derive.compute` 的 `differentiate` 步骤会返回 `equivalent: false`，这是正常的：求导本来就不保持表达式等价。检查学生步骤是否等价应使用 `check_equals`。
- `scholarly_chart.py` 只支持 `bar/line/pie/scatter`；函数图、几何图、受力图、电路图和分子结构需要新写 SVG 渲染器。
- 图表生成是同步 Pillow 调用，接口里用线程池执行，避免阻塞事件循环。
- 符号验算和图表接口不经过模型，不消耗 token。
