<p align="center">
  <img src="branding/logo-mark.svg" width="84" alt="Examsaver logo">
</p>

# Examsaver

面向高中生和大学生的本地优先 AI 学习助手。用你自己的模型 API Key，会话、图片缓存和学习记录都保存在本机。

> 当前是 **v3.0 可运行版本**：在 v2.0 的长对话记忆、视觉读图、错题本和跨平台安装包之上，新增学习模式讲解详细度（详细 / 中等 / 粗略），以及大范围学习请求的课程拆分：AI 会先给出覆盖全部知识点的课程路线图，再按详细度一课、一章或一单元地讲，避免一次塞满或静默漏点。

## 已实现

- **本地 WebUI**：FastAPI + React，浏览器访问 `127.0.0.1`，跨 Windows/macOS/Linux。
- **浅色 / 深色主题**：顶部太阳/月亮按钮切换，首次跟随系统偏好并记住选择；暖象牙、陶土色和衬线标题的 Claude 风格界面。
- **自带模型 Key**：支持任意 OpenAI 兼容接口，默认 DeepSeek `https://api.deepseek.com/v1`。
- **流式回答**：SSE 流式输出，支持 Markdown、LaTeX/KaTeX、代码块。
- **会话管理**：本地 SQLite 保存，自动标题，支持恢复、重命名、软删除。
- **长对话上下文与长期记忆**：每次请求默认带入最近约 4.8 万字符的对话，历史消息仍完整保存在本地；超过一定长度后自动生成滚动摘要，并按当前问题检索较早的相关片段，一起注入模型。可在设置中把上下文预算调到 4000–200000 字符，适配长上下文模型或本地小模型。
- **视觉读图（可选）**：在设置中填写视觉模型后，粘贴或上传的题目截图会先转写成文字、公式和图表信息，再交给主模型讲解；未配置时仍可使用文字提取和可选 OCR。
- **停止、重新生成与编辑上一条**：生成过程中可以立即停止；回答完成后可重新生成，或把上一条提问取回输入框修改后重发，不需要另起会话。
- **会话与消息搜索**：侧栏搜索框按标题和消息内容检索本地会话，并显示命中片段。
- **错题本**：自动汇总最近一次自测中的错题，按知识点筛选，可一键再测或回到原对话；支持导出 Markdown。
- **复习提醒**：到期知识点会在顶栏提示，可开启浏览器通知；侧栏“复习计划”集中查看。
- **备份与恢复**：在设置中下载包含会话、自测、上传文件和图片缓存的 ZIP 备份，也可以恢复备份；API Key 不会进入备份，也不会被恢复覆盖。
- **首次启动引导**：没有配置模型时自动打开引导，提供 DeepSeek 和本地 Ollama 预设，可先测试连接再保存。
- **自动配图**：根据问题自动检索并插入最多 3–4 张许可清晰的图片；图片卡片显示来源、作者、许可和原始链接。
- **化学结构**：优先使用 PubChem（二维结构式 + 3D 构象）和 NCI CACTUS（二维结构式），支持中文常用名映射。
- **其他图源**：Wikimedia Commons、Openverse（无需 Key，但中国大陆可能无法直连）；Pexels、Unsplash、Pixabay（在设置中填自己的 Key）。
- **只使用许可清晰来源**：CC0 / Public Domain / CC BY / CC BY-SA / Pexels License / Unsplash License / Pixabay Content License；PubChem 和 NCI CACTUS 为公开数据/图像来源，不接入全网无许可图片搜索。
- **学习模式**：按“目标 → 概念 → 图示 → 例题 → 易错点 → 小结 → 自测题”组织回答。
- **讲解详细度**：学习模式输入框旁可选择详细、中等、粗略。详细按一小节/概念簇精讲（1-3 个知识点），中等按章/节讲解（3-6 个知识点），粗略按单元/大章搭框架（5-8 个知识点）。选择会记住，并随每次请求发送给模型。
- **课程拆分**：当学生要求学完一本书、一个单元、一章，或知识点太多一次讲不完时，AI 先给出覆盖全部单元、章节和知识点的“课程路线图”，然后按当前详细度只讲当前一课/章/单元；结尾列出覆盖检查与下一项，回复“继续”即可推进。暂时略讲的内容会明确标注“待补”，不会静默遗漏。
- **辅导模式**：服务端先独立解题并保存答案/提示阶梯，辅导模型只拿到当前提示；会检测并拦截最终答案泄露，学生请求后才允许看完整解答。
- **随堂小测试卷**：学习模式回答结束后，自动在对话末尾生成一份以单选题为主的小测（最多 1 道简答）；在试卷内作答后交卷，客观题自动判分，简答题交给 AI 按评分要点批改。有错题时自动把批改结果交给 AI，并在对话中流式讲解错题；只有选择题且全对时，结果暂存并自动带入下一次对话。
- **复习排期**：自测后按 FSRS 安排下次复习，侧栏“复习计划”显示到期知识点。
- **聊天记录导出**：可选择全部或部分消息，在浏览器本地导出长图 PNG 或 A4 多页 PDF，包含图片、来源和许可信息。
- **拖拽 / 粘贴文件上传**：支持图片、PDF、DOCX、TXT、Markdown、CSV、JSON 和常见代码文件；可直接从剪贴板粘贴截图或多个文件。PDF/DOCX/文本会提取文字送入模型；图片会保存并显示，安装 Tesseract 及 `chi_sim`/`eng` 语言包后还会尝试 OCR。
- **可配置端口**：默认 `5000`，可在设置中修改，下次启动生效；被占用时自动顺延。
- **本地工具**：右上角“工具”面板支持 SymPy 符号验算、函数图、几何图、受力图、串联电路、分子结构 SVG 和 CSV 数据图表；不经过模型，不消耗 token。
- **网页搜索**：可接自建 SearXNG（开启 JSON 输出），回答会注入搜索结果并附参考来源；不配置时只用模型知识。
- **基础安全策略**：拒绝危险化学品合成、暴力、色情、自伤等内容的可操作请求；自伤话题给出支持性回应。
- **演示模式**：没有 API Key 时可用 `EXAMSAVER_MOCK_LLM=1` 体验界面和图片检索。

## 还没做

- 云端同步与多用户
- 自动更新与正式代码签名/公证
- 移动端原生应用

## 快速开始

需要 Python 3.12+、Node.js 20+、pnpm。

```bash
python3 -m venv .venv
.venv/bin/pip install -e .

cd web
pnpm install
# 如果 pnpm 提示 esbuild 构建脚本被忽略：
# pnpm approve-builds --all
pnpm build
cd ..

.venv/bin/python -m examsaver
```

浏览器会自动打开 `http://127.0.0.1:5000`。端口可以在设置里修改，下次启动生效；如果被占用，会自动顺延。

开发模式：

```bash
# 终端 1：后端，固定 5000 供 Vite 代理
.venv/bin/python -m examsaver --no-browser --port 5000 --reload

# 终端 2：前端
cd web && pnpm dev
```

## 配置模型

打开右上角“设置”：

- Base URL：`https://api.deepseek.com/v1`
- 模型：`deepseek-chat`
- API Key：你自己的 Key

也可以接其他 OpenAI 兼容服务（SiliconFlow、OpenRouter、Ollama 等），填入对应的 Base URL、模型名和 Key。Base URL 是 `localhost` / `127.0.0.1` 的本地模型可以留空 Key。

**网页搜索**：在设置里启用并填写自建 SearXNG 地址；SearXNG 需要开启 JSON 输出。不配置时只使用模型知识。回答会附参考来源链接。

**密钥存储**：优先使用系统钥匙串（macOS Keychain、Windows Credential Locker、Linux Secret Service）。钥匙串不可用时，自动回退到 `data/secrets.enc`：Fernet 加密，密钥文件 `data/.secrets.key` 权限 0600。API Key 不再写入 SQLite。可用 `EXAMSAVER_SECRET_BACKEND=file` 强制使用加密文件模式。

## 图片源

| 来源 | Key | 内容 | 备注 |
|---|---|---|---|
| PubChem | 不需要 | 化学二维结构、3D 构象 | 本项目的化学结构主图源 |
| NCI CACTUS | 不需要 | 化学二维结构 | 另一套结构渲染，补充 PubChem |
| Wikimedia Commons | 不需要 | 教育图、照片、示意图 | 中国大陆可能无法直连 |
| Openverse | 不需要 | CC 图片聚合 | 中国大陆可能无法直连 |
| Pexels | 需要 | 照片 | 在设置中填写 |
| Unsplash | 需要 | 照片 | 在设置中填写 |
| Pixabay | 需要 | 照片/插画 | 在设置中填写 |

图片在运行时下载到 `data/assets/`，不打包进安装包；卡片始终显示来源、作者和许可。只接受许可清晰的来源，不用“来源未知”的网图。许可信息来自图源元数据，正式使用前请以原始页面为准。

## 数据与隐私

- 数据目录：源码运行时为 `data/`；安装包运行时会使用用户数据目录（Windows `%APPDATA%\Examsaver`、macOS `~/Library/Application Support/Examsaver`、Linux `~/.local/share/examsaver`）。可通过 `EXAMSAVER_DATA_DIR` 覆盖。
- 会话、消息、图片元数据和非密钥设置都在本地 SQLite：`data/examsaver.sqlite3`。
- API Key 存在系统钥匙串；不可用时存在 `data/secrets.enc`（Fernet 加密，主密钥 0600）。
- 没有遥测，不上传到 Examsaver 服务器。
- 会离开本机的只有：你配置的模型 API 请求、图源检索请求、图片下载请求。
- 聊天记录导出完全在浏览器本地完成，不经过服务端。
- 上传文件保存在 `data/uploads/`；只有提取出的文字会进入模型上下文，图片当前不会发送给文字模型。

## 安全

当前安全层是基础版本：关键词/模式拦截 + 系统提示 + 图源 safe search。它不是完美的内容审核系统，不能替代学校、家长或平台的安全措施。遇到危险化学合成、暴力、色情、自伤等内容，系统会拒绝或转向安全支持。

## 许可证

本项目以 **AGPL-3.0-only** 发布，见 [LICENSE](LICENSE)。

`examsaver/scholar_tools/` 中的 `symbolic_derive.py` 和 `scholarly_chart.py` 来自 Scholarime，已经由版权人重新许可为 **AGPL-3.0-only**；来源和边界见 [examsaver/scholar_tools/PROVENANCE.md](examsaver/scholar_tools/PROVENANCE.md)。

目录下的 `scholarime/` 原项目仍使用 **CC BY-NC-SA 4.0**（禁止商业使用），**不属于本项目的 AGPL 代码**，已被 `.gitignore` 排除。未复制的 NC 模块（系统综述筛检、less-ai-tone 等）不在本项目中。依赖与第三方声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

## 开发与测试

```bash
# 后端单元测试（55 个）
.venv/bin/python -m unittest discover -s tests -v

# 前端类型检查
cd web && pnpm exec tsc --noEmit
```

## 安装包构建

GitHub Actions 工作流 `.github/workflows/build-installers.yml` 会构建：

- Windows x64：Inno Setup 安装包
- macOS：签名为 ad-hoc 的 DMG（架构跟随 runner）
- Linux x86_64：AppImage + 便携 tar.gz

在 GitHub 的 Actions 页面手动运行 **Build installers**，产物在对应 workflow run 的 Artifacts 中；推送 `v*` 标签时还会自动创建同名 GitHub Release 并附上各平台安装包与校验和。安装包目前未做 Windows 代码签名和 Apple 公证，首次运行可能触发 SmartScreen / Gatekeeper 提示。

本地构建 Linux 版本：

```bash
cd web && pnpm install && pnpm build && cd ..
.venv/bin/pip install -e ".[build]"
.venv/bin/python -m PyInstaller packaging/examsaver.spec --noconfirm --clean
VERSION=3.0.0 ARCH=x86_64 bash packaging/linux/build_appimage.sh
```

PyInstaller 不能从 Linux 交叉编译 Windows/macOS 版本，因此这两个平台由 CI 对应 runner 构建。

## 路线图

1. **学科工具增强**：物理单位/量纲校验、化学配平、更多几何/电路模板。
2. **后续 Scholarime 工具**：按需接入学术检索/引用核验、统计与数据清洗；继续排除 NC 模块。
3. **自动更新与正式签名**：代码签名、Apple 公证和增量更新。
4. **跨设备学习记录同步**：在保持本地优先的前提下提供可选的端到端加密同步。
