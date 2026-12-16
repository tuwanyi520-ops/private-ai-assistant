from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
import json
import asyncio
import logging
from pydantic import BaseModel
from typing import List

from agent_setup import agent, chat_model
from langchain_core.messages import HumanMessage, AIMessage, trim_messages

app = FastAPI()

# 本地调试保留，云端同源时其实用不到
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    messages: List[dict]

@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):

    async def event_generator():
        try:
            raw_messages = []
            for m in request.messages:
                if m["role"] == "user":
                    raw_messages.append(HumanMessage(content=m["content"]))
                else:
                    raw_messages.append(AIMessage(content=m["content"]))

            # 暂时使用完整历史消息，先排除原先 max_tokens=100 过小的问题。
            logging.info("收到聊天请求，消息数：%s", len(raw_messages))

            async for event in agent.astream_events(
                {"messages": raw_messages},
                version="v2"
            ):
                event_name = event.get("event")
                logging.info("Agent 事件：%s | %s", event_name, event.get("name"))

                if event_name == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    content = chunk.content
                    if isinstance(content, str) and content:
                        yield f"data: {json.dumps({'content': content}, ensure_ascii=False)}\\n\\n"

            yield "data: [DONE]\\n\\n"

        except asyncio.CancelledError:
            # 浏览器刷新、关闭页面或点击停止时，允许取消信号向上抛出。
            logging.info("客户端断开连接，Agent 流程收到取消信号")
            raise
        except Exception as e:
            logging.exception("Agent 执行失败")
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\\n\\n"
            yield "data: [DONE]\\n\\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

@app.get("/")
async def index():
    return FileResponse("index_vue.html")