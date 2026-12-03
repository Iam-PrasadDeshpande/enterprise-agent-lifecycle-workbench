"""Cut a ~3 minute LinkedIn-style summary (desktop only) from the recorded full demo, with new narration (Windows SAPI, offline), headline per scene and burned-in subtitles.
Usage: python scripts/make_summary_video.py <full_demo.mp4> <out_dir>
Each scene = (source start seconds in the full demo, speed-up, headline, narration). The app footage is cropped to remove the old caption bar. No phone footage is used."""
import re, subprocess, sys, wave
from pathlib import Path
import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

SRC, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
FF = imageio_ffmpeg.get_ffmpeg_exe()
VOICE, RATE = "Microsoft Zira Desktop", -1
FB, FR = "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/segoeui.ttf"
BG, ACC = (15, 32, 52), (255, 176, 32)

SCENES = [
    (58, 1.0, "Retiring an AI agent is a business decision",
     "Retiring an AI agent is not a technical switch-off. It is a business decision with technical consequences. This is ALDW, a lifecycle workbench for enterprise agents, from onboarding to retirement."),
    (72, 1.0, "Owners decide. The advisor only advises.",
     "Every agent has an accountable owner. A read-only advisor answers in plain language, shows its trace, and refuses to retire anything. Decisions belong to people."),
    (94, 1.2, "Clear boundaries: trusted, modelled, shared",
     "The architecture has clear boundaries: a trusted control plane, a local sandbox, and modelled platforms that are never contacted. Shared components stay. Dedicated ones go."),
    (131, 1.8, "Gates and signals can say no",
     "Agents pass four human gates, and production also needs a promotion signal. Signals recommend with evidence, but they never change state on their own."),
    (231, 1.5, "Economics: cost, usage, quality",
     "Cost belongs to a business owner. The portfolio shows usage, cost per outcome, quality and model end-of-life signals. This is where a retirement conversation begins."),
    (265, 2.0, "Owner leaves: recertify, never orphan",
     "When an owner leaves, the agent is not orphaned. Access is recertified, and a tenant scan finds permissions nobody declared."),
    (316, 1.6, "Footprint: what goes, what stays",
     "Retirement starts with the footprint: what goes with the agent, what is shared and must stay, and who depends on it."),
    (436, 2.2, "Plan, notice window, approvals by role",
     "Consumers get a notice window. A dry run proves nothing changes yet. Then approvals from different roles, each bound to the exact plan, and stale if anything shifts."),
    (492, 2.4, "Execute: rules enforced, not suggested",
     "Run too early and the system refuses. Advance the calendar, and execution closes requests, resolves obligations, revokes access and stops the runtime, step by step, with evidence."),
    (538, 2.4, "Verify: prove it is gone",
     "A command finishing is not success. Verification probes every exposed path, and each must be denied. Undeclared access blocks closure, and there is no accept-the-risk button."),
    (630, 1.6, "Independent closure and retirement report",
     "An independent validator closes it against fifteen criteria, each with evidence. The report records why, who was accountable, and the lessons learned."),
    (905, 2.0, "Live lifecycle: onboard to pilot",
     "Then the whole life runs live. Register an agent, pass four gates, and production is still refused until the promotion signal is ready."),
    (1018, 2.2, "Suspend is not retire",
     "Deploy, run, and suspend in an emergency. Suspension is reversible, and deliberately separate from retirement."),
    (1175, 3.0, "Finance agent: dependants and obligations",
     "Retiring a finance agent needs written acknowledgements from dependants, three approver roles, and resolved obligations, before anything is switched off."),
    (1327, 3.0, "Failures and edge cases, tested",
     "Failures are rehearsed too: stale approvals, legal holds, partial failures, and shared credentials that cannot be retired."),
    (715, 2.0, "Evidence you can verify",
     "Every action is a hash-chained evidence event, verified live, with honest limits. The design is compared with industry guidance, and no compliance is claimed."),
    (777, 1.0, "Retirement: a business process with technical proof",
     "Retirement is a business process with technical proof. Accountable owners decide, consumers are told, access disappears, and an independent validator closes it. Try the live app."),
]


def font(p, s): return ImageFont.truetype(p, s)


def wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw: cur = t
        else: lines.append(cur); cur = w
    return lines + [cur]


def bg_png(i, head, path):
    im = Image.new("RGB", (1920, 1080), BG); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 1920, 8], fill=ACC)
    d.text((80, 34), "ALDW  ·  AGENT LIFECYCLE & RETIREMENT", font=font(FB, 24), fill=ACC)
    f = font(FB, 52)
    for k, ln in enumerate(wrap(d, head, f, 1760)[:1]): d.text((80, 66 + k * 60), ln, font=f, fill=(255, 255, 255))
    d.rectangle([76, 146, 1844, 944], outline=(60, 85, 115), width=2)
    d.text((80, 1046), "Synthetic data  ·  simulated calendar  ·  no live systems connected", font=font(FR, 22), fill=(150, 165, 185))
    d.text((1840 - d.textlength(f"{i + 1}/{len(SCENES)}", font=font(FR, 22)), 1046), f"{i + 1}/{len(SCENES)}", font=font(FR, 22), fill=(150, 165, 185))
    im.save(path)


def sub_png(text, path):
    im = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = font(FB, 38)
    lines = wrap(d, text, f, 1700); h = len(lines) * 50 + 24; y0 = 1000 - h
    d.rounded_rectangle([110, y0, 1810, y0 + h], radius=14, fill=(0, 0, 0, 200))
    for k, ln in enumerate(lines): d.text((960 - d.textlength(ln, font=f) / 2, y0 + 12 + k * 50), ln, font=f, fill=(255, 255, 255))
    im.save(path)


def synth(i, text):
    wav, txt = OUT / f"s{i:02d}.wav", OUT / f"s{i:02d}.txt"; txt.write_text(text, encoding="utf8")
    ps = (f"Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SelectVoice('{VOICE}'); $s.Rate={RATE}; "
          f"$s.SetOutputToWaveFile('{wav}'); $s.Speak([IO.File]::ReadAllText('{txt}', [Text.Encoding]::UTF8)); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    with wave.open(str(wav)) as w: return wav, w.getnframes() / w.getframerate()


def tfmt(t): ms = int(round(t * 1000)); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


clips, srt, off, n = [], [], 0.0, 1
for i, (start, speed, head, say) in enumerate(SCENES):
    wav, dur = synth(i, say); d = dur + 0.5
    bgp = OUT / f"bg{i:02d}.png"; bg_png(i, head, bgp)
    sents = re.split(r"(?<=[.!?])\s+", say); tot = sum(len(s) for s in sents); t = 0.0; ins, flt, last = [], "", "[b]"
    inputs = ["-loop", "1", "-i", str(bgp), "-ss", str(start), "-t", f"{d * speed:.2f}", "-i", str(SRC), "-i", str(wav)]
    flt = (f"[1:v]setpts=(PTS-STARTPTS)/{speed},fps=25,crop=1440:646:0:0,scale=1764:-2,setsar=1[v];[0:v][v]overlay=78:148:shortest=1[b0];")
    cur = "b0"
    for k, s in enumerate(sents):
        span = dur * len(s) / tot; a, z = t, t + span + (0.5 if k == len(sents) - 1 else 0); t += span
        sp = OUT / f"sub{i:02d}_{k}.png"; sub_png(s, sp); inputs += ["-loop", "1", "-i", str(sp)]
        flt += f"[{cur}][{3 + k}:v]overlay=0:0:enable='between(t,{a:.2f},{z:.2f})'[b{k + 1}];"; cur = f"b{k + 1}"
        srt.append(f"{n}\n{tfmt(off + a)} --> {tfmt(off + z)}\n{s}\n"); n += 1
    out = OUT / f"scene{i:02d}.mp4"
    cmd = [FF, "-y", *inputs, "-filter_complex", flt + f"[2:a]aresample=44100,apad,atrim=0:{d:.2f}[a]", "-map", f"[{cur}]", "-map", "[a]", "-t", f"{d:.2f}",
           "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-r", "25", "-c:a", "aac", "-b:a", "160k", "-ac", "2", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: print(r.stderr[-1500:]); raise SystemExit(f"scene {i} failed")
    clips.append(out); off += d; print(f"scene {i:02d} {d:5.1f}s  src@{start}s x{speed}  {head}")

lst = OUT / "list.txt"; lst.write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf8")
final = OUT / "ALDW_Summary_LinkedIn.mp4"
r = subprocess.run([FF, "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(final)], capture_output=True, text=True, cwd=str(OUT))
if r.returncode: print(r.stderr[-1500:]); raise SystemExit("concat failed")
(OUT / "ALDW_Summary_LinkedIn.srt").write_text("\n".join(srt), encoding="utf8")
(OUT / "narration.md").write_text("\n\n".join(f"**{h}**\n{s}" for _, _, h, s in SCENES), encoding="utf8")
print("OK", final, f"{off:.0f}s ({off / 60:.1f} min)")
