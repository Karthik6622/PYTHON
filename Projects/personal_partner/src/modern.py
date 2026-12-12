"""Modern look: soft glass cards, animated typing dots and a voice equaliser instead of plain spinners."""

from __future__ import annotations

MODERN_CSS = """
<style>
@keyframes ks-rise { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: none; } }
@keyframes ks-dot { 0%, 80%, 100% { transform: scale(.55); opacity: .35; } 40% { transform: scale(1); opacity: 1; } }
@keyframes ks-bar { 0%, 100% { transform: scaleY(.25); } 50% { transform: scaleY(1); } }
@keyframes ks-shimmer { 0% { background-position: -300px 0; } 100% { background-position: 300px 0; } }

[data-testid="stChatMessage"] {
  animation: ks-rise .28s ease-out both;
  background: linear-gradient(135deg, rgba(168,85,247,.10), rgba(99,102,241,.06)) !important;
  border: 1px solid rgba(168,85,247,.22);
  border-radius: 1.1rem;
  backdrop-filter: blur(10px);
  box-shadow: 0 6px 24px rgba(8,4,15,.45);
}
[data-testid="stChatInput"] { border-radius: 1.4rem; box-shadow: 0 0 0 1px rgba(168,85,247,.35), 0 10px 30px rgba(168,85,247,.12); }
.stButton > button, .stDownloadButton > button { border-radius: .8rem; transition: transform .15s ease, box-shadow .15s ease; }
.stButton > button:hover { transform: translateY(-1px); box-shadow: 0 8px 22px rgba(168,85,247,.28); }
[data-testid="stSidebar"] { backdrop-filter: blur(12px); }

.ks-typing { display: inline-flex; align-items: center; gap: .55rem; padding: .35rem .2rem; color: #c9b6ee; font-size: .92rem; }
.ks-typing i { width: .5rem; height: .5rem; border-radius: 50%; background: linear-gradient(135deg, #c084fc, #818cf8); display: inline-block; animation: ks-dot 1.2s infinite ease-in-out; }
.ks-typing i:nth-child(2) { animation-delay: .18s; }
.ks-typing i:nth-child(3) { animation-delay: .36s; }

.ks-voice-loading { display: inline-flex; align-items: center; gap: .7rem; padding: .55rem .9rem; border-radius: 999px;
  background: rgba(168,85,247,.12); border: 1px solid rgba(168,85,247,.3); color: #e4d6ff; font-size: .9rem; }
.ks-voice-loading span { display: inline-flex; align-items: flex-end; gap: 3px; height: 1.1rem; }
.ks-voice-loading b { width: 3px; height: 100%; border-radius: 2px; background: linear-gradient(#c084fc, #818cf8); transform-origin: bottom; animation: ks-bar 1s infinite ease-in-out; }
.ks-voice-loading b:nth-child(2) { animation-delay: .12s; } .ks-voice-loading b:nth-child(3) { animation-delay: .24s; }
.ks-voice-loading b:nth-child(4) { animation-delay: .36s; } .ks-voice-loading b:nth-child(5) { animation-delay: .48s; }

.ks-skeleton { height: .8rem; margin: .45rem 0; border-radius: .4rem; max-width: 92%;
  background: linear-gradient(90deg, rgba(168,85,247,.10) 25%, rgba(168,85,247,.28) 50%, rgba(168,85,247,.10) 75%); background-size: 600px 100%; animation: ks-shimmer 1.4s infinite linear; }
@media (prefers-reduced-motion: reduce) { * { animation-duration: .01ms !important; animation-iteration-count: 1 !important; } }
</style>
"""

TYPING_HTML = '<div class="ks-typing"><i></i><i></i><i></i><span>{label}</span></div>'
VOICE_LOADING_HTML = '<div class="ks-voice-loading"><span><b></b><b></b><b></b><b></b><b></b></span>Preparing the voice…</div>'
