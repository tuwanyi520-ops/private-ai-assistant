from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import DirectoryLoader,PyPDFLoader
import os
from dotenv import load_dotenv

load_dotenv()

# 1. 向量模型
embeddings = OpenAIEmbeddings(
    api_key=os.getenv("ZHIPU_API_KEY"), 
    base_url="https://open.bigmodel.cn/api/paas/v4/",
    model="embedding-2",
    # 💡 核心补丁：关闭对本地 token 长度的自动检查，直接发送纯文本
    check_embedding_ctx_length=False, 
    # 💡 核心补丁：限制每次请求最多传 10 个文本块，防止一次发太多超出智谱的数组长度限制
    chunk_size=10 
)

print(" [系统日志] 正在读取 PDF 文件...")
# 2. 核心：使用 PyPDFLoader 读取 PDF
loader = PyPDFLoader("广州简效智能科技有限公司-公司简介-v3.pdf")
# load() 会返回一个文档对象列表，里面包含了每一页的内容和页码
docs = loader.load() 

print(f" [系统日志] 成功读取了 {len(docs)} 页内容，正在切分文本...")
# 3. 切分文本（注意：我们现在传入的是 docs 对象，而不是纯文本，这样页码不会丢）
text_splitter = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=100)
splits = text_splitter.split_documents(docs)

print(f" [系统日志] 正在把 {len(splits)} 个文本块存入 Chroma 数据库...")
# 4. 存入 Chroma（直接存 Document 对象，它会自动把页码当成 metadata 一起存进去）
vectorstore = Chroma.from_documents(
    documents=splits,
    embedding=embeddings,
    persist_directory="./chroma_db" 
)

print("✅ PDF 建库完成！你的真实文档已经存入数据库。")