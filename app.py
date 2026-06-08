"""Gradio UI — Agent ofertowy B2B."""

import tempfile, os
import markdown as md_lib
import gradio as gr
from graph import graph, run_turn

# Wygeneruj graf jako PNG raz przy starcie (server-side, bez JS)
_tmp = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
_tmp.write(graph.get_graph().draw_mermaid_png())
_tmp.close()
_GRAPH_PNG_PATH: str = _tmp.name

CSS = """
/* ── layout ─────────────────────────────────────────────── */
body, .gradio-container {
    background: #0f0f0f !important;
    font-family: 'Inter', system-ui, sans-serif !important;
}
.main-wrap { max-width: 960px; margin: 0 auto; padding: 32px 32px 24px; }

/* ── header ─────────────────────────────────────────────── */
.header { margin-bottom: 28px; }
.header h1 {
    font-size: 1.4rem;
    font-weight: 500;
    color: #e8e8e8;
    letter-spacing: -0.02em;
    margin: 0 0 4px;
}
.header p { font-size: 0.82rem; color: #555; margin: 0; }

/* ── tabs ────────────────────────────────────────────────── */
.tabs > .tab-nav {
    background: transparent !important;
    border-bottom: 1px solid #222 !important;
    margin-bottom: 20px;
}
.tabs > .tab-nav button {
    background: transparent !important;
    color: #444 !important;
    border: none !important;
    border-bottom: 2px solid transparent !important;
    font-size: 0.82rem !important;
    padding: 8px 16px !important;
    margin-bottom: -1px;
    transition: color 0.15s, border-color 0.15s !important;
}
.tabs > .tab-nav button.selected {
    color: #e8e8e8 !important;
    border-bottom-color: #5c6fff !important;
}
.tabitem { background: transparent !important; border: none !important; }

/* ── chat container ──────────────────────────────────────── */
.chat-wrap {
    background: #161616;
    border: 1px solid #222;
    border-radius: 16px;
    overflow: hidden;
    margin-bottom: 16px;
}
.chat-messages {
    min-height: 480px;
    height: calc(100vh - 340px);
    max-height: 700px;
    overflow-y: auto;
    padding: 28px 28px 12px;
    scroll-behavior: smooth;
}

/* ── message bubbles ─────────────────────────────────────── */
.msg { display: flex; gap: 12px; margin-bottom: 24px; align-items: flex-start; }
.msg-user { flex-direction: row-reverse; }
.avatar {
    width: 28px; height: 28px; border-radius: 50%;
    display: flex; align-items: center; justify-content: center;
    font-size: 0.7rem; font-weight: 600; flex-shrink: 0; margin-top: 2px;
}
.avatar-user { background: #2a2a2a; color: #888; }
.avatar-agent { background: #1a1a2e; color: #6b7fff; }
.bubble {
    max-width: 78%;
    padding: 12px 16px;
    border-radius: 14px;
    font-size: 0.88rem;
    line-height: 1.6;
    word-break: break-word;
}
.bubble-user  { background: #1e1e1e; color: #d4d4d4; border-top-right-radius: 4px; white-space: pre-wrap; }
.bubble-agent { background: #13132a; color: #c8ccff; border-top-left-radius: 4px; max-height: 480px; overflow-y: auto; }
.bubble-empty { color: #444; font-style: italic; }

/* markdown inside agent bubble */
.bubble-agent p { margin: 0 0 6px; }
.bubble-agent p:last-child { margin: 0; }
.bubble-agent ul, .bubble-agent ol { margin: 4px 0 6px; padding-left: 18px; }
.bubble-agent li { margin: 2px 0; }
.bubble-agent strong, .bubble-agent b { color: #dde0ff; font-weight: 600; }
.bubble-agent h1, .bubble-agent h2, .bubble-agent h3 {
    color: #dde0ff; margin: 10px 0 4px; font-size: 0.92rem; font-weight: 600;
}
.bubble-agent hr { border: none; border-top: 1px solid #2a2a4a; margin: 8px 0; }
.bubble-agent code { background: #1a1a3a; padding: 1px 5px; border-radius: 3px; font-size: 0.82rem; }
.bubble-agent table { border-collapse: collapse; width: 100%; margin: 6px 0; font-size: 0.84rem; }
.bubble-agent th { background: #1e1e40; color: #a8b0ff; font-weight: 600; text-align: left; padding: 6px 10px; border: 1px solid #2a2a4a; }
.bubble-agent td { padding: 5px 10px; border: 1px solid #2a2a4a; color: #c0c4f0; vertical-align: top; }
.bubble-agent tr:nth-child(even) td { background: #161630; }

/* ── input area ──────────────────────────────────────────── */
.input-area {
    background: #161616;
    border: 1px solid #222;
    border-radius: 16px;
    padding: 16px 16px 12px;
    display: flex;
    flex-direction: column;
    gap: 10px;
}
.input-area textarea {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    color: #d4d4d4 !important;
    font-size: 0.88rem !important;
    line-height: 1.6 !important;
    resize: none !important;
    outline: none !important;
    padding: 0 !important;
}
.input-area textarea::placeholder { color: #3a3a3a !important; }
.input-row { display: flex; justify-content: flex-end; align-items: center; gap: 12px; }

/* ── send button ─────────────────────────────────────────── */
.send-btn {
    background: #5c6fff !important;
    color: #fff !important;
    border: none !important;
    border-radius: 10px !important;
    padding: 8px 20px !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    cursor: pointer !important;
    transition: background 0.15s !important;
    box-shadow: none !important;
}
.send-btn:hover   { background: #4a5ce6 !important; }
.send-btn:disabled { background: #222 !important; color: #444 !important; }

/* ── graph tab ───────────────────────────────────────────── */
.graph-wrap {
    background: #111;
    border: 1px solid #1e1e1e;
    border-radius: 16px;
    padding: 32px;
    min-height: calc(100vh - 300px);
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: auto;
}
.graph-wrap svg {
    max-width: 100%;
    height: auto;
}

/* ── graph image ─────────────────────────────────────────── */
.graph-img { border-radius: 12px; overflow: hidden; background: #111; }
.graph-img img { max-width: 100%; height: auto; display: block; }

/* ── hide gradio chrome ──────────────────────────────────── */
footer { display: none !important; }
.gr-textbox label, .gr-textbox .label-wrap { display: none !important; }
"""




# ---------------------------------------------------------------------------
# Chat helpers
# ---------------------------------------------------------------------------

def _render_messages(history: list[dict]) -> str:
    if not history:
        return '<div class="msg"><div class="bubble bubble-empty">Wyślij wiadomość aby zacząć…</div></div>'
    html = ""
    for m in history:
        if m["role"] == "user":
            text = m["content"].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            html += (
                f'<div class="msg msg-user">'
                f'<div class="avatar avatar-user">ty</div>'
                f'<div class="bubble bubble-user">{text}</div>'
                f'</div>'
            )
        else:
            md_html = md_lib.markdown(m["content"], extensions=["tables", "nl2br"])
            html += (
                f'<div class="msg">'
                f'<div class="avatar avatar-agent">ai</div>'
                f'<div class="bubble bubble-agent">{md_html}</div>'
                f'</div>'
            )
    # Auto-scroll anchor
    html += '<div id="chat-bottom"></div>'
    return html + "<script>document.getElementById('chat-bottom')?.scrollIntoView({behavior:'smooth'});</script>"


def chat(user_input: str, history: list[dict], thread_id: str):
    if not user_input.strip():
        return _render_messages(history), history, thread_id, ""

    history = history + [{"role": "user", "content": user_input}]
    yield _render_messages(history), history, thread_id, ""

    answer = run_turn(user_input, thread_id)
    history = history + [{"role": "assistant", "content": answer}]

    yield _render_messages(history), history, thread_id, ""


def new_session():
    import uuid
    tid = str(uuid.uuid4())
    # Nie startujemy grafu — czekamy aż user napisze pierwszy
    return _render_messages([]), [], tid, ""


# ---------------------------------------------------------------------------
# UI
# ---------------------------------------------------------------------------

with gr.Blocks(title="Agent Ofertowy") as demo:
    history_state = gr.State([])
    thread_state  = gr.State("")

    with gr.Column(elem_classes="main-wrap"):
        gr.HTML(
            '<div class="header">'
            '<h1>Agent Ofertowy B2B</h1>'
            '<p>Powered by LangGraph · GPT-4o</p>'
            '</div>'
        )

        with gr.Tabs(elem_classes="tabs"):

            # ── Tab: Chat ────────────────────────────────────────
            with gr.Tab("Chat", elem_classes="tabitem"):
                with gr.Column(elem_classes="chat-wrap"):
                    chat_html = gr.HTML(
                        _render_messages([]),
                        elem_classes="chat-messages",
                    )

                with gr.Column(elem_classes="input-area"):
                    inp = gr.Textbox(
                        placeholder="Wpisz odpowiedź…",
                        lines=2,
                        max_lines=6,
                        show_label=False,
                        container=False,
                    )
                    with gr.Row(elem_classes="input-row"):
                        new_btn  = gr.Button("Nowa sesja", size="sm", variant="secondary")
                        send_btn = gr.Button("Wyślij", elem_classes="send-btn", size="sm")

            # ── Tab: Graf ────────────────────────────────────────
            with gr.Tab("Graf", elem_classes="tabitem"):
                gr.Image(
                    value=_GRAPH_PNG_PATH,
                    type="filepath",
                    show_label=False,
                    container=False,
                    elem_classes="graph-img",
                )

    # ── Events ──────────────────────────────────────────────────
    send_btn.click(
        fn=chat,
        inputs=[inp, history_state, thread_state],
        outputs=[chat_html, history_state, thread_state, inp],
    )
    inp.submit(
        fn=chat,
        inputs=[inp, history_state, thread_state],
        outputs=[chat_html, history_state, thread_state, inp],
    )
    new_btn.click(
        fn=new_session,
        inputs=[],
        outputs=[chat_html, history_state, thread_state, inp],
    )

    # Inicjalizacja — ustaw thread_id przy załadowaniu strony
    demo.load(
        fn=new_session,
        inputs=[],
        outputs=[chat_html, history_state, thread_state, inp],
    )

if __name__ == "__main__":
    demo.launch(css=CSS, theme=gr.themes.Base())
