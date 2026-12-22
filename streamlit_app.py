"""Chat UI for the restaurant agent. Run: uv run streamlit run streamlit_app.py"""

import asyncio

import streamlit as st
from pydantic_ai.messages import ToolReturnPart

from src.agent import create_agent
from src.dependencies import create_dependencies
from src.settings import get_settings


async def ask(text: str, history: list):
    """Run one turn with fresh connections (Streamlit reruns the script each time)."""
    settings = get_settings()
    async with create_dependencies(settings) as deps:
        return await create_agent(settings).run(text, deps=deps, message_history=history)


def saved_results(result) -> list[str]:
    """Confirmations returned by the tools, so IDs are always visible."""
    return [
        part.content
        for message in result.new_messages()
        for part in message.parts
        if isinstance(part, ToolReturnPart) and str(part.content).startswith("SAVED")
    ]


st.set_page_config(page_title="Saffron Courtyard", page_icon="🍽️")
st.title("🍽️ Saffron Courtyard")
st.caption("Menu questions, delivery orders, table bookings and complaints")

st.session_state.setdefault("chat", [])
st.session_state.setdefault("history", [])

if st.sidebar.button("New conversation"):
    st.session_state.chat = []
    st.session_state.history = []


def show(message: dict) -> None:
    with st.chat_message(message["role"]):
        st.markdown(message["text"])
        for confirmation in message.get("saved", []):
            st.success(confirmation)


for message in st.session_state.chat:
    show(message)

if text := st.chat_input("Type your message..."):
    user = {"role": "user", "text": text}
    st.session_state.chat.append(user)
    show(user)
    try:
        with st.spinner("Please wait..."):
            result = asyncio.run(ask(text, st.session_state.history))
        st.session_state.history = result.all_messages()
        reply = {"role": "assistant", "text": result.output, "saved": saved_results(result)}
    except Exception as error:
        busy = "503" in str(error) or "429" in str(error)
        reply = {
            "role": "assistant",
            "text": "The AI model is busy. Please try again in a minute."
            if busy
            else f"Something went wrong: {type(error).__name__}",
        }
        print(f"{type(error).__name__}: {error}")
    st.session_state.chat.append(reply)
    show(reply)