#!/usr/bin/env python3
"""Mary Celeste parallax cinematic renderer (720x1280, 30fps).
Layers per scene: blurred background (slow) + feathered main plate (medium)
+ foreground waves/fog/birds/dust (fast) = 3-layer parallax.
Requires: Pillow, numpy, ffmpeg. VO wavs in audio/vo-N.wav (pre-rendered Piper).
"""
import argparse, json, math, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

W, H, FPS = 720, 1280, 30
ROOT = os.path.dirname(os.path.abspath(__file__))

def font(size, bold=True):
    names = ["DejaVuSerif-Bold.ttf" if bold else "DejaVuSerif.ttf"]
    for base in ["/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/TTF/", ""]:
        for n in names:
            p = base + n
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default()

# scene visual config: image, flip, crop center start->end (fractions), crop scale start->end, kind
VIS = {
    "ship":       ("assets/scene-ship.webp",     False, (0.42,0.50),(0.50,0.46), 0.92,0.78, "sea"),
    "harbor":     ("assets/scene-harbor.webp",   False, (0.52,0.52),(0.46,0.47), 0.94,0.80, "harbor"),
    "cabin":      ("assets/scene-cabin.webp",    False, (0.55,0.50),(0.50,0.55), 0.90,0.74, "cabin"),
    "ship_flip":  ("assets/scene-ship.webp",     True,  (0.55,0.45),(0.46,0.52), 0.78,0.92, "sea"),
    "cabin2":     ("assets/scene-cabin.webp",    True,  (0.48,0.56),(0.56,0.48), 0.80,0.94, "cabin"),
    "barrels":    ("assets/scene-harbor.webp",   False, (0.42,0.72),(0.50,0.64), 0.72,0.60, "harbor"),
    "lifeboat":   ("assets/scene-lifeboat.webp", False, (0.50,0.52),(0.44,0.46), 0.94,0.80, "sea"),
    "ship_close": ("assets/scene-ship.webp",     False, (0.46,0.46),(0.50,0.52), 0.76,0.95, "sea"),
}

def ease(t): return t*t*(3-2*t)
def lerp(a,b,t): return a+(b-a)*t

_cache = {}
def load(path, flip):
    key=(path,flip)
    if key not in _cache:
        im = Image.open(os.path.join(ROOT,path)).convert("RGB")
        if flip: im = im.transpose(Image.FLIP_LEFT_RIGHT)
        _cache[key]=im
    return _cache[key]

def plate(im, cx, cy, scale):
    """Crop a 9:16 window (scale = fraction of width) around center, resize to canvas."""
    iw, ih = im.size
    cw = int(iw*scale); ch = int(cw*16/9)
    if ch > ih: ch = ih; cw = int(ch*9/16)
    x = int(min(max(cx*iw-cw/2,0), iw-cw)); y = int(min(max(cy*ih-ch/2,0), ih-ch))
    return im.crop((x,y,x+cw,y+ch)).resize((W,H), Image.BICUBIC)

def feather_mask(margin=28):
    m = Image.new("L",(W,H),0); d=ImageDraw.Draw(m)
    d.rectangle([margin,margin,W-margin,H-margin],fill=255)
    return m.filter(ImageFilter.GaussianBlur(42))

MASK = feather_mask()
VIGN = None
def vignette():
    global VIGN
    if VIGN is None:
        y,x = np.mgrid[0:H,0:W]
        d = np.sqrt(((x-W/2)/(W*0.75))**2 + ((y-H/2)/(H*0.75))**2)
        a = np.clip((d-0.55)*0.55,0,0.62)
        VIGN = Image.fromarray((a*255).astype(np.uint8),"L")
    return VIGN

def foreground(kind, t, seed):
    """Fast foreground layer: waves / fog / birds / dust."""
    ov = Image.new("RGBA",(W,H),(0,0,0,0)); d=ImageDraw.Draw(ov)
    rng = np.random.default_rng(seed)
    if kind in ("sea","harbor"):
        # dark wave silhouettes, two bands moving at different speeds
        for band,(base,amp,alpha,speed) in enumerate([(1130,26,120,55),(1215,34,175,95)]):
            pts=[]
            for x in range(-40,W+41,20):
                y = base + amp*math.sin((x+t*speed)/95.0+band*2.1) + amp*0.5*math.sin((x-t*speed*0.6)/47.0)
                pts.append((x,y))
            d.polygon(pts+[(W+40,H+40),(-40,H+40)], fill=(8,14,24,alpha))
        # drifting fog bands
        for i in range(3):
            fy = 300+i*260 + 18*math.sin(t*0.25+i)
            fx = ((t*(14+i*9)+i*300) % (W+560))-280
            d.ellipse([fx-280,fy-42,fx+280,fy+42], fill=(255,225,190,26))
        # birds
        for i in range(5):
            bx = ((i*173 + t*(26+i*6)) % (W+120))-60
            by = 150+i*46 + 12*math.sin(t*0.9+i*1.7)
            flap = 7*math.sin(t*6+i)
            d.line([bx-13,by-flap,bx,by], fill=(20,16,18,190), width=3)
            d.line([bx,by,bx+13,by-flap], fill=(20,16,18,190), width=3)
    else:  # cabin dust motes + light haze
        for i in range(46):
            px = (rng.random()*W + t*(6+i%5*3)) % W
            py = (rng.random()*H - t*(4+i%4*2)) % H
            r = 1.5+(i%3)
            d.ellipse([px-r,py-r,px+r,py+r], fill=(255,220,170,70))
        d.ellipse([-220,120,420,760], fill=(255,205,140,20))
    return ov

def wrap(text, fnt, maxw=620):
    words, lines, cur = text.split(), [], ""
    tmp = ImageDraw.Draw(Image.new("RGB",(10,10)))
    for w in words:
        trial = (cur+" "+w).strip()
        if tmp.textlength(trial, font=fnt) <= maxw: cur=trial
        else: lines.append(cur); cur=w
    if cur: lines.append(cur)
    return lines

def phrases(text):
    out=[]
    for part in text.replace("...","…").split(". "):
        p=part.strip().rstrip(".")
        if p: out.append(p+("." if not p.endswith(("?","…")) else ""))
    # split long phrases at commas for readable subtitles
    final=[]
    for p in out:
        if len(p.split())>11 and "," in p:
            bits=[b.strip() for b in p.split(",")]
            buf=""
            for b in bits:
                if len((buf+" "+b).split())<=11: buf=(buf+", "+b) if buf else b
                else: final.append(buf+","); buf=b
            if buf: final.append(buf)
        else: final.append(p)
    return final

def draw_text(frame, scene, local_t, vo_dur):
    d = ImageDraw.Draw(frame,"RGBA")
    # location label, fade in/out
    label = scene.get("label","")
    if label:
        a = int(235*min(1,local_t/0.6)*min(1,max(0,(vo_dur+0.4-local_t))/0.6))
        if a>0:
            spaced = " ".join(list(label))
            size=26
            f = font(size); tw = d.textlength(spaced, font=f)
            while tw>620 and size>16:
                size-=2; f=font(size); tw=d.textlength(spaced,font=f)
            x=(W-tw)/2; y=118
            d.text((x,y), spaced, font=f, fill=(255,238,210,a), stroke_width=2, stroke_fill=(0,0,0,int(a*0.85)))
            d.line([W/2-70,y+46,W/2+70,y+46], fill=(255,210,150,int(a*0.8)), width=2)
    # subtitle phrase by word-proportional timing
    ph = phrases(scene["text"]); total_words=sum(len(p.split()) for p in ph)
    acc=0; current=None
    vt = local_t-0.3
    for p in ph:
        dur = vo_dur*len(p.split())/total_words
        if acc <= vt < acc+dur: current=p; break
        acc+=dur
    if current and 0 <= vt <= vo_dur+0.25:
        f = font(30)  # locked spec: 30px at 720x1280
        lines = wrap(current, f)
        lh=40; y0 = 1068 - lh*len(lines)
        for i,line in enumerate(lines):
            tw=d.textlength(line,font=f); x=(W-tw)/2
            d.text((x,y0+i*lh), line, font=f, fill=(255,255,255,255),
                   stroke_width=3, stroke_fill=(0,0,0,255))
    return frame

def scene_frame(scene, idx, local_t, dur, vo_dur, subtitles=True):
    path,flip,c0,c1,s0,s1,kind = VIS[scene["scene"]]
    im = load(path,flip)
    t = ease(min(max(local_t/dur,0),1))
    cx,cy = lerp(c0[0],c1[0],t), lerp(c0[1],c1[1],t)
    scale = lerp(s0,s1,t)
    # background layer: blurred, moves opposite & slower
    bg = plate(im, lerp(c1[0],c0[0],t), lerp(c1[1],c0[1],t), min(1.0,scale*1.18))
    bg = bg.filter(ImageFilter.GaussianBlur(14))
    bg = ImageEnhance.Brightness(bg).enhance(0.82)
    # midground plate with feathered edge, slight counter-offset
    mid = plate(im,cx,cy,scale)
    frame = bg.copy()
    frame.paste(mid,(int(10*math.sin(t*math.pi)*(1 if idx%2==0 else -1)),0),MASK)
    # foreground fast layer
    frame = Image.alpha_composite(frame.convert("RGBA"), foreground(kind, local_t+idx*7.3, idx))
    # vignette + top/bottom gradient
    black = Image.new("RGBA",(W,H),(0,0,0,255))
    frame = Image.composite(black, frame, vignette())
    if subtitles:
        frame = draw_text(frame, scene, local_t, vo_dur)
    return frame.convert("RGB")

def wav_duration(p):
    with wave.open(p) as w: return w.getnframes()/w.getframerate()

def build_audio(scenes, starts, vo_durs, total):
    sr=44100
    mix=np.zeros(int(total*sr),dtype=np.float64)
    for i,(st,vd) in enumerate(zip(starts,vo_durs)):
        raw=os.path.join(ROOT,f"audio/vo-{i}.wav"); tmp=f"/tmp/mc-vo-{i}.wav"
        subprocess.run(["ffmpeg","-y","-v","error","-i",raw,"-filter:a","atempo=1.08,aresample=44100",tmp],check=True)
        with wave.open(tmp) as w:
            data=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).astype(np.float64)/32768
        pos=int((st+0.3)*sr); end=min(len(mix),pos+len(data))
        mix[pos:end]+=data[:end-pos]*0.95
    # self-made ambient music: low pad + ocean noise + sparse notes
    t=np.arange(len(mix))/sr
    music=np.zeros_like(mix)
    chords=[(110.0,164.81,261.63),(87.31,130.81,220.0),(98.0,146.83,246.94),(110.0,164.81,261.63)]
    seg=len(mix)//4
    for i,ch in enumerate(chords):
        s=slice(i*seg,(i+1)*seg if i<3 else len(mix)); tt=t[s]
        env=0.6+0.4*np.sin(2*np.pi*tt/17+i)
        for f in ch: music[s]+=0.028*env*np.sin(2*np.pi*f*tt)
    rng=np.random.default_rng(7)
    noise=np.convolve(rng.standard_normal(len(mix)),np.ones(900)/900,mode="same")
    swell=0.5+0.5*np.sin(2*np.pi*t/9.5)
    music+=noise*0.55*swell
    for j,nt in enumerate([4,13,23,34,45,56,65]):
        if nt>=total: continue
        f=[440,523.25,392,587.33,440,659.25,523.25][j]
        s=int(nt*sr); ln=int(3.2*sr); tt=np.arange(ln)/sr
        note=0.05*np.sin(2*np.pi*f*tt)*np.exp(-tt*1.4)
        music[s:s+ln]+=note[:max(0,min(ln,len(mix)-s))]
    fade=np.minimum(1,np.minimum(t/2.5,(total-t)/3))
    mix+=music*np.clip(fade,0,1)
    mix=np.clip(mix,-0.97,0.97)
    out=os.path.join(ROOT,"audio/mix.wav")
    with wave.open(out,"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((mix*32767).astype(np.int16).tobytes())
    return out

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--out",default=os.path.join(ROOT,"mary-celeste-parallax-720x1280.mp4"))
    ap.add_argument("--cover",default=os.path.join(ROOT,"cover-mary-celeste.jpg"))
    args=ap.parse_args()
    scenes=json.load(open(os.path.join(ROOT,"script.json")))
    vo_durs=[wav_duration(os.path.join(ROOT,f"audio/vo-{i}.wav"))/1.08 for i in range(len(scenes))]
    durs=[d+0.65 for d in vo_durs]
    starts=[]; acc=0
    for d in durs: starts.append(acc); acc+=d
    total=acc
    print(f"scenes={len(scenes)} total={total:.2f}s vo={[round(d,1) for d in vo_durs]}",flush=True)
    audio=build_audio(scenes,starts,vo_durs,total)
    # cover: clean frame, no subtitles
    scene_frame(scenes[0],0,2.0,durs[0],vo_durs[0],subtitles=False).save(args.cover,quality=90)
    cmd=["ffmpeg","-y","-v","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}",
         "-r",str(FPS),"-i","-","-i",audio,"-c:v","libx264","-pix_fmt","yuv420p",
         "-crf","19","-preset","medium","-c:a","aac","-b:a","128k","-shortest",args.out]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    nframes=int(total*FPS); fade=0.5
    for n in range(nframes):
        gt=n/FPS
        idx=max(i for i,s in enumerate(starts) if s<=gt)
        local=gt-starts[idx]
        frame=scene_frame(scenes[idx],idx,local,durs[idx],vo_durs[idx])
        # crossfade into next scene
        remain=durs[idx]-local
        if idx+1<len(scenes) and remain<fade:
            nxt=scene_frame(scenes[idx+1],idx+1,fade-remain,durs[idx+1],vo_durs[idx+1])
            frame=Image.blend(frame,nxt,1-remain/fade)
        proc.stdin.write(frame.tobytes())
        if n%300==0: print(f"frame {n}/{nframes}",flush=True)
    proc.stdin.close(); proc.wait()
    if proc.returncode: sys.exit(proc.returncode)
    print("done",args.out)

if __name__=="__main__":
    main()
