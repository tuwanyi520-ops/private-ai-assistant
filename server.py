from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
import json
import asyncio
import logging
from pydantic import BaseModel
from typing import List
import os
from agent_setup import agent, chat_model
from langchain_core.messages import HumanMessage, AIMessage, trim_messages
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

app = FastAPI()

# 本地调试保留，云端同源时其实用不到
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: Literal["user", "ai"]

    content: str = Field(min_length=1, max_length=12000)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("消息内容不能为空")

        return value


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def validate_last_message(self):
        if self.messages[-1].role != "user":
            raise ValueError("最后一条消息必须是用户消息")

        return self


@app.post("/api/chat")
async def chat_endpoint(request: Request, body: ChatRequest):

    async def event_generator():
        try:
            raw_messages = []
            for m in body.messages:
                if m["role"] == "user":
                    raw_messages.append(HumanMessage(content=m["content"]))
                else:
                    raw_messages.append(AIMessage(content=m["content"]))

            # 暂时使用完整历史消息，先排除原先 max_tokens=100 过小的问题。
            logging.info("收到聊天请求，消息数：%s", len(raw_messages))

            from langchain_core.messages.utils import count_tokens_approximately

            trimmed_messages = trim_messages(
                raw_messages,
                max_tokens=4000,
                strategy="last",
                token_counter=count_tokens_approximately,
                start_on="human",
                include_system=True,
            )
            TOOL_STATUS_MAP = {
                "search_local_pdf": "正在检索公司资料…",
                "tavily_search_results_json": "正在联网搜索…",
            }
            config = {"recursion_limit": int(os.getenv("AGENT_RECURSION_LIMIT", "8"))}
            # ③ 把裁剪后的消息传给 Agent（把原来的 raw_messages 换成 trimmed_messages）
            async for event in agent.astream_events(
                {"messages": trimmed_messages},
                version="v2",
                config=config,
            ):
                if await request.is_disconnected():
                    logging.info("客户端已断开，停止生成")
                    break
                event_name = event.get("event")
                logging.info("Agent 事件：%s | %s", event_name, event.get("name"))
                tool_name = event.get("name", "")

                if event_name == "on_tool_start":
                    status = TOOL_STATUS_MAP.get(
                        tool_name, f"正在调用工具：{tool_name}…"
                    )
                    yield f"data: {json.dumps({'status': status}, ensure_ascii=False)}\n\n"
                    continue

                if event_name == "on_tool_end":
                    yield f"data: {json.dumps({'status': '资料已拿到，正在整理回答…'}, ensure_ascii=False)}\n\n"
                    continue

                if event_name == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    content = chunk.content
                    if isinstance(content, str) and content:
                        yield f"data: {json.dumps({'content': content}, ensure_ascii=False)}\n\n"
                if event_name == "on_tool_error":
                    yield format_sse(
                        {"status": f"工具 {tool_name} 执行失败，正在处理..."}
                    )
                    continue

            yield "data: [DONE]\n\n"

        except asyncio.CancelledError:
            # 浏览器刷新、关闭页面或点击停止时，允许取消信号向上抛出。
            logging.info("客户端断开连接，Agent 流程收到取消信号")
            raise
        except asyncio.CancelledError:
            logging.info("Agent 流程被客户端取消")
            raise

        except Exception:
            logging.exception("Agent 执行失败")

        yield format_sse(
            {"error": "服务暂时出现异常，请稍后重试", "code": "AGENT_EXECUTION_FAILED"}
        )

    yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def format_sse(data):
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/")
async def index():
    return FileResponse("index_vue.html")
