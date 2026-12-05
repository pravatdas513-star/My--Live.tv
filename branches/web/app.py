"""
BRANCH: web
Minimalist MyLiveTV PWA: 100% Browser-Direct Telegram streaming (0 MB Render video bandwidth),
scrub-locked Live TV player with inside-screen overlay controls and true fullscreen.
"""
import struct
import zlib
from functools import lru_cache
from fastapi import APIRouter
from fastapi.responses import HTMLResponse, JSONResponse, Response

router = APIRouter(tags=["web"])


@lru_cache(maxsize=4)
def _make_png_icon(size: int) -> bytes:
    bg, accent, white = (15, 23, 42, 255), (56, 189, 248, 255), (248, 250, 252, 255)
    pad = size // 6
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            in_frame = pad <= x < size - pad and pad <= y < size - pad
            in_inner = (pad + size // 14) <= x < (size - pad - size // 14) and (pad + size // 14) <= y < (size - pad - size // 14)
            cx, cy = x - size // 2, y - size // 2
            in_play = (-size // 10 <= cx <= size // 8) and (abs(cy) <= (size // 8 - cx) * 0.65)
            row.extend(white if in_play else (accent if (in_frame and not in_inner) else bg))
        rows.append(bytes(row))
    raw_data = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw_data, 6)) + chunk(b"IEND", b"")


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
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if (url.pathname.startsWith('/direct-stream/')) {
    e.respondWith(handleDirectStream(e.request, url));
    return;
  }
  if (url.pathname.startsWith('/api/')) return;
  e.respondWith(fetch(e.request, { cache: 'no-store' }).catch(() => caches.match(e.request)));
});

async function handleDirectStream(request, url) {
  const parts = url.pathname.split('/').filter(Boolean);
  const vaultId = Number(parts[1]);
  const msgId = Number(parts[2]);
  const rangeHeader = request.headers.get('range') || 'bytes=0-';

  const allClients = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
  const client = allClients[0];
  if (!client) {
    return new Response('No active player window', { status: 503 });
  }

  return new Promise((resolve) => {
    const channel = new MessageChannel();
    channel.port1.onmessage = (ev) => {
      const data = ev.data;
      if (!data || data.error) {
        resolve(new Response(data ? data.error : 'Stream error', { status: 502 }));
        return;
      }
      const headers = {
        'Content-Type': data.mimeType || 'video/mp4',
        'Accept-Ranges': 'bytes',
        'Content-Length': String(data.chunk.byteLength),
        'Content-Range': `bytes ${data.start}-${data.end}/${data.fileSize}`,
        'Cache-Control': 'no-store',
      };
      resolve(new Response(data.chunk, { status: 206, headers }));
    };
    client.postMessage(
      { type: 'FETCH_TG_RANGE', vaultId, msgId, rangeHeader },
      [channel.port2]
    );
  });
}
"""
    return Response(content=js.strip(), media_type="application/javascript", headers={"Cache-Control": "no-store"})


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
    *{box-sizing:border-box;margin:0;padding:0}
    body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0b1120;color:#f8fafc;min-height:100vh;padding-bottom:32px}
    header{display:flex;justify-content:space-between;align-items:center;padding:14px 18px;background:#0f172a;border-bottom:1px solid #1e293b;position:sticky;top:0;z-index:20}
    header h1{font-size:1.2rem;font-weight:700;color:#38bdf8}
    #installBtn{background:#38bdf8;color:#0b1120;border:none;padding:8px 15px;border-radius:8px;font-weight:700;font-size:.88rem;cursor:pointer}
    .container{max-width:900px;margin:16px auto;padding:0 14px}
    .player-wrap{background:#000;border:1px solid #1e293b;border-radius:12px;overflow:hidden;margin-bottom:16px}
    .video-stage{position:relative;width:100%;aspect-ratio:16/9;background:#000;overflow:hidden;user-select:none}
    .video-stage:fullscreen,.video-stage:-webkit-full-screen{width:100vw;height:100vh;aspect-ratio:auto;display:flex;align-items:center;justify-content:center;background:#000}
    video{width:100%;height:100%;display:block;object-fit:contain;background:#000}
    .video-overlay{position:absolute;inset:0;display:flex;flex-direction:column;justify-content:space-between;padding:12px 14px;background:linear-gradient(180deg,rgba(0,0,0,.45) 0%,rgba(0,0,0,0) 28%,rgba(0,0,0,0) 68%,rgba(0,0,0,.72) 100%);opacity:1;transition:opacity .25s ease;pointer-events:none}
    .video-stage.hide-ui .video-overlay{opacity:0}
    .video-stage.hide-ui{cursor:none}
    .ov-top,.ov-bottom{display:flex;justify-content:space-between;align-items:center;gap:10px}
    .ov-center{display:flex;justify-content:center;align-items:center}
    .center-play{pointer-events:auto;width:58px;height:58px;border-radius:50%;border:2px solid rgba(255,255,255,.85);background:rgba(15,23,42,.68);color:#fff;font-size:1.35rem;display:flex;align-items:center;justify-content:center;cursor:pointer;backdrop-filter:blur(4px)}
    .center-play:hover{background:rgba(56,189,248,.85);color:#0b1120;border-color:#38bdf8}
    .live-badge{display:inline-flex;align-items:center;gap:6px;background:#dc2626;color:#fff;font-size:.74rem;font-weight:800;letter-spacing:.04em;padding:4px 9px;border-radius:6px}
    .p2p-badge{background:rgba(16,185,129,.22);border:1px solid #10b981;color:#6ee7b7;font-size:.72rem;font-weight:700;padding:3px 8px;border-radius:6px}
    .ov-left,.ov-right{display:flex;align-items:center;gap:8px;pointer-events:auto}
    .ov-btn{background:rgba(15,23,42,.72);color:#f8fafc;border:1px solid rgba(255,255,255,.25);padding:6px 11px;border-radius:8px;font-size:.82rem;font-weight:600;cursor:pointer;backdrop-filter:blur(4px)}
    .ov-btn:hover{border-color:#38bdf8;color:#38bdf8}
    .now-bar{background:#0f172a;border-top:1px solid #1e293b;padding:12px 14px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}
    .now-info{display:flex;flex-direction:column;gap:2px}
    .now-title{font-size:1.05rem;font-weight:700}
    .next-title{font-size:.86rem;color:#94a3b8}
    .status-note{background:#1e293b;color:#cbd5e1;padding:7px 14px;font-size:.8rem;border-top:1px solid #334155;word-break:break-word}
    .channels{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
    .ch-card{background:#111827;border:2px solid #1e293b;border-radius:12px;padding:14px;cursor:pointer;transition:border-color .15s}
    .ch-card.active{border-color:#38bdf8;background:#172554}
    .ch-name{font-size:1rem;font-weight:700;color:#38bdf8;margin-bottom:6px}
    .ch-now{font-size:.94rem;font-weight:600;color:#f8fafc}
    .ch-next{font-size:.82rem;color:#94a3b8;margin-top:4px}
    .install-tip{display:none;background:#1e293b;border:1px solid #38bdf8;border-radius:10px;padding:10px 12px;margin-bottom:12px;font-size:.85rem}
    .sleep-screen{position:absolute;inset:0;display:none;flex-direction:column;align-items:center;justify-content:center;gap:10px;background:radial-gradient(circle at center,#1e293b 0%,#020617 100%);color:#f8fafc;text-align:center;padding:24px;z-index:20}
    .sleep-screen.active{display:flex}
    .sleep-title{font-size:clamp(1.6rem,4vw,2.6rem);font-weight:800;letter-spacing:.02em}
    .sleep-sub{font-size:.95rem;color:#94a3b8}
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
      <div class="video-stage" id="videoStage">
        <video id="tvPlayer" autoplay playsinline disablePictureInPicture oncontextmenu="return false;"></video>
        <div class="video-overlay" id="videoOverlay">
          <div class="ov-top">
            <span class="live-badge">● LIVE</span>
            <span class="p2p-badge" id="p2pStatus">Connecting Direct...</span>
          </div>
          <div class="ov-center">
            <button class="center-play" id="centerPlayBtn" aria-label="Play or Pause">▶</button>
          </div>
          <div class="ov-bottom">
            <div class="ov-left">
              <button class="ov-btn" id="playBtn">Play</button>
              <button class="ov-btn" id="muteBtn">Mute</button>
            </div>
            <div class="ov-right">
              <button class="ov-btn" id="fsBtn">⛶ Fullscreen</button>
            </div>
          </div>
        </div>
        <div class="sleep-screen" id="sleepScreen">
          <div class="sleep-title" id="sleepTitle">Go to sleep</div>
          <div class="sleep-sub" id="sleepSub">Off Air - Broadcast resumes at 07:00 IST</div>
        </div>
      </div>
      <div class="now-bar">
        <div class="now-info">
          <div class="now-title" id="nowTitle">Now: Loading...</div>
          <div class="next-title" id="nextTitle">Next: —</div>
        </div>
      </div>
      <div class="status-note" id="statusNote">Starting MyLiveTV...</div>
    </div>
    <div class="channels" id="channelGrid"></div>
  </div>
  <script type="module">
    let selectedCh = "1", nowData = null, currentKey = "", pendingSeek = 0;
    let needsSeek = false, isSystemSeeking = false, lastValidTime = 0;
    let deferredPrompt = null, hideTimer = null;
    let tgClient = null, tgReadyPromise = null, swReady = false, defaultVaultId = null;
    const mediaCache = new Map();

    const player = document.getElementById('tvPlayer');
    const videoStage = document.getElementById('videoStage');
    const centerPlayBtn = document.getElementById('centerPlayBtn');
    const playBtn = document.getElementById('playBtn');
    const muteBtn = document.getElementById('muteBtn');
    const fsBtn = document.getElementById('fsBtn');
    const p2pStatus = document.getElementById('p2pStatus');
    const statusNote = document.getElementById('statusNote');

    function setNote(msg) {
      statusNote.textContent = msg;
    }

    window.addEventListener('error', (e) => setNote('JS Error: ' + (e.message || e.error)));
    window.addEventListener('unhandledrejection', (e) => setNote('Async Error: ' + String(e.reason)));

    async function loadMtkruto() {
      const urls = [
        "https://cdn.jsdelivr.net/npm/@mtkruto/browser@0.223.0/esm/mod.js",
        "https://esm.sh/@mtkruto/browser@0.223.0"
      ];
      let lastErr = null;
      for (const u of urls) {
        try {
          setNote('Loading MTKruto engine...');
          return await import(u);
        } catch (err) {
          lastErr = err;
        }
      }
      throw new Error('MTKruto CDN load failed: ' + String(lastErr));
    }

    async function ensureServiceWorker() {
      if (!('serviceWorker' in navigator)) {
        setNote('Browser does not support Service Workers for direct streaming.');
        return false;
      }
      try {
        await navigator.serviceWorker.register('/sw.js');
        await Promise.race([
          navigator.serviceWorker.ready,
          new Promise((res) => setTimeout(res, 2500))
        ]);
        if (!navigator.serviceWorker.controller) {
          await new Promise((res) => {
            navigator.serviceWorker.addEventListener('controllerchange', res, { once: true });
            setTimeout(res, 1500);
          });
        }
        swReady = true;
        return true;
      } catch (err) {
        setNote('Service Worker error: ' + String(err));
        return false;
      }
    }

    async function getTgClient() {
      if (tgClient) return tgClient;
      if (tgReadyPromise) return tgReadyPromise;
      tgReadyPromise = (async () => {
        const { Client, StorageLocalStorage } = await loadMtkruto();
        setNote('Fetching stream config...');
        const res = await fetch('/api/stream/config');
        if (!res.ok) throw new Error(`Config HTTP ${res.status}`);
        const cfg = await res.json();
        defaultVaultId = cfg.vault_id;
        setNote('Connecting browser directly to Telegram WebSocket...');
        const cli = new Client({
          storage: new StorageLocalStorage("mylivetv_tg_v1"),
          apiId: cfg.api_id,
          apiHash: cfg.api_hash,
        });
        await cli.start({ botToken: cfg.bot_token });
        tgClient = cli;
        p2pStatus.textContent = 'Direct: User Internet';
        setNote('Connected directly to Telegram — 0 MB Render video bandwidth.');
        return cli;
      })().catch((err) => {
        tgReadyPromise = null;
        p2pStatus.textContent = 'Direct Failed';
        setNote('Telegram connect error: ' + String(err));
        throw err;
      });
      return tgReadyPromise;
    }

    async function getMediaMeta(vaultId, msgId) {
      const key = `${vaultId}:${msgId}`;
      if (mediaCache.has(key)) return mediaCache.get(key);
      const cli = await getTgClient();
      const msg = await cli.getMessage(vaultId, msgId);
      const media = msg && (msg.video || msg.document);
      if (!media || !media.fileId) throw new Error('Video not found in Telegram Vault');
      const meta = {
        fileId: media.fileId,
        fileSize: media.fileSize,
        mimeType: (media.mimeType === 'video/x-matroska' ? 'video/mp4' : (media.mimeType || 'video/mp4')),
      };
      mediaCache.set(key, meta);
      return meta;
    }

    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.addEventListener('message', async (ev) => {
        const msg = ev.data;
        if (!msg || msg.type !== 'FETCH_TG_RANGE') return;
        const port = ev.ports[0];
        try {
          const meta = await getMediaMeta(msg.vaultId, msg.msgId);
          const fileSize = meta.fileSize;
          const m = /bytes=(\d*)-(\d*)/.exec(msg.rangeHeader || 'bytes=0-');
          let start = m && m[1] ? parseInt(m[1], 10) : 0;
          let reqEnd = m && m[2] ? parseInt(m[2], 10) : Math.min(start + 1024 * 1024 - 1, fileSize - 1);
          const end = Math.min(reqEnd, start + 1024 * 1024 - 1, fileSize - 1);
          const needed = end - start + 1;

          const CHUNK_ALIGN = 524288;
          const alignedOffset = Math.floor(start / CHUNK_ALIGN) * CHUNK_ALIGN;
          const skip = start - alignedOffset;

          const cli = await getTgClient();
          const parts = [];
          let collected = 0;
          let skipped = 0;

          for await (const chunk of cli.download(meta.fileId, { offset: alignedOffset, chunkSize: CHUNK_ALIGN })) {
            let view = chunk;
            if (skipped < skip) {
              const cut = Math.min(view.byteLength, skip - skipped);
              view = view.subarray(cut);
              skipped += cut;
            }
            if (view.byteLength > 0) {
              const take = Math.min(view.byteLength, needed - collected);
              parts.push(view.subarray(0, take));
              collected += take;
            }
            if (collected >= needed) break;
          }

          const out = new Uint8Array(collected);
          let pos = 0;
          for (const p of parts) { out.set(p, pos); pos += p.byteLength; }

          port.postMessage(
            { chunk: out.buffer, start, end: start + collected - 1, fileSize, mimeType: meta.mimeType },
            [out.buffer]
          );
        } catch (err) {
          setNote('Stream chunk error: ' + String(err));
          port.postMessage({ error: String(err) });
        }
      });
    }

    window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); deferredPrompt = e; });
    window.addEventListener('appinstalled', () => {
      deferredPrompt = null;
      document.getElementById('installBtn').textContent = 'App Installed';
      document.getElementById('installTip').style.display = 'none';
    });
    document.getElementById('installBtn').addEventListener('click', async () => {
      const tip = document.getElementById('installTip');
      if (deferredPrompt) { deferredPrompt.prompt(); await deferredPrompt.userChoice; deferredPrompt = null; }
      else { tip.textContent = 'Tap your browser menu (⋮ or Share) and select "Install app" or "Add to Home screen".'; tip.style.display = 'block'; }
    });

    function showControls() {
      videoStage.classList.remove('hide-ui');
      clearTimeout(hideTimer);
      if (!player.paused) {
        hideTimer = setTimeout(() => { videoStage.classList.add('hide-ui'); }, 3000);
      }
    }

    function updatePlayMuteUI() {
      const paused = player.paused;
      playBtn.textContent = paused ? 'Play' : 'Pause';
      centerPlayBtn.textContent = paused ? '▶' : '❚❚';
      muteBtn.textContent = player.muted ? 'Unmute' : 'Mute';
      if (paused) { clearTimeout(hideTimer); videoStage.classList.remove('hide-ui'); }
      else showControls();
    }
    function togglePlay(e) {
      if (e) e.stopPropagation();
      if (player.paused) player.play().catch(() => {}); else player.pause();
      showControls();
    }

    videoStage.addEventListener('mousemove', showControls);
    videoStage.addEventListener('click', () => {
      if (videoStage.classList.contains('hide-ui')) showControls();
      else togglePlay();
    });
    playBtn.addEventListener('click', togglePlay);
    centerPlayBtn.addEventListener('click', togglePlay);
    muteBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      player.muted = !player.muted;
      updatePlayMuteUI();
      showControls();
    });

    async function toggleFullscreen(e) {
      if (e) e.stopPropagation();
      const isFs = !!(document.fullscreenElement || document.webkitFullscreenElement);
      try {
        if (isFs) {
          if (document.exitFullscreen) await document.exitFullscreen();
          else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
          if (screen.orientation && screen.orientation.unlock) { try { screen.orientation.unlock(); } catch (_) {} }
        } else {
          if (videoStage.requestFullscreen) await videoStage.requestFullscreen();
          else if (videoStage.webkitRequestFullscreen) videoStage.webkitRequestFullscreen();
          else if (player.webkitEnterFullscreen) player.webkitEnterFullscreen();
          if (screen.orientation && screen.orientation.lock) { try { await screen.orientation.lock('landscape'); } catch (_) {} }
        }
      } catch (_) {}
      showControls();
    }

    fsBtn.addEventListener('click', toggleFullscreen);
    document.addEventListener('fullscreenchange', () => {
      const isFs = !!(document.fullscreenElement || document.webkitFullscreenElement);
      fsBtn.textContent = isFs ? '✕ Exit' : '⛶ Fullscreen';
      showControls();
    });

    player.addEventListener('play', updatePlayMuteUI);
    player.addEventListener('pause', updatePlayMuteUI);
    player.addEventListener('volumechange', updatePlayMuteUI);

    function applyLiveSeek() {
      if (!needsSeek || !isFinite(player.duration) || player.duration <= 0) return;
      const target = pendingSeek > 0 ? (pendingSeek % player.duration) : 0;
      if (target > 1 && Math.abs(player.currentTime - target) > 3) {
        isSystemSeeking = true;
        try { player.currentTime = target; lastValidTime = target; } catch (e) {}
        setTimeout(() => { isSystemSeeking = false; }, 500);
      } else { lastValidTime = player.currentTime; }
    }

    player.addEventListener('timeupdate', () => { if (!isSystemSeeking && !needsSeek) lastValidTime = player.currentTime; });
    player.addEventListener('seeking', () => {
      if (isSystemSeeking || needsSeek) return;
      if (Math.abs(player.currentTime - lastValidTime) > 2) {
        isSystemSeeking = true;
        try { player.currentTime = lastValidTime; } catch (e) {}
        setTimeout(() => { isSystemSeeking = false; }, 300);
      }
    });
    document.addEventListener('keydown', (e) => {
      if (['ArrowLeft', 'ArrowRight', 'j', 'l', 'J', 'L'].includes(e.key)) e.preventDefault();
    });

    player.addEventListener('loadedmetadata', () => { applyLiveSeek(); player.play().catch(() => {}); updatePlayMuteUI(); });
    player.addEventListener('canplay', () => { if (needsSeek) { applyLiveSeek(); needsSeek = false; } });

    async function loadStream(cid, ch) {
      const key = `${cid}:${ch.message_id || 'none'}`;
      if (key === currentKey) return;
      currentKey = key;
      const sleepEl = document.getElementById('sleepScreen');
      const overlayEl = document.getElementById('videoOverlay');
      const isOffline = Boolean(ch.is_offline || ch.status === 'offline');
      if (isOffline) {
        if (sleepEl) {
          document.getElementById('sleepTitle').textContent = ch.offline_message || 'Go to sleep';
          document.getElementById('sleepSub').textContent = `Off Air - Broadcast resumes at ${ch.resume_at || '07:00 IST'}`;
          sleepEl.classList.add('active');
        }
        if (overlayEl) overlayEl.style.display = 'none';
        needsSeek = false;
        player.pause();
        player.removeAttribute('src');
        player.load();
        setNote(`Off Air - Broadcast resumes at ${ch.resume_at || '07:00 IST'}`);
        return;
      }
      if (sleepEl) sleepEl.classList.remove('active');
      if (overlayEl) overlayEl.style.display = '';
      if (!ch.message_id) {
        needsSeek = false;
        player.removeAttribute('src');
        player.load();
        return;
      }
      try {
        if (!swReady) await ensureServiceWorker();
        await getTgClient();
        const vId = ch.vault_id || defaultVaultId;
        if (!vId) {
          setNote('Missing vault_id from server config.');
          return;
        }
        pendingSeek = ch.seek_seconds || 0;
        needsSeek = pendingSeek > 0;
        lastValidTime = 0;
        player.src = `/direct-stream/${vId}/${ch.message_id}`;
        player.load();
      } catch (err) {
        currentKey = "";
        setNote('Load stream failed: ' + String(err));
      }
    }

    function render() {
      if (!nowData) return;
      const grid = document.getElementById('channelGrid'); grid.innerHTML = '';
      Object.entries(nowData.channels).forEach(([cid, ch]) => {
        const card = document.createElement('div');
        card.className = 'ch-card' + (cid === selectedCh ? ' active' : '');
        card.innerHTML = `<div class="ch-name">CH ${cid} • ${ch.channel_name}</div><div class="ch-now">Now: ${ch.show}</div><div class="ch-next">Next: ${ch.next_show}</div>`;
        card.onclick = () => { selectedCh = cid; render(); };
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
        setNote('Loading channel schedule...');
        const res = await fetch('/api/schedule/now');
        nowData = await res.json();
        render();
      } catch (e) {
        setNote('Schedule fetch error: ' + String(e));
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
    return HTMLResponse(content=HTML_PAGE, headers={"Cache-Control": "no-store"})
