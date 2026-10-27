"""Actual independently qualified A/B commissioning footage with English narration."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import wave

from setup.render_native_diagnostic_video import ass_file

NARRATION = [
    (0., "This is actual Isaac Sim footage at five times simulation speed. It records a two line packaging and handling cycle, using finite prepared liquid, original empty containers, and finite lids."),
    (12., "Both lines fill their original containers. OpenModelica supplies conservative liquid dynamics and accounts for mass, passive tracer, and declared process energy. This liquid model is separate from the visible rigid body dynamics."),
    (26., "Finite lid feeds deliver physical lids to the closure stations. The closed assemblies then pass gross weight checking and approach their supported robot pickup positions. Products do not appear halfway along the line."),
    (39., "The robot grips container A zero zero zero by its body, lifts it through physical contact, and places the same body and lid on the Q five zero two support."),
    (50., "The fixture locates the body and applies a measured lid retention pull near two newtons for one second. This is a contact retention check, not a seal or leak test. The fixture then parks."),
    (62., "The robot retrieves the original assembly, rotates it ninety degrees, and lowers it onto the good receiving conveyor. Support, release, clearance, and downstream transport are checked independently."),
    (75., "Container B follows the same loading, inspection, and unloading chain. Both original bodies and lids eventually cross the external export boundary while physically supported. No actor is replaced or removed."),
    (89., "Frozen independent readers reconstruct both complete handoff sequences, both contact proofs, the process balances, and the native recording clock. The earlier failed run remains preserved separately."),
    (102., "This qualifies a prepared inlet commissioning segment, not the whole factory. Full upstream recipes, shared utilities, cleaning, external P L C and R O S two control, sustained operation, and recovery remain required. No attack was applied.")
]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("episode", type=Path)
    p.add_argument("--audit", type=Path, required=True)
    p.add_argument("--recording-audit", type=Path, required=True)
    p.add_argument("--ffmpeg", type=Path, required=True)
    p.add_argument("--powershell", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    a.output = a.output.resolve()
    a.episode = a.episode.resolve()
    a.ffmpeg = a.ffmpeg.resolve()
    a.output.mkdir(parents=True, exist_ok=False)
    load = lambda path: json.loads(path.read_text())
    result, audit, recording_audit = load(a.episode / "result.json"), load(a.audit), load(a.recording_audit)
    recording = load(a.episode / "native_recording.json")
    if not result["component_expectation_met"] or result["case"] != "nominal" or abs(result["final_sim_s"] - 502.8) > 1e-7:
        raise ValueError("Storyboard requires the closed 502.8 s original A/B cycle")
    if not audit["passed"] or not recording_audit["passed"] or set(audit["physically_exported_ids"]) != {"A000", "B000"}:
        raise ValueError("Both independent production and recording readbacks required")
    if load(a.episode / "command_override_events.json"):
        raise ValueError("This is a normal commissioning storyboard, not an attack clip")
    frames = recording["frames"]
    if len(frames) != 2514 or recording["period_s"] != .2:
        raise ValueError("The complete indexed 5 Hz capture is required")
    for i, frame in enumerate(frames):
        expected = f"native_frames/{i:06d}.png"
        if frame["file"] != expected or hashlib.sha256((a.episode / expected).read_bytes()).hexdigest() != frame["sha256"]:
            raise ValueError("Native frame bytes do not match the indexed source")
        if i and abs(frame["sim_s"] - frames[i - 1]["sim_s"] - .2) > 1e-7:
            raise ValueError("Do not hide native capture gaps with fixed-speed playback")
    source = Path(__file__).read_bytes()
    (a.output / "render_source.py").write_bytes(source)
    dependency = Path(__file__).with_name("render_native_diagnostic_video.py")
    (a.output / "ass_helper_source.py").write_bytes(dependency.read_bytes())
    def run(arguments, logfile):
        with (a.output / logfile).open("x", encoding="utf-8") as stream:
            answer = subprocess.run([str(a.ffmpeg), "-hide_banner", "-n", *arguments], cwd=a.output,
                                    stdout=stream, stderr=subprocess.STDOUT,
                                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        if answer.returncode:
            raise RuntimeError("Preserve failed FFmpeg log: " + logfile)
    quote = lambda value: "'" + str(value).replace("'", "''") + "'"
    commands = ["$ErrorActionPreference='Stop'", "Add-Type -AssemblyName System.Speech"]
    for i, (_, text) in enumerate(NARRATION):
        commands += ["$cpsVoice=[System.Speech.Synthesis.SpeechSynthesizer]::new()",
                     "$cpsVoice.SelectVoice('Microsoft Zira Desktop')", "$cpsVoice.Rate=1",
                     f"$cpsVoice.SetOutputToWaveFile({quote(a.output / f'narration_{i:02d}.wav')})",
                     f"$cpsVoice.Speak({quote(text)})", "$cpsVoice.Dispose()"]
    script = "\n".join(commands)
    (a.output / "narration_source.ps1").write_text(script + "\n", encoding="utf-8")
    with (a.output / "narration_generation.log").open("x") as log:
        voice = subprocess.run([str(a.powershell.resolve()), "-NoProfile", "-NonInteractive", "-Command", script],
                               stdout=log, stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if voice.returncode:
        raise RuntimeError("English narration failed; retain the original log")
    clips = []
    previous_end = 0.
    parameters = None
    for i, (requested, text) in enumerate(NARRATION):
        with wave.open(str(a.output / f"narration_{i:02d}.wav"), "rb") as stream:
            current = (stream.getnchannels(), stream.getsampwidth(), stream.getframerate())
            data = stream.readframes(stream.getnframes())
            duration = stream.getnframes() / stream.getframerate()
        parameters = current if parameters is None else parameters
        if parameters != current:
            raise ValueError("Narration formats differ")
        start = max(requested, previous_end + .25 if clips else 0.)
        clips.append({"start_s": start, "duration_s": duration, "text": text, "data": data})
        previous_end = start + duration
    fps = 25
    main_s = len(frames) / fps
    freeze_s = math.ceil(max(8., previous_end - main_s + .5) * fps) / fps
    total_s = main_s + freeze_s
    events = [(0., main_s, "Header", "ACTUAL NATIVE FOOTAGE | A/B ORIGINAL-BODY CYCLE\\NIndependent commissioning readback PASS | NO ATTACK APPLIED", 1)]
    captions = [
        (0, 25, "Finite prepared liquid, original empty bodies and finite lids.\\NDual-line filling with OpenModelica process balances."),
        (25, 38, "Physical lid supply -> closure -> gross-weight checking.\\NThe same original bodies continue to PICK."),
        (38, 49, "A000 / LA000: body grip -> actual robot lift -> supported Q502."),
        (49, 62, "Q502: measured 2.0 +/- 0.15 N retention pull for 1 s.\\NContact proof and fixture cleanup; no seal/leak claim."),
        (62, 74, "Original A000: Q502 re-pick -> rotation -> supported GOOD reception.\\NActual supported external export at 357.45 s."),
        (74, 88, "Original B000 / LB000: the same physical loading and inspection chain.\\NOriginal failed PICK_CLEAR episode remains preserved separately."),
        (88, main_s, "B000 supported external export at 501.7833 s.\\NBoth original body/lid paths independently reconstructed.")
    ]
    events += [(start, end, "Footer", text, 2) for start, end, text in captions]
    events += [(i / fps, (i + 1) / fps, "Clock", f"Simulation time {frame['sim_s']:.1f} s | 5x playback", 3) for i, frame in enumerate(frames)]
    ass_file(a.output / "native.ass", events)
    ass_file(a.output / "result.ass", [(0, freeze_s, "Header", "LABELLED FINAL-FRAME FREEZE | SOURCE TIME 502.7 s\\NPrepared-inlet commissioning PASS; whole factory remains incomplete", 1),
                                       (0, freeze_s, "Footer", "Native case ended at 502.8 s; both original bodies and lids exported.\\NUpstream / utilities / CIP / external PLC-ROS2 / sustained recovery still required.", 2)])
    common = ["-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-threads", "4"]
    run(["-framerate", str(fps), "-start_number", "0", "-i", str(a.episode / "native_frames/%06d.png"),
         "-vf", "ass=native.ass", "-frames:v", str(len(frames)), *common, "native.mp4"], "encode_native.log")
    run(["-loop", "1", "-i", str(a.episode / frames[-1]["file"]), "-vf", "ass=result.ass", "-t", str(freeze_s), *common, "result.mp4"], "encode_result.log")
    (a.output / "concat.txt").write_text("file 'native.mp4'\nfile 'result.mp4'\n")
    run(["-f", "concat", "-safe", "0", "-i", "concat.txt", "-c", "copy", "silent.mp4"], "concat.log")
    channels, width, rate = parameters
    audio = bytearray(round(total_s * rate) * channels * width)
    for clip in clips:
        start = round(clip["start_s"] * rate) * channels * width
        audio[start:start + len(clip["data"])]=clip["data"]
    with wave.open(str(a.output / "narration_full.wav"), "wb") as stream:
        stream.setnchannels(channels)
        stream.setsampwidth(width)
        stream.setframerate(rate)
        stream.writeframes(audio)
    run(["-i", "silent.mp4", "-i", "narration_full.wav", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", "native_AB_cycle_EN.mp4"], "mux.log")
    video = a.output / "native_AB_cycle_EN.mp4"
    run(["-i", str(video), "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], "decode_verification.log")
    decoded = [int(x) for x in re.findall(r"frame=\s*(\d+)", (a.output / "decode_verification.log").read_text())]
    if not decoded or decoded[-1] != len(frames) + round(freeze_s * fps):
        raise ValueError("Decoded frame count differs from indexed footage plus labelled freeze")
    metadata = {"scope": "Actual independently qualified original A/B commissioning footage, not whole-factory qualification or an attack case",
                "video": video.name, "sha256": hashlib.sha256(video.read_bytes()).hexdigest(), "bytes": video.stat().st_size,
                "native_frame_count": len(frames), "video_fps": fps, "playback_speed": 5,
                "source_first_sim_s": frames[0]["sim_s"], "source_last_sim_s": frames[-1]["sim_s"],
                "native_video_duration_s": main_s, "labelled_freeze_duration_s": freeze_s, "total_video_duration_s": total_s,
                "decoded_video_frames": decoded[-1], "audit_sha256": hashlib.sha256(a.audit.read_bytes()).hexdigest(),
                "recording_audit_sha256": hashlib.sha256(a.recording_audit.read_bytes()).hexdigest(),
                "recording_index_sha256": hashlib.sha256((a.episode / "native_recording.json").read_bytes()).hexdigest(),
                "renderer_source_sha256": hashlib.sha256(source).hexdigest(), "ASS_helper_sha256": hashlib.sha256(dependency.read_bytes()).hexdigest(),
                "ffmpeg_sha256": hashlib.sha256(a.ffmpeg.read_bytes()).hexdigest(), "speech_host": str(a.powershell.resolve()),
                "narration_voice": "Microsoft Zira Desktop en-US, locally synthesized narration", "narration": [{k: v for k, v in clip.items() if k != "data"} for clip in clips],
                "scene_replay_or_generated_trajectories": False, "whole_testbed_qualified": False}
    (a.output / "manifest.json").write_text(json.dumps(metadata, indent=2) + "\n")
    (a.output / "narration_en.md").write_text("# Original A/B commissioning — English narration\n\n" + "\n\n".join(f"{clip['start_s']:.2f} s: {clip['text']}" for clip in clips) + "\n")
    print(json.dumps({k: v for k, v in metadata.items() if k != "narration"}, indent=2), flush=True)


if __name__ == "__main__":
    main()
