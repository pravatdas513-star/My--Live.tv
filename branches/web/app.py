"""
BRANCH: web
Minimalist MyLiveTV PWA: scrub-locked Live TV player with inside-screen overlay controls, true fullscreen, and server-side multi-audio dropdown.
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
    js = (
        "self.addEventListener('install',()=>self.skipWaiting());"
        "self.addEventListener('activate',e=>e.waitUntil(clients.claim()));"
        "self.addEventListener('fetch',e=>{if(e.request.url.includes('/api/'))return;"
        "e.respondWith(fetch(e.request,{cache:'no-store'}).catch(()=>caches.match(e.request)));});"
    )
    return Response(content=js, media_type="application/javascript", headers={"Cache-Control": "no-store"})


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
    .ov-left,.ov-right{display:flex;align-items:center;gap:8px;pointer-events:auto}
    .ov-btn{background:rgba(15,23,42,.72);color:#f8fafc;border:1px solid rgba(255,255,255,.25);padding:6px 11px;border-radius:8px;font-size:.82rem;font-weight:600;cursor:pointer;backdrop-filter:blur(4px)}
    .ov-btn:hover{border-color:#38bdf8;color:#38bdf8}
    .now-bar{background:#0f172a;border-top:1px solid #1e293b;padding:12px 14px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px}
    .now-info{display:flex;flex-direction:column;gap:2px}
    .now-title{font-size:1.05rem;font-weight:700}
    .next-title{font-size:.86rem;color:#94a3b8}
    .track-controls{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
    .track-btn,.track-select{background:#1e293b;color:#f8fafc;border:1px solid #334155;padding:6px 12px;border-radius:8px;font-size:.82rem;font-weight:600;cursor:pointer;outline:none}
    .track-btn:hover,.track-select:hover,.track-select:focus{border-color:#38bdf8;color:#38bdf8}
    .track-select option{background:#0f172a;color:#f8fafc}
    .track-msg{display:none;background:#1e293b;color:#cbd5e1;padding:8px 14px;font-size:.82rem;border-top:1px solid #334155}
    .channels{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px}
    .ch-card{background:#111827;border:2px solid #1e293b;border-radius:12px;padding:14px;cursor:pointer;transition:border-color .15s}
    .ch-card.active{border-color:#38bdf8;background:#172554}
    .ch-name{font-size:1rem;font-weight:700;color:#38bdf8;margin-bottom:6px}
    .ch-now{font-size:.94rem;font-weight:600;color:#f8fafc}
    .ch-next{font-size:.82rem;color:#94a3b8;margin-top:4px}
    .install-tip{display:none;background:#1e293b;border:1px solid #38bdf8;border-radius:10px;padding:10px 12px;margin-bottom:12px;font-size:.85rem}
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
      </div>
      <div class="now-bar">
        <div class="now-info">
          <div class="now-title" id="nowTitle">Now: Loading...</div>
          <div class="next-title" id="nextTitle">Next: —</div>
        </div>
        <div class="track-controls">
          <select class="track-select" id="langSelect" aria-label="Audio Language">
            <option value="0">Audio: Default</option>
          </select>
          <button class="track-btn" id="subBtn">CC: Off</button>
        </div>
      </div>
      <div class="track-msg" id="trackMsg"></div>
    </div>
    <div class="channels" id="channelGrid"></div>
  </div>
  <script>
    let selectedCh = "1", nowData = null, currentKey = "", pendingSeek = 0;
    let needsSeek = false, isSystemSeeking = false, lastValidTime = 0, remuxBaseOffset = 0;
    let deferredPrompt = null, serverAudioTracks = [], activeAudioIdx = 0, activeSubIdx = -1, hideTimer = null;

    const player = document.getElementById('tvPlayer');
    const videoStage = document.getElementById('videoStage');
    const centerPlayBtn = document.getElementById('centerPlayBtn');
    const playBtn = document.getElementById('playBtn');
    const muteBtn = document.getElementById('muteBtn');
    const fsBtn = document.getElementById('fsBtn');
    const langSelect = document.getElementById('langSelect');
    const subBtn = document.getElementById('subBtn');
    const trackMsg = document.getElementById('trackMsg');

    if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => {});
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

    function showTrackNote(msg) {
      trackMsg.textContent = msg; trackMsg.style.display = 'block';
      clearTimeout(window._tNote);
      window._tNote = setTimeout(() => { trackMsg.style.display = 'none'; }, 4000);
    }

    function populateAudioDropdown() {
      langSelect.innerHTML = '';
      if (!serverAudioTracks.length) {
        const opt = document.createElement('option');
        opt.value = '0';
        opt.textContent = 'Audio: Default';
        langSelect.appendChild(opt);
        langSelect.disabled = true;
        return;
      }
      serverAudioTracks.forEach((t, i) => {
        const opt = document.createElement('option');
        opt.value = String(i);
        opt.textContent = `Audio: ${t.label}`;
        langSelect.appendChild(opt);
      });
      langSelect.value = String(activeAudioIdx);
      langSelect.disabled = serverAudioTracks.length <= 1;
    }

    function resetTrackButtons() {
      activeSubIdx = -1;
      subBtn.textContent = 'CC: Off';
      populateAudioDropdown();
    }

    async function fetchServerTracks(cid, msgId) {
      serverAudioTracks = [];
      activeAudioIdx = 0;
      langSelect.innerHTML = '<option value="0">Audio: Loading...</option>';
      langSelect.disabled = true;
      try {
        const res = await fetch(`/api/stream/${cid}/tracks?m=${msgId}`);
        const data = await res.json();
        serverAudioTracks = Array.isArray(data.audio) ? data.audio : [];
      } catch (_) {
        serverAudioTracks = [];
      }
      resetTrackButtons();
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

    langSelect.addEventListener('change', () => {
      const idx = parseInt(langSelect.value, 10);
      if (isNaN(idx) || !serverAudioTracks[idx] || idx === activeAudioIdx) return;
      const active = nowData && nowData.channels ? nowData.channels[selectedCh] : null;
      if (!active || !active.message_id) return;

      const currentPos = Math.floor(remuxBaseOffset + (player.currentTime || 0));
      activeAudioIdx = idx;
      const track = serverAudioTracks[activeAudioIdx];
      showTrackNote(`Switching audio to ${track.label} (~2-3s)...`);

      if (activeAudioIdx === 0) {
        remuxBaseOffset = 0;
        pendingSeek = currentPos;
        needsSeek = pendingSeek > 0;
        lastValidTime = 0;
        player.src = `/api/stream/${selectedCh}?m=${active.message_id}`;
      } else {
        remuxBaseOffset = currentPos;
        pendingSeek = 0;
        needsSeek = false;
        lastValidTime = 0;
        player.src = `/api/stream/${selectedCh}?m=${active.message_id}&audio=${track.index}&ss=${currentPos}`;
      }
      player.load();
      player.play().catch(() => {});
    });

    subBtn.addEventListener('click', () => {
      const tracks = player.textTracks;
      if (!tracks || tracks.length === 0) { showTrackNote('No subtitle tracks exposed by browser for this video.'); return; }
      activeSubIdx = (activeSubIdx + 1 >= tracks.length) ? -1 : activeSubIdx + 1;
      for (let i = 0; i < tracks.length; i++) tracks[i].mode = (i === activeSubIdx) ? 'showing' : 'disabled';
      if (activeSubIdx === -1) { subBtn.textContent = 'CC: Off'; showTrackNote('Subtitles turned off'); }
      else {
        const label = tracks[activeSubIdx].label || tracks[activeSubIdx].language || `Sub ${activeSubIdx + 1}`;
        subBtn.textContent = `CC: ${label}`; showTrackNote(`Subtitles: ${label}`);
      }
    });

    player.addEventListener('loadedmetadata', () => { applyLiveSeek(); player.play().catch(() => {}); updatePlayMuteUI(); });
    player.addEventListener('canplay', () => { if (needsSeek) { applyLiveSeek(); needsSeek = false; } });

    function loadStream(cid, ch) {
      const key = `${cid}:${ch.message_id || 'none'}`;
      if (key === currentKey) return;
      currentKey = key;
      remuxBaseOffset = 0;
      if (!ch.message_id) { needsSeek = false; player.removeAttribute('src'); player.load(); return; }
      pendingSeek = ch.seek_seconds || 0; needsSeek = pendingSeek > 0; lastValidTime = 0;
      player.src = `/api/stream/${cid}?m=${ch.message_id}`;
      player.load();
      fetchServerTracks(cid, ch.message_id);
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
      try { const res = await fetch('/api/schedule/now'); nowData = await res.json(); render(); } catch (e) {}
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
