"""Join the demo parts into one MP4 (1440x810; phone parts are centred on a dark background) and merge their subtitles with the right offsets.
Usage: python scripts/concat_demo.py <out.mp4> <part1.mp4> [part2.mp4 ...]   (each part folder also holds ALDW_demo.srt)"""
import re, subprocess, sys
from pathlib import Path
import imageio_ffmpeg

FF = imageio_ffmpeg.get_ffmpeg_exe()
out, parts = Path(sys.argv[1]), [Path(p) for p in sys.argv[2:]]


def duration(p):
    r = subprocess.run([FF, "-i", str(p)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))


def tsec(s):
    h, m, rest = s.split(":"); sec, ms = rest.split(","); return int(h) * 3600 + int(m) * 60 + int(sec) + int(ms) / 1000


def tfmt(t):
    ms = int(round(t * 1000)); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


durs = [duration(p) for p in parts]
cmd = [FF, "-y"]
for p in parts:
    cmd += ["-i", str(p)]
fl = ""
for i in range(len(parts)):
    fl += (f"[{i}:v]scale=1440:810:force_original_aspect_ratio=decrease,pad=1440:810:(ow-iw)/2:(oh-ih)/2:color=0x0f2034,setsar=1,fps=25[v{i}];"
           f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{i}];")
fl += "".join(f"[v{i}][a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=1[v][a]"
# merged subtitles
idx, off, lines = 1, 0.0, []
for p, d in zip(parts, durs):
    srt = p.parent / "ALDW_demo.srt"
    if srt.exists():
        for blk in srt.read_text(encoding="utf8").strip().split("\n\n"):
            b = blk.split("\n")
            if len(b) >= 3:
                a, z = b[1].split(" --> ")
                lines.append(f"{idx}\n{tfmt(tsec(a) + off)} --> {tfmt(tsec(z) + off)}\n" + "\n".join(b[2:]) + "\n"); idx += 1
    off += d
srt_out = out.with_suffix(".srt"); srt_out.write_text("\n".join(lines), encoding="utf8")
cmd += ["-i", str(srt_out), "-filter_complex", fl, "-map", "[v]", "-map", "[a]", "-map", f"{len(parts)}:s", "-c:v", "libx264", "-preset", "medium", "-crf", "26", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng", "-movflags", "+faststart", str(out)]
r = subprocess.run(cmd, capture_output=True, text=True)
if r.returncode:
    print(r.stderr[-1500:]); raise SystemExit("ffmpeg failed")
print("OK", out, f"{sum(durs) / 60:.1f} min")
