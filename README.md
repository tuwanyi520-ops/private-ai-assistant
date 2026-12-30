# 🤖 涂涂的私人 AI 助理 (RAG + LangGraph)

基于 LangChain / LangGraph、NiceGUI 和 ChromaDB 构建的全栈 AI 智能助理。支持本地 PDF 知识库检索（RAG）、联网搜索、多会话管理，并拥有现代化的流式输出深色 UI。

## ✨ 核心功能

- 📄 本地 PDF RAG：Chroma 向量库 + MultiQuery 查询改写 + Flashrank 重排。
- 🌐 智能工具路由：基于大模型判断，自主决定使用本地知识库检索还是联网搜索，本地 PDF 检索 / Tavily 联网搜索。
- 💬 多会话持久化：类似 ChatGPT 的侧边栏，支持新建、切换、删除会话，聊天记录本地 JSON 持久化，。
- 🎨 现代流式 UI：纯白简约主题，支持打字机效果流式输出，代码块一键复制。
- 🛡️ 异步防冲突：底层引入状态锁，防止流式输出时多会话切换导致的 UI 串台与重复渲染。

## 🛠️ 技术栈

- **大模型编排**：LangChain / LangGraph
- **LLM & 向量模型**：DeepSeek (Chat) + 智谱 (Embedding)
- **向量数据库**：ChromaDB
- **前端 UI**：Vue 3 CDN、Marked.js、Tailwind CSS
- **后端**：FastAPI、Uvicorn
- **联网搜索**：Tavily Search API

---

## 🚀 快速开始

### 1. 环境准备

确保你的电脑上已安装 **Python 3.10 或更高版本**。
将项目克隆到本地后，打开终端（如 Windows 的 CMD、PowerShell 或 VSCode 终端），进入项目根目录。

### 2. 创建并激活虚拟环境

Windows 系统：
python -m venv .venv
.\.venv\Scripts\activate

Mac/Linux 系统：
python3 -m venv .venv
source .venv/bin/activate

### 3. 安装依赖

pip install -r requirements.txt

如果下载速度慢，建议使用国内清华镜像源加速：
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

### 4. 配置 API 密钥

1. 复制根目录下的 `.env.example` 文件，重命名为 `.env`。
2. 在 `.env` 文件中填入你申请的真实 API Key：
   DEEPSEEK_API_KEY=你的DeepSeek密钥
   ZHIPU_API_KEY=你的智谱密钥
   TAVILY_API_KEY=你的Tavily密钥

**如何免费申请这些 Key？**

- [DeepSeek 开放平台](https://platform.deepseek.com/) (注册即送额度，负责对话)
- [智谱 AI 开放平台](https://open.bigmodel.cn/) (注册送额度，负责文档向量化)
- [Tavily](https://tavily.com/) (每月 1000 次免费搜索额度，负责联网)

### 5. 构建本地知识库 (必须步骤)

将你想让 AI 学习的 PDF 文件重命名为 `test.pdf`，放在项目根目录下。
运行建库脚本（这会将 PDF 切分、向量化并存入本地 `chroma_db` 文件夹）：
python build_db.py

等待终端输出 `✅ PDF 建库完成！` 即可进行下一步。

### 6. 启动应用

**方式一：Windows 一键启动（推荐）**

双击项目根目录下的 `start.bat`，脚本会优先使用项目虚拟环境 `.venv` 中的 Python 启动 FastAPI 服务；如果虚拟环境不存在，则自动使用系统 Python。

**方式二：命令行启动**

在项目根目录打开终端，执行：

```bash
python -m uvicorn server:app --reload --port 8000
```

启动成功后，打开浏览器访问：

http://127.0.0.1:8000

**前端访问说明：**

前端页面基于 Vue 3 构建，采用 HTML 文件形式实现，由 FastAPI 提供静态页面访问。访问根路由 `/` 时，后端会自动返回 `index_vue.html`，前端通过 `/api/chat` 与后端进行接口通信。

因此，**无需单独启动前端服务，也不要直接通过浏览器打开 HTML 文件**，启动后端服务即可访问完整应用。

注意：开发模式下使用 `--reload` 可以在 Python 后端代码修改后自动重启服务。

---

## 📂 项目结构

.
├── .env.example # 环境变量模板
├── agent_setup.py # Agent 核心配置（模型、工具、LangGraph 编排）
├── build_db.py # PDF 解析与向量数据库构建脚本
├── nice_ui_agent.py # NiceGUI 前端界面与交互逻辑
├── requirements.txt # 项目依赖清单
├── start.bat # Windows 一键启动脚本
├── test.pdf # 测试用的 PDF 文件（请替换为你自己的资料）
└── chroma_db/ # 自动生成的本地向量数据库文件夹

## ⚠️ 常见问题与注意事项

1. **路径问题**：请确保项目所在的文件夹路径不包含中文和空格，否则可能导致底层环境报错。
2. **网络问题**：由于需要调用外部 API，请确保你的网络可以正常访问这些接口。
3. **隐私安全**：请妥善保管你的 `.env` 文件，切勿将其上传至 GitHub。本项目已在 `.gitignore` 中屏蔽该文件。
4. **VSCode 报错**：如果在 VSCode 中预览本文件提示路径错误，请尝试关闭其他 Markdown 预览插件，或直接推送到 GitHub 网页查看。
