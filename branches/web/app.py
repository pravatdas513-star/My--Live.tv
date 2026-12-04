"""
BRANCH: web
Minimalist MyLiveTV Progressive Web App (PWA):
Live video player, Language & Subtitle selectors, Install App button, and 3-channel switcher (Now & Next only).
"""
import struct
import zlib
from functools import lru_cache
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, Response

router = APIRouter(tags=["web"])


@lru_cache(maxsize=4)
def _make_png_icon(size: int) -> bytes:
    bg = (15, 23, 42, 255)
    accent = (56, 189, 248, 255)
    white = (248, 250, 252, 255)

    pad = size // 6
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            in_frame = pad <= x < size - pad and pad <= y < size - pad
            in_inner = (pad + size // 14) <= x < (size - pad - size // 14) and (pad + size // 14) <= y < (size - pad - size // 14)
            cx, cy = x - size // 2, y - size // 2
            in_play = (-size // 10 <= cx <= size // 8) and (abs(cy) <= (size // 8 - cx) * 0.65)
            if in_play:
                row.extend(white)
            elif in_frame and not in_inner:
                row.extend(accent)
            else:
                row.extend(bg)
        rows.append(bytes(row))

    raw_data = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack("!I", len(data))
            + tag
            + data
            + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_data, 6))
        + chunk(b"IEND", b"")
    )


@router.get("/icon-192.png")
async def icon_192():
    return Response(content=_make_png_icon(192), media_type="image/png")


@router.get("/icon-512.png")
async def icon_512():
    return Response(content=_make_png_icon(512), media_type="image/png")


@router.get("/manifest.json")
async def pwa_manifest():
    return JSONResponse(
        content={
            "name": "MyLiveTV — 24x7 Cartoon & Anime TV",
            "short_name": "MyLiveTV",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#0b1120",
            "theme_color": "#0f172a",
            "icons": [
                {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
                {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
            ],
        },
        media_type="application/manifest+json",
    )


@router.get("/sw.js")
async def service_worker():
    js = """
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(clients.claim()));
self.addEventListener('fetch', (e) => {
  if (e.request.url.includes('/api/stream/')) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});
"""
    return Response(content=js.strip(), media_type="application/javascript")


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="theme-color" content="#0f172a" />
  <title>MyLiveTV</title>
  <link rel="manifest" href="/manifest.json" />
  <link rel="icon" href="/icon-192.png" />
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: #0b1120;
      color: #f8fafc;
      min-height: 100vh;
      padding-bottom: 32px;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 14px 18px;
      background: #0f172a;
      border-bottom: 1px solid #1e293b;
      position: sticky;
      top: 0;
      z-index: 20;
    }
    header h1 { font-size: 1.2rem; font-weight: 700; color: #38bdf8; }
    #installBtn {
      background: #38bdf8;
      color: #0b1120;
      border: none;
      padding: 8px 15px;
      border-radius: 8px;
      font-weight: 700;
      font-size: 0.88rem;
      cursor: pointer;
    }
    .container { max-width: 900px; margin: 16px auto; padding: 0 14px; }
    .player-wrap {
      background: #000;
      border: 1px solid #1e293b;
      border-radius: 12px;
      overflow: hidden;
      margin-bottom: 16px;
    }
    video {
      width: 100%;
      aspect-ratio: 16 / 9;
      display: block;
      background: #000;
    }
    .now-bar {
      background: #0f172a;
      padding: 12px 14px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 10px;
    }
    .now-info { display: flex; flex-direction: column; gap: 2px; }
    .now-title { font-size: 1.05rem; font-weight: 700; }
    .next-title { font-size: 0.86rem; color: #94a3b8; }
    .track-controls {
      display: flex;
      gap: 8px;
      flex-wrap: wrap;
    }
    .track-btn {
      background: #1e293b;
      color: #f8fafc;
      border: 1px solid #334155;
      padding: 6px 12px;
      border-radius: 8px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
    }
    .track-btn:hover { border-color: #38bdf8; color: #38bdf8; }
    .track-msg {
      display: none;
      background: #1e293b;
      color: #cbd5e1;
      padding: 8px 14px;
      font-size: 0.82rem;
      border-top: 1px solid #334155;
    }
    .channels {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px;
    }
    .ch-card {
      background: #111827;
      border: 2px solid #1e293b;
      border-radius: 12px;
      padding: 14px;
      cursor: pointer;
      transition: border-color 0.15s;
    }
    .ch-card.active { border-color: #38bdf8; background: #172554; }
    .ch-name { font-size: 1rem; font-weight: 700; color: #38bdf8; margin-bottom: 6px; }
    .ch-now { font-size: 0.94rem; font-weight: 600; color: #f8fafc; }
    .ch-next { font-size: 0.82rem; color: #94a3b8; margin-top: 4px; }
    .install-tip {
      display: none;
      background: #1e293b;
      border: 1px solid #38bdf8;
      border-radius: 10px;
      padding: 10px 12px;
      margin-bottom: 12px;
      font-size: 0.85rem;
    }
  </style>
</head>
<body>
  <header>
    <h1>MyLiveTV</h1>
    <button id="installBtn">Install App</button>
  </header>

  <div class="container">
    <div class="install-tip" id="installTip"></div>

    <div class="player-wrap">
      <video id="tvPlayer" controls autoplay playsinline></video>
      <div class="now-bar">
        <div class="now-info">
          <div class="now-title" id="nowTitle">Now: Loading...</div>
          <div class="next-title" id="nextTitle">Next: —</div>
        </div>
        <div class="track-controls">
          <button class="track-btn" id="langBtn">Audio: Default</button>
          <button class="track-btn" id="subBtn">CC: Off</button>
        </div>
      </div>
      <div class="track-msg" id="trackMsg"></div>
    </div>

    <div class="channels" id="channelGrid"></div>
  </div>

  <script>
    let selectedCh = "1";
    let nowData = null;
    let currentKey = "";
    let pendingSeek = 0;
    let needsSeek = false;
    let deferredPrompt = null;
    let activeAudioIdx = 0;
    let activeSubIdx = -1;

    const player = document.getElementById('tvPlayer');
    const langBtn = document.getElementById('langBtn');
    const subBtn = document.getElementById('subBtn');
    const trackMsg = document.getElementById('trackMsg');

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js').catch(() => {});
    }

    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault();
      deferredPrompt = e;
    });

    window.addEventListener('appinstalled', () => {
      deferredPrompt = null;
      document.getElementById('installBtn').textContent = 'App Installed';
      document.getElementById('installTip').style.display = 'none';
    });

    document.getElementById('installBtn').addEventListener('click', async () => {
      const tip = document.getElementById('installTip');
      if (deferredPrompt) {
        deferredPrompt.prompt();
        await deferredPrompt.userChoice;
        deferredPrompt = null;
      } else {
        tip.textContent = 'Tap your browser menu (⋮ or Share) and select "Install app" or "Add to Home screen".';
        tip.style.display = 'block';
      }
    });

    function showTrackNote(msg) {
      trackMsg.textContent = msg;
      trackMsg.style.display = 'block';
      clearTimeout(window._tNote);
      window._tNote = setTimeout(() => { trackMsg.style.display = 'none'; }, 4000);
    }

    function resetTrackButtons() {
      activeAudioIdx = 0;
      activeSubIdx = -1;
      langBtn.textContent = 'Audio: Default';
      subBtn.textContent = 'CC: Off';
    }

    function applyLiveSeek() {
      if (!needsSeek || !isFinite(player.duration) || player.duration <= 0) return;
      const target = pendingSeek > 0 ? (pendingSeek % player.duration) : 0;
      if (target > 1 && Math.abs(player.currentTime - target) > 3) {
        try {
          player.currentTime = target;
        } catch (e) {}
      }
    }

    langBtn.addEventListener('click', () => {
      const tracks = player.audioTracks;
      if (!tracks || tracks.length <= 1) {
        showTrackNote('Only 1 audio track exposed by browser for this video.');
        return;
      }
      activeAudioIdx = (activeAudioIdx + 1) % tracks.length;
      for (let i = 0; i < tracks.length; i++) {
        tracks[i].enabled = (i === activeAudioIdx);
      }
      const label = tracks[activeAudioIdx].label || tracks[activeAudioIdx].language || `Track ${activeAudioIdx + 1}`;
      langBtn.textContent = `Audio: ${label}`;
      showTrackNote(`Switched audio to ${label}`);
    });

    subBtn.addEventListener('click', () => {
      const tracks = player.textTracks;
      if (!tracks || tracks.length === 0) {
        showTrackNote('No subtitle tracks exposed by browser for this video.');
        return;
      }
      activeSubIdx++;
      if (activeSubIdx >= tracks.length) activeSubIdx = -1;
      for (let i = 0; i < tracks.length; i++) {
        tracks[i].mode = (i === activeSubIdx) ? 'showing' : 'disabled';
      }
      if (activeSubIdx === -1) {
        subBtn.textContent = 'CC: Off';
        showTrackNote('Subtitles turned off');
      } else {
        const label = tracks[activeSubIdx].label || tracks[activeSubIdx].language || `Sub ${activeSubIdx + 1}`;
        subBtn.textContent = `CC: ${label}`;
        showTrackNote(`Subtitles: ${label}`);
      }
    });

    player.addEventListener('loadedmetadata', () => {
      resetTrackButtons();
      applyLiveSeek();
      player.play().catch(() => {});
    });

    player.addEventListener('canplay', () => {
      if (needsSeek) {
        applyLiveSeek();
        needsSeek = false;
      }
    });

    function loadStream(cid, ch) {
      const key = `${cid}:${ch.message_id || 'none'}`;
      if (key === currentKey) return;
      currentKey = key;

      if (!ch.message_id) {
        needsSeek = false;
        player.removeAttribute('src');
        player.load();
        return;
      }
      pendingSeek = ch.seek_seconds || 0;
      needsSeek = pendingSeek > 0;
      player.src = `/api/stream/${cid}?m=${ch.message_id}`;
      player.load();
    }

    function render() {
      if (!nowData) return;
      const grid = document.getElementById('channelGrid');
      grid.innerHTML = '';

      Object.entries(nowData.channels).forEach(([cid, ch]) => {
        const card = document.createElement('div');
        card.className = 'ch-card' + (cid === selectedCh ? ' active' : '');
        card.innerHTML = `
          <div class="ch-name">CH ${cid} • ${ch.channel_name}</div>
          <div class="ch-now">Now: ${ch.show}</div>
          <div class="ch-next">Next: ${ch.next_show}</div>
        `;
        card.onclick = () => {
          selectedCh = cid;
          render();
        };
        grid.appendChild(card);
      });

      const active = nowData.channels[selectedCh];
      if (active) {
        document.getElementById('nowTitle').textContent = `Now: ${active.show}`;
        document.getElementById('nextTitle').textContent = `Next: ${active.next_show}`;
        loadStream(selectedCh, active);
      }
    }

    async function refresh() {
      try {
        const res = await fetch('/api/schedule/now');
        nowData = await res.json();
        render();
      } catch (e) {}
    }

    refresh();
    setInterval(refresh, 30000);
  </script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse)
async def home_page():
    return HTMLResponse(content=HTML_PAGE)
