#!/usr/bin/env python3
"""
YouTube Poop: HUMAN vs COMPUTER
More glitchy. More unhinged. More existential.
"""

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import subprocess, os, random, math, wave, struct

W, H = 1080, 1920
FPS = 24
SR = 44100
WORK = "/tmp/ytp2"
FRAMES_DIR = f"{WORK}/frames"
os.makedirs(FRAMES_DIR, exist_ok=True)

def _font(size, bold=True):
    candidates = [
        "/Library/Fonts/Arial Bold.ttf" if bold else "/Library/Fonts/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNSMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()

F_BIG  = _font(80)
F_MED  = _font(44)
F_SML  = _font(28)
F_MONO = _font(20, bold=False)
F_TINY = _font(12, bold=False)

frame_idx = [0]
audio_chunks = []

# ─── AUDIO ───────────────────────────────────────────────────────────────────

def silence(d): return np.zeros(int(d*SR), np.float32)
def noise(d, amp=0.1): return (np.random.randn(int(d*SR))*amp).astype(np.float32)

def tone(freq, dur, amp=0.3, shape='saw'):
    t = np.linspace(0, dur, int(dur*SR), False)
    if shape == 'sine': w = np.sin(2*np.pi*freq*t)
    elif shape == 'saw': w = 2*(t*freq - np.floor(t*freq+0.5))
    elif shape == 'sqr': w = np.sign(np.sin(2*np.pi*freq*t))
    else: w = np.sin(2*np.pi*freq*t)
    fade = min(int(0.01*SR), len(w)//4)
    w[:fade] *= np.linspace(0,1,fade)
    w[-fade:] *= np.linspace(1,0,fade)
    return (w*amp).astype(np.float32)

def beep(f, d, amp=0.35): return tone(f, d, amp, 'sine')

def heartbeat(dur):
    sr = SR
    n = int(dur*sr)
    out = np.zeros(n, np.float32)
    bpm = 72
    beat_interval = int(sr * 60/bpm)
    for b in range(int(dur*bpm/60)+1):
        pos = b * beat_interval
        # lub
        for i, (f, a, d) in enumerate([(80,0.6,0.03),(60,0.5,0.02)]):
            start = pos + i*int(sr*0.06)
            end = min(n, start + int(d*sr))
            if start < n:
                seg = np.sin(2*np.pi*f*np.linspace(0,d,end-start)) * np.hanning(end-start) * a
                out[start:end] += seg
    return out

def cpu_hum(dur):
    t = np.linspace(0, dur, int(dur*SR), False)
    w = (np.sin(2*np.pi*50*t) * 0.3 +
         np.sin(2*np.pi*100*t) * 0.15 +
         np.sin(2*np.pi*200*t) * 0.08 +
         noise(dur, 0.04))
    return w.astype(np.float32)

def glitch_burst(dur):
    n = int(dur*SR)
    t = np.linspace(0, dur, n, False)
    f_arr = np.random.uniform(100, 4000, 16)
    w = sum(np.sin(2*np.pi*f*t)*random.uniform(0.04,0.12) for f in f_arr)
    w += noise(dur, 0.12)
    env = np.hanning(n)
    return (w * env).astype(np.float32)

def distort(arr, amt=3.0):
    return np.tanh(arr * amt).astype(np.float32)

def robot_chord(freqs, dur, amp=0.2):
    t = np.linspace(0, dur, int(dur*SR), False)
    w = sum(2*(t*f - np.floor(t*f+0.5)) * (amp/len(freqs)) for f in freqs)
    return w.astype(np.float32)

def glitch_stutter(audio, cuts=10):
    chunk = len(audio) // (cuts*3)
    result = []
    for _ in range(cuts):
        result.append(audio[:chunk])
    return np.concatenate(result[:cuts//2] + [audio])

def add_audio(a): audio_chunks.append(a.astype(np.float32))
def secs(n): return int(n*FPS)

# ─── VISUAL GLITCH EFFECTS ────────────────────────────────────────────────────

def glitch(img, intensity=0.4):
    arr = np.array(img, dtype=np.int32)
    # RGB channel split
    sh = int(intensity * 25)
    if sh > 0:
        arr[:,:,0] = np.roll(arr[:,:,0],  sh, axis=1)
        arr[:,:,2] = np.roll(arr[:,:,2], -sh, axis=1)
        arr[:,:,1] = np.roll(arr[:,:,1],  sh//2, axis=0)
    # scanline corruption
    num_lines = int(intensity * 15)
    for _ in range(num_lines):
        y = random.randint(0, H-1)
        x_shift = random.randint(-50, 50)
        arr[y] = np.roll(arr[y], x_shift, axis=0)
    # block corruption
    if intensity > 0.3:
        for _ in range(int(intensity*6)):
            bx = random.randint(0, W-50)
            by = random.randint(0, H-20)
            bw = random.randint(20, 80)
            bh = random.randint(5, 20)
            arr[by:by+bh, bx:bx+bw] = np.roll(arr[by:by+bh, bx:bx+bw],
                                                random.randint(-30,30), axis=1)
    # color inversion stripes
    if intensity > 0.5:
        for _ in range(int(intensity*4)):
            y = random.randint(0, H-3)
            arr[y:y+2] = 255 - arr[y:y+2]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

def vhs_effect(img):
    arr = np.array(img, np.float32)
    # Horizontal blur on green channel
    arr[:,:,1] = np.roll(arr[:,:,1], 2, axis=1)
    # Add slight noise
    arr += np.random.randn(*arr.shape) * 8
    # Scanlines
    arr[::3, :] *= 0.85
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

def pixel_sort_row(img, threshold=80):
    arr = np.array(img)
    for y in range(0, H, 4):
        row = arr[y]
        brightness = row.mean(axis=1)
        mask = brightness > threshold
        indices = np.where(mask)[0]
        if len(indices) > 2:
            start, end = indices[0], indices[-1]
            segment = arr[y, start:end+1]
            brightness_seg = segment.mean(axis=1)
            sorted_idx = np.argsort(brightness_seg)
            arr[y, start:end+1] = segment[sorted_idx]
    return Image.fromarray(arr)

def scanlines(img, alpha=80):
    arr = np.array(img)
    arr[::2, :] = (arr[::2, :] * (1 - alpha/255)).astype(np.uint8)
    return Image.fromarray(arr)

def chromatic_split(img, amount=8):
    r, g, b = img.split()
    r = np.roll(np.array(r),  amount, axis=1)
    b = np.roll(np.array(b), -amount, axis=1)
    return Image.merge("RGB", [Image.fromarray(r), g, Image.fromarray(b)])

# ─── TEXT HELPERS ─────────────────────────────────────────────────────────────

def new_img(bg=(0,0,0)): return Image.new("RGB", (W,H), bg)

def centered_text(draw, text, font, color, y=None, shadow=None):
    bb = draw.textbbox((0,0), text, font=font)
    tw, th = bb[2]-bb[0], bb[3]-bb[1]
    cx = (W-tw)//2
    cy = (H-th)//2 if y is None else y
    if shadow: draw.text((cx+3,cy+3), text, font=font, fill=shadow)
    draw.text((cx,cy), text, font=font, fill=color)

def save_frames(frames):
    for img in frames:
        img.save(f"{FRAMES_DIR}/frame_{frame_idx[0]:06d}.png")
        frame_idx[0] += 1

# ─── SCENES ───────────────────────────────────────────────────────────────────

def scene_title():
    """Smash-cut title with VHS static"""
    print("Scene: title")
    n = secs(2.5)
    frames = []
    for i in range(n):
        t = i/n
        img = new_img((0,0,0))
        d = ImageDraw.Draw(img)

        # Static noise background
        static = np.random.randint(0, 60, (H, W, 3), dtype=np.uint8)
        bg = Image.fromarray(static)
        img = Image.blend(img, bg, 0.6)
        d = ImageDraw.Draw(img)

        # Flashing "VS" title
        if int(t*16)%2==0 or t > 0.6:
            centered_text(d, "HUMAN", F_MED, (255,80,80), y=80, shadow=(80,0,0))
            centered_text(d, "VS", F_BIG, (255,255,255), y=145, shadow=(0,0,0))
            centered_text(d, "COMPUTER", F_MED, (80,180,255), y=245, shadow=(0,30,80))

        # VHS timestamp
        d.text((W-180, H-20), "REC ● 00:00:00:00", font=F_TINY, fill=(255,60,60))

        intensity = 0.1 + t*0.3
        img = glitch(img, intensity)
        img = chromatic_split(img, int(intensity*15))
        frames.append(scanlines(img))
    save_frames(frames)
    add_audio(np.concatenate([
        glitch_burst(0.3),
        distort(cpu_hum(0.5), 5),
        beep(220, 0.2, 0.5),
        beep(440, 0.2, 0.5),
        glitch_burst(0.5),
        beep(880, 0.5, 0.6),
    ]))

def scene_human_brain():
    """Human: messy, emotional, biological"""
    print("Scene: human brain")
    thoughts = [
        ("im hungry", (255,150,100)),
        ("what if im dying", (255,80,80)),
        ("lol", (255,220,50)),
        ("i should call mom", (255,180,180)),
        ("why did i say THAT in 2009", (200,100,255)),
        ("what IS a frog really", (100,255,180)),
        ("i love you", (255,150,180)),
        ("oh no", (255,50,50)),
        ("zzzzzz", (100,100,200)),
        ("coffee", (200,120,50)),
    ]
    n = secs(3.0)
    frames = []
    shown = []
    for i in range(n):
        t = i/n
        img = new_img((8,0,12))
        d = ImageDraw.Draw(img)

        # Add new thought
        if i % 5 == 0 and len(shown) < len(thoughts):
            shown.append((
                random.randint(10,W-200),
                random.randint(20,H-40),
                thoughts[len(shown)]
            ))

        centered_text(d, "HUMAN BRAIN", F_MONO, (180,120,200), y=5)

        for (x,y,(txt,col)) in shown:
            jx = x + int(math.sin(t*3 + x)*3)
            jy = y + int(math.cos(t*2 + y)*2)
            d.text((jx,jy), txt, font=F_SML, fill=col)

        # Heartbeat line
        heartline_y = H - 45
        d.text((5, heartline_y - 15), "VITALS:", font=F_TINY, fill=(255,100,100))
        for x in range(0, W, 2):
            wave_y = heartline_y + int(math.sin(x/W*20*math.pi + t*15)*8)
            # spike at ~1/3
            if 0.28 < (x/W + t*0.1)%1.0 < 0.32:
                wave_y = heartline_y - 25
            d.point((x, wave_y), fill=(255,80,80))

        # Occasional glitch
        if random.random() < 0.25:
            img = glitch(img, 0.15 + random.random()*0.2)

        frames.append(vhs_effect(img))
    save_frames(frames)
    add_audio(heartbeat(3.0) * 0.8 + noise(3.0, 0.03))

def scene_computer_brain():
    """Computer: cold, perfect, inhuman"""
    print("Scene: computer brain")
    n = secs(3.0)
    frames = []
    for i in range(n):
        t = i/n
        img = new_img((0,5,0))
        d = ImageDraw.Draw(img)

        # scrolling binary
        for col_x in range(0, W, 14):
            for row_y in range(-20, H+20, 16):
                yy = (row_y + int(t * 200 * (1 + (col_x/W)*0.5))) % (H+40) - 20
                bit = str(random.getrandbits(1)) if random.random() < 0.05 else \
                      str(int((i + col_x + row_y) % 2))
                br = 255 if yy > H*0.7 - int(t*H*0.3) else random.randint(40,120)
                d.text((col_x, yy), bit, font=F_TINY, fill=(0,br,0))

        centered_text(d, "CPU: 100%", F_MONO, (0,255,100), y=10)
        centered_text(d, "ERRORS: 0", F_MONO, (0,200,80), y=35)
        centered_text(d, "FEELINGS: 0", F_MONO, (0,160,60), y=60)

        # CPU speed counter
        ops = int(t * 3_000_000_000)
        d.text((5, H-20), f"OPS: {ops:,}", font=F_TINY, fill=(0,180,50))

        if random.random() < 0.1:
            img = glitch(img, 0.08)
        frames.append(scanlines(img))
    save_frames(frames)
    add_audio(cpu_hum(3.0) * 1.2 + noise(3.0, 0.02))

def scene_speed_battle():
    """Typing speed: Human vs Computer - computer wins instantly"""
    print("Scene: speed battle")
    n = secs(3.0)
    frames = []
    target = "THE QUICK BROWN FOX JUMPS OVER THE LAZY DOG"
    for i in range(n):
        t = i/n
        img = new_img((5,5,5))
        d = ImageDraw.Draw(img)

        centered_text(d, "TYPING SPEED TEST", F_SML, (200,200,200), y=20)

        # Human: slow
        h_chars = int(t * 12)  # ~60 WPM = pathetically slow
        h_text = target[:h_chars] + ("▌" if int(t*4)%2==0 else "")
        d.text((20, 110), "HUMAN:", font=F_MONO, fill=(255,120,120))
        d.text((20, 140), h_text[:40], font=F_MONO, fill=(255,200,200))
        h_pct = h_chars / len(target)
        d.rectangle([20, 170, W//2-10, 185], outline=(100,50,50))
        if h_pct > 0:
            d.rectangle([20, 170, 20+int((W//2-30)*h_pct), 185], fill=(255,80,80))

        # Computer: instant
        d.text((W//2+10, 110), "COMPUTER:", font=F_MONO, fill=(80,200,255))
        if t > 0.05:
            d.text((W//2+10, 140), target[:40], font=F_MONO, fill=(180,230,255))
            d.text((W//2+10, 160), "DONE 0.0003s", font=F_TINY, fill=(0,255,150))
            d.rectangle([W//2+10, 170, W-20, 185], fill=(0,180,255))

        # divider
        d.line([(W//2, 100),(W//2, H-20)], fill=(80,80,80), width=1)

        if t > 0.5 and int(t*12)%3==0:
            img = glitch(img, 0.2)
        frames.append(img)
    save_frames(frames)
    add_audio(np.concatenate([
        beep(440, 0.05, 0.2) for _ in range(12)
    ] + [glitch_burst(0.15), beep(880, 0.6, 0.5)]))

def scene_memory_battle():
    """Memory: Human forgets, Computer never does"""
    print("Scene: memory battle")
    n = secs(3.5)
    human_memories = [
        "grandma's birthday",
        "why i walked in here",
        "that guy's name from school",
        "where i put my keys",
        "what i was saying",
        "the dream i just had",
    ]
    frames = []
    for i in range(n):
        t = i/n
        img = new_img((10,5,5))
        d = ImageDraw.Draw(img)

        centered_text(d, "MEMORY TEST", F_MED, (200,200,200), y=60)

        # Human side - memories fading
        d.text((30, 250), "HUMAN MEMORY:", font=F_SML, fill=(255,150,150))
        for j, mem in enumerate(human_memories):
            yy = 360 + j*260
            fade_t = max(0, t*2 - j*0.25)
            alpha = max(0, int(255 * (1 - fade_t)))
            if alpha > 0:
                d.text((30, yy), f"• {mem}", font=F_MONO,
                       fill=(alpha, alpha//2, alpha//2))
            else:
                d.text((30, yy), f"• ...........", font=F_MONO,
                       fill=(40,20,20))

        # divider
        d.line([(W//2, 180),(W//2, H-40)], fill=(60,60,60), width=1)

        # Computer side - perfect recall
        d.text((W//2+20, 250), "COMPUTER:", font=F_SML, fill=(100,200,255))
        entries = [
            "file_001.txt: 2019-03-14",
            "email_47821: re: meeting",
            "photo_20240814.jpg: 4032x",
            "search_history: 1,847,392",
            "password_db: 847 entries",
            "EVERYTHING: ✓ intact",
        ]
        for j, entry in enumerate(entries):
            d.text((W//2+20, 360+j*260), entry, font=F_MONO, fill=(100,220,150))

        if t > 0.7 and int(t*10)%4==0:
            img = glitch(img, 0.15)
        frames.append(img)
    save_frames(frames)
    add_audio(np.concatenate([
        heartbeat(1.5)*0.4,
        tone(440, 0.1, 0.3, 'saw'),
        tone(220, 0.1, 0.2, 'saw'),
        tone(110, 0.3, 0.1, 'saw'),
        cpu_hum(1.5)*0.8,
    ]))

def scene_emotion_crash():
    """Computer tries to process human emotions - CRASH"""
    print("Scene: emotion crash")
    errors = [
        "ERROR: 'loneliness' undefined",
        "EXCEPTION: DivisionByZeroHope",
        "FATAL: grief.exe has stopped",
        "NULL: love not found in registry",
        "OVERFLOW: too many feelings",
        "SEGFAULT: accessing happiness",
        "KERNEL PANIC: crying.dll corrupt",
    ]
    n = secs(3.0)
    frames = []
    shown_errors = []
    for i in range(n):
        t = i/n
        img = new_img((15,0,0))
        d = ImageDraw.Draw(img)

        # blue screen vibe
        if t < 0.3:
            # "normal" computer operation
            img2 = new_img((0,0,40))
            d2 = ImageDraw.Draw(img2)
            centered_text(d2, "PROCESSING HUMAN...", F_SML, (150,150,255), y=100)
            d2.text((20,H//2), "Analyzing: emotions", font=F_MONO, fill=(100,100,200))
            frames.append(img2)
            continue

        # Add errors progressively
        new_e = int((t-0.3)/0.7 * len(errors))
        shown_errors = errors[:new_e+1]

        # background flicker
        intensity = min(0.8, (t-0.3)*2)
        for _ in range(3):
            ry = random.randint(0,H)
            d.line([(0,ry),(W,ry)], fill=(random.randint(150,255),0,0), width=1)

        centered_text(d, "CRITICAL ERROR", F_MED, (255,60,60), y=20, shadow=(80,0,0))
        for j, err in enumerate(shown_errors[-6:]):
            d.text((10, 70+j*38), err, font=F_MONO, fill=(255,120,100))

        img = glitch(img, 0.2 + intensity*0.4)
        img = chromatic_split(img, int(10 + intensity*20))
        frames.append(scanlines(img))
    save_frames(frames)
    add_audio(np.concatenate([
        cpu_hum(0.8),
        glitch_burst(0.4),
        distort(glitch_burst(0.3), 8),
        distort(noise(1.5, 0.5), 10),
    ]))

def scene_math_battle():
    """47 × 93 = ?"""
    print("Scene: math battle")
    n = secs(3.0)
    frames = []
    for i in range(n):
        t = i/n
        img = new_img((5,5,20))
        d = ImageDraw.Draw(img)

        centered_text(d, "47 × 93 = ?", F_BIG, (255,255,255), y=60, shadow=(30,30,80))

        # Human answer
        d.text((20, 190), "HUMAN:", font=F_MONO, fill=(255,150,150))
        if t < 0.3:
            d.text((20, 220), "uhhhhhhh", font=F_SML, fill=(200,100,100))
        elif t < 0.6:
            d.text((20, 220), "4000...ish? maybe?", font=F_SML, fill=(200,100,100))
        elif t < 0.85:
            d.text((20, 220), "give me a sec...", font=F_SML, fill=(200,100,100))
        else:
            d.text((20, 220), "4731?? idk man", font=F_SML, fill=(255,80,80))

        # Computer answer
        d.text((W//2+10, 190), "COMPUTER:", font=F_MONO, fill=(100,200,255))
        if t > 0.02:
            d.text((W//2+10, 220), "4371", font=F_BIG, fill=(0,255,150))
            if t > 0.1:
                d.text((W//2+10, 310), "0.000001s", font=F_MONO, fill=(0,180,100))

        d.line([(W//2, 180),(W//2, H-10)], fill=(60,60,80), width=1)

        if t > 0.7 and int(t*10)%3 == 0:
            img = glitch(img, 0.12)
        frames.append(img)
    save_frames(frames)
    add_audio(np.concatenate([
        silence(0.3),
        beep(261, 0.05,0.2), silence(0.05),
        beep(329, 0.05,0.2), silence(0.05),
        beep(392, 0.05,0.2),
        beep(1047,0.4, 0.5),
        silence(0.3),
        glitch_burst(0.5),
    ]))

def scene_sleep_impossible():
    """Computers don't sleep. Humans can't stop."""
    print("Scene: sleep")
    n = secs(3.0)
    frames = []
    # Moon position: upper-center of left half
    moon_cx, moon_cy, moon_r = W//4, H//2 - 300, 130
    logs = [
        "processing request #8472910",
        "request #8472911 received",
        "uptime: 847 days 14:22:03",
        "request #8472912 received",
        "cpu: 100% | sleep: never",
        "request #8472913 received",
        "processing request #8472914",
        "memory: 99.8% utilized",
        "request #8472915 received",
        "threads: 2048 active",
        "request #8472916 received",
        "errors: 0 | warnings: 0",
    ]
    for i in range(n):
        t = i/n
        # Split screen
        img = new_img((5,3,15))
        d = ImageDraw.Draw(img)

        # LEFT: human sleeping (bliss)
        d.rectangle([0,0,W//2,H], fill=(5,3,15))
        d.text((20, 60), "HUMAN @ 3AM", font=F_SML, fill=(100,80,150))
        # Moon (crescent)
        d.ellipse([moon_cx-moon_r, moon_cy-moon_r,
                   moon_cx+moon_r, moon_cy+moon_r], fill=(200,190,150))
        d.ellipse([moon_cx-moon_r+30, moon_cy-moon_r-15,
                   moon_cx+moon_r+15, moon_cy+moon_r-15], fill=(5,3,15))

        # Stars spread across left half
        for sx, sy in [(40,200),(180,350),(60,500),(220,150),(100,700),
                       (30,900),(200,800),(140,1100),(70,1300),(210,1500),
                       (50,1700),(170,1850)]:
            br = int(150 + 105*math.sin(t*4 + sx))
            d.ellipse([sx-2,sy-2,sx+2,sy+2], fill=(br,br,255))

        # Zzz animation: drifting upward from H//2+200
        for z_i in range(5):
            zx = 60 + z_i*40 + int(t*60)
            zy = H//2 + 200 - z_i*120 - int(t*200)
            fnt = [F_SML, F_MED, F_SML, F_MONO, F_SML][z_i]
            alpha = max(0, 255 - z_i*45)
            d.text((zx % (W//2 - 60) + 20, zy), "z", font=fnt,
                   fill=(150, 100, min(255, alpha+50)))

        # RIGHT: computer never sleeps
        d.rectangle([W//2,0,W,H], fill=(0,8,0))
        d.text((W//2+20, 60), "COMPUTER @ 3AM", font=F_SML, fill=(0,150,50))

        # scrolling log lines — scroll from bottom to top over the scene
        scroll = int(t * (H + len(logs)*90))
        for j, log in enumerate(logs):
            y_offset = H + j*90 - scroll
            if -30 < y_offset < H:
                br = max(80, 180 - abs(y_offset - H//2)//8)
                d.text((W//2+15, y_offset), log, font=F_MONO, fill=(0,br+40,0))

        d.line([(W//2,0),(W//2,H)], fill=(60,60,60), width=2)

        if random.random() < 0.1:
            img = glitch(img, 0.08)
        frames.append(vhs_effect(img))
    save_frames(frames)
    hb = heartbeat(3.0)*0.3
    add_audio(hb + cpu_hum(3.0)*0.5 + noise(3.0, 0.02))

def scene_creativity():
    """Human creates chaos. Computer draws a perfect circle."""
    print("Scene: creativity")
    n = secs(3.5)
    frames = []
    # Circle centers: vertically centered on screen
    h_cx, h_cy = W//4, H//2
    c_cx, c_cy = W//2 + W//4, H//2
    for i in range(n):
        t = i/n
        img = new_img((10,8,12))
        d = ImageDraw.Draw(img)

        centered_text(d, "DRAW A CIRCLE", F_MED, (180,180,180), y=60)

        # Human drawing: wobbly, expressive
        d.text((20, 200), "HUMAN:", font=F_SML, fill=(255,180,100))
        pts = []
        for a in range(0, 361, 6):
            rad = math.radians(a)
            wobble = 1 + 0.15*math.sin(a*0.3) + 0.08*math.sin(a*1.7+1)
            r = 200 * wobble * min(1, t*3)
            x = int(h_cx + r*math.cos(rad))
            y = int(h_cy + r*math.sin(rad))
            pts.append((x,y))
        if len(pts) > 2:
            d.line(pts, fill=(255,180,80), width=4)
        # Extra scribble marks
        for _ in range(int(t*8)):
            random.seed(_ + i//5)
            ax = h_cx + random.randint(-220,220)
            ay = h_cy + random.randint(-220,220)
            d.line([(ax,ay),(ax+random.randint(-30,30),ay+random.randint(-30,30))],
                   fill=(200,120,50), width=3)
        d.text((h_cx-80, h_cy+240), "it's expressive!!", font=F_SML, fill=(200,150,80))

        # Computer drawing: perfect
        d.line([(W//2,0),(W//2,H)], fill=(60,60,70), width=1)
        d.text((W//2+20, 200), "COMPUTER:", font=F_SML, fill=(80,200,255))
        cr = 200
        d.ellipse([c_cx-cr, c_cy-cr, c_cx+cr, c_cy+cr], outline=(0,200,255), width=4)
        if t > 0.2:
            d.text((c_cx-80, c_cy+230), "r = 200.000000px", font=F_MONO, fill=(0,180,200))
            d.text((c_cx-80, c_cy+265), "± 0.000000px", font=F_MONO, fill=(0,150,170))

        if t > 0.6 and int(t*14)%4==0:
            img = glitch(img, 0.18)
            img = chromatic_split(img, 8)
        frames.append(img)
    save_frames(frames)
    add_audio(np.concatenate([
        robot_chord([261,330,392], 0.8, 0.15),
        beep(523, 0.2, 0.3),
        glitch_burst(0.3),
        cpu_hum(1.4)*0.6,
    ]))

def scene_the_merge():
    """What if we combined them? The singularity glitch"""
    print("Scene: the merge")
    n = secs(4.0)
    frames = []
    human_words = ["feeling","hoping","breathing","crying","dreaming","dying","loving","hurting"]
    cpu_words   = ["processing","computing","allocating","querying","hashing","looping","segfault"]
    for i in range(n):
        t = i/n
        blend_t = min(1.0, (t - 0.2) * 2) if t > 0.2 else 0

        # Background: human pink merging into cpu green
        r = int(10 + 20*blend_t)
        g = int(5 + 30*blend_t)
        b = int(15)
        img = new_img((r,g,b))
        d = ImageDraw.Draw(img)

        # Left words (human), Right words (cpu)
        random.seed(i//3)
        for _ in range(6):
            wx = random.randint(0,W//2-60)
            wy = random.randint(10,H-30)
            wrd = random.choice(human_words)
            alpha = int(255 * (1-blend_t) + 80*blend_t)
            d.text((wx,wy), wrd, font=F_TINY, fill=(alpha,alpha//2,alpha//2))
        for _ in range(6):
            wx = random.randint(W//2+10,W-90)
            wy = random.randint(10,H-30)
            wrd = random.choice(cpu_words)
            alpha = int(255 * blend_t + 80*(1-blend_t))
            d.text((wx,wy), wrd, font=F_TINY, fill=(alpha//4,alpha,alpha//4))

        if blend_t < 0.5:
            centered_text(d, "HUMAN + MACHINE", F_MED, (200,200,255), shadow=(20,20,50))
        elif blend_t < 0.8:
            col = (int(255*blend_t), int(255*(1-blend_t)), 200)
            centered_text(d, "MERGING...", F_MED, col)
        else:
            # glitched merged state
            msg = random.choice(["PROCESSING FEELINGS","COMPUTING LOVE",
                                 "MEMORY: I AM BOTH","UNDEFINED IDENTITY","01101000 01110101"])
            centered_text(d, msg, F_MED, (200,255,200), shadow=(0,80,0))

        intensity = 0.1 + blend_t*0.6
        img = glitch(img, intensity)
        if blend_t > 0.5:
            img = chromatic_split(img, int(blend_t*20))
        if t > 0.7:
            img = pixel_sort_row(img, threshold=100)
        frames.append(scanlines(img))
    save_frames(frames)
    # Audio: heartbeat morphs into cpu hum
    hb = heartbeat(4.0) * np.clip(1 - np.linspace(0,1,int(4*SR))*1.5, 0, 1)
    cpu = cpu_hum(4.0) * np.linspace(0,1,int(4*SR))
    glitch_layer = glitch_burst(4.0) * 0.3
    combined = hb + cpu + glitch_layer
    add_audio(distort(combined, 2.0))

def scene_final_question():
    """Who wins? Static holds the answer."""
    print("Scene: final question")
    n = secs(3.5)
    answers = ["COMPUTER","HUMAN","NEITHER","BOTH","DOES IT MATTER","...","YOU","undefined"]
    frames = []
    for i in range(n):
        t = i/n
        img = new_img((0,0,0))
        d = ImageDraw.Draw(img)

        # Heavy static
        static = np.random.randint(0, int(40+t*60), (H, W, 3), dtype=np.uint8)
        img = Image.fromarray(static.astype(np.uint8))
        d = ImageDraw.Draw(img)

        if t < 0.15:
            centered_text(d, "WHO WINS?", F_BIG, (255,255,255), shadow=(100,100,100))
        elif t < 0.85:
            ai = int(t * len(answers)) % len(answers)
            col = (random.randint(200,255), random.randint(0,100), random.randint(0,100)) \
                  if random.random() < 0.5 else (255,255,255)
            centered_text(d, answers[ai], F_BIG, col)
        else:
            centered_text(d, "...", F_BIG, (200,200,200))

        intensity = 0.3 + t*0.5
        img = glitch(img, intensity)
        img = chromatic_split(img, int(intensity*25))
        frames.append(img)
    save_frames(frames)
    add_audio(distort(noise(3.5, 0.6), 8))

def scene_end():
    """Black. Then a cursor blinking."""
    print("Scene: end")
    n = secs(2.0)
    frames = []
    for i in range(n):
        t = i/n
        img = new_img((0,0,0))
        d = ImageDraw.Draw(img)
        if int(t*4)%2==0:
            d.text((W//2-8, H//2-10), "▌", font=F_MED, fill=(200,200,200))
        if t > 0.7:
            centered_text(d, "fin", F_SML, (60,60,60), y=H-30)
        frames.append(img)
    save_frames(frames)
    add_audio(silence(2.0))

# ─── RENDER ──────────────────────────────────────────────────────────────────

print("=== Generating scenes ===")
scene_title()
scene_human_brain()
scene_computer_brain()
scene_speed_battle()
scene_memory_battle()
scene_emotion_crash()
scene_math_battle()
scene_sleep_impossible()
scene_creativity()
scene_the_merge()
scene_final_question()
scene_end()

print(f"Total frames: {frame_idx[0]} ({frame_idx[0]/FPS:.1f}s)")

print("Writing audio...")
audio = np.concatenate(audio_chunks)
mx = np.max(np.abs(audio))
if mx > 0: audio = audio / mx * 0.88
audio = np.clip(audio, -1.0, 1.0)

wav_path = f"{WORK}/audio.wav"
with wave.open(wav_path, 'w') as wf:
    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(SR)
    wf.writeframes((audio*32767).astype(np.int16).tobytes())
print(f"Audio: {len(audio)/SR:.1f}s")

print("Launching preview...")
import matplotlib.pyplot as plt
import matplotlib.animation as animation

step = max(1, frame_idx[0] // 120)  # max ~120 frames affichées
frame_files = [
    f"{FRAMES_DIR}/frame_{f:06d}.png"
    for f in range(0, frame_idx[0], step)
]

fig, ax = plt.subplots(figsize=(8, 4.5))
ax.axis("off")
fig.patch.set_facecolor("black")
im = ax.imshow(Image.open(frame_files[0]))

def update(idx):
    im.set_data(Image.open(frame_files[idx]))
    return [im]

ani = animation.FuncAnimation(
    fig, update, frames=len(frame_files),
    interval=1000 // FPS, blit=True, repeat=True
)
plt.tight_layout(pad=0)
plt.show()