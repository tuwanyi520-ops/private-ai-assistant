import asyncio
import json
import os
from nicegui import ui, app
from agent_setup import agent

# ================= 1. 数据与状态层 =================

def get_all_chats():
    # 💡 核心：如果用户有独立存储，就读出来；如果没有，就初始化一个空列表
    if 'get_all_chats()' not in app.storage.user:
        app.storage.user['get_all_chats()'] = [{"id": 1, "title": "新的对话", "messages": []}]
    return app.storage.user['get_all_chats()']

def get_current_chat_id():
    if 'get_current_chat_id()' not in app.storage.user:
        app.storage.user['get_current_chat_id()'] = 1
    return app.storage.user['get_current_chat_id()']

def set_current_chat_id(cid):
    app.storage.user['get_current_chat_id()'] = cid

def save_chats():
    # 将修改后的列表重新写回同一个用户存储键，确保嵌套 list/dict 的变更被持久化。
    app.storage.user['get_all_chats()'] = get_all_chats()

def get_current_chat():
    chats = get_all_chats()
    cid = get_current_chat_id()
    for chat in chats:
        if chat["id"] == cid:
            return chat
    return chats[0]

# ================= 2. 左侧历史记录逻辑 =================
@ui.refreshable
def history_list():
    ui.label("历史记录").classes('text-sm text-[#9d8ebd] mt-4 mb-2 px-2')
    chats = get_all_chats()
    cid = get_current_chat_id()
    # 注意这里要把 reversed(all_chats) 改成 reversed(chats)
    for chat in reversed(chats):
        bg_color = 'bg-[#2f2f40]' if chat["id"] == cid else 'bg-transparent'
        with ui.row().classes(f'w-full rounded p-1 px-2 transition-all items-center justify-between {bg_color}'):
            ui.label(chat["title"]).classes('text-sm text-gray-200 truncate flex-1 cursor-pointer hover:text-white').on('click', lambda c=chat: switch_chat(c["id"]))
            ui.button(icon='delete') \
                .props('flat dense color=grey size=sm') \
                .classes('cursor-pointer hover:text-red-400') \
                .on('click.stop', lambda c=chat: delete_chat(c["id"]))

def switch_chat(chat_id):
    set_current_chat_id(chat_id)
    history_list.refresh()
    render_messages.refresh()

def create_new_chat():
    chats = get_all_chats()
    new_id = max([c["id"] for c in chats]) + 1 if chats else 1
    chats.append({"id": new_id, "title": "新的对话", "messages": []})
    save_chats()
    set_current_chat_id(new_id)
    history_list.refresh()
    render_messages.refresh()

def delete_chat(chat_id):
    chats = get_all_chats()
    # 过滤掉要删除的
    new_chats = [c for c in chats if c["id"] != chat_id]
    if not new_chats:
        new_chats = [{"id": 1, "title": "新的对话", "messages": []}]
    
    app.storage.user['get_all_chats()'] = new_chats
    
    if get_current_chat_id() == chat_id:
        set_current_chat_id(new_chats[-1]["id"])
    
    save_chats()
    history_list.refresh()
    render_messages.refresh()

def clear_current_chat():
    chat = get_current_chat()
    chat["messages"] = []
    chat["title"] = "新的对话"
    save_chats()
    history_list.refresh()
    render_messages.refresh()

# ================= 3. 聊天区渲染逻辑 =================
@ui.refreshable
def render_messages():
    chat = get_current_chat()
    if not chat["messages"]:
        with ui.column().classes('w-full h-full items-center justify-center text-center gap-3 py-12'):
            ui.label('🤖').classes('text-5xl')
            ui.label('有什么可以帮你？').classes('text-2xl font-semibold text-[#e0def4]')
            ui.label('可以问我问题、整理资料，或让我协助完成任务。').classes('text-sm text-[#9692aa]')
    for msg in chat["messages"]:
        if msg["role"] == "user":
            with ui.row().classes('w-full justify-end'):
                ui.chat_message(msg["content"], name='涂涂', sent=True, avatar='https://robohash.org/user.png')
        else:
            with ui.row().classes('w-full justify-start'):
                with ui.chat_message(name='AI 助理', sent=False, avatar='https://robohash.org/ai.png').classes('w-full max-w-[92%] lg:max-w-[88%]'):
                    ui.markdown(msg["content"]).classes('p-0 m-0 text-[15px] leading-relaxed compact-markdown w-full')
    
    scroll_to_bottom()

def scroll_to_bottom():
    """在浏览器下一帧绘制前滚动到底部，避免切换历史对话时先闪出顶部内容。"""
    try:
        ui.run_javascript('''
            requestAnimationFrame(() => {
                const chatBox = document.getElementById("chat-box");
                if (chatBox) {
                    chatBox.scrollTop = chatBox.scrollHeight;
                }
            });
        ''')
    except Exception:
        pass

# ================= 4. 发送消息逻辑（终极缝合版） =================
async def send_message():
    user_text = input_box.value
    if not user_text.strip():
        return
    
    input_box.value = ""
    input_box.disable()
    send_btn.disable()
    
    target_chat_id = get_current_chat_id()
    target_chat = get_current_chat()
    
    if len(target_chat["messages"]) == 0:
        target_chat["title"] = user_text[:10] + ("..." if len(user_text) > 10 else "")
        history_list.refresh()
    
    target_chat["messages"].append({"role": "user", "content": user_text})
    save_chats()
    render_messages.refresh()
    
    with chat_container:
        temp_row = ui.row().classes('w-full justify-start') # 👈 接住这个临时的行
        with temp_row:
            with ui.chat_message(name='AI 助理', sent=False, avatar='https://robohash.org/ai.png').classes('w-full max-w-[92%] lg:max-w-[88%]') as ai_container:
                with ui.row().classes('items-center gap-2') as loading_row:
                    ui.spinner(size='sm', color='white')
                    ui.label('正在查阅资料并思考...').classes('text-gray-400')
    
    scroll_to_bottom()
    full_response = ""
    
    try:
        langchain_messages = [(m["role"], m["content"]) for m in target_chat["messages"]]
        
        async for event in agent.astream_events({"messages": langchain_messages}, version="v2"):
            if get_current_chat_id() != target_chat_id:
                break
                
            if event["event"] == "on_chat_model_stream":
                chunk = event["data"]["chunk"]
                
                if hasattr(chunk, "tool_calls") and chunk.tool_calls:
                    continue
                if hasattr(chunk, "additional_kwargs") and "tool_calls" in chunk.additional_kwargs:
                    continue
                
                content = chunk.content
                if content and isinstance(content, str):
                    if full_response == "":
                        ai_container.clear() 
                        with ai_container:
                            markdown_ui = ui.markdown().classes('p-0 m-0 text-[15px] leading-relaxed compact-markdown w-full')
                    
                    full_response += content
                    markdown_ui.content = full_response
                    scroll_to_bottom()
        
        if full_response:
            target_chat["messages"].append({"role": "assistant", "content": full_response})
            save_chats()
        
    except Exception as e:
        if get_current_chat_id() == target_chat_id:
            if full_response == "":
                ai_container.clear()
                with ai_container:
                    ui.label(f"出错了: {str(e)}").classes('text-red-500')
            else:
                target_chat["messages"].append({"role": "assistant", "content": full_response + f"\n[中断: {str(e)}]"})
            save_chats()
        
    finally:
        input_box.enable()
        send_btn.enable()
        input_box.run_method('focus')
        
        # 👈 如果还在当前对话，删除刚才的临时气泡，并触发整体重绘
        if get_current_chat_id() == target_chat_id:
            temp_row.delete() # 删掉临时行
            render_messages.refresh() # 此时历史记录里已经存了AI的回答，重绘出来
        else:
            history_list.refresh()

# ================= 5. 全局 CSS 与 JS =================
ui.add_head_html('''
<style>
        /* 🆕 温和的全局样式，不再暴力摧毁布局 */
    html, body {
        margin: 0 !important;
        padding: 0 !important;
        width: 100% !important;
        height: 100% !important;
        overflow: hidden !important;
    }
    body, .q-page {
        background-color: #1a1a24 !important;
        color: #e0def4 !important;
    }
    .q-page {
        height: var(--app-viewport-height, 100dvh) !important;
        min-height: 0 !important;
        overflow: hidden !important;
    }
    .nicegui-content {
        width: 100% !important;
        height: 100% !important;
        min-height: 0 !important;
    }
    .app-dynamic-height {
        width: 100% !important;
        height: var(--app-viewport-height, 100dvh) !important;
        min-height: 0 !important;
        overflow: hidden !important;
    }
    #chat-box {
        width: 100% !important;
        max-width: 1120px !important;
        margin-left: auto !important;
        margin-right: auto !important;
        overscroll-behavior: contain;
        scrollbar-gutter: stable;
        overflow-anchor: none;
        scroll-behavior: auto !important;
    }
    .chat-input-wrap {
        width: 100% !important;
        max-width: 1120px !important;
        margin-left: auto !important;
        margin-right: auto !important;
        background: linear-gradient(to top, #1a1a24 82%, rgba(26,26,36,0)) !important;
    }
    .q-drawer {
        background-color: #13131a !important;
    }
    .q-message-text { max-width: min(100%, 980px) !important; padding: 12px 16px !important; border-radius: 16px !important; box-shadow: none !important; font-size: 14.5px !important; line-height: 1.6 !important; }
    .q-message-text:before { display: none !important; }
    .q-message-sent .q-message-text { background: linear-gradient(135deg, #b478e8 0%, #9d6be0 100%) !important; color: #ffffff !important; }
    .q-message-received .q-message-text { background-color: #2f2f40 !important; color: #ffffff !important; border: 1px solid #4a4a60 !important; }
    .q-message-received .compact-markdown, .q-message-received .compact-markdown p, .q-message-received .compact-markdown li, .q-message-received .compact-markdown span, .q-message-received .compact-markdown strong { color: #f8f8f2 !important; }
    .q-message-name { margin-bottom: 8px !important; font-size: 12px !important; color: #d0bdf4 !important; }
    .q-message-avatar { align-self: flex-start !important; margin-top: 28px !important; }
    .compact-markdown p { margin-top: 0px !important; margin-bottom: 12px !important; }
    .compact-markdown p:last-child { margin-bottom: 0px !important; }
    .compact-markdown h1, .compact-markdown h2, .compact-markdown h3 { font-size: 16px !important; font-weight: 600 !important; margin-top: 20px !important; margin-bottom: 10px !important; color: #e0def4 !important; border-bottom: 1px solid #6b5b8a !important; padding-bottom: 4px !important; }
    .compact-markdown ul, .compact-markdown ol { margin-top: 4px !important; margin-bottom: 12px !important; padding-left: 20px !important; }
    .compact-markdown li { margin-bottom: 6px !important; }
    .compact-markdown pre { margin-top: 12px !important; margin-bottom: 12px !important; padding: 16px !important; padding-top: 40px !important; border-radius: 12px !important; background-color: #16161e !important; border: 1px solid #332d45 !important; overflow-x: auto; position: relative; }
    .compact-markdown code { font-family: Consolas, monospace !important; font-size: 13px !important; color: #cba6f7 !important; }
    .my-copy-btn { position: absolute; top: 10px; right: 10px; padding: 4px 12px; font-size: 12px; color: #b4befe; background-color: #2a2a38; border: 1px solid #4b3f63; border-radius: 6px; cursor: pointer; transition: all 0.2s; }
    .my-copy-btn:hover { background-color: #b478e8; color: #ffffff; border-color: #b478e8; }
    ::-webkit-scrollbar { width: 8px; height: 8px; }
    ::-webkit-scrollbar-track { background: #1a1a24; }
    ::-webkit-scrollbar-thumb { background: #4a4a60; border-radius: 4px; }
    ::-webkit-scrollbar-thumb:hover { background: #b478e8; }
    .q-field__control { background-color: #2a2a38 !important; border-radius: 8px !important; }
    .q-field__native, .q-field__prefix, .q-field__suffix, .q-field__input { color: white !important; }
    .q-field__native { min-height: 42px !important; }
    .q-btn { transition: transform .15s ease, opacity .15s ease; }
    .q-btn:active { transform: scale(.97); }
    /* 移动端布局与 iOS 输入框适配 */
@media (max-width: 640px) {
    /* 手机端气泡最大宽度放宽到 95% */
    .q-message-text { max-width: 95% !important; font-size: 13px !important; padding: 10px 12px !important; }
    /* 手机端代码块横滑，防止撑破屏幕 */
    .compact-markdown pre { padding: 10px !important; padding-top: 35px !important; font-size: 12px !important; }
    /* 隐藏头像和名字，给文字腾出空间 */
    .q-message-avatar { display: none !important; }
    .q-message-name { display: none !important; }

    /* iOS Safari：输入框字体至少 16px，避免聚焦时自动缩放页面 */
    .q-field__native,
    .q-field__input,
    .q-field__native::placeholder {
        font-size: 16px !important;
        line-height: 1.4 !important;
    }
    .q-field__control {
        min-height: 48px !important;
    }
    .q-field__native {
        min-height: 48px !important;
    }

    /* 页面与输入栏分别处理底部安全区，避免输入栏贴住手势区域 */
    .q-page {
        padding-bottom: 0 !important;
    }
    .chat-input-wrap {
        padding-bottom: calc(8px + env(safe-area-inset-bottom, 0px)) !important;
    }
    .app-dynamic-height {
        height: var(--app-viewport-height, 100dvh) !important;
    }

    /* 输入区始终处于聊天布局最上层，并保留 iPhone 底部安全距离 */
    .chat-input-wrap {
        position: relative !important;
        z-index: 10 !important;
        flex-shrink: 0 !important;
    }

    #chat-box {
        min-height: 0 !important;
        -webkit-overflow-scrolling: touch;
    }
}
</style>
<script>
    const addCopyButtons = (root = document) => {
        root.querySelectorAll('.compact-markdown pre').forEach(pre => {
            if (pre.querySelector('.my-copy-btn')) return;
            const btn = document.createElement('button');
            btn.className = 'my-copy-btn';
            btn.type = 'button';
            btn.innerText = '复制代码';
            btn.onclick = async () => {
                const code = pre.querySelector('code');
                if (!code) return;
                try {
                    await navigator.clipboard.writeText(code.innerText);
                    btn.innerText = '已复制';
                    btn.style.color = '#50fa7b';
                    setTimeout(() => { btn.innerText = '复制代码'; btn.style.color = '#b4befe'; }, 1600);
                } catch (error) {
                    btn.innerText = '复制失败';
                }
            };
            pre.appendChild(btn);
        });
    };
    addCopyButtons();
    const copyObserver = new MutationObserver(() => addCopyButtons());
    copyObserver.observe(document.body, { childList: true, subtree: true });
    // iOS：键盘弹起时 visualViewport 会缩小，用它同步网页可视区域高度。
    // 使用 CSS px 直接设置，避免 --vh 再乘 100 时产生单位/取整误差。
    const updateAppViewport = () => {
        const viewportHeight = window.visualViewport
            ? window.visualViewport.height
            : window.innerHeight;

        document.documentElement.style.setProperty(
            '--app-viewport-height',
            `${Math.round(viewportHeight)}px`
        );
    };

    window.addEventListener('resize', updateAppViewport, { passive: true });
    window.addEventListener('orientationchange', updateAppViewport, { passive: true });
    window.addEventListener('pageshow', updateAppViewport, { passive: true });

    if (window.visualViewport) {
        window.visualViewport.addEventListener('resize', updateAppViewport, { passive: true });
        window.visualViewport.addEventListener('scroll', updateAppViewport, { passive: true });
    }

    updateAppViewport();
</script>
''', shared=True)

@ui.page('/')
def main_page():
    global drawer, chat_container, input_box, send_btn
    # ================= 6. 页面布局 =================

    ui.page_title('涂涂的私人 AI 助理')

    # 左侧侧边栏
    with ui.left_drawer().classes('bg-[#13131a] border-r border-[#2f2f40] w-64') as drawer:
        with ui.column().classes('w-full p-4'):
            ui.button('➕ 新建对话', on_click=create_new_chat).classes('w-full bg-[#b478e8] text-white mb-2').props('flat')
            history_list()


    # 右侧主容器 (手机上内边距小一点)
    with ui.column().classes('app-dynamic-height w-full flex flex-col p-0 m-0'):
        # 顶部标题栏 (手机上字小一点，隐藏清空按钮的文字只留图标)
        with ui.row().classes('w-full items-center justify-between px-2 sm:px-6 py-2 sm:py-4 border-b border-[#2f2f40] bg-[#1a1a24] shrink-0'):
            with ui.row().classes('items-center'):
                ui.button(icon='menu', on_click=drawer.toggle).props('flat color=white')
                ui.label('🤖 私人 AI 助理').classes('text-base sm:text-xl font-bold')
        
            # 手机上只显示图标，隐藏文字
            with ui.button('🗑️ 清空对话', on_click=clear_current_chat).props('flat color=grey').classes('text-xs sm:text-sm'):
                ui.icon('delete').classes('sm:hidden') # 手机端只显示图标
                ui.label('清空对话').classes('hidden sm:block') # 电脑端显示文字
    
        # 聊天区 (手机上限制最大宽度，padding小一点)
        chat_container = ui.column().classes('w-full max-w-5xl mx-auto flex-1 overflow-y-auto p-3 sm:p-6 min-h-0').props('id=chat-box')
        with chat_container:
            render_messages()
    
        # 底部输入区
        with ui.row().classes('chat-input-wrap w-full max-w-5xl mx-auto px-2 sm:px-4 pt-2 pb-3 sm:pb-5 shrink-0'):
            with ui.row().classes('w-full items-center gap-1 sm:gap-2 flex-nowrap bg-[#2a2a38] border border-[#4a4a60] rounded-xl p-1 sm:p-2 sm:pl-4 shadow-lg'):
                input_box = ui.input(placeholder='输入你的问题...') \
                    .classes('flex-1 text-base sm:text-base min-w-0') \
                    .props('borderless dark') \
                    .on('keydown.enter', send_message)
                # 手机端发送按钮小一点
                send_btn = ui.button('发送', on_click=send_message).classes('bg-[#b478e8] text-white px-3 sm:px-6 h-8 sm:h-10 rounded-lg text-sm sm:text-base')

ui.run(title="私人助理", dark=True, host="0.0.0.0", port=7860, storage_secret="tuwanyi_secret_123")
