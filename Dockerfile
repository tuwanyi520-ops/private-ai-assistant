FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# .dockerignore 已排除 .env / chroma_db 等敏感与本地文件，
# 构建上下文仅包含代码与静态资源
COPY . .

# 知识库不入镜像：运行时通过卷挂载到 /app/chroma_db，
# 或在容器内放好 PDF 后执行 python build_db.py 重建
VOLUME ["/app/chroma_db"]

EXPOSE 7860

# 运行前必须通过环境变量注入（勿写入镜像）：
#   -e DEEPSEEK_API_KEY=sk-xxx
#   -e ZHIPU_API_KEY=xxx
#   -e TAVILY_API_KEY=tvly-xxx
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "7860"]