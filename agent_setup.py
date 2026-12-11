import os
from dotenv import load_dotenv
from langchain_deepseek import ChatDeepSeek
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.tools import create_retriever_tool
from langchain_tavily import TavilySearch

# 💡 引入 LangGraph 的核心模块
from langchain.agents import create_agent

load_dotenv()

# 1. 初始化模型
chat_model = ChatDeepSeek(
    model="deepseek-chat", 
    api_key=os.getenv("DEEPSEEK_API_KEY")
)

# 2. 初始化向量模型
embeddings = OpenAIEmbeddings(
    api_key=os.getenv("ZHIPU_API_KEY"), 
    base_url="https://open.bigmodel.cn/api/paas/v4/",
    model="embedding-2",
    check_embedding_ctx_length=False, 
    chunk_size=10 
)

# 3. 连接本地 PDF 数据库
vectorstore = Chroma(persist_directory="./chroma_db", embedding_function=embeddings)
retriever = vectorstore.as_retriever(search_kwargs={"k": 3})
retriever_tool = create_retriever_tool(
    retriever, 
    name="search_local_pdf",
    description="当你需要回答关于 ADA 水族造景、W300、水草、鱼缸尺寸等专业文档内容时，必须使用此工具检索本地 PDF。"
)

# 4. 联网搜索工具
web_search_tool = TavilySearch(max_results=3)

# 5. 组装工具列表
tools = [retriever_tool, web_search_tool]

# 6. System Prompt
system_prompt = (
    "你是一个严谨、高效的私人助理。你拥有两个工具：\n"
    "1. search_local_pdf：查本地 ADA 水族造景等专业文档。\n"
    "2. tavily_search_results_json：联网搜索实时信息。\n\n"
    "【最高指令】\n"
    "1. 除非用户明确询问 ADA 水族、造景、鱼缸相关的问题，否则严禁主动提及水草、鱼缸等任何衍生话题。\n"
    "2. 回答必须直切主题，禁止说多余的废话。\n"
    "3. 如果引用了本地 PDF，必须在句末标明 [引用: 第X页]。"
)

# 💡 核心魔法：使用 LangGraph 的 create_agent
# 它会在底层为你生成一个标准的 StateGraph（状态图）
agent = create_agent(chat_model, tools, system_prompt=system_prompt)