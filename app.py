"""
AI 面试陪练（由「AI 智能伴侣」改造）

改造点（和原版一一对应，方便对照学习）：
1. 角色从"伴侣"换成"面试官"：侧边栏选目标岗位和难度，
   系统提示词按岗位组装，AI 出题、追问、点评。
2. 会话名加随机后缀，同一秒新建两次也不会撞车（原版只有秒级时间戳）。
3. 去掉对 resources/logo.png 的依赖（原版缺这个文件会报错），改用文字标题。
4. 流式输出先判断 choices 是否为空再取内容（原版直接取 [0] 会崩）。
5. 没配 API 密钥时给出友好提示，而不是抛一串英文报错。

运行：streamlit run app.py（需先设置环境变量 DEEPSEEK_API_KEY）
"""

import json
import os
import secrets
from datetime import datetime

import streamlit as st
from openai import OpenAI

# 设置页面的配置项
st.set_page_config(
    page_title="AI 面试陪练",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 岗位与出题范围：字典的键是侧边栏下拉框的选项，值是给 AI 的出题范围说明
POSITION_TOPICS = {
    "软件测试": "测试理论（等价类、边界值）、接口测试、缺陷报告、Python 基础、MySQL 常用查询",
    "Python 开发": "Python 基础、FastAPI 接口开发、MySQL、Git、计算机网络基础",
    "应用开发": "Python 基础、数据库增删改查、接口设计、项目经验深挖",
}

# 难度说明：拼进系统提示词，控制出题深浅
LEVEL_GUIDES = {
    "入门": "题目以概念和基础操作为主，点评时多给鼓励和具体改法",
    "进阶": "题目包含场景题和追问，点评时指出回答的漏洞",
    "压力面": "题目刁钻、连续追问，点评严格，但最后给出改进方向",
}


def build_system_prompt(position, level):
    """按岗位和难度组装面试官的系统提示词（纯函数，方便单独测试）。"""
    return f"""
你是一名资深面试官，正在面试一位应聘「{position}」岗位的应届生。
出题范围：{POSITION_TOPICS[position]}。
难度要求：{LEVEL_GUIDES[level]}。
规则：
1. 开场先简短自我介绍，然后出第一道题。
2. 一次只问一道题，等候选人回答后再点评。
3. 点评分三段：答对了什么、漏了什么、更完整的答法要点。
4. 点评完出下一道题；候选人说"结束"时给出总评和复习建议。
5. 候选人说"提示"时只给思路，不直接给答案。
6. 语气专业但不刻薄，像真实面试一样自然。
"""


def generate_session_name():
    """会话名 = 时间 + 随机后缀。同一秒连点两次新建，后缀不同就不会撞车。"""
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + "_" + secrets.token_hex(3)


def save_session():
    if st.session_state.current_session:
        session_data = {
            "position": st.session_state.position,
            "level": st.session_state.level,
            "current_session": st.session_state.current_session,
            "messages": st.session_state.messages,
        }
        os.makedirs("sessions", exist_ok=True)
        with open(f"sessions/{st.session_state.current_session}.json", "w", encoding="utf-8") as f:
            json.dump(session_data, f, ensure_ascii=False, indent=2)


def load_sessions():
    session_list = []
    if os.path.exists("sessions"):
        for filename in os.listdir("sessions"):
            if filename.endswith(".json"):
                session_list.append(filename[:-5])
    session_list.sort(reverse=True)
    return session_list


def load_session(session_name):
    try:
        path = f"sessions/{session_name}.json"
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                session_data = json.load(f)
            st.session_state.messages = session_data["messages"]
            st.session_state.position = session_data["position"]
            st.session_state.level = session_data["level"]
            st.session_state.current_session = session_name
    except Exception:
        st.error("加载会话失败！")


def delete_session(session_name):
    try:
        path = f"sessions/{session_name}.json"
        if os.path.exists(path):
            os.remove(path)
            if session_name == st.session_state.current_session:
                st.session_state.messages = []
                st.session_state.current_session = generate_session_name()
    except Exception:
        st.error("删除会话失败！")


def get_client():
    """创建 AI 客户端。没配密钥时返回 None，页面上给友好提示。"""
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        return None
    return OpenAI(api_key=api_key, base_url="https://api.deepseek.com")


# 大标题（原版用了 st.logo 加载图片文件，这里改纯文字，少一个出错点）
st.title("🎯 AI 面试陪练")

# 初始化会话状态
if "messages" not in st.session_state:
    st.session_state.messages = []
if "position" not in st.session_state:
    st.session_state.position = "软件测试"
if "level" not in st.session_state:
    st.session_state.level = "入门"
if "current_session" not in st.session_state:
    st.session_state.current_session = generate_session_name()

# 展示聊天记录
st.text(f"会话名称: {st.session_state.current_session} ｜ 岗位: {st.session_state.position} ｜ 难度: {st.session_state.level}")
for message in st.session_state.messages:
    st.chat_message(message["role"]).write(message["content"])

client = get_client()
if client is None:
    st.warning("还没有配置 DEEPSEEK_API_KEY 环境变量，配置好之后刷新页面就能开始面试。")

# 左侧侧边栏
with st.sidebar:
    st.subheader("面试控制面板")

    if st.button("开始新面试", width="stretch", icon="✏️"):
        save_session()
        if st.session_state.messages:
            st.session_state.messages = []
            st.session_state.current_session = generate_session_name()
            save_session()
            st.rerun()

    st.text("面试历史")
    for session in load_sessions():
        col1, col2 = st.columns([4, 1])
        with col1:
            if st.button(session, width="stretch", icon="📄", key=f"load_{session}",
                         type="primary" if session == st.session_state.current_session else "secondary"):
                load_session(session)
                st.rerun()
        with col2:
            if st.button("", width="stretch", icon="❌️", key=f"delete_{session}"):
                delete_session(session)
                st.rerun()

    st.divider()

    st.subheader("面试设置")
    st.session_state.position = st.selectbox(
        "目标岗位", list(POSITION_TOPICS.keys()),
        index=list(POSITION_TOPICS.keys()).index(st.session_state.position),
    )
    st.session_state.level = st.selectbox(
        "难度", list(LEVEL_GUIDES.keys()),
        index=list(LEVEL_GUIDES.keys()).index(st.session_state.level),
    )
    st.caption("说「开始」出第一题，说「提示」要思路，说「结束」看总评。")

# 消息输入框
prompt = st.chat_input("输入你的回答，或说「开始」")
if prompt and client is not None:
    st.chat_message("user").write(prompt)
    st.session_state.messages.append({"role": "user", "content": prompt})

    response = client.chat.completions.create(
        model="deepseek-chat",
        messages=[
            {"role": "system", "content": build_system_prompt(st.session_state.position, st.session_state.level)},
            *st.session_state.messages,
        ],
        stream=True,
    )

    # 流式输出：逐块拼接。先确认 choices 不为空再取内容（原版直接取 [0]，空块会崩）
    response_message = st.empty()
    full_response = ""
    for chunk in response:
        if not chunk.choices:
            continue
        content = chunk.choices[0].delta.content
        if content:
            full_response += content
            response_message.chat_message("assistant").write(full_response)

    st.session_state.messages.append({"role": "assistant", "content": full_response})
    save_session()
