import os
import hashlib
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.document_loaders import PyPDFLoader

BASE_DIR = Path(__file__).resolve().parent
PDF_PATH = BASE_DIR / "广州简效智能科技有限公司-公司简介-v3.pdf"
CHROMA_DIR = BASE_DIR / "chroma_db"

load_dotenv(BASE_DIR / ".env")


def get_embeddings():
    api_key = os.getenv("ZHIPU_API_KEY")

    if not api_key:
        raise RuntimeError("缺少 ZHIPU_API_KEY")

    return OpenAIEmbeddings(
        api_key=api_key,
        base_url="https://open.bigmodel.cn/api/paas/v4/",
        model="embedding-2",
        check_embedding_ctx_length=False,
        chunk_size=10,
    )


def generate_document_id(doc):
    metadata = doc.metadata or {}

    source = metadata.get("source", "")
    page = metadata.get("page", 0)
    start_index = metadata.get("start_index", 0)

    content = f"{source}|{page}|{start_index}|{doc.page_content}"

    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def main():
    if not PDF_PATH.exists():
        raise FileNotFoundError(f"找不到 PDF 文件：{PDF_PATH}")

    embeddings = get_embeddings()

    print("正在读取 PDF...")

    loader = PyPDFLoader(str(PDF_PATH))
    docs = loader.load()

    if not docs:
        raise RuntimeError("PDF 没有解析出有效内容")

    for doc in docs:
        metadata = doc.metadata or {}

        page = int(metadata.get("page", 0))

        metadata["source"] = PDF_PATH.name
        metadata["page_label"] = str(metadata.get("page_label") or page + 1)

        doc.metadata = metadata

    print(f"读取完成，共 {len(docs)} 页")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000, chunk_overlap=100, add_start_index=True
    )

    splits = splitter.split_documents(docs)

    if not splits:
        raise RuntimeError("文本切分结果为空")

    print(f"共切分为 {len(splits)} 个文本块")

    vectorstore = Chroma(
        persist_directory=str(CHROMA_DIR), embedding_function=embeddings
    )

    # 查询当前 PDF 已经存在的记录
    existing = vectorstore.get(where={"source": PDF_PATH.name}, include=["metadatas"])

    old_ids = set(existing.get("ids", []))

    # 为每个新文本块生成稳定 ID
    new_ids = [generate_document_id(doc) for doc in splits]

    new_id_set = set(new_ids)

    # 只添加数据库中尚不存在的记录
    pending_docs = []
    pending_ids = []

    for doc, doc_id in zip(splits, new_ids):
        if doc_id not in old_ids:
            pending_docs.append(doc)
            pending_ids.append(doc_id)

    if pending_docs:
        vectorstore.add_documents(documents=pending_docs, ids=pending_ids)

    # 删除已经失效的旧片段
    stale_ids = old_ids - new_id_set

    if stale_ids:
        vectorstore.delete(ids=list(stale_ids))

    print("PDF 建库完成！")
    print(f"本次有效文本块：{len(splits)}")
    print(f"新增文本块：{len(pending_docs)}")
    print(f"删除旧文本块：{len(stale_ids)}")


if __name__ == "__main__":
    main()
