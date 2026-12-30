from contextlib import suppress
import asyncio
import json
import logging
import os
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator
from typing import Literal

from agent_setup import agent
from langchain_core.messages import AIMessage, HumanMessage, trim_messages
from langchain_core.messages.utils import count_tokens_approximately

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    force=True,
)

app = FastAPI()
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
    logging.info("[CHAT] 收到 /api/chat 请求，消息数=%s", len(body.messages))

    async def event_generator():
        next_event_task = None
        event_iterator = None
        content_buffer = ""
        stream_event_count = 0
        stream_char_count = 0
        first_text_at = None
        model_started_at = {}
        tool_started_at = {}
        started_at = time.monotonic()
        last_event_at = started_at
        last_heartbeat_at = started_at
        last_content_flush_at = started_at

        heartbeat_seconds = 15
        flush_interval = 0.05  # 最多约 50ms 刷新一次，避免每个 Token 单独触发前端渲染。
        flush_chars = 48       # 累积到一定字符数时立即推送，兼顾实时性。
        idle_timeout = max(30, int(os.getenv("AGENT_IDLE_TIMEOUT", "180")))
        total_timeout = max(idle_timeout, int(os.getenv("AGENT_TOTAL_TIMEOUT", "300")))

        def extract_text(chunk):
            content = getattr(chunk, "content", "")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return "".join(
                    item.get("text", "")
                    for item in content
                    if isinstance(item, dict) and item.get("type") == "text"
                )
            return ""

        try:
            # 立即确认后端已接收请求，前端不必等模型首个 Token 才显示状态。
            yield format_sse({"status": "已收到请求，正在准备对话上下文…"})

            raw_messages = [
                HumanMessage(content=message.content)
                if message.role == "user"
                else AIMessage(content=message.content)
                for message in body.messages
            ]

            logging.info("[CHAT] 开始整理消息历史")
            trimmed_messages = trim_messages(
                raw_messages,
                max_tokens=4000,
                strategy="last",
                token_counter=count_tokens_approximately,
                start_on="human",
                include_system=True,
            )
            logging.info("[CHAT] 消息历史整理完成，准备启动 Agent")
            yield format_sse({"status": "上下文准备完成，正在请求 AI 模型…"})

            config = {
                "recursion_limit": int(os.getenv("AGENT_RECURSION_LIMIT", "8"))
            }
            tool_status_map = {
                "search_local_pdf": "正在检索本地知识库…",
                "tavily_search": "正在联网搜索…",
                "tavily_search_results_json": "正在联网搜索…",
            }
            tool_done_status_map = {
                "search_local_pdf": "本地资料检索完成，正在整理回答…",
                "tavily_search": "联网搜索完成，正在整理回答…",
                "tavily_search_results_json": "联网搜索完成，正在整理回答…",
            }

            event_iterator = agent.astream_events(
                {"messages": trimmed_messages},
                version="v2",
                config=config,
            ).__aiter__()
            next_event_task = asyncio.create_task(event_iterator.__anext__())

            while True:
                now = time.monotonic()
                heartbeat_wait = max(0.01, heartbeat_seconds - (now - last_heartbeat_at))
                wait_timeout = heartbeat_wait
                if content_buffer:
                    flush_wait = max(0.01, flush_interval - (now - last_content_flush_at))
                    wait_timeout = min(wait_timeout, flush_wait)

                done, _ = await asyncio.wait({next_event_task}, timeout=wait_timeout)
                now = time.monotonic()

                if not done:
                    if await request.is_disconnected():
                        logging.info("[CHAT] 客户端已断开，取消 Agent")
                        return

                    if content_buffer and now - last_content_flush_at >= flush_interval:
                        yield format_sse({"content": content_buffer})
                        content_buffer = ""
                        last_content_flush_at = now

                    elapsed = now - started_at
                    idle_elapsed = now - last_event_at

                    if elapsed >= total_timeout:
                        yield format_sse({
                            "error": f"本次生成超过 {total_timeout} 秒，已停止等待。",
                            "code": "AGENT_TOTAL_TIMEOUT",
                        })
                        logging.warning("[CHAT] Agent 达到总时长上限：%.1f 秒", elapsed)
                        break

                    if idle_elapsed >= idle_timeout:
                        yield format_sse({
                            "error": f"AI 模型连续 {idle_timeout} 秒没有返回新事件，请检查模型 API 或工具服务。",
                            "code": "AGENT_IDLE_TIMEOUT",
                        })
                        logging.warning("[CHAT] Agent 达到无事件超时：%.1f 秒", idle_elapsed)
                        break

                    if now - last_heartbeat_at >= heartbeat_seconds:
                        logging.info(
                            "[CHAT] Agent 仍在运行，已耗时 %.1f 秒，最近事件距今 %.1f 秒",
                            elapsed,
                            idle_elapsed,
                        )
                        yield format_sse({
                            "status": f"AI 正在处理中，已等待 {int(elapsed)} 秒…"
                        })
                        last_heartbeat_at = now
                    continue

                try:
                    event = next_event_task.result()
                except StopAsyncIteration:
                    break

                now = time.monotonic()
                last_event_at = now
                if now - started_at >= total_timeout:
                    yield format_sse({
                        "error": f"本次生成超过 {total_timeout} 秒，已停止等待。",
                        "code": "AGENT_TOTAL_TIMEOUT",
                    })
                    logging.warning("[CHAT] Agent 达到总时长上限：%.1f 秒", now - started_at)
                    break
                next_event_task = asyncio.create_task(event_iterator.__anext__())

                event_name = event.get("event")
                tool_name = event.get("name", "")
                metadata = event.get("metadata") or {}
                run_id = event.get("run_id") or tool_name

                # Token 事件不逐条打印 INFO，避免终端 I/O 拖慢流式响应。
                if event_name == "on_chat_model_stream":
                    chunk = event.get("data", {}).get("chunk")
                    token_text = extract_text(chunk)
                    if token_text:
                        if first_text_at is None:
                            first_text_at = now
                            logging.info(
                                "[MODEL_STREAM] 首个正文 Token 到达，耗时 %.2f 秒",
                                first_text_at - started_at,
                            )
                        content_buffer += token_text
                        stream_event_count += 1
                        stream_char_count += len(token_text)

                    if len(content_buffer) >= flush_chars or (
                        content_buffer and now - last_content_flush_at >= flush_interval
                    ):
                        yield format_sse({"content": content_buffer})
                        content_buffer = ""
                        last_content_flush_at = now
                    continue

                # 事件切换前先刷新正文，保证状态与内容顺序正确。
                if content_buffer:
                    yield format_sse({"content": content_buffer})
                    content_buffer = ""
                    last_content_flush_at = now

                if event_name in {
                    "on_chain_start", "on_chain_end", "on_chat_model_start",
                    "on_chat_model_end", "on_tool_start", "on_tool_end", "on_tool_error"
                }:
                    logging.info(
                        "[AGENT_EVENT] event=%s name=%s node=%s step=%s",
                        event_name,
                        tool_name,
                        metadata.get("langgraph_node"),
                        metadata.get("langgraph_step"),
                    )

                if event_name == "on_chat_model_start":
                    model_started_at[run_id] = now
                    yield format_sse({"status": "AI 已开始分析问题…"})
                elif event_name == "on_tool_start":
                    tool_started_at[run_id] = now
                    logging.info("[TOOL_PERF] 工具开始：%s", tool_name)
                    yield format_sse({
                        "status": tool_status_map.get(tool_name, f"正在调用工具：{tool_name}…")
                    })
                elif event_name == "on_tool_end":
                    tool_start = tool_started_at.pop(run_id, None)
                    if tool_start is not None:
                        logging.info(
                            "[TOOL_PERF] 工具完成：%s，耗时 %.2f 秒",
                            tool_name,
                            now - tool_start,
                        )
                    yield format_sse({
                        "status": tool_done_status_map.get(tool_name, "工具执行完成，正在整理回答…")
                    })
                elif event_name == "on_tool_error":
                    tool_started_at.pop(run_id, None)
                    logging.error("[AGENT_TOOL] 工具执行失败：%s", tool_name)
                    yield format_sse({"status": f"工具 {tool_name} 执行失败，正在处理异常…"})
                elif event_name == "on_chat_model_end":
                    model_start = model_started_at.pop(run_id, None)
                    if model_start is not None:
                        logging.info(
                            "[MODEL_PERF] 模型调用完成：%s，耗时 %.2f 秒",
                            tool_name or "ChatDeepSeek",
                            now - model_start,
                        )
                    logging.info(
                        "[MODEL_STREAM] 本次已接收流式事件 %s 个，正文字符 %s 个",
                        stream_event_count,
                        stream_char_count,
                    )

            if content_buffer:
                yield format_sse({"content": content_buffer})

            yield "data: [DONE]\n\n"
            logging.info("[CHAT] Agent 事件流结束，总耗时 %.2f 秒", time.monotonic() - started_at)

        except asyncio.CancelledError:
            logging.info("[CHAT] 请求任务被取消")
            raise
        except Exception as error:
            logging.exception("[CHAT] Agent 执行失败：%s", error)
            yield format_sse({
                "error": f"服务执行异常：{type(error).__name__}: {error}",
                "code": "AGENT_EXECUTION_FAILED",
            })
            yield "data: [DONE]\n\n"
        finally:
            if next_event_task and not next_event_task.done():
                next_event_task.cancel()
                with suppress(asyncio.CancelledError, StopAsyncIteration, Exception):
                    await next_event_task
            if event_iterator is not None:
                with suppress(Exception):
                    await event_iterator.aclose()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def format_sse(data):
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/")
async def index():
    return FileResponse("index_vue.html")


@app.get("/favicon.svg")
async def favicon():
    return FileResponse("favicon.svg", media_type="image/svg+xml")
