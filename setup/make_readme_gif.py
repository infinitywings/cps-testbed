"""Make the README animation (docs/figures/simulation.gif) from the native footage of the qualified F2 run.

Source: docs/evidence/native-line-cycle-slm2b-20261103/native_line_AB_cycle_EN.mp4 (actual Isaac Sim footage at 5x
simulation speed, fed by the native OpenModelica plant; no attack). The step windows follow that video's
narration_en.md. The clip is cropped to the cell, sped up 2.5x more, and captioned step by step.

    python setup/make_readme_gif.py --ffmpeg <path to ffmpeg>
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'docs/evidence/native-line-cycle-slm2b-20261103/native_line_AB_cycle_EN.mp4'
OUT = ROOT / 'docs/figures/simulation.gif'
START, END, SPEED, FPS, WIDTH = 13.0, 80.0, 2.5, 8, 760
# (start, end) in source seconds, from narration_en.md, and the caption shown over that window.
STEPS = [(13.0, 27.0, 'The OpenModelica wet plant has made the batch. Plant, PLC and robot now share one clock.'),
         (27.0, 38.7, '1/5  Gravity heads dose product from the plant. Lids are fed, closed and weighed.'),
         (38.7, 48.2, '2/5  The UR10 grips the container body and places it on the Q502 fixture.'),
         (48.2, 57.0, '3/5  Q502 pulls the lid with about 2 N for 1 s, a contact retention check.'),
         (57.0, 70.0, '4/5  The UR10 lowers it onto the GOOD conveyor. Supported export.'),
         (70.0, 80.0, '5/5  The second container follows the same physical chain.')]
FONT = 'C\\:/Windows/Fonts/segoeui.ttf'


def caption_filters():
    out = []
    for a, b, text in STEPS:
        t0, t1 = (a - START) / SPEED, (b - START) / SPEED
        out.append(f"drawtext=fontfile='{FONT}':text='{text}':fontsize=17:fontcolor=white:x=16:y=h-38:"
                   f"enable='between(t,{t0:.2f},{t1:.2f})'")
    out.append(f"drawtext=fontfile='{FONT}':text='PlantArena · actual Isaac Sim footage, 12.5x simulation speed, no attack':"
               f"fontsize=14:fontcolor=0xd5dee6:x=16:y=12")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--ffmpeg', default='ffmpeg')
    args = ap.parse_args()
    base = (f'[0:v]trim={START}:{END},setpts=(PTS-STARTPTS)/{SPEED},fps={FPS},'
            f'crop=880:470:220:150,scale={WIDTH}:-2:flags=lanczos,'
            f'pad=iw:ih+88:0:40:color=0x14202b,' + ','.join(caption_filters()))
    graph = base + ',split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4'
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False, encoding='utf-8') as f:
        f.write(graph)
        script = f.name
    subprocess.run([args.ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', str(SRC),
                    '-filter_complex_script', script, '-loop', '0', str(OUT)], check=True)
    print('wrote', OUT, f'{OUT.stat().st_size / 1e6:.1f} MB')


if __name__ == '__main__':
    main()
