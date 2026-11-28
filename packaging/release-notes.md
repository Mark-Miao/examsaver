Examsaver 是一个本地优先的 AI 学习助手：使用自己的 OpenAI 兼容 API Key，把会话、图片缓存、自测和复习记录保存在本机。

### 本次构建

- 全平台应用图标、桌面快捷方式、侧边栏 Logo 和浏览器 favicon 更新为“书签猫头鹰”线条标志
- 对话中的 AI 头像仍保留橙色圆点
- 输入框支持从剪贴板粘贴多张图片或文件

### 主要功能

- 流式长对话与本地会话管理
- 许可清晰的教育图片检索、化学结构图与本地 SVG 图示
- 学习模式回答末尾自动附随堂小测：以单选题为主，交卷后自动判分
- 错题自动交给 AI 讲解；纯选择题全对时结果带入下一次对话
- FSRS 复习计划、拖拽上传、PDF/DOCX 文本提取
- 长图 / A4 PDF 聊天记录导出
- 可选的 SearXNG 网页搜索
- 浅色 / 深色主题

### 安装包

- Windows x64：Inno Setup 安装包
- macOS：DMG（架构跟随构建 runner）
- Linux x86_64：AppImage、Debian 包、便携 tar.gz

安装包尚未做 Windows 代码签名和 Apple 公证。Windows 可能提示 SmartScreen，macOS 可能提示 Gatekeeper。

### 数据与隐私

API Key 只保存在本机：优先使用系统钥匙串，否则使用 Fernet 加密文件。会话和上传文件保存在用户数据目录，没有遥测，也不会上传到 Examsaver 服务器。

### 许可证

AGPL-3.0-only。第三方许可信息见仓库中的 `THIRD_PARTY_NOTICES.md`。

校验和见附件 `SHA256SUMS.txt`。
