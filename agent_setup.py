import os
import logging
from dotenv import load_dotenv

# 💡 开启日志打印：这样你就能在终端看到大模型改写了什么搜索词
logging.basicConfig(level=logging.INFO)
logging.getLogger("langchain.retrievers.multi_query").setLevel(logging.INFO)

from langchain.agents import create_agent
from langchain_deepseek import ChatDeepSeek
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.tools import create_retriever_tool
from langchain_tavily import TavilySearch

# 💡 使用新版迁移后的包路径
from langchain_classic.retrievers import MultiQueryRetriever,ContextualCompressionRetriever
# 🆕 引入本地重排器
from langchain_community.document_compressors import FlashrankRerank
from langchain_core.prompts import PromptTemplate

load_dotenv()

chat_model = ChatDeepSeek(
    model="deepseek-chat", 
    api_key=os.getenv("DEEPSEEK_API_KEY")
)

embeddings = OpenAIEmbeddings(
    api_key=os.getenv("ZHIPU_API_KEY"), 
    base_url="https://open.bigmodel.cn/api/paas/v4/",
    model="embedding-2",
    check_embedding_ctx_length=False, 
    chunk_size=10 
)

vectorstore = Chroma(persist_directory="./chroma_db", embedding_function=embeddings)
base_retriever = vectorstore.as_retriever(search_kwargs={"k": 5})

# 自定义 Prompt 模板（原版的英文 Prompt 有时会让 DeepSeek 输出格式错乱）
QUERY_PROMPT = PromptTemplate(
    input_variables=["question"],
    template="""你是一个 AI 语言助手。你的任务是根据用户的初始问题，生成 3 个不同版本的搜索查询，以便在向量数据库中检索相关文档。
请提取核心关键词（如产品型号、专有名词等），每行生成一个查询，不要带任何序号或前缀。
用户初始问题：{question}
生成查询："""
)

multi_query_retriever = MultiQueryRetriever.from_llm(
    retriever=base_retriever,
    llm=chat_model,
    prompt=QUERY_PROMPT
)

# 💡 核心魔法 2：Rerank 重排序
# top_n=2 表示经过重排后，只把最最最相关的 2 个片段交给大模型
compressor = FlashrankRerank(top_n=3)

# 用 ContextualCompressionRetriever 把“多路查询”和“重排”缝合起来
compression_retriever = ContextualCompressionRetriever(
    base_compressor=compressor, 
    base_retriever=multi_query_retriever
)

# 💡 注意：这里把原来的 multi_query_retriever 换成 compression_retriever
retriever_tool = create_retriever_tool(
    compression_retriever,  
    name="search_local_pdf",
    description="当你需要回答关于广州简效智能科技有限公司的公司简介、业务范围、产品服务、团队与资质等公司文档内容时，必须使用此工具检索本地 PDF。"
)
web_search_tool = TavilySearch(max_results=3)

agent = create_agent(
    model=chat_model, 
    tools=[retriever_tool, web_search_tool],
    system_prompt=(
    "你是一个严谨、幽默的私人助理。\n"
    "【最高指令】：直接输出最终回答！严禁输出任何内部思考过程、检索词或英文重写句子！\n"
    "【排版要求】：\n"
    "1. 使用标准 Markdown，段落之间必须空行。\n"
    "2. 讲故事、长文必须正常分段，不要挤成一大段。\n"
    "3. 标题只写短标题（不超过 15 字），严禁把整段正文写进 # 标题。\n"
    "4. 禁止把整篇回答整体加粗。\n"
    "如果引用了本地 PDF，必须在句末标明 [引用: 第X页]。"
)
)

print("✅ Agent 初始化完成，已启用 Query 改写。")