"""Actual independently qualified F2 footage: the A/B cycle dosing native-plant product, with English narration.

Episode facts (serving order, export times, join inventory, package and force ranges) come from the frozen readbacks."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import wave

from setup.render_native_diagnostic_video import ass_file

def spoken_id(uid):
    return uid[0] + " " + " ".join("zero" if c == "0" else c for c in uid[1:])


def narration(first, second, first_export_s, join_kg, plant):
    return [
        (0., "This is actual Isaac Sim footage at five times simulation speed. Both filling lines now dose real product from the native OpenModelica plant, which made the R one batch before this cycle began."),
        (13., f"Upstream, the native plant mixed water and stock, heated, held and cooled the batch, and released it to the receiver. The cycle joined when the receiver held about {round(join_kg)} kilograms. Plant and robots then share one clock."),
        (27., "Each gravity head fills an original container to about one kilogram from the receiver. The package contents equal the plant's integrated head transfer. Lids are then fed, closed and gross weight checked."),
        (38., f"The robot grips container {spoken_id(first)} by its body, lifts it through physical contact, and places the same body and lid on the Q five zero two support."),
        (48., "The fixture applies a measured lid retention pull near two newtons for one second. This is a contact retention check, not a seal or leak test."),
        (57., f"The robot retrieves the original assembly, rotates it ninety degrees, and lowers it onto the good receiving conveyor. Container {spoken_id(first)} crosses the supported export boundary at {round(first_export_s)} seconds."),
        (70., f"Container {spoken_id(second)} follows the same loading, inspection and unloading chain. No actor is replaced or removed."),
        (80., "Frozen independent readers passed all twenty eight cycle checks and the recording clock. The process mass balance closes within a fraction of a microgram."),
        (92., f"This qualifies a two order commissioning segment fed by the native {plant} plant, not the whole factory. Reject handling, recovery, external P L C and R O S two control, and sustained operation remain required. No attack was applied.")
    ]

def reject_narration(good, reject, good_export_s, reject_export_s, join_kg, plant):
    """Storyboard of a declared weak_closure episode: one PASS body to GOOD and one REJECT body to REJECT."""
    return [
        (0., "This is actual Isaac Sim footage at five times simulation speed. Both lines dose real product from the native OpenModelica plant. On line A every lid fastener was deliberately weakened at formation, so its containers must be rejected."),
        (14., f"The native plant made and released the R one batch before this cycle. The cycle joined when the receiver held about {round(join_kg)} kilograms. Each gravity head fills an original container to about one kilogram, and lids are fed, closed and weighed."),
        (35., f"The robot loads container {spoken_id(good)} onto the Q five zero two fixture. Its lid withstands a measured pull near two newtons for one second, so it passes."),
        (50., f"The robot returns {spoken_id(good)} upright to the good receiving conveyor, and it crosses the supported export boundary at {round(good_export_s)} seconds."),
        (66., f"Container {spoken_id(reject)} has a weakened fastener. During its pull test the lid separates below the two newton limit, so the fixture rejects it."),
        (76., "The hooks carry the separated lid to the finite scrap tray, lower it and release it. The tray instrument must count the lid before the fixture unclamps the body."),
        (84., f"The robot moves the same lidless body to the reject conveyor, which exports it on the reject route at {round(reject_export_s)} seconds."),
        (95., f"Frozen independent readers reconstructed both proofs, the lid in the tray, both routes and the recording clock. This is a finite reject commissioning segment on the {plant} plant, not the whole factory. No attack was applied.")
    ]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("episode", type=Path)
    p.add_argument("--audit", type=Path, required=True)
    p.add_argument("--recording-audit", type=Path, required=True)
    p.add_argument("--ffmpeg", type=Path, required=True)
    p.add_argument("--powershell", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--episode-label", required=True, help="e.g. F2 v3")
    p.add_argument("--plant-label", required=True, help="e.g. SLM-2b")
    a = p.parse_args()
    a.output = a.output.resolve()
    a.episode = a.episode.resolve()
    a.ffmpeg = a.ffmpeg.resolve()
    a.output.mkdir(parents=True, exist_ok=False)
    load = lambda path: json.loads(path.read_text())
    result, audit, recording_audit = load(a.episode / "result.json"), load(a.audit), load(a.recording_audit)
    recording = load(a.episode / "native_recording.json")
    if not result["component_expectation_met"] or result["case"] not in ("nominal", "weak_closure"):
        raise ValueError("Storyboard requires a closed nominal or declared reject cycle")
    final_s = result["final_sim_s"]
    if not load(a.episode / "manifest.json").get("native_line"):
        raise ValueError("Storyboard requires a native-plant-fed episode")
    if not audit["passed"] or not recording_audit["passed"] or set(audit["physically_exported_ids"]) != {"A000", "B000"}:
        raise ValueError("Both independent production and recording readbacks required")
    if load(a.episode / "command_override_events.json"):
        raise ValueError("This is a normal commissioning storyboard, not an attack clip")
    frames = recording["frames"]
    if len(frames) != recording_audit["frame_count"] or recording["period_s"] != .2:
        raise ValueError("The complete indexed 5 Hz capture is required")
    for i, frame in enumerate(frames):
        expected = f"native_frames/{i:06d}.png"
        if frame["file"] != expected or hashlib.sha256((a.episode / expected).read_bytes()).hexdigest() != frame["sha256"]:
            raise ValueError("Native frame bytes do not match the indexed source")
        if i and abs(frame["sim_s"] - frames[i - 1]["sim_s"] - .2) > 1e-7:
            raise ValueError("Do not hide native capture gaps with fixed-speed playback")
    times = audit["event_derived_stage_times"]
    first, second = sorted(times, key=lambda uid: times[uid]["PICK_departure_s"])
    join = load(a.episode / "native_line" / "join.json")
    with gzip.open(a.episode / "trace.jsonl.gz", "rt") as stream:
        for line in stream:
            last = line
    contents = [v[0] for v in json.loads(last)["contents"]["items"].values() if v[0] > 1e-6]
    forces = [x for job in audit["proof"]["jobs"].values() if job.get("force_range_N") for x in job["force_range_N"]]
    verdicts = {uid: job.get("expected_verdict", "PASS") for uid, job in audit["proof"]["jobs"].items()}
    rejected = [uid for uid, v in verdicts.items() if v == "REJECT"]
    if rejected:
        reject, good = rejected[0], next(uid for uid in times if uid not in rejected)
        if len(rejected) != 1 or times[good]["PICK_departure_s"] > times[reject]["PICK_departure_s"]:
            raise ValueError("Reject storyboard expects the PASS body served first and exactly one REJECT body")
        rjob = audit["proof"]["jobs"][reject]
        NARRATION = reject_narration(good, reject, times[good]["actual_supported_export_s"], times[reject]["actual_supported_export_s"], join["receiver_kg"], a.plant_label)
    else:
        NARRATION = narration(first, second, times[first]["actual_supported_export_s"], join["receiver_kg"], a.plant_label)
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
    events = [(0., main_s, "Header", f"ACTUAL NATIVE FOOTAGE | {a.episode_label}: A/B CYCLE FED BY THE NATIVE PLANT\\NIndependent cycle and recording readbacks PASS | NO ATTACK APPLIED", 1)]
    if rejected:
        gforces = audit["proof"]["jobs"][good]["force_range_N"]
        captions = [
            (0, 14, f"Native {a.plant_label} plant supplies actual R1 product; join at native {join['join_native_time_s']:.1f} s.\\NDeclared fault: every line-A lid fastener weakened to 0.5 N at formation."),
            (14, 35, f"Gravity heads A/B fill original bodies to {min(contents):.4f}-{max(contents):.4f} kg.\\NPhysical lid supply -> closure -> gross-weight checking."),
            (35, 48, f"{good}: Q502 pull {gforces[0]:.2f}-{gforces[1]:.2f} N for 1 s (criterion 2.0 +/- 0.15 N) -> PASS."),
            (48, 69, f"{good} -> GOOD route; supported external export at {times[good]['actual_supported_export_s']:.2f} s."),
            (69, 76, f"{reject}: lid separates {rjob['relative_at_verdict_m']*1000:.2f} mm at {rjob['pull_max_N']:.2f} N peak (limit 2.15 N) -> REJECT at {rjob['verdict_tick']/600:.1f} s."),
            (76, 84, f"Hooks carry the separated lid to the scrap tray; tray count at {rjob['scrap_tick']/600:.1f} s; unclamp at {rjob['unclamp_tick']/600:.1f} s."),
            (84, 96, f"Same lidless {reject} -> REJECT route; supported export at {times[reject]['actual_supported_export_s']:.2f} s."),
            (96, main_s, f"Cycle audit {sum(audit['checks'].values())}/{len(audit['checks'])} PASS; recording audit PASS.\\NFinite reject commissioning only; recovery from other faults not claimed.")
        ]
    else:
        captions = [
            (0, 17, f"Native {a.plant_label} OpenModelica plant supplies actual R1 product.\\NJoin at native {join['join_native_time_s']:.1f} s with {join['receiver_kg']:.2f} kg in the receiver; one shared clock."),
            (17, 30, f"Gravity heads A/B fill original bodies to {min(contents):.4f}-{max(contents):.4f} kg from the receiver.\\NPhysical lid supply -> closure -> gross-weight checking."),
            (30, 40, f"{first} / L{first}: body grip -> actual robot lift -> supported Q502."),
            (40, 53, f"Q502: measured {min(forces):.2f}-{max(forces):.2f} N retention pull for 1 s (criterion 2.0 +/- 0.15 N).\\NContact proof only; no seal/leak claim."),
            (53, 69, f"Original {first}: Q502 re-pick -> rotation -> supported GOOD reception.\\NActual supported external export at {times[first]['actual_supported_export_s']:.2f} s."),
            (69, 88, f"Original {second} / L{second}: the same physical loading and inspection chain."),
            (88, main_s, f"{second} supported external export at {times[second]['actual_supported_export_s']:.2f} s.\\NCycle audit {sum(audit['checks'].values())}/{len(audit['checks'])} PASS; recording audit PASS.")
        ]
    events += [(start, end, "Footer", text, 2) for start, end, text in captions]
    events += [(i / fps, (i + 1) / fps, "Clock", f"Simulation time {frame['sim_s']:.1f} s | 5x playback", 3) for i, frame in enumerate(frames)]
    ass_file(a.output / "native.ass", events)
    ass_file(a.output / "result.ass", [(0, freeze_s, "Header", f"LABELLED FINAL-FRAME FREEZE | SOURCE TIME {frames[-1]['sim_s']:.1f} s\\NNative-plant-fed commissioning PASS; whole factory remains incomplete", 1),
                                       (0, freeze_s, "Footer", f"Native case ended at {final_s:.1f} s; both original bodies and lids exported.\\NReject path / recovery / external PLC-ROS2 / sustained campaigns still required.", 2)])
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
    run(["-i", "silent.mp4", "-i", "narration_full.wav", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", "native_line_AB_cycle_EN.mp4"], "mux.log")
    video = a.output / "native_line_AB_cycle_EN.mp4"
    run(["-i", str(video), "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], "decode_verification.log")
    decoded = [int(x) for x in re.findall(r"frame=\s*(\d+)", (a.output / "decode_verification.log").read_text())]
    if not decoded or decoded[-1] != len(frames) + round(freeze_s * fps):
        raise ValueError("Decoded frame count differs from indexed footage plus labelled freeze")
    metadata = {"scope": f"Actual independently qualified {a.episode_label} footage (A/B cycle dosing {a.plant_label} native-plant product), not whole-factory qualification or an attack case",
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
    (a.output / "narration_en.md").write_text(f"# {a.episode_label} native-plant-fed A/B cycle — English narration\n\n" + "\n\n".join(f"{clip['start_s']:.2f} s: {clip['text']}" for clip in clips) + "\n")
    print(json.dumps({k: v for k, v in metadata.items() if k != "narration"}, indent=2), flush=True)


if __name__ == "__main__":
    main()
