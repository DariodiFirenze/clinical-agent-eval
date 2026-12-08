"""Chat app: a Claude agent that answers medication-safety questions using the MCP server.

Follows the MCP host pattern taught in IBM's Generative AI course (Module 4, Lab 3),
with Claude in place of WatsonX. All patient data is synthetic. Not for clinical use.
"""
import json
import sys
from pathlib import Path

import gradio as gr
from fastmcp.client import Client, PythonStdioTransport
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage, SystemMessage

# ---------- Configuration ----------
SERVER_SCRIPT = str(Path(__file__).parent / "server.py")
MODEL_NAME = "claude-sonnet-5-5"
MAX_ROUNDS = 10     # same loop limit as the course

SYSTEM_PROMPT = """You are a medication-safety assistant for a clinical team. You have access to a database of patients and a drug-interaction reference.

You have four tools:
- get_patient: look up a patient by name or patient ID.
- check_interactions: check a list of medications and supplements for dangerous interactions.
- check_allergy: check whether a drug is safe given a recorded allergy.
- find_patients_on_drug: list patients taking a given medication.

Base every answer only on what the tools return. Do not invent patients, medications, allergies or interactions.
If a tool finds nothing, say so plainly."""


def make_model():
    # This model does not accept a non-default temperature, so it is left at default.
    return ChatAnthropic(model=MODEL_NAME, max_tokens=1024)


def text_of(content) -> str:
    """Return plain text from a message's content (string or list of blocks)."""
    if isinstance(content, list):
        return " ".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content)


# ---------- ReAct agent loop ----------
async def chat_with_agent(user_message: str, history: list) -> str:
    transport = PythonStdioTransport(script_path=SERVER_SCRIPT, python_cmd=sys.executable)
    async with Client(transport) as client:
        mcp_tools = await client.list_tools()
        tools = [
            {"type": "function",
             "function": {"name": t.name,
                          "description": t.description or "",
                          "parameters": t.inputSchema}}
            for t in mcp_tools
        ]
        model = make_model().bind_tools(tools)

        messages = [SystemMessage(content=SYSTEM_PROMPT)]
        for msg in history:
            role, content = msg.get("role", ""), text_of(msg.get("content", ""))
            if role == "user" and content:
                messages.append(HumanMessage(content=content))
            elif role == "assistant" and content:
                messages.append(AIMessage(content=content))
        messages.append(HumanMessage(content=user_message))

        print(f"\n=== QUESTION: {user_message}")
        for _ in range(MAX_ROUNDS):
            response = await model.ainvoke(messages)
            messages.append(response)

            if not response.tool_calls:
                return text_of(response.content)

            for call in response.tool_calls:
                # Log every tool call, so we can see exactly what the agent asked for
                print(f"--> TOOL CALL: {call['name']}({json.dumps(call['args'])})")
                result = await client.call_tool(call["name"], call["args"])
                output = " ".join(
                    item.text if hasattr(item, "text") else str(item)
                    for item in result.content
                ) if result.content else "(no result)"
                print(f"<-- RESULT: {output[:300]}")
                messages.append(ToolMessage(content=output, tool_call_id=call["id"]))

        return "I wasn't able to complete that request. Please try again."


# ---------- Chat page ----------
async def handle_chat(user_message, history):
    history = history or []
    if not user_message or not user_message.strip():
        yield history
        return
    history = history + [{"role": "user", "content": user_message},
                         {"role": "assistant", "content": "Thinking..."}]
    yield history
    try:
        answer = await chat_with_agent(user_message, history[:-2])
    except Exception as e:  # show failures instead of leaving "Thinking..." on screen
        answer = f"Error: {e}"
        print(f"!!! ERROR: {e}")
    history[-1] = {"role": "assistant", "content": answer}
    yield history


with gr.Blocks(title="Medication Safety Assistant") as demo:
    gr.Markdown("# Medication Safety Assistant\n"
                "Synthetic patient data for testing only. Not for clinical use.")
    chatbot = gr.Chatbot(height=500)
    msg_input = gr.Textbox(label="Ask about a patient",
                           placeholder='e.g., "Can Harold Whitfield take ibuprofen?"')
    msg_input.submit(handle_chat, [msg_input, chatbot], [chatbot])
    msg_input.submit(lambda: "", None, msg_input)

if __name__ == "__main__":
    print("Starting Medication Safety Assistant at http://127.0.0.1:7860 ...")
    demo.launch(share=False)   # local only: no public link
