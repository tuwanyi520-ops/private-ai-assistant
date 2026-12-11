# 🤖 涂涂的私人 AI 助理 (RAG + LangGraph)

基于 LangChain、LangGraph、NiceGUI 和 Chroma 构建的全栈 AI 智能助理。

## ✨ 核心功能
- 📄 **本地 PDF 知识库检索 (RAG)**：精准解析文档，回答带页码溯源。
- 🌐 **联网搜索与工具路由**：基于 Tavily 的实时搜索，自主决定调用本地库还是联网。
- 💬 **多会话管理与持久化**：类似 ChatGPT 的侧边栏，聊天记录防丢失。
- 🎨 **现代流式 UI**：深色粉紫主题，支持流式打字机效果与代码一键复制。

## 🛠️ 如何运行 (Windows)
1. 复制 `.env.example` 为 `.env`，填入你自己的 API Key。
2. 将你的私人文档命名为 `test.pdf` 放入根目录，运行 `python build_db.py` 建立向量库。
3. 双击 `start.bat` 即可一键启动。
4. 浏览器访问 `http://localhost:8080`。

## 🧠 技术栈
Python / LangChain / LangGraph / NiceGUI / ChromaDB / DeepSeek / Tavily