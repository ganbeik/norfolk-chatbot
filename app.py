"""Norfolk County prosecution data chatbot (prototype).

Run:  streamlit run app.py
Needs an OpenRouter API key for written answers: OPENROUTER_API_KEY in a .env file next to
this script (never committed: .env is in .gitignore), in .streamlit/secrets.toml, or pasted
under Settings in the sidebar. Without a key the app runs in offline mode and shows the
closest chart for each question.

Pages (sidebar): Chat (home) · Charts (all charts by question) · Court map · About the data.
"""
from __future__ import annotations

import csv
import hmac
import html as _html
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

import core
from widget import chart_html
from court_map import COURT_CHART, court_map_html, map_available
from chart_views import heatmap_html, kind_for, view_options

HERE = Path(__file__).parent
DATA_DIR = HERE / "data"
FEEDBACK_FILE = HERE / "feedback.csv"     # local only (gitignored); on Streamlit Cloud see the app logs

SUGGESTIONS = [
    "How did dismissals of domestic violence charges change from 2017 to 2025?",
    "Which district court has the highest share of cases with a dismissal?",
    "What are the most common crime types countywide?",
    "What kinds of crimes most often end in a nolle prosequi in Superior Court?",
]

# Plain-language labels for the headline numbers (hover shows the exact definition).
KPI_LABELS = {
    "Charge rows, receipt cohort 2017–2025": "Charges received",
    "Distinct cases received": "Cases received",
    "Dated outcome rows in window": "Charges with an outcome",
    "Cases with any nolle prosequi": "Cases with a nolle prosequi",
}
DATA_RANGE = "2017–2025"

st.set_page_config(page_title="Norfolk Prosecution Data", page_icon="⚖️", layout="centered")
st.html(f"<style>{(HERE / 'style.css').read_text(encoding='utf-8')}</style>")


@st.cache_resource
def load_store() -> core.Store:
    return core.Store.load(DATA_DIR)


def load_dotenv(path: Path = HERE / ".env") -> None:
    """Read KEY=value lines from .env into the environment (no extra package needed)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_dotenv()


def get_secret(name: str) -> str | None:
    try:
        if name in st.secrets:   # Streamlit Cloud: app settings -> Secrets
            return st.secrets[name]
    except Exception:  # no secrets file
        pass
    return os.environ.get(name)


def get_api_key() -> str | None:
    return st.session_state.get("api_key") or get_secret("OPENROUTER_API_KEY")


# ----------------------------------------------------------------------------- password screen
LOGIN_ONLY_CSS = """
[data-testid="stSidebar"], [data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"]
  {display: none !important;}
[data-testid="stMainBlockContainer"] {min-height: 100dvh; display: flex; flex-direction: column;
  justify-content: center; padding-top: 2rem; padding-bottom: 2rem;}
"""


def require_password() -> None:
    """Show the login screen and stop the script until the shared APP_PASSWORD is entered.
    If APP_PASSWORD isn't set, the app is open (handy for local development)."""
    expected = get_secret("APP_PASSWORD")
    if not expected or st.session_state.get("authed"):
        if st.session_state.pop("just_authed", False):   # soften the switch from login to chat
            st.html('<style>[data-testid="stMainBlockContainer"] {animation: login-fade 300ms ease-out both;}</style>')
        return

    first_view = not st.session_state.get("login_seen")
    st.session_state.login_seen = True
    fails = st.session_state.get("login_fails", 0)
    css = LOGIN_ONLY_CSS
    if first_view:   # entrance plays once; Streamlit reruns on every submit
        css += (".login-hero {animation: login-rise 350ms cubic-bezier(.2,.8,.2,1) both;}"
                ".st-key-login {animation: login-rise 350ms cubic-bezier(.2,.8,.2,1) 80ms both;}")
    elif fails:      # alternate two identical keyframes so each new mistake replays the nudge
        css += f".st-key-login {{animation: login-nudge-{fails % 2} 250ms ease-out;}}"

    st.html(f'<style>{css}</style>'
            '<div class="hero login-hero"><div class="mark">⚖</div>'
            '<h1>Norfolk Prosecution Data</h1>'
            '<p>Enter the password to open the chatbot.</p></div>')
    with st.container(key="login"):
        with st.form("login_form", border=False):
            entered = st.text_input("Password", type="password", autocomplete="current-password")
            st.html('<p class="login-help">Ask the project team if you don\'t have the password.</p>')
            submitted = st.form_submit_button("Continue", type="primary", width="stretch")
        if submitted:
            if hmac.compare_digest(entered.encode(), expected.encode()):
                st.session_state.authed = True
                st.session_state.just_authed = True
                st.session_state.pop("login_fails", None)
                st.rerun()
            st.session_state.login_fails = fails + 1
            st.html('<p class="login-error" role="alert">That password isn\'t right. Try again.</p>')
    st.html(f'<p class="hero-foot">AI prototype · DA records · {DATA_RANGE}</p>')
    st.stop()


# ----------------------------------------------------------------------------- answer helpers
FOLLOWUP_RE = re.compile(r"^\s*\**follow-?ups?:?\**\s*:?\s*(.+)$", re.IGNORECASE)


def split_followups(text: str) -> tuple[str, list[str]]:
    """Take the model's last 'Follow-ups: a | b | c' line off the answer text."""
    lines = (text or "").rstrip().splitlines()
    for i in range(len(lines) - 1, max(-1, len(lines) - 4), -1):
        m = FOLLOWUP_RE.match(lines[i])
        if m:
            qs = [q.strip(" -•*\"'") for q in m.group(1).split("|")]
            body = "\n".join(lines[:i] + lines[i + 1:]).rstrip()
            return body, [q for q in qs if len(q) > 3][:3]
    return text, []


def visible_text(buf: str) -> str:
    """The part of a still-streaming answer to show: never the 'Follow-ups:' line, even half-written."""
    lines = buf.split("\n")
    for i, line in enumerate(lines):
        if FOLLOWUP_RE.match(line):
            return "\n".join(lines[:i]).rstrip()
    tail = lines[-1].strip().strip("*").strip().lower()
    if tail and "follow-ups:".startswith(tail.replace("followup", "follow-up")):
        buf = "\n".join(lines[:-1]).rstrip()
    return buf + "**" if buf.count("**") % 2 else buf     # close bold that is still being written


def source_line(store: core.Store, chart_id: str) -> str:
    """'Based on <total> <unit> · <years>' for the chart (the chart itself already shows its title)."""
    try:
        sp = store.spec(chart_id)
    except KeyError:
        return ""
    total, unit = None, sp.get("denomLabel") or "records"
    denom, sdenom = sp.get("denom"), sp.get("sdenom")
    nums = [x for x in denom if isinstance(x, (int, float))] if isinstance(denom, list) else []
    if nums:
        # one shared denominator repeated per bar -> that number; otherwise separate groups -> their sum
        total = nums[0] if len(set(nums)) == 1 else sum(nums)
    elif isinstance(sdenom, dict) and sdenom:
        total = sum(v for v in sdenom.values() if isinstance(v, (int, float)))
    parts = []
    if total:
        parts.append(f"Based on {int(total):,} {unit}")
    cats = sp.get("categories") or []
    if sp.get("isYear") in (True, "True") and cats:
        parts.append(f"{cats[0]}–{cats[-1]}")
    parts.append("Norfolk DA public-records extract")
    return " · ".join(parts)


def source_html(text: str) -> str:
    return f'<p class="src">{_html.escape(text)}</p>' if text else ""


def describe_lookup(store: core.Store, entry: dict) -> str | None:
    """One readable line for a data lookup in the tool log: chart title · years."""
    if entry.get("tool") != "get_chart_data":
        return None
    args = entry.get("input") or {}
    try:
        sp = store.spec(args.get("chart_id", ""))
    except KeyError:
        return None
    line = f"<b>{_html.escape(sp['title'])}</b>"
    if sp.get("isYear"):
        lo = args.get("from_year") or sp["categories"][0]
        hi = args.get("to_year") or sp["categories"][-1]
        line += f" <span>· {lo}–{hi}</span>" if str(lo) != str(hi) else f" <span>· {lo}</span>"
    return line


def log_feedback(n: int):
    """Save a thumbs up/down for answer n (session, local CSV, and the app log)."""
    value = st.session_state.get(f"fb_{n}")
    if value is None:
        return
    msgs = st.session_state.messages
    question = next((m["content"] for m in reversed(msgs[:n]) if m["role"] == "user"), "")
    row = [datetime.now(timezone.utc).isoformat(timespec="seconds"), "up" if value == 1 else "down",
           question, msgs[n].get("content", "")[:300]]
    print("FEEDBACK", row, flush=True)                 # visible under Manage app -> logs
    try:
        new = not FEEDBACK_FILE.exists()
        with FEEDBACK_FILE.open("a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time_utc", "rating", "question", "answer_start"])
            w.writerow(row)
    except OSError:
        pass


def ask(question: str):
    """Queue a question (suggestion chip or follow-up) for the next run of the chat page."""
    st.session_state.pending = question


def pick_followup(key: str):
    q = st.session_state.get(key)
    if q:
        st.session_state.pending = q
        st.session_state[key] = None


def draw_chart(store: core.Store, c: dict, key: str, compact: bool = False):
    view = c.get("view")
    if view == "Heatmap":
        html, height = heatmap_html(store, c["chart_id"], c.get("from_year"), c.get("to_year"), c.get("series"))
        if hasattr(st, "iframe"):
            st.iframe(html, height="content")
        else:
            components.html(html, height=height, scrolling=True)
        return
    args = (store, c["chart_id"], c.get("from_year"), c.get("to_year"), c.get("series"))
    kind = kind_for(store.spec(c["chart_id"]), view)      # None = the chart's own type
    if st.session_state.get("chart_style", "Dashboard") == "Dashboard":
        html, height = chart_html(*args, compact=compact, kind=kind)   # built from our data file only
        height = max(260, height - 60)                        # starting guess; the frame then resizes to fit
        if hasattr(st, "iframe"):
            st.iframe(html, height="content")
        else:                                                 # Streamlit before st.iframe existed
            components.html(html, height=height, scrolling=True)
    else:
        from charts import make_figure   # Plotly alternative (needs plotly)
        st.caption(store.spec(c["chart_id"])["title"])
        st.plotly_chart(make_figure(*args), width="stretch", key=key, config={"displaylogo": False})


def user_bubble(text: str):
    """The question, right-aligned in a navy bubble (like a messaging app)."""
    st.markdown(f'<div class="user-row"><div class="user-bubble">{_html.escape(text)}</div></div>',
                unsafe_allow_html=True)


def draw_court_map(store: core.Store, outcome: str | None = None):
    """Interactive District Court service-area map, shaded by the court outcome chart."""
    if not map_available(store):
        return
    html, height = court_map_html(store, outcome)      # built from our data files only
    if hasattr(st, "iframe"):
        st.iframe(html, height="content")
    else:
        components.html(html, height=height, scrolling=True)


def chart_controls(sp: dict, prefix: str = "", start: dict | None = None, tight: bool = False) -> dict:
    """Chart type, year range and series pickers for one chart. Returns draw_chart arguments.
    prefix keeps widget keys unique per chat answer; start = the range/series the answer used;
    tight = chat layout (years and series tucked into a small popover)."""
    start = start or {}
    args = {"chart_id": sp["id"]}
    key = f"{prefix}{sp['id']}"
    opts = view_options(sp)
    # a scatter always needs both of its measures, so it gets no "Show" picker
    names = [x["name"] for x in sp["series"]] if sp.get("kind") != "scatter" else []
    is_year = sp.get("isYear") in (True, "True") and len(sp.get("categories") or []) > 1
    has_filters = is_year or len(names) > 1

    bar = st.container(horizontal=True, vertical_alignment="center") if tight else st.container()
    with bar:
        if len(opts) > 1:
            args["view"] = st.segmented_control("Chart type", opts, default=opts[0], key=f"view_{key}",
                                                label_visibility="collapsed") or opts[0]
        box = (st.popover("Years & series", icon=":material/tune:") if tight else st.container()) \
            if has_filters else None
    if box is None:
        return args

    with box:
        cols = st.columns([3, 2]) if is_year and len(names) > 1 and not tight else [st.container()]
        if is_year:
            years = [int(c) for c in sp["categories"]]
            lo = int(start.get("from_year") or years[0])
            hi = int(start.get("to_year") or years[-1])
            lo, hi = min(max(lo, years[0]), years[-1]), min(max(hi, years[0]), years[-1])
            with cols[0]:
                y0, y1 = st.select_slider("Years", options=years, value=(lo, hi), key=f"yr_{key}")
            args.update(from_year=y0, to_year=y1)
        if len(names) > 1:
            first = [n for n in (start.get("series") or []) if n in names] or names
            with cols[-1]:
                shown = st.multiselect("Show", names, default=first, key=f"ser_{key}",
                                       placeholder="Pick what to show")
            if shown and len(shown) < len(names):
                args["series"] = shown
    return args


AVATAR = ":material/balance:"


def render_extras(msg: dict, n: int, store: core.Store, last: bool):
    """Everything under an answer's text: charts, follow-up chips (latest answer only), feedback, Sources."""
    for j, c in enumerate(msg.get("charts", [])):
        try:
            picked = chart_controls(store.spec(c["chart_id"]), prefix=f"ans{n}_{j}_", start=c, tight=True)
            draw_chart(store, picked, key=f"fig_{n}_{j}", compact=True)
            st.html(source_html(source_line(store, c["chart_id"])))
            if c["chart_id"] == COURT_CHART:          # court outcomes: also show them on the map
                draw_court_map(store)
        except KeyError:
            st.warning(f"Chart {c['chart_id']} is not in the data file.")

    if msg.get("followups") and last:
        st.html('<p class="next-label">Ask next</p>')
        st.pills("Ask next", msg["followups"], key=f"fu_{n}", label_visibility="collapsed",
                 on_change=pick_followup, args=(f"fu_{n}",))

    lookups = [d for d in (describe_lookup(store, t) for t in msg.get("tool_log", [])) if d]
    with st.container(horizontal=True, key=f"actions_{n}", vertical_alignment="center"):
        st.feedback("thumbs", key=f"fb_{n}", on_change=log_feedback, args=(n,))
        if lookups:
            with st.popover("Sources", icon=":material/database:"):
                st.caption("Numbers in this answer were read from:")
                st.html("".join(f'<p class="src-item">{x}</p>' for x in dict.fromkeys(lookups)))
                st.caption("Summary tables behind the dashboard charts; no individual records.")


def render_message(msg: dict, n: int, store: core.Store, last: bool):
    if msg["role"] == "user":
        user_bubble(msg["content"])
        return
    with st.chat_message("assistant", avatar=AVATAR):
        st.markdown(msg["content"])
        render_extras(msg, n, store, last)


def answer(prompt: str, store: core.Store, model: str, on_step=None, on_text=None) -> dict:
    history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.messages[:-1]]
    key = get_api_key()
    if key:
        try:
            ans = core.ask_openrouter(key, store, history, prompt, model=model,
                                      on_step=on_step, on_text=on_text)
            failed = False
        except Exception as e:  # auth, rate limit, network, stream error
            msg = str(e)
            hint = ("Check the API key." if " 401" in msg or " 403" in msg
                    else "Out of credits: add credits on openrouter.ai." if " 402" in msg
                    else "Try again in a moment.")
            ans = core.Answer(f"Couldn't reach the model ({type(e).__name__}). {hint} "
                              "Showing the closest chart instead.",
                              core.offline_answer(store, prompt).charts, [], True)
            failed = True
    else:
        ans, failed = core.offline_answer(store, prompt), False
    body, followups = split_followups(ans.text)
    return {"role": "assistant", "content": body, "charts": ans.charts,
            "tool_log": ans.tool_log, "followups": followups, "error": failed}


# ----------------------------------------------------------------------------- pages
store = load_store()
st.session_state.setdefault("messages", [])
st.session_state.setdefault("chart_style", "Dashboard")
st.session_state.setdefault("model", core.MODELS[0])


def answer_live(prompt: str, n: int) -> dict:
    """Ask the model and show its answer as it is written: a status line that follows each data
    lookup, then the text streaming in, then the chart, follow-ups and Sources once it's done."""
    with st.chat_message("assistant", avatar=AVATAR):
        status = st.status("Looking up the numbers…")
        box = st.empty()
        buf = []

        def on_step(name, args):
            if name == "get_chart_data":
                try:
                    status.update(label=f"Reading: {store.spec(args.get('chart_id', ''))['title']}")
                except KeyError:
                    pass
            elif name == "show_chart":
                status.update(label="Preparing the chart…")

        def on_text(piece):
            if not buf:
                status.update(label="Writing the answer…")
            buf.append(piece)
            box.markdown(visible_text("".join(buf)) + " ▌")

        bot = answer(prompt, store, st.session_state.model, on_step=on_step, on_text=on_text)
        k = sum(t["tool"] == "get_chart_data" for t in bot["tool_log"])
        if bot.get("error"):
            status.update(label="Couldn't reach the model", state="error")
        else:
            status.update(label=f"Checked {k} data table{'s' if k != 1 else ''}" if k else "Done",
                          state="complete")
        box.markdown(bot["content"])
        render_extras(bot, n, store, last=True)
    return bot


def chat_page():
    typed = st.chat_input("Ask a question about Norfolk prosecution data…")
    prompt = typed or st.session_state.pop("pending", None)
    msgs = st.session_state.messages

    if not msgs and not prompt:
        st.html('<div class="hero"><div class="mark">⚖</div>'
                '<h1>Ask about Norfolk County prosecution data</h1>'
                f'<p>Outcomes, dismissals, nolle prosequi, courts and crime types for charges received '
                f'{DATA_RANGE}. Every answer comes with its chart.</p></div>')
        cols = st.columns(2)
        for i, q in enumerate(SUGGESTIONS):
            with cols[i % 2]:
                st.button(q, key=f"sugg_{i}", on_click=ask, args=(q,), width="stretch")
        if not get_api_key():
            st.html('<p class="hero-foot">Offline mode: you\'ll get the closest chart instead of a written '
                    'answer. Add an OpenRouter key under Settings for written answers.</p>')
        return

    last_bot = -1 if prompt else max((i for i, m in enumerate(msgs) if m["role"] == "assistant"), default=-1)
    for n, m in enumerate(msgs):
        render_message(m, n, store, last=(n == last_bot))

    if prompt:
        msgs.append({"role": "user", "content": prompt})
        user_bubble(prompt)
        if get_api_key():
            bot = answer_live(prompt, len(msgs))
        else:                      # offline answers are instant: no progress or streaming needed
            bot = answer(prompt, store, st.session_state.model)
            render_message(bot, len(msgs), store, last=True)
        msgs.append(bot)


def charts_page():
    st.html('<div class="page-title">Charts</div>'
            '<p class="page-sub">Every chart behind the chatbot, grouped by question. Point at a color for '
            'details, click the legend to hide a series, and switch Percent / Count on each chart.</p>')
    sections = {s["q"]: s for s in store.data["sections"]}
    qs = sorted({sp["q"] for sp in store.data["specs"]}, key=lambda q: int(q) if str(q).isdigit() else 99)
    labels = {q: (sections[q]["short"] if q in sections else f"Q{q}") for q in qs}
    pick = st.segmented_control("Question", qs, format_func=lambda q: labels[q], default=qs[0],
                                label_visibility="collapsed") or qs[0]
    if pick in sections:
        s = sections[pick]
        st.html(f'<p class="section-title">{_html.escape(s["title"])}</p>')
        st.caption(f"{s.get('status', '')} · {s.get('summary', '')}")
    for sp in [sp for sp in store.data["specs"] if sp["q"] == pick]:
        draw_chart(store, chart_controls(sp), key=f"explore_{sp['id']}")
        st.html(source_html(source_line(store, sp["id"])))
        if sp["id"] == COURT_CHART:
            draw_court_map(store)


def map_page():
    st.html('<div class="page-title">Court map</div>'
            '<p class="page-sub">Which District Court serves each town, and how case outcomes differ between '
            'them. Pick an outcome above the map; point at or tap an area for its towns and numbers.</p>')
    if map_available(store):
        draw_court_map(store)
    else:
        st.info("Map data not found: run make_court_map.py to build data/court_map.json.")


def about_page():
    st.html('<div class="page-title">About the data</div>'
            f'<p class="page-sub">Norfolk County District Attorney\'s Office public-records extract of charges '
            f'received {DATA_RANGE}.</p>')
    kpis = [k for k in store.data.get("kpis", []) if k["label"] in KPI_LABELS]
    if kpis:
        cols = st.columns(len(kpis))
        for c, k in zip(cols, kpis):
            c.metric(KPI_LABELS[k["label"]], k["value"], help=k["label"])

    st.html('<p class="section-label">Source</p>')
    st.markdown("File `NFK-Data-final-2017-2025_redacted.csv`. The chatbot and charts use only summary "
                "tables built from this file; no individual records are shown.")
    st.markdown("Court service-area boundaries: [eledroos/norfolk-district-court-service-areas]"
                "(https://github.com/eledroos/norfolk-district-court-service-areas), built from MassGIS town "
                "boundaries and Trial Court town lists (verified Nov 30, 2026). Simplified for display.")

    st.html('<p class="section-label">What each question covers</p>')
    for s in store.data["sections"]:
        st.markdown(f"**{s['short']}** · {s.get('status', '')}  \n{s.get('summary', '')}")

    st.html('<p class="section-label">What the data can’t answer</p>')
    st.markdown(
        "- Victim characteristics (the extract has no victim records)\n"
        "- Results by town (police agencies can't be mapped to the town where an incident happened)\n"
        "- Bail and pretrial detention (withheld from this extract)\n"
        "- Sentencing, defendant race or sex, and per-capita rates (not part of these questions yet)\n"
        "- Anything about a specific person, case or docket")

    st.html('<p class="section-label">Method</p>')
    st.markdown(
        "- Counts are charge rows or cases as labeled on each chart; every percentage shows its denominator.\n"
        "- Missing values are kept separate from explicit \"unknown\" codes.\n"
        "- Groups (for example DV and sexual assault cases) can overlap, so they must not be added together.\n"
        "- The chatbot reads the numbers behind these charts through a lookup tool and is instructed "
        "never to state a number it didn't look up. It's an AI prototype: check key numbers against the chart.")
    if store.data.get("footer"):
        st.caption(store.data["footer"])


def new_chat():
    st.session_state.messages = []
    for k in [k for k in st.session_state if str(k).startswith(("fb_", "fu_", "view_ans", "yr_ans", "ser_ans"))]:
        del st.session_state[k]


pages = [st.Page(chat_page, title="Chat", icon=":material/chat_bubble:", default=True),
         st.Page(charts_page, title="Charts", icon=":material/bar_chart:"),
         st.Page(map_page, title="Court map", icon=":material/map:"),
         st.Page(about_page, title="About the data", icon=":material/info:")]
pg = st.navigation(pages, position="hidden")
require_password()

with st.sidebar:
    st.html('<div class="brand"><div class="mark">⚖</div><div>'
            '<div class="name">Norfolk Prosecution Data</div>'
            f'<div class="tag">DA records · {DATA_RANGE} · prototype</div></div></div>')
    if st.button("New chat", icon=":material/edit_square:", type="primary", width="stretch", on_click=new_chat):
        st.switch_page(pages[0])
    st.html('<p class="side-label">Browse</p>')
    for p in pages:
        st.page_link(p)

    st.html('<p class="side-label">Settings</p>')
    key = get_api_key()
    with st.expander("Model and display", icon=":material/tune:"):
        if not key:
            entered = st.text_input("OpenRouter API key", type="password",
                                    help="Kept only for this browser session. Or put OPENROUTER_API_KEY in .env.")
            if entered:
                st.session_state.api_key = entered.strip()
                st.rerun()
        st.selectbox("Model", core.MODELS, key="model", help="Low-cost models only during development.")
        st.radio("Chart style", ["Dashboard", "Plotly"], key="chart_style", horizontal=True,
                 help="Dashboard: same interactive charts as norfolk_dashboard.html. Plotly: standard Plotly charts.")
    st.html(f'<p class="side-note"><span class="dot" style="background:{"#14a38b" if key else "#d4a017"}"></span>'
            + ("Written answers on" if key else "Offline: showing charts only") + "</p>")

pg.run()
