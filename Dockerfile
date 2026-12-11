# 1. 指定使用 Python 3.11（稳定兼容版）
FROM python:3.11-slim

# 2. 安装 pydub 依赖的底层多媒体库 ffmpeg
RUN apt-get update && apt-get install -y ffmpeg

# 3. 设置工作目录
WORKDIR /app

# 4. 复制依赖文件并安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 5. 复制项目所有文件
COPY . .

# 6. 暴露端口
EXPOSE 7860

# 7. 启动命令
CMD ["python", "nice_ui_agent.py"]