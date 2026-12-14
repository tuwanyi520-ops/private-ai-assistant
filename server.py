from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
import json
from pydantic import BaseModel
from typing import List

from agent_setup import agent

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
    langchain_messages = [(m["role"], m["content"]) for m in request.messages]

    async def event_generator():
        try:
            async for event in agent.astream_events({"messages": langchain_messages}, version="v2"):
                if event["event"] == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    content = chunk.content
                    if content and isinstance(content, str):
                        if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                            continue
                        yield f"data: {json.dumps({'content': content}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

@app.get("/")
async def index():
    return FileResponse("index_vue.html")