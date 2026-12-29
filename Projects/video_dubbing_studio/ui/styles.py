"""Visual design: a cinematic neon dashboard (aurora background, glass cards, gradient accents, pipeline stepper)."""

from __future__ import annotations

import html

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@600;800;900&family=Inter:wght@400;500;600;700&display=swap');

:root {--pink:#ff2d95; --violet:#8b5cf6; --cyan:#22d3ee; --gold:#fbbf24; --glass:rgba(23,18,52,.62); --line:rgba(167,139,250,.28);}

[data-testid="stAppViewContainer"] {
  font-family:'Inter', sans-serif;
  background:
    radial-gradient(900px 500px at 8% -5%, rgba(255,45,149,.28), transparent 60%),
    radial-gradient(900px 600px at 100% 0%, rgba(34,211,238,.22), transparent 60%),
    radial-gradient(1000px 700px at 50% 110%, rgba(139,92,246,.30), transparent 60%),
    #07060f;
  background-attachment: fixed;
}
[data-testid="stHeader"] {background: transparent;}
.block-container {padding-top: 2.4rem; padding-bottom: 3rem; max-width: 1320px;}

/* hero */
.hero {position:relative; overflow:hidden; border-radius:24px; padding:2rem 2.2rem 1.6rem; margin-bottom:1.1rem;
  background:linear-gradient(120deg, rgba(255,45,149,.20), rgba(139,92,246,.20), rgba(34,211,238,.18));
  border:1px solid var(--line); box-shadow:0 20px 60px rgba(0,0,0,.55), inset 0 0 60px rgba(139,92,246,.15);}
.hero::before {content:""; position:absolute; inset:-60%; z-index:0;
  background:conic-gradient(from 0deg, transparent, rgba(255,45,149,.22), transparent 30%, rgba(34,211,238,.22), transparent 60%);
  animation:spin 14s linear infinite;}
.hero > * {position:relative; z-index:1;}
.hero p.studio-title {font-family:'Orbitron', sans-serif; font-size:2.7rem !important; font-weight:900; letter-spacing:.06em; margin:0; line-height:1.15;
  background:linear-gradient(90deg, var(--pink), var(--violet), var(--cyan), var(--gold), var(--pink)); background-size:300% 100%;
  -webkit-background-clip:text; background-clip:text; color:transparent; animation:flow 7s linear infinite;
  filter:drop-shadow(0 0 18px rgba(255,45,149,.45));}
.studio-sub {opacity:.85; margin:.45rem 0 0; font-size:1.08rem;}
.eq {display:flex; gap:4px; align-items:flex-end; height:30px; margin-top:1rem;}
.eq span {width:5px; border-radius:3px; background:linear-gradient(180deg, var(--cyan), var(--pink)); animation:bounce 1.1s ease-in-out infinite;}

/* pipeline stepper */
.stepper {display:flex; flex-wrap:wrap; gap:.5rem; margin-bottom:1.4rem;}
.step {flex:1 1 120px; text-align:center; padding:.55rem .4rem; border-radius:14px; font-size:.72rem; font-weight:700; letter-spacing:.04em;
  text-transform:uppercase; background:var(--glass); border:1px solid var(--line); opacity:.6;}
.step.done {opacity:1; border-color:rgba(34,211,238,.8); background:linear-gradient(135deg, rgba(34,211,238,.25), rgba(16,185,129,.18));
  box-shadow:0 0 18px rgba(34,211,238,.35);}
.step.active {opacity:1; border-color:var(--pink); background:linear-gradient(135deg, rgba(255,45,149,.45), rgba(139,92,246,.45));
  animation:pulse 1.8s ease-in-out infinite;}

/* section headings */
h3 {font-family:'Orbitron', sans-serif !important; letter-spacing:.03em; border-left:5px solid var(--pink); padding-left:.8rem !important;
  text-shadow:0 0 22px rgba(139,92,246,.7);}

/* metric cards */
.metric-card {background:var(--glass); backdrop-filter:blur(14px); border:1px solid var(--line); border-radius:18px; padding:1rem 1.1rem;
  height:100%; position:relative; overflow:hidden; transition:transform .2s, box-shadow .2s;}
.metric-card::after {content:""; position:absolute; left:0; right:0; bottom:0; height:3px; background:linear-gradient(90deg, var(--pink), var(--violet), var(--cyan));}
.metric-card:hover {transform:translateY(-4px); box-shadow:0 14px 32px rgba(139,92,246,.4);}
.metric-card .label {font-size:.7rem; opacity:.65; text-transform:uppercase; letter-spacing:.12em;}
.metric-card .value {font-size:1.25rem; font-weight:700; margin-top:.25rem; overflow-wrap:anywhere;}

/* sidebar */
[data-testid="stSidebar"] {background:linear-gradient(180deg, #170b33 0%, #0b0920 55%, #061722 100%); border-right:1px solid var(--line);}
[data-testid="stSidebar"] [role="radiogroup"] label {width:100%; padding:.55rem .7rem; margin:.12rem 0; border-radius:12px;
  border:1px solid transparent; transition:all .18s;}
[data-testid="stSidebar"] [role="radiogroup"] label:hover {background:rgba(139,92,246,.22); transform:translateX(4px);}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {background:linear-gradient(90deg, rgba(255,45,149,.38), rgba(139,92,246,.22));
  border-color:rgba(255,45,149,.7); box-shadow:0 0 18px rgba(255,45,149,.3);}

/* buttons */
.stButton > button, .stDownloadButton > button {border-radius:14px; font-weight:700; border:1px solid var(--line); background:var(--glass); transition:all .2s;}
.stButton > button:hover, .stDownloadButton > button:hover {transform:translateY(-2px); border-color:var(--cyan); box-shadow:0 0 22px rgba(34,211,238,.45);}
button[data-testid="stBaseButton-primary"] {background:linear-gradient(90deg, var(--pink), var(--violet), var(--cyan), var(--pink)) !important;
  background-size:300% 100% !important; border:0 !important; color:#fff !important; animation:flow 6s linear infinite;
  box-shadow:0 8px 26px rgba(255,45,149,.45);}
.stButton > button:disabled {filter:grayscale(.8); opacity:.45; box-shadow:none; transform:none;}

/* uploader, containers, media */
[data-testid="stFileUploaderDropzone"] {background:var(--glass); border:2px dashed var(--violet); border-radius:20px; padding:1.6rem;}
[data-testid="stFileUploaderDropzone"]:hover {border-color:var(--pink); box-shadow:0 0 30px rgba(255,45,149,.35);}
[data-testid="stExpander"] details {border-radius:16px; background:var(--glass);}
[data-testid="stAlert"] {border-radius:14px; backdrop-filter:blur(10px);}
[data-testid="stDataFrame"] {border:1px solid var(--line); border-radius:14px; overflow:hidden;}
video {border-radius:18px; border:1px solid var(--line); box-shadow:0 18px 50px rgba(139,92,246,.4);}

@keyframes spin {to {transform:rotate(360deg);}}
@keyframes flow {to {background-position:300% 0;}}
@keyframes pulse {50% {box-shadow:0 0 28px rgba(255,45,149,.8);}}
@keyframes bounce {0%,100% {height:6px;} 50% {height:30px;}}
@media (prefers-reduced-motion: reduce) {*, *::before {animation:none !important;}}
</style>
"""


def apply() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def header(pages: list[str], active: str, done: set[str]) -> None:
    bars = "".join(f'<span style="animation-delay:{(i * 7 % 11) / 10:.1f}s"></span>' for i in range(36))
    st.markdown(
        '<div class="hero"><p class="studio-title">AI VIDEO DUBBING STUDIO</p>'
        '<p class="studio-sub">Transform any video into a professionally narrated and dubbed video using AI.</p>'
        f'<div class="eq">{bars}</div></div>',
        unsafe_allow_html=True,
    )
    steps = "".join(
        f'<div class="step {"active" if p == active else "done" if p in done else ""}">{html.escape(p)}</div>' for p in pages
    )
    st.markdown(f'<div class="stepper">{steps}</div>', unsafe_allow_html=True)


def metric(label: str, value: str) -> str:
    return f'<div class="metric-card"><div class="label">{html.escape(label)}</div><div class="value">{html.escape(value)}</div></div>'


def metrics_row(items: list[tuple[str, str]]) -> None:
    columns = st.columns(len(items))
    for column, (label, value) in zip(columns, items):
        column.markdown(metric(label, value), unsafe_allow_html=True)
