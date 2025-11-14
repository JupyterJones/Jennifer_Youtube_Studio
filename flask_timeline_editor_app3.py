#!/usr/bin/env python3
"""
Flask Timeline Editor (FFmpeg) — corrected to use static/ directories and keep the same /* endpoints.

Features:
- static/uploads, static/clips, static/audio, static/output are created automatically
- Upload from phone over LAN
- Create precise clips using ffmpeg (video-only or with audio)
- Timeline JSON UI that posts to /export_video, /export_audio, /mux_audio
- Create silence mp3 via ffmpeg lavfi anullsrc
- Uses icecream.ic for debug (no logging)
- All files served from /static/... so browser accesses them directly
- Keep original API route names so existing integrations continue to work

Run:
    python3 this_file.py
Open from phone on the same LAN: http://<your-pc-ip>:5000
"""
import os
import uuid
import subprocess
from datetime import datetime
from flask import (
    Flask, request, jsonify, render_template_string, send_from_directory
)
from icecream import ic

# ----------------------------
# Configuration (static paths)
# ----------------------------
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

UPLOAD_DIR = os.path.join(STATIC_DIR, "uploads")
CLIP_DIR = os.path.join(STATIC_DIR, "clips")
AUDIO_DIR = os.path.join(STATIC_DIR, "audio")
OUT_DIR = os.path.join(STATIC_DIR, "output")

ALLOWED_VIDEO_EXTS = {"mp4", "mov", "mkv", "avi", "webm", "3gp"}
ALLOWED_AUDIO_EXTS = {"mp3", "wav", "m4a", "aac"}

for d in (STATIC_DIR, UPLOAD_DIR, CLIP_DIR, AUDIO_DIR, OUT_DIR):
    os.makedirs(d, exist_ok=True)

ic("Static dirs ready:", UPLOAD_DIR, CLIP_DIR, AUDIO_DIR, OUT_DIR)

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 6 * 1024 * 1024 * 1024  # 6GB upload cap

# ----------------------------
# Utilities
# ----------------------------
def secure_filename(fn: str) -> str:
    keep = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_."
    return ''.join(c if c in keep else '_' for c in fn)

def ext_of(fn: str) -> str:
    return os.path.splitext(fn)[1].lower().lstrip('.')

def run_ffmpeg(cmd: list):
    """Run ffmpeg/ffprobe command and return (rc, stdout+stderr)"""
    ic("FFMPEG CMD:", ' '.join(cmd))
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        ic('rc', proc.returncode)
        ic('stderr', proc.stderr[:400])
        return proc.returncode, proc.stdout + proc.stderr
    except Exception as e:
        ic('ffmpeg exception', e)
        return 1, str(e)

# ----------------------------
# HTML / UI (single-file)
# ----------------------------
INDEX_HTML = r"""
<!doctype html>
<html>
<head>
  <meta charset="utf-8">
  <title>LAN Timeline Editor (FFmpeg)</title>
  <style>
    body{font-family: Arial, sans-serif;background:#121212;color:#eee;margin:0;padding:18px}
    .panel{background:#1b1b1b;padding:12px;border-radius:8px;margin-bottom:12px}
    .videos{display:flex;flex-wrap:wrap;gap:12px}
    .video-card{width:220px;background:#222;padding:8px;border-radius:6px}
    .timeline{background:#111;padding:8px;border-radius:6px;min-height:120px}
    .clip-row{display:flex;gap:8px;align-items:center;margin:6px 0;flex-wrap:wrap}
    label{display:block;margin-bottom:6px}
    input[type=file]{display:block;margin-bottom:8px}
    button{background:#2b7;border:none;padding:8px 10px;border-radius:6px;cursor:pointer}
    .danger{background:#c55}
    .muted{color:#aaa;font-size:0.9em}
  </style>
</head>
<body>
  <h2>LAN Timeline Editor — FFmpeg (static/* structure)</h2>

  <div class="panel">
    <h3>Upload a video from your phone</h3>
    <form id="uploadForm">
      <input type="file" id="fileInput" name="file" accept="video/*" />
      <button type="submit">Upload</button>
    </form>
    <div id="uploadStatus" class="muted"></div>
  </div>

  <div class="panel">
    <h3>Available Videos & Clips</h3>
    <div id="videos" class="videos"></div>
  </div>

  <div class="panel">
    <h3>Timeline (add clips below)</h3>
    <div class="timeline" id="timeline"></div>
    <div style="margin-top:8px">
      <button id="exportVideo">Export joined VIDEO (no sound)</button>
      <button id="exportAudio">Export joined AUDIO</button>
      <button id="muxAudio">Mux latest audio into latest video</button>
    </div>
  </div>

  <div class="panel">
    <h3>Create silence (mp3)</h3>
    <label>Duration seconds: <input id="silenceDuration" type="number" value="3" min="0.1" step="0.1" /></label>
    <button id="makeSilence">Create Silence MP3</button>
    <div id="silenceStatus" class="muted"></div>
  </div>

<script>
async function api(path, opts){ const res = await fetch(path, opts); return res.json(); }

async function refreshVideos(){
  const data = await api('/videos');
  const wrap = document.getElementById('videos'); wrap.innerHTML='';
  data.videos.forEach(v=>{
    const card = document.createElement('div'); card.className='video-card';
    let src = '';
    let mediaHTML = '';
    const isVideo = v.location === 'uploads' || v.location === 'clips';

    if (v.location === 'uploads') {
      src = `/static/uploads/${encodeURIComponent(v.filename)}`;
    } else if (v.location === 'clips') {
      src = `/static/clips/${encodeURIComponent(v.filename)}`;
    } else if (v.location === 'audio') {
      src = `/static/audio/${encodeURIComponent(v.filename)}`;
    }

    if (isVideo) {
      mediaHTML = `<video src="${src}" width="200" controls muted playsinline></video>`;
    } else { // audio
      mediaHTML = `<audio src="${src}" controls style="width:200px"></audio>`;
    }

    card.innerHTML = `
      <div style="font-size:0.85em;word-break:break-all">${v.filename}</div>
      ${mediaHTML}
      <div class="muted">${v.location}</div>
      <div style="margin-top:6px">
        <button onclick="addToTimeline('${v.filename}','${v.location}')">Add to timeline</button>
        ${isVideo ? `<button onclick="createClipPrompt('${v.filename}','${v.location}')">Create clip</button>` : ''}
        ${isVideo ? `<button onclick="extractAudio('${v.filename}','${v.location}')">Extract Audio</button>` : ''}
      </div>
    `;
    wrap.appendChild(card);
  });
}

let timeline = []; // {id, filename, location, start, end, label}

function redrawTimeline(){
  const t = document.getElementById('timeline'); t.innerHTML='';
  timeline.forEach((c, idx)=>{
    const row = document.createElement('div'); row.className='clip-row';
    row.innerHTML = `
      <div style="min-width:240px"><strong>${c.label||c.filename}</strong><div class="muted">${c.location}</div></div>
      <div>Start: <input type="number" value="${c.start}" step="0.1" onchange="updateClip(${idx}, 'start', this.value)" /></div>
      <div>End: <input type="number" value="${c.end}" step="0.1" onchange="updateClip(${idx}, 'end', this.value)" /></div>
      <div><button onclick="moveClip(${idx}, -1)">◀</button><button onclick="moveClip(${idx},1)">▶</button></div>
      <div><button onclick="removeClip(${idx})" class="danger">Delete</button></div>
    `;
    t.appendChild(row);
  });
}

function updateClip(i, key, val){ timeline[i][key] = parseFloat(val); redrawTimeline(); }
function moveClip(i, dir){ const newIdx = i+dir; if(newIdx<0||newIdx>=timeline.length) return; const item=timeline.splice(i,1)[0]; timeline.splice(newIdx,0,item); redrawTimeline(); }
function removeClip(i){ timeline.splice(i,1); redrawTimeline(); }

function addToTimeline(filename, location){ timeline.push({id:crypto.randomUUID(), filename, location, start:0, end:5, label: filename}); redrawTimeline(); }

async function createClipPrompt(filename, location){
  const s = prompt('start seconds (e.g. 12.3)', '0'); if(s===null) return;
  const e = prompt('end seconds (e.g. 18.5)', '5'); if(e===null) return;
  const res = await api('/clip', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ filename, start:parseFloat(s), end:parseFloat(e), video_only:true, location }) });
  alert(JSON.stringify(res));
  await refreshVideos();
}

async function extractAudio(filename, location){
  const res = await api('/extract_audio', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ filename, location }) });
  alert(JSON.stringify(res));
  if (res.ok) {
    await refreshVideos();
  }
}

async function exportJoinedVideo(){
  document.getElementById('exportVideo').disabled=true;
  const res = await api('/export_video', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ timeline }) });
  document.getElementById('exportVideo').disabled=false;
  if(res.ok){
    window.open(`/static/output/${res.output}`);
  } else alert(JSON.stringify(res));
}

async function exportJoinedAudio(){
  document.getElementById('exportAudio').disabled=true;
  const res = await api('/export_audio', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ timeline }) });
  document.getElementById('exportAudio').disabled=false;
  if(res.ok){
    window.open(`/static/output/${res.output}`);
  } else alert(JSON.stringify(res));
}

async function muxLastAudioIntoLastVideo(){
  const res = await api('/mux_audio', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ timeline }) });
  if(res.ok) window.open(`/static/output/${res.output}`);
  else alert(JSON.stringify(res));
}

window.addEventListener('load', ()=>{
  refreshVideos();
  document.getElementById('uploadForm').addEventListener('submit', async ev=>{
    ev.preventDefault(); const f = document.getElementById('fileInput').files[0];
    if(!f) return alert('pick a file');
    const fd = new FormData(); fd.append('file', f);
    const r = await fetch('/upload', { method:'POST', body:fd });
    const j = await r.json(); document.getElementById('uploadStatus').textContent = JSON.stringify(j);
    await refreshVideos();
  });
  document.getElementById('exportVideo').addEventListener('click', exportJoinedVideo);
  document.getElementById('exportAudio').addEventListener('click', exportJoinedAudio);
  document.getElementById('muxAudio').addEventListener('click', muxLastAudioIntoLastVideo);
  document.getElementById('makeSilence').addEventListener('click', async ()=>{
    const d = parseFloat(document.getElementById('silenceDuration').value)||0;
    const res = await api('/silence', { method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ duration:d }) });
    document.getElementById('silenceStatus').textContent = JSON.stringify(res);
    await refreshVideos();
  });
});
</script>
</body>
</html>
"""

# ----------------------------
# Routes: HTML UI
# ----------------------------
@app.route('/trim')
def trim():
    return render_template_string(INDEX_HTML)

# ----------------------------
# API endpoints (kept same as before)
# ----------------------------
@app.route('/videos')
def videos():
    """List uploaded and clip videos for UI (returns which folder they belong to)."""
    vids = []
    # uploads
    for fn in sorted(os.listdir(UPLOAD_DIR)):
        if ext_of(fn) in ALLOWED_VIDEO_EXTS:
            path = os.path.join(UPLOAD_DIR, fn)
            vids.append({'filename': fn, 'size': os.path.getsize(path), 'mtime': os.path.getmtime(path), 'location': 'uploads'})
    # clips
    for fn in sorted(os.listdir(CLIP_DIR)):
        if ext_of(fn) in ALLOWED_VIDEO_EXTS:
            path = os.path.join(CLIP_DIR, fn)
            vids.append({'filename': fn, 'size': os.path.getsize(path), 'mtime': os.path.getmtime(path), 'location': 'clips'})
    # audio files (in audio dir) also present as possible timeline items
    for fn in sorted(os.listdir(AUDIO_DIR)):
        if ext_of(fn) in ALLOWED_AUDIO_EXTS:
            path = os.path.join(AUDIO_DIR, fn)
            vids.append({'filename': fn, 'size': os.path.getsize(path), 'mtime': os.path.getmtime(path), 'location': 'audio'})
    return jsonify({'videos': vids})

@app.route('/upload', methods=['POST'])
def upload():
    """Upload a file into static/uploads (keeps original name but sanitized)."""
    f = request.files.get('file')
    if not f:
        return jsonify({'ok': False, 'error': 'no file'}), 400
    name = secure_filename(f.filename or f"upload_{datetime.utcnow().timestamp()}")
    ext = ext_of(name)
    if ext not in ALLOWED_VIDEO_EXTS:
        return jsonify({'ok': False, 'error': f'ext {ext} not allowed'}), 400
    outname = f"{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}_{name}"
    dest = os.path.join(UPLOAD_DIR, outname)
    f.save(dest)
    ic('uploaded', dest)
    return jsonify({'ok': True, 'filename': outname})

@app.route('/clip', methods=['POST'])
def clip():
    """
    Create a clip. JSON: { filename, start, end, video_only, location }
    location helps locate whether filename is in uploads, clips, or audio directories.
    """
    j = request.get_json() or {}
    filename = j.get('filename')
    start = float(j.get('start', 0))
    end = float(j.get('end', max(5, start + 5)))
    video_only = bool(j.get('video_only', True))
    location = j.get('location', 'uploads')

    if not filename:
        return jsonify({'ok': False, 'error': 'missing filename'}), 400

    # Determine source path using provided location
    if location == 'uploads':
        src = os.path.join(UPLOAD_DIR, filename)
    elif location == 'clips':
        src = os.path.join(CLIP_DIR, filename)
    elif location == 'audio':
        src = os.path.join(AUDIO_DIR, filename)
    else:
        src = os.path.join(UPLOAD_DIR, filename)

    if not os.path.exists(src):
        return jsonify({'ok': False, 'error': 'file not found: ' + src}), 404

    duration = max(0.05, end - start)
    outname = f"clip_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.mp4"
    outpath = os.path.join(CLIP_DIR, outname)

    # Use ffmpeg to cut precisely and re-encode to have consistent codec; remove audio if requested
    cmd = [
        'ffmpeg', '-y', '-ss', str(start), '-i', src, '-t', str(duration),
        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23'
    ]
    if video_only:
        cmd += ['-an']
    else:
        cmd += ['-c:a', 'aac', '-b:a', '128k']
    cmd.append(outpath)

    rc, out = run_ffmpeg(cmd)
    if rc != 0:
        return jsonify({'ok': False, 'error': out}), 500
    return jsonify({'ok': True, 'out': outname})

@app.route('/export_video', methods=['POST'])
def export_video():
    """
    Export timeline (list of items) into a single joined MP4 (video-only).
    Timeline items should be {filename, location, start, end}
    """
    j = request.get_json() or {}
    timeline = j.get('timeline') or []
    if not timeline:
        return jsonify({'ok': False, 'error': 'empty timeline'}), 400

    parts = []
    tmp_created = []
    try:
        for item in timeline:
            fn = item['filename']
            loc = item.get('location', 'uploads')
            start = float(item.get('start', 0))
            end = float(item.get('end', start + 5))
            # resolve src
            if loc == 'uploads':
                src = os.path.join(UPLOAD_DIR, fn)
            elif loc == 'clips':
                src = os.path.join(CLIP_DIR, fn)
            elif loc == 'audio':
                src = os.path.join(AUDIO_DIR, fn)
            else:
                src = os.path.join(UPLOAD_DIR, fn)
            if not os.path.exists(src):
                return jsonify({'ok': False, 'error': f'file {fn} not found in {loc}'}), 404
            tmp_name = f"tmp_{uuid.uuid4().hex[:8]}.mp4"
            tmp_path = os.path.join(CLIP_DIR, tmp_name)
            duration = max(0.05, float(end - start))

            # If item is audio, create a silent black video clip. Otherwise, process as video.
            if loc == 'audio':
                cmd = ['ffmpeg', '-y', '-f', 'lavfi', '-i', 'color=c=black:s=1280x720:r=30',
                       '-t', str(duration), '-c:v', 'libx264', '-preset', 'veryfast',
                       '-crf', '28', '-an', tmp_path]
            else:
                cmd = ['ffmpeg', '-y', '-ss', str(start), '-i', src, '-t', str(duration),
                       '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-an', tmp_path]

            rc, out = run_ffmpeg(cmd)
            if rc != 0:
                raise RuntimeError(out)
            parts.append(tmp_path)
            tmp_created.append(tmp_path)

        # create concat list file (must use absolute paths or safe 0)
        listfile = os.path.join(CLIP_DIR, f'concat_{uuid.uuid4().hex[:6]}.txt')
        with open(listfile, 'w') as f:
            for p in parts:
                # write absolute path (safer)
                f.write(f"file '{p.replace(chr(39), chr(92) + chr(39))}'\n")
        outname = f"joined_video_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.mp4"
        outpath = os.path.join(OUT_DIR, outname)
        cmd = ['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', listfile, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-an', outpath]
        rc, out = run_ffmpeg(cmd)
        if rc != 0:
            raise RuntimeError(out)
        return jsonify({'ok': True, 'output': outname})
    except Exception as e:
        ic('export error', e)
        return jsonify({'ok': False, 'error': str(e)}), 500
    finally:
        # cleanup tmp files and listfile
        try:
            for t in tmp_created:
                if os.path.exists(t): os.remove(t)
        except Exception:
            pass
        try:
            if 'listfile' in locals() and os.path.exists(listfile): os.remove(listfile)
        except Exception:
            pass

@app.route('/export_audio', methods=['POST'])
def export_audio():
    """
    Given timeline produce joined mp3 in static/output.
    Timeline items can be video files (extract audio) or audio files in static/audio.
    """
    j = request.get_json() or {}
    timeline = j.get('timeline') or []
    if not timeline:
        return jsonify({'ok': False, 'error': 'empty timeline'}), 400

    parts = []
    tmp_created = []
    try:
        for item in timeline:
            fn = item['filename']
            loc = item.get('location', 'uploads')
            start = float(item.get('start', 0))
            end = float(item.get('end', start + 5))
            # resolve src
            if loc == 'uploads':
                src = os.path.join(UPLOAD_DIR, fn)
            elif loc == 'clips':
                src = os.path.join(CLIP_DIR, fn)
            elif loc == 'audio':
                src = os.path.join(AUDIO_DIR, fn)
            else:
                src = os.path.join(UPLOAD_DIR, fn)
            if not os.path.exists(src):
                return jsonify({'ok': False, 'error': f'file {fn} not found in {loc}'}), 404
            tmp_name = f"tmp_audio_{uuid.uuid4().hex[:8]}.mp3"
            tmp_path = os.path.join(AUDIO_DIR, tmp_name)
            duration = max(0.05, end - start)
            cmd = ['ffmpeg', '-y', '-ss', str(start), '-i', src, '-t', str(duration), '-vn', '-acodec', 'libmp3lame', '-q:a', '2', tmp_path]
            rc, out = run_ffmpeg(cmd)
            if rc != 0:
                raise RuntimeError(out)
            parts.append(tmp_path)
            tmp_created.append(tmp_path)

        # write list file for audio concat
        listfile = os.path.join(AUDIO_DIR, f'concat_audio_{uuid.uuid4().hex[:6]}.txt')
        with open(listfile, 'w') as f:
            for p in parts:
                f.write(f"file '{p.replace(chr(39), chr(92) + chr(39))}'\n")
        outname = f"joined_audio_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.mp3"
        outpath = os.path.join(OUT_DIR, outname)
        cmd = ['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', listfile, '-c:a', 'libmp3lame', '-q:a', '2', outpath]
        rc, out = run_ffmpeg(cmd)
        if rc != 0:
            raise RuntimeError(out)
        return jsonify({'ok': True, 'output': outname})
    except Exception as e:
        ic('audio export error', e)
        return jsonify({'ok': False, 'error': str(e)}), 500
    finally:
        try:
            for t in tmp_created:
                if os.path.exists(t): os.remove(t)
        except Exception:
            pass
        try:
            if 'listfile' in locals() and os.path.exists(listfile): os.remove(listfile)
        except Exception:
            pass

@app.route('/silence', methods=['POST'])
def silence():
    """Create an mp3 silence file of given duration (seconds) in static/audio."""
    j = request.get_json() or {}
    duration = float(j.get('duration', 1.0))
    if duration <= 0:
        return jsonify({'ok': False, 'error': 'duration must be > 0'}), 400
    outname = f"silence_{int(duration*1000)}ms_{uuid.uuid4().hex[:6]}.mp3"
    outpath = os.path.join(AUDIO_DIR, outname)
    # Create silence using anullsrc
    cmd = [
        'ffmpeg', '-y', '-f', 'lavfi', '-i', f"anullsrc=channel_layout=stereo:sample_rate=44100",
        '-t', str(duration), '-ac', '2', '-q:a', '9', outpath
    ]
    rc, out = run_ffmpeg(cmd)
    if rc != 0:
        return jsonify({'ok': False, 'error': out}), 500
    return jsonify({'ok': True, 'file': outname})

@app.route('/extract_audio', methods=['POST'])
def extract_audio():
    """
    Extract audio from a video file into an MP3.
    JSON: { filename, location }
    """
    j = request.get_json() or {}
    filename = j.get('filename')
    location = j.get('location', 'uploads')

    if not filename:
        return jsonify({'ok': False, 'error': 'missing filename'}), 400

    # Determine source path
    if location == 'uploads':
        src = os.path.join(UPLOAD_DIR, filename)
    elif location == 'clips':
        src = os.path.join(CLIP_DIR, filename)
    else:
        # Audio files don't have audio to extract, but let's prevent errors
        return jsonify({'ok': False, 'error': 'cannot extract audio from an audio file'}), 400

    if not os.path.exists(src):
        return jsonify({'ok': False, 'error': 'file not found: ' + src}), 404

    outname = f"audio_{os.path.splitext(filename)[0]}_{uuid.uuid4().hex[:6]}.mp3"
    outpath = os.path.join(AUDIO_DIR, outname)

    cmd = ['ffmpeg', '-y', '-i', src, '-vn', '-acodec', 'libmp3lame', '-q:a', '2', outpath]
    rc, out = run_ffmpeg(cmd)
    if rc != 0:
        return jsonify({'ok': False, 'error': out}), 500
    return jsonify({'ok': True, 'out': outname})

@app.route('/mux_audio', methods=['POST'])
def mux_audio():
    """
    Mux latest joined video and latest joined audio in static/output into a single MP4.
    This is a helper; you can also call export_video and export_audio then mux.
    """
    files = sorted(os.listdir(OUT_DIR), key=lambda x: os.path.getmtime(os.path.join(OUT_DIR, x)))
    last_video = None
    last_audio = None
    for fn in reversed(files):
        if ext_of(fn) in ALLOWED_VIDEO_EXTS and not last_video:
            last_video = fn
        if ext_of(fn) in ALLOWED_AUDIO_EXTS and not last_audio:
            last_audio = fn
        if last_video and last_audio:
            break
    if not last_video or not last_audio:
        return jsonify({'ok': False, 'error': 'need both a video and an audio file in static/output/'}), 400
    vpath = os.path.join(OUT_DIR, last_video)
    apath = os.path.join(OUT_DIR, last_audio)
    outname = f"muxed_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.mp4"
    outpath = os.path.join(OUT_DIR, outname)
    # copy video stream, encode audio to aac, map streams
    cmd = ['ffmpeg', '-y', '-i', vpath, '-i', apath, '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-map', '0:v:0', '-map', '1:a:0', '-shortest', outpath]
    rc, out = run_ffmpeg(cmd)
    if rc != 0:
        return jsonify({'ok': False, 'error': out}), 500
    return jsonify({'ok': True, 'output': outname})

# ----------------------------
# Run server
# ----------------------------
if __name__ == '__main__':
    ic('Starting Flask Timeline Editor on 0.0.0.0:5000...')
    app.run(host='0.0.0.0', port=5000, debug=False)
