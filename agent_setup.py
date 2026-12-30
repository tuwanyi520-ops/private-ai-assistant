import os
import logging
from dotenv import load_dotenv
import asyncio
import time

# 💡 开启日志打印：这样你就能在终端看到大模型改写了什么搜索词
logging.basicConfig(level=logging.INFO)
logging.getLogger("langchain.retrievers.multi_query").setLevel(logging.INFO)

from langchain.agents import create_agent
from langchain_deepseek import ChatDeepSeek
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma
from langchain_core.tools import tool
from pathlib import Path
from langchain_tavily import TavilySearch

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")
# 💡 使用新版迁移后的包路径
from langchain_classic.retrievers import (
    MultiQueryRetriever,
    ContextualCompressionRetriever,
)

# 🆕 引入本地重排器
from langchain_community.document_compressors import FlashrankRerank
from langchain_core.prompts import PromptTemplate

load_dotenv()

chat_model = ChatDeepSeek(
    model="deepseek-chat",
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    temperature=0,
)

embeddings = OpenAIEmbeddings(
    api_key=os.getenv("ZHIPU_API_KEY"),
    base_url="https://open.bigmodel.cn/api/paas/v4/",
    model="embedding-2",
    check_embedding_ctx_length=False,
    chunk_size=10,
    request_timeout=20,
    max_retries=1,
)

vectorstore = Chroma(
    persist_directory=BASE_DIR / "chroma_db", embedding_function=embeddings
)
base_retriever = vectorstore.as_retriever(search_kwargs={"k": 5})

# 自定义 Prompt 模板（原版的英文 Prompt 有时会让 DeepSeek 输出格式错乱）
QUERY_PROMPT = PromptTemplate(
    input_variables=["question"],
    template="""你是一个 AI 语言助手。你的任务是根据用户的初始问题，生成 3 个不同版本的搜索查询，以便在向量数据库中检索相关文档。
请提取核心关键词（如产品型号、专有名词等），每行生成一个查询，不要带任何序号或前缀。
用户初始问题：{question}
生成查询：""",
)

# 💡 查询改写与重排说明：
# MultiQuery 会额外调用一次大模型生成改写查询，并对每个查询分别调用 Embedding 接口；
# FlashRank 首次运行还需下载模型。对单个 PDF 的小知识库收益有限，默认关闭以减少延迟。
# 如需更高质量的召回，在 .env 中设置 USE_MULTI_QUERY=1、USE_RERANK=1 即可开启。
USE_MULTI_QUERY = os.getenv("USE_MULTI_QUERY", "0").strip() == "1"
USE_RERANK = os.getenv("USE_RERANK", "0").strip() == "1"

final_retriever = base_retriever

if USE_MULTI_QUERY:
    final_retriever = MultiQueryRetriever.from_llm(
        retriever=base_retriever,
        llm=chat_model,
        prompt=QUERY_PROMPT,
        include_original=True,
    )
    logging.info("RAG 已启用 MultiQuery 查询改写")

if USE_RERANK:
    # top_n=3 表示经过重排后，只把最相关的 3 个片段交给大模型
    compressor = FlashrankRerank(top_n=3)

    final_retriever = ContextualCompressionRetriever(
        base_compressor=compressor, base_retriever=final_retriever
    )

    logging.info("RAG 已启用 FlashRank 重排序")


# 注册最终检索器
# retriever_tool = create_retriever_tool(
#     final_retriever,
#     name="search_local_pdf",
#     description=(
#         "当需要回答有关广州简效智能科技有限公司的公司简介、"
#         "业务范围、产品服务、团队与资质等文档内容时，"
#         "必须调用此工具检索本地 PDF。"
#     ),
# )
@tool
async def search_local_pdf(query: str) -> str:
    """
    检索企业本地 PDF 知识库。

    用于查询公司的简介、业务范围、产品服务、
    团队信息、企业资质和客户案例等内容。
    """

    start_time = time.perf_counter()

    logging.info("[RAG] 开始检索本地知识库，query=%s", query)

    try:
        docs = await asyncio.wait_for(final_retriever.ainvoke(query), timeout=30)

    except asyncio.TimeoutError:
        logging.error("[RAG] 本地知识库检索超过 30 秒")
        return "[检索失败] 本地知识库查询超时，请稍后重试。"

    except Exception:
        logging.exception("[RAG] 本地知识库检索失败")
        return "[检索失败] 本地知识库暂时不可用，请稍后重试。"

    elapsed = time.perf_counter() - start_time

    logging.info("[RAG] 检索完成，命中 %s 个片段，耗时 %.2f 秒", len(docs), elapsed)

    if not docs:
        return "[未找到证据] 知识库中没有检索到相关资料，请明确告知用户资料不足。"

    results = []

    for index, doc in enumerate(docs, start=1):
        metadata = doc.metadata or {}

        source = (
            str(metadata.get("source", "未知文档"))
            .replace("\\", "/")
            .rsplit("/", 1)[-1]
        )

        page_label = metadata.get("page_label")

        if page_label is None:
            page = metadata.get("page")

            if page is not None:
                page_label = str(int(page) + 1)

        if page_label is None:
            page_label = "未知页码"

        results.append(f"""
[证据 {index}]
来源文件：{source}
PDF页码：第 {page_label} 页

正文内容：
{doc.page_content}
""")

    return "\n\n".join(results)


web_search_tool = TavilySearch(max_results=3)

SYSTEM_PROMPT = """
你是一个严谨、友好的私人助理。直接输出对用户有帮助的最终回答，不要输出内部思考过程。

【工具使用规则】
- 涉及广州简效智能科技有限公司的公司简介、业务范围、产品服务、团队或资质时，必须调用 search_local_pdf 检索本地知识库。
- 涉及天气、新闻、近期动态等实时信息时，调用联网搜索工具，不要凭训练知识猜测实时结果。
- 如果引用本地 PDF，必须在对应事实句末标注 [引用: 第X页]；没有页码依据时不得编造页码。

【Markdown 输出规则】
1. 使用标准 Markdown。段落之间空一行。
2. 标题必须单独成行，标题前后各空一行。标题保持简短，不要把正文写进标题。
3. 不得把标题标记（#）拼接在正文、列表项或表格行末尾。
4. 有序列表每项单独一行，格式为“1. 内容”；无序列表每项单独一行，格式为“- 内容”。
5. 需要表格时，必须输出完整的 GFM 表格。表头、分隔行和每条数据行分别独占一行。
6. 表格分隔行必须紧跟表头，中间不能有空行；表格前后与其他段落之间各空一行。
7. 同一张表格每行列数必须一致，不要在表格前添加列表符号，不要把表格嵌套在列表项中。
8. 不要用代码围栏包裹普通表格；只有用户要求代码或原样文本时才使用代码围栏。
9. 复杂内容优先使用标题和列表；只有适合横向比较时才使用表格。
10. 输出前检查 Markdown 结构，确保标题、列表、表格没有粘连。
- 当需要调用工具时，必须直接调用工具，不要在调用前输出任何过渡语、
  英文说明、状态描述或“我来帮你查询”等内容。
- 不要向用户展示工具调用前的中间文本。
- 只有收到工具结果后，才开始组织最终回答。
- 如果工具返回包含 [检索失败]，必须如实告知用户检索失败，
  不得使用模型自身知识编造企业资料。
- 如果工具返回包含 [未找到证据]，明确告知用户知识库没有足够依据。
"""

agent = create_agent(
    model=chat_model,
    tools=[search_local_pdf, web_search_tool],
    system_prompt=SYSTEM_PROMPT,
)

print(
    "✅ Agent 初始化完成（查询改写：{}，重排序：{}）。".format(
        "开启" if USE_MULTI_QUERY else "关闭", "开启" if USE_RERANK else "关闭"
    )
)
