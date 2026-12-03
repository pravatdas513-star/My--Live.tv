"""
BRANCH: web
Serves the MyLiveTV Progressive Web App (PWA) with a built-in Install App button,
live 3-channel switcher, and 24-hour IST TV Guide.
"""
import struct
import zlib
from functools import lru_cache
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, Response

router = APIRouter(tags=["web"])


@lru_cache(maxsize=4)
def _make_png_icon(size: int) -> bytes:
    """Generate a solid branded PNG icon in memory (zero external deps) for PWA installability."""
    bg = (15, 23, 42, 255)      # #0f172a
    accent = (56, 189, 248, 255) # #38bdf8
    white = (248, 250, 252, 255)

    pad = size // 6
    rows = []
    for y in range(size):
        row = bytearray([0])  # filter type 0
        for x in range(size):
            # Simple TV frame + play triangle feel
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
const CACHE_NAME = 'mylivetv-v1';
self.addEventListener('install', (e) => {
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(clients.claim());
});
self.addEventListener('fetch', (e) => {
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
  <title>MyLiveTV — Live Cartoon & Anime Channels</title>
  <link rel="manifest" href="/manifest.json" />
  <link rel="icon" href="/icon-192.png" />
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: #0b1120;
      color: #f8fafc;
      min-height: 100vh;
      padding-bottom: 40px;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 14px 20px;
      background: #0f172a;
      border-bottom: 1px solid #1e293b;
      position: sticky;
      top: 0;
      z-index: 20;
    }
    .brand { display: flex; align-items: center; gap: 10px; }
    .brand h1 { font-size: 1.2rem; font-weight: 700; color: #38bdf8; }
    .clock { font-size: 0.85rem; color: #94a3b8; }
    #installBtn {
      background: #38bdf8;
      color: #0b1120;
      border: none;
      padding: 9px 16px;
      border-radius: 8px;
      font-weight: 700;
      font-size: 0.9rem;
      cursor: pointer;
      transition: opacity 0.2s;
    }
    #installBtn:hover { opacity: 0.9; }
    .container { max-width: 960px; margin: 20px auto; padding: 0 16px; }
    .screen {
      background: linear-gradient(135deg, #1e293b, #0f172a);
      border: 1px solid #334155;
      border-radius: 14px;
      padding: 28px 20px;
      text-align: center;
      margin-bottom: 20px;
    }
    .live-badge {
      display: inline-block;
      background: #ef4444;
      color: #fff;
      font-size: 0.72rem;
      font-weight: 700;
      padding: 3px 9px;
      border-radius: 999px;
      letter-spacing: 0.5px;
      margin-bottom: 10px;
    }
    .screen h2 { font-size: 1.6rem; margin-bottom: 6px; }
    .screen p { color: #cbd5e1; font-size: 0.95rem; margin-bottom: 6px; }
    .screen .meta { font-size: 0.82rem; color: #94a3b8; margin-top: 10px; }
    .channels {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 14px;
      margin-bottom: 24px;
    }
    .ch-card {
      background: #111827;
      border: 2px solid #1e293b;
      border-radius: 12px;
      padding: 16px;
      cursor: pointer;
      transition: border-color 0.2s, transform 0.15s;
    }
    .ch-card:hover { border-color: #38bdf8; transform: translateY(-2px); }
    .ch-card.active { border-color: #38bdf8; background: #172554; }
    .ch-num { font-size: 0.75rem; color: #38bdf8; font-weight: 700; text-transform: uppercase; }
    .ch-name { font-size: 1.1rem; font-weight: 700; margin: 4px 0 8px; }
    .ch-show { font-size: 0.95rem; color: #f8fafc; font-weight: 600; }
    .ch-slot { font-size: 0.8rem; color: #94a3b8; margin-top: 4px; }
    .guide-box {
      background: #0f172a;
      border: 1px solid #1e293b;
      border-radius: 12px;
      padding: 16px;
    }
    .guide-box h3 { font-size: 1rem; margin-bottom: 12px; color: #38bdf8; }
    .guide-list { display: grid; gap: 8px; max-height: 320px; overflow-y: auto; }
    .guide-row {
      display: flex;
      justify-content: space-between;
      padding: 8px 10px;
      background: #111827;
      border-radius: 8px;
      font-size: 0.88rem;
    }
    .guide-time { color: #94a3b8; font-variant-numeric: tabular-nums; }
    .install-tip {
      display: none;
      background: #1e293b;
      border: 1px solid #38bdf8;
      border-radius: 10px;
      padding: 12px 14px;
      margin-bottom: 16px;
      font-size: 0.88rem;
      color: #e2e8f0;
    }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <h1>MyLiveTV</h1>
      <span class="clock" id="istClock">Loading IST...</span>
    </div>
    <button id="installBtn">Install App</button>
  </header>

  <div class="container">
    <div class="install-tip" id="installTip"></div>

    <div class="screen" id="playerScreen">
      <span class="live-badge">LIVE 24x7</span>
      <h2 id="activeShow">Loading channel...</h2>
      <p id="activeChannelName">—</p>
      <div class="meta" id="activeMeta">Syncing with broadcast clock...</div>
    </div>

    <div class="channels" id="channelGrid"></div>

    <div class="guide-box">
      <h3 id="guideTitle">24-Hour Schedule (IST)</h3>
      <div class="guide-list" id="guideList">Loading guide...</div>
    </div>
  </div>

  <script>
    let selectedCh = "1";
    let nowData = null;
    let guideData = null;
    let deferredPrompt = null;

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js').catch(() => {});
    }

    window.addEventListener('beforeinstallprompt', (e) => {
      e.preventDefault();
      deferredPrompt = e;
      document.getElementById('installBtn').textContent = 'Install App';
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
        const choice = await deferredPrompt.userChoice;
        if (choice.outcome === 'accepted') {
          document.getElementById('installBtn').textContent = 'Installing...';
        }
        deferredPrompt = null;
      } else {
        tip.textContent = 'If the install popup did not open automatically, tap your browser menu (⋮ or Share) and select "Install app" or "Add to Home screen".';
        tip.style.display = 'block';
      }
    });

    function render() {
      if (!nowData) return;
      document.getElementById('istClock').textContent = nowData.ist_time;

      const grid = document.getElementById('channelGrid');
      grid.innerHTML = '';

      Object.entries(nowData.channels).forEach(([cid, ch]) => {
        const card = document.createElement('div');
        card.className = 'ch-card' + (cid === selectedCh ? ' active' : '');
        card.innerHTML = `
          <div class="ch-num">Channel ${cid}</div>
          <div class="ch-name">${ch.channel_name}</div>
          <div class="ch-show">Now: ${ch.show}</div>
          <div class="ch-slot">${ch.slot_start} – ${ch.slot_end} IST • Next: ${ch.next_show}</div>
        `;
        card.onclick = () => { selectedCh = cid; render(); };
        grid.appendChild(card);
      });

      const active = nowData.channels[selectedCh];
      if (active) {
        document.getElementById('activeShow').textContent = active.show;
        document.getElementById('activeChannelName').textContent = `Channel ${selectedCh} • ${active.channel_name}`;
        const vidState = active.message_id ? `Vault Video #${active.message_id}` : 'Schedule live • Vault video links pending';
        document.getElementById('activeMeta').textContent =
          `${active.slot_start} – ${active.slot_end} IST | Up Next: ${active.next_show} | ${vidState}`;
      }

      if (guideData && guideData.channels[selectedCh]) {
        const g = guideData.channels[selectedCh];
        document.getElementById('guideTitle').textContent = `${g.name} — 24-Hour Guide (IST)`;
        const list = document.getElementById('guideList');
        list.innerHTML = g.slots.map(s => `
          <div class="guide-row">
            <span class="guide-time">${s.start} – ${s.end}</span>
            <span>${s.show}</span>
          </div>
        `).join('');
      }
    }

    async function refresh() {
      try {
        const [nRes, gRes] = await Promise.all([
          fetch('/api/schedule/now'),
          guideData ? Promise.resolve(null) : fetch('/api/schedule/guide')
        ]);
        nowData = await nRes.json();
        if (gRes) guideData = await gRes.json();
        render();
      } catch (err) {
        document.getElementById('activeMeta').textContent = 'Reconnecting to server...';
      }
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
