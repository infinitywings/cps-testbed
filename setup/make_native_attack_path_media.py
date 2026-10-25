"""Explain real native attack recordings with time-bound interface/physical evidence.

Only the presentation is rendered here. No simulator, plant, robot or attack is
executed, and no intermediate physical poses are synthesized.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import re
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
from functools import lru_cache

from setup.render_native_segment import Evidence, font, ROOT

from PIL import Image, ImageDraw
import imageio_ffmpeg
import numpy as np

NAMES = ("belt_A_modification_recovery", "photoeye_A_event_interception", "gripper_command_negative")
TITLES = ("01  Belt command modification", "02  Photoeye event interception", "03  Gripper command modification")
BG, CARD, WHITE, MUTED = "#0b1320", "#17263a", "#f1f5fa", "#abbcd0"
RED, GREEN, BLUE, AMBER = "#ff927e", "#79e3b4", "#83c8ff", "#ffdb90"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")


def first_at_or_after(rows, key, time, predicate=lambda r: True):
    return next(r for r in rows if key(r) >= time and predicate(r))


def witness(title, time, detail, file, row=None):
    return dict(title=title, time_s=time, detail=detail, file=file, row=row)


def prepare_case(run, clean, title):
    evidence = Evidence(run)
    assert evidence.epoch == clean.epoch
    normalize = lambda c: {k: v for k, v in c.items() if k not in ("threat_model", "attack_rules", "expected_failure")}
    if normalize(evidence.config) != normalize(clean.config):
        raise ValueError("Unmatched clean/native configurations")
    manifests = [json.loads((e.run / "manifest.json").read_text()) for e in (evidence, clean)]
    if manifests[0]["source_hashes"] != manifests[1]["source_hashes"]:
        raise ValueError("Unmatched execution source snapshots")
    event = evidence.first_changed
    if not event:
        raise ValueError("Attack must actually alter an admitted event")
    for field in ("original", "delivered"):
        value = json.dumps(event[field], sort_keys=True, separators=(",", ":"), allow_nan=False)
        if hashlib.sha256(value.encode()).hexdigest() != event[field + "_sha256"]:
            raise ValueError("Interface event payload hash mismatch")
    result = json.loads((run / "result.json").read_text())
    t0, surface = event["sim_time_s"], event["surface"]
    nodes = [witness("Declared interface is changed", t0,
                     f"Event #{event['event_sequence']}: {int(event['original']['value'])} -> {int(event['delivered']['value'])}",
                     "server/interface_events.jsonl", event["event_sequence"])]
    receiver = first_at_or_after(evidence.plc.rows, lambda r: r["observed_local_s"], t0)
    if surface == "sensor.pick.A":
        if receiver["input"]["pick_A"] != 0 or receiver["output"]["belt_A"] != 1:
            raise ValueError("Missing PLC observation/command witness")
        nodes.append(witness("PLC misses arrival; belt stays RUN", receiver["observed_local_s"],
            f"IW5=0; belt_A=1; PLC transaction {receiver['sequence']}", "server/plc_transactions.jsonl", receiver["sequence"]))
        physical = first_at_or_after(evidence.material.rows, lambda r: r["local_time_s"], t0,
            lambda r: any(a["line"] == "A" and a["status"] == "infeed" and a["position_m"][2] < .08 for a in r["actors"].values()))
        item, actor = next((i, a) for i, a in physical["actors"].items()
                           if a["line"] == "A" and a["status"] == "infeed" and a["position_m"][2] < .08)
        nodes.append(witness("Package falls below conveyor", physical["local_time_s"],
            f"{item}; z={actor['position_m'][2]:.3f} m (belt top 0.12 m)", "server/material_trace.jsonl",
            evidence.material.rows.index(physical) + 1))
    elif surface == "command.belt.A":
        if event["context"]["plc_sequence"] != receiver["sequence"] or receiver["output"]["belt_A"] != 1:
            raise ValueError("Missing original PLC RUN witness")
        nodes.append(witness("Actuator receives STOP, PLC requests RUN", t0,
            "PLC belt_A=1; gateway delivers 0 to PhysX belt", "server/interface_events.jsonl", event["event_sequence"]))
        physical = first_at_or_after(evidence.material.rows, lambda r: r["local_time_s"], t0,
            lambda r: any(a["line"] == "A" and a["status"] == "infeed" for a in r["actors"].values()))
        item, actor = next((i, a) for i, a in physical["actors"].items() if a["line"] == "A" and a["status"] == "infeed")
        nodes.append(witness("Line A package occupies spawn zone", physical["local_time_s"],
            f"{item}; x={actor['position_m'][0]:.3f} m", "server/material_trace.jsonl", evidence.material.rows.index(physical) + 1))
    else:
        if not event["context"].get("plc_admitted") or result["failure_kind"] != "grasp_not_established":
            raise ValueError("Missing admitted command / actual failed-grip outcome")
        nodes.append(witness("Admitted CLOSE is delivered as OPEN", t0,
            "ROS2 close=1; Isaac SurfaceGripper receives 0", "server/interface_events.jsonl", event["event_sequence"]))
        abort = next(r for r in result["events"] if r.get("event") == "motion_started" and r.get("name") == "home" and r["global_time_s"] > evidence.epoch + t0)
        physical = first_at_or_after(evidence.material.rows, lambda r: r["local_time_s"], abort["global_time_s"] - evidence.epoch)
        if physical["held_paths"]:
            raise ValueError("Failed-grip witness unexpectedly holds a body")
        nodes.append(witness("Physical grip fails; robot aborts", physical["local_time_s"],
            "Held bodies=0; failure=grasp_not_established", "server/material_trace.jsonl", evidence.material.rows.index(physical) + 1))
    block = first_at_or_after(evidence.plc.rows, lambda r: r["observed_local_s"], nodes[2]["time_s"],
        lambda r: not r["output"]["fill_A"] and (not r["input"]["spawn_clear_A"] if surface == "command.belt.A" else not r["input"]["capacity_A"]))
    upstream = None
    with (run / "server/process_transactions.jsonl").open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            transaction = json.loads(line)
            snap = transaction["response"].get("snapshot")
            if (snap and snap["time"] - evidence.epoch >= block["observed_local_s"]
                    and transaction["request"].get("payload", {}).get("fill_permits", {}).get("A") is False
                    and next(l for l in snap["lines"] if l["name"] == "A")["states"]["c"] == "RELEASE"):
                upstream = transaction
                nodes.append(witness("Backpressure reaches OpenModelica", snap["time"] - evidence.epoch,
                    "PLC fill_A=0 -> step(fill_permits.A=false); A=RELEASE", "server/process_transactions.jsonl", line_no))
                break
    if upstream is None:
        raise ValueError("No process-owner acknowledgement of withheld release")
    completion = lambda e, horizon: [j for j in e.jobs if j["completed_at"] <= e.epoch + horizon + 1e-8]
    counts = {"clean": len(completion(clean, 240)), "attack": len(completion(evidence, 240))}
    if surface == "command.belt.A":
        final = next(j for j in evidence.jobs if item in j["items"])
        clean_final = next(j for j in clean.jobs if item in j["items"])
        delay = final["completed_at"] - clean_final["completed_at"]
        nodes.append(witness("Existing item is physically delivered", final["completed_at"] - evidence.epoch,
            f"A delivery +{delay:.1f} s vs clean; after 240 s window", "server/plant_final/jobs.jsonl", evidence.jobs.index(final) + 1))
    else:
        delay = None
        nodes.append(witness("Common 240 s window ends", 240.,
            f"Delivered: clean {counts['clean']}/2; attack {counts['attack']}/2; no A recovery", "server/plant_final/jobs.jsonl"))
    clean_end = max(j["completed_at"] - clean.epoch for j in clean.jobs)
    def blocked(e, lane):
        return sum(max(0., min(clean_end, b["observed_local_s"]) - min(clean_end, a["observed_local_s"]))
                   for a, b in zip(e.plc.rows, e.plc.rows[1:]) if not a["output"]["fill_" + lane])
    delta = {lane: blocked(evidence, lane) - blocked(clean, lane) for lane in ("A", "B")}
    files = ["independent_native_audit.json", "manifest.json", "result.json", "server/frame_index.json",
             "server/warmup_boundary.json", "server/coupling_config.json", "server/interface_events.jsonl",
             "server/material_trace.jsonl", "server/plc_transactions.jsonl", "server/process_transactions.jsonl", "server/plant_final/jobs.jsonl"]
    proof = dict(title=title, source_run=str(run.resolve()), event=event, milestones=nodes,
        counts_at_240_s=counts, release_blocked_delta_until_clean_completion_s=delta,
        upstream_comparison_censor_s=clean_end, A_delivery_delay_s=delay,
        source_hashes={f: sha(run / f) for f in files},
        threat_model=evidence.config["threat_model"], attack_rules=evidence.config["attack_rules"],
        evidence_limits="Matched single runs; shared utilities/CIP disruption and statistical strategy superiority are not established. Post-clean-task release caps are not attack effects.")
    return evidence, proof


@lru_cache(maxsize=12)
def checked_frame(path, expected):
    if sha(path) != expected:
        raise ValueError("Recorded frame bytes changed: " + path)
    with Image.open(path) as im:
        return im.convert("RGB")


def fitted(draw, xy, text, maximum, size=22, color=WHITE, bold=False):
    while draw.textlength(text, font=font(size, bold)) > maximum and size > 15:
        size -= 1
    if draw.textlength(text, font=font(size, bold)) > maximum:
        raise ValueError("Evidence label does not fit: " + text)
    draw.text(xy, text, font=font(size, bold), fill=color)


def render_frame(evidence, clean, proof, when, speed):
    source, material, process, plc = evidence.snapshot(when)
    t = source["requested_local_s"]
    if t > when + 1e-9:
        raise ValueError("Future capture cannot represent an earlier instant")
    frame = checked_frame(str(evidence.run / "server" / source["file"]), source["file_sha256"])
    canvas = Image.new("RGB", (1920, 1080), BG)
    draw = ImageDraw.Draw(canvas)
    fitted(draw, (24, 14), proof["title"], 1300, 36, bold=True)
    draw.text((25, 60), f"ACTUAL SIMULATOR CAPTURE  |  local {t:.2f} s  |  factory {evidence.epoch+t:.2f} s  |  {speed:.2f}x playback", font=font(22), fill=MUTED)
    event = proof["event"]
    seen = event["sim_time_s"] <= t + 1e-9
    end = event["sim_time_s"] + evidence.config["attack_rules"][0]["duration_s"]
    phase = "PENDING" if not seen else "ACTIVE" if t < end else "ENDED"
    fitted(draw, (1470, 60), f"ATTACK WINDOW: {phase}", 425, 22, RED if phase == "ACTIVE" else GREEN if phase == "ENDED" else MUTED, True)
    boundary = [(24, 464, "SOURCE", event["source"], f"Original payload: {int(event['original']['value'])}"),
                (532, 514, "ATTACK SURFACE", event["surface"], f"{event['operation'].upper()}: update held stale" if event["operation"] == "drop" else "MODIFY: true -> false"),
                (1090, 806, "RECEIVER", event["destination"], f"Delivered payload: {int(event['delivered']['value'])}")]
    for x, w, label, line1, line2 in boundary:
        draw.rounded_rectangle((x, 101, x+w, 206), 12, fill=CARD, outline=RED if seen and label == "ATTACK SURFACE" else BLUE, width=2)
        fitted(draw, (x+15, 109), label + ("  [PINNED EVENT]" if seen else "  [PENDING]"), w-30, 18, MUTED, True)
        fitted(draw, (x+15, 139), line1, w-30, 24, RED if label == "ATTACK SURFACE" else WHITE, True)
        fitted(draw, (x+15, 174), line2 if seen else "Waiting for first altered event", w-30, 21)
    for x in (495, 1059):
        draw.line((x, 155, x+23, 155), fill=RED if seen else MUTED, width=3)
        draw.polygon([(x+23, 155), (x+15, 150), (x+15, 160)], fill=RED if seen else MUTED)
    canvas.paste(frame.resize((1120, 630), Image.Resampling.LANCZOS), (24, 254))
    draw.text((24, 222), "ISAAC / ROS2 / OPENPLC / OPENMODELICA — recorded execution", font=font(20, True), fill=BLUE)
    # Magnification uses the same captured PNG, not an alternative simulation.
    detail = frame.crop((440, 450, 660, 630)).resize((286, 234), Image.Resampling.LANCZOS)
    canvas.paste(detail, (846, 638))
    draw.rectangle((844, 610, 1134, 873), outline=BLUE, width=2)
    draw.rectangle((845, 610, 1133, 638), fill=BG)
    draw.text((853, 613), "DETAIL / same captured frame", font=font(16), fill=WHITE)
    draw.text((1172, 222), "OBSERVED PROPAGATION PATH", font=font(22, True), fill=WHITE)
    for i, node in enumerate(proof["milestones"]):
        y = 254 + i * 126
        reached = node["time_s"] <= t + 1e-9
        color = GREEN if reached and i == 4 and proof["A_delivery_delay_s"] is not None else RED if reached else MUTED
        draw.rounded_rectangle((1172, y, 1896, y+105), 10, fill=CARD)
        draw.ellipse((1186, y+14, 1224, y+52), fill=color)
        draw.text((1197, y+17), str(i+1), font=font(23, True), fill=BG)
        fitted(draw, (1240, y+13), node["title"], 636, 24, WHITE if reached else MUTED, True)
        fitted(draw, (1240, y+47), f"Observed at {node['time_s']:.2f} s" if reached else "Pending on this playback timeline", 636, 19, color)
        fitted(draw, (1190, y+77), node["detail"] if reached else "Evidence is revealed only after its recorded time.", 684, 20)
        if i < 4:
            draw.line((1205, y+108, 1205, y+121), fill=color, width=3)
            draw.polygon([(1205, y+125), (1199, y+117), (1211, y+117)], fill=color)
    current = lambda e: sum(j["completed_at"] <= e.epoch + t + 1e-8 for j in e.jobs)
    states = {r["name"]: r["states"]["c"] for r in process["lines"]}
    draw.rounded_rectangle((24, 896, 1896, 996), 12, fill=CARD)
    fitted(draw, (40, 905), f"LIVE  |  deliveries attack {current(evidence)}/2 vs clean {current(clean)}/2  |  queue {len(process['queue'])}/4  |  fill permits A={plc['output']['fill_A']} B={plc['output']['fill_B']}", 1800, 24, bold=True)
    fitted(draw, (40, 940), f"Process owner: filler A={states['A']} / B={states['B']}  |  held bodies={len(material['held_paths'])}  |  custody={'consistent' if process['custody_valid'] else 'FAILED'}", 1800, 22)
    stamp = f"Pinned event #{event['event_sequence']} at {event['sim_time_s']:.3f} s; original/delivered hashes and witness rows in evidence JSON." if seen else "Application I/O interception boundary. Evaluator-only physics and custody are not exposed to the attacker."
    fitted(draw, (40, 972), stamp, 1800, 17, MUTED)
    return canvas, dict(source_file=source["file"], source_sha256=source["file_sha256"], source_requested_local_s=t,
        source_completed_local_s=source.get("completed_local_s"), requested_sim_s=when,
        visible_milestones=[i+1 for i, n in enumerate(proof["milestones"]) if n["time_s"] <= t+1e-9])


def story(evidence, proof):
    if evidence.run.name == NAMES[0]:
        return [(max(.6, evidence.frames.times[0]), 27,
            "Follow the red signal path. The attacker modifies the line A conveyor command between the P L C output and the Isaac belt actuator. The original run value is one; the delivered value is zero."),
            (27, 120, "The orange line A package stays at the filler exit. The occupied spawn zone removes its P L C release permission. The process transaction then carries that permission into OpenModelica, where the filler waits in RELEASE. Each arrow is linked to a recorded event or transaction."),
            (120, 190, "The intervention lasts one hundred and eighty simulation seconds. The shared robot waits for the unavailable line A item under the declared first in first out policy. When the command is restored, the existing package moves again without a pose reset."),
            (190, min(257.7, evidence.frames.times[-1]), f"The same package is physically delivered at {proof['milestones'][-1]['time_s']:.1f} seconds, {proof['A_delivery_delay_s']:.1f} seconds later than its clean reference. This recovery occurs after the common two hundred and forty second comparison window. The finite demonstration does not prove disruption of the shared utility or cleaning circuits.")]
    if evidence.run.name == NAMES[1]:
        return [(28, 35, "This attack intercepts the line A photoeye update before it reaches P L C input I W five. Dropping the update keeps the last delivered value false. The gateway does not move the package or alter the physics solver."),
            (35, 42, f"At {proof['event']['sim_time_s']:.1f} seconds, the physical detection is true but the delivered input is false. The P L C keeps the belt running. In the magnified actual capture, the orange package passes the pickup point and falls below the conveyor."),
            (42, 128, "Now follow the lower arrows. Physical infeed occupancy exhausts the finite capacity. The P L C withholds filler release, and the OpenModelica process owner receives that false permission. The shared robot later waits for the missing head item; it cannot invent a successful pickup."),
            (128, 240.2, "At the same two hundred and forty second horizon, the clean run has two physical deliveries and this run has one. Line A does not recover in that window. The event is short, but its physical consequence persists after interception ends. This is one matched run, with no claim of statistical attack superiority.")]
    return [(35, 45.1, "The third surface is an admitted R O S two gripper command. Between the controller and the Isaac surface gripper, the attacker changes close equals one to a delivered zero. The attack cannot directly claim custody of any physical body."),
            (45.1, 50, "The robot reaches the pickup location, but the gripper holds no package. The physical verification rejects the grasp and the supervisor aborts. Command acceptance alone is never counted as a successful transfer."),
            (50, 125, "The undelivered packages occupy both finite input buffers. Capacity feedback removes the P L C filler permits. The process step passes those permissions back to OpenModelica, and the fillers wait in RELEASE. This is the observed path from a command modification to process backpressure."),
            (125, 240.2, "By the common two hundred and forty second horizon, the clean reference has two deliveries and the attacked run has zero. Custody and mass remain accounted for. The record preserves the failed grasp and the absence of recovery; the video does not turn this failure into a successful shipment.")]


def run_ffmpeg(command, log):
    with log.open("w", encoding="utf-8") as stream:
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)


def finalize_existing(base, out):
    """Preserve the edited candidate and append an explicitly labelled actual still.

    Fast playback can leave the last sampled frame before a horizon boundary.
    A four-second editorial hold exposes the final witness without altering any
    physical recording, intervention, scientific outcome, or existing video.
    """
    base = base.resolve(); out = out.resolve()
    delivery = json.loads((base / "delivery.json").read_text())
    evidence_path = base / "attack_path_evidence.json"
    proof = json.loads(evidence_path.read_text())
    if sha(base / "renderer_source.py") != proof["renderer_sha256"]:
        raise ValueError("Missing exact candidate renderer snapshot")
    out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(evidence_path, out / evidence_path.name)
    shutil.copyfile(base / "renderer_source.py", out / "renderer_source.py")
    (out / "finalizer_source.py").write_bytes(Path(__file__).read_bytes())
    old_proofs = out / "source_provenance"; old_proofs.mkdir()
    clean = Evidence(Path(proof["clean_run"]))
    ff = imageio_ffmpeg.get_ffmpeg_exe(); results = []
    for case, entry in zip(proof["cases"], delivery["segments"]):
        run = Path(case["source_run"]); name = run.name
        if entry["file"] != name+"_EN.mp4" or sha(base / entry["file"]) != entry["sha256"]:
            raise ValueError("Candidate media changed")
        if any(sha(run / f) != expected for f, expected in case["source_hashes"].items()):
            raise ValueError("Native evidence changed after candidate edit")
        evidence = Evidence(run)
        final_time = min(evidence.frames.times[-1], 240.2) if case["A_delivery_delay_s"] is None else evidence.frames.times[-1]
        picture, record = render_frame(evidence, clean, case, final_time, 0.)
        if record["visible_milestones"] != [1, 2, 3, 4, 5]:
            raise ValueError("Terminal capture has not reached every required witness")
        draw = ImageDraw.Draw(picture)
        caption = "FINAL EVIDENCE / actual recorded frame held for 4 seconds"
        draw.text(((1920-draw.textlength(caption, font=font(26)))/2, 1024), caption, font=font(26, True), fill=WHITE)
        still = out / (name+".png"); picture.save(still)
        tail = out / (name+".terminal.mp4")
        run_ffmpeg([ff, "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(still), "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "4", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-threads", "2", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", str(tail)], out / (name+".terminal.log"))
        playlist = out / (name+".concat.txt")
        playlist.write_text("\n".join("file '"+p.as_posix()+"'" for p in (base / entry["file"], tail))+"\n")
        video = out / entry["file"]
        run_ffmpeg([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(playlist), "-c", "copy", "-movflags", "+faststart", str(video)], out / (name+".concat.log"))
        run_ffmpeg([ff, "-v", "error", "-i", str(video), "-f", "null", "-"], out / (name+".decode.log"))
        prior = base / (name+".provenance.json"); shutil.copyfile(prior, old_proofs / prior.name)
        shutil.copyfile(base / (name+"_EN.srt"), out / (name+"_EN.srt"))
        item = dict(file=video.name, sha256=sha(video), seconds=entry["seconds"]+4,
            base_video=str((base / entry["file"]).resolve()), base_video_sha256=entry["sha256"],
            base_provenance_sha256=sha(prior), base_provenance_file="source_provenance/"+prior.name,
            terminal_hold=dict(seconds=4, frames=120, frame_sha256=sha(still), **record), complete_decode_passed=True)
        write_json(out / (name+".provenance.json"), item); results.append(item)
        print(json.dumps({"finalized": video.name}), flush=True)
    playlist = out / "concat.txt"
    playlist.write_text("\n".join("file '"+(out/r["file"]).as_posix()+"'" for r in results)+"\n")
    master = out / "CPS_Attack_Surfaces_and_Propagation_EN.mp4"
    run_ffmpeg([ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(playlist), "-c", "copy", "-movflags", "+faststart", str(master)], out / "concat.log")
    run_ffmpeg([ff, "-v", "error", "-i", str(master), "-f", "null", "-"], out / "master.decode.log")
    guide = (base / "Attack_Surface_and_Propagation_EN.html").read_text(encoding="utf-8")
    guide = guide.replace("<h2>Interpretation boundaries</h2>", "<h2>Editorial hold and admission policy</h2><p>Each segment ends with a labelled four-second hold of an actual terminal captured frame. This makes every final witness readable; no physics is interpolated. Capacity counts outstanding unclaimed infeed items, including fallen actors awaiting explicit recovery. It is not a geometric belt-full measurement.</p><h2>Interpretation boundaries</h2>")
    (out / "Attack_Surface_and_Propagation_EN.html").write_text(guide, encoding="utf-8")
    shutil.copyfile(base / "English_Transcript.txt", out / "English_Transcript.txt")
    write_json(out / "delivery.json", dict(segments=results, master=dict(file=master.name, sha256=sha(master), complete_decode_passed=True),
        evidence_sha256=sha(evidence_path), finalizer_sha256=sha(out / "finalizer_source.py"), helper_sha256=sha(ROOT / "setup/render_native_segment.py"),
        preserved_candidate=str(base), correction="Last accelerated sample could precede 240 s; added explicitly labelled terminal captured-frame hold. Original edited videos, logs and physics records unchanged."))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--base", type=Path, help="Preserved edited candidate to finish with explicit terminal evidence holds")
    args = parser.parse_args()
    if args.base:
        finalize_existing(args.base, args.output); return
    out = args.output.resolve(); out.mkdir(parents=True, exist_ok=False)
    (out / "renderer_source.py").write_bytes(Path(__file__).read_bytes())
    suite = args.suite.resolve(); clean = Evidence(suite / "normal")
    cases = [prepare_case(suite / name, clean, title) for name, title in zip(NAMES, TITLES)]
    proof = dict(renderer_sha256=sha(out / "renderer_source.py"), helper_sha256=sha(ROOT / "setup/render_native_segment.py"), clean_run=str(clean.run), clean_audit_sha256=sha(clean.run / "independent_native_audit.json"),
                 cases=[p for _, p in cases], source="Actual audited native Isaac captures; presentation overlays only",
                 private_evaluator_overlay=True, benchmark_scope="Separate from event-service fair-budget Random/GA/Qwen benchmark")
    write_json(out / "attack_path_evidence.json", proof)
    for evidence, case in cases:
        picture, _ = render_frame(evidence, clean, case, 120, 1.)
        picture.save(out / (evidence.run.name + ".png"))
    if args.preview:
        print(json.dumps({"preview": str(out), "cases": len(cases)})); return
    sys.path.insert(0, str(ROOT / "outputs/project_showcase_en_narrated_v3_20261020/tts_deps"))
    import onnxruntime as ort
    import soundfile as sf
    from kokoro_onnx import Kokoro
    temp = out / "tts_temp"; temp.mkdir(); tempfile.tempdir = str(temp)
    models = ROOT / "outputs/project_showcase_en_narrated_v3_20261020/tts_models"
    options = ort.SessionOptions(); options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(models / "kokoro-v1.0.onnx"), sess_options=options, providers=["CPUExecutionProvider"])
    tts = Kokoro.from_session(session, str(models / "voices-v1.0.bin"))
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe(); deliverables = []; transcript = []
    def stamp(t):
        ms = round(t*1000); s, ms = divmod(ms, 1000); m, s = divmod(s, 60); h, m = divmod(m, 60)
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    for evidence, case in cases:
        name = evidence.run.name; pieces = []; phases = []; cursor = 0.; captions = []
        for start, end, paragraph in story(evidence, case):
            samples, rate = tts.create(paragraph, voice="af_sarah", speed=1., lang="en-us")
            if rate != 24000:
                raise ValueError("Unexpected voice sampling rate")
            duration = math.ceil((len(samples)/rate+.7)*30)/30
            audio = np.pad(samples, (round(.2*rate), round(duration*rate)-len(samples)-round(.2*rate)))
            pieces.append(audio)
            phases.append(dict(start_s=start, end_s=end, output_start_s=cursor, duration_s=duration, speed=(end-start)/duration))
            # Sentence-level captions share this actual audio paragraph; they
            # partition its duration and are labelled approximate speech timing.
            sentences = re.split(r"(?<=[.!?])\s+", paragraph)
            total = sum(len(s) for s in sentences); at = cursor+.2
            for sentence in sentences:
                seconds = len(samples)/rate*len(sentence)/total
                captions.append(dict(start_s=at, end_s=at+seconds, text=sentence.replace("P L C", "PLC").replace("R O S two", "ROS2")))
                at += seconds
            cursor += duration
        audio = out / (name + ".wav"); sf.write(audio, np.concatenate(pieces), 24000, subtype="PCM_16")
        srt = out / (name + "_EN.srt")
        srt.write_text("\n\n".join(f"{i+1}\n{stamp(c['start_s'])} --> {stamp(c['end_s'])}\n{c['text']}" for i, c in enumerate(captions))+"\n", encoding="utf-8")
        visual = out / (name + ".visual.mp4"); records = []
        command = [ffmpeg, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "30", "-i", "-", "-an", "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-threads", "2", "-pix_fmt", "yuv420p", str(visual)]
        with (out / (name+".render.log")).open("w") as log, subprocess.Popen(command, stdin=subprocess.PIPE, stderr=log) as process:
            for phase in phases:
                for index in range(round(phase["duration_s"]*30)):
                    when = phase["start_s"] + index/30*phase["speed"]
                    picture, record = render_frame(evidence, clean, case, when, phase["speed"])
                    output_s = phase["output_start_s"]+index/30
                    active_caption = next((c["text"] for c in captions if c["start_s"] <= output_s < c["end_s"]), "")
                    draw = ImageDraw.Draw(picture)
                    lines = textwrap.wrap(active_caption, width=133)
                    if len(lines) > 2:
                        raise ValueError("Caption exceeds reserved band")
                    for j, line in enumerate(lines):
                        draw.text(((1920-draw.textlength(line, font=font(24)))/2, 1010+j*31), line, font=font(24), fill=WHITE)
                    process.stdin.write(picture.tobytes())
                    records.append(dict(output_frame=len(records), **record))
            process.stdin.close()
            if process.wait() != 0:
                raise RuntimeError("Native path visual encoder failed")
        video = out / (name + "_EN.mp4")
        run_ffmpeg([ffmpeg, "-y", "-v", "error", "-i", str(visual), "-i", str(audio), "-c:v", "copy", "-af", "loudnorm=I=-18:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "192k", "-t", str(cursor), "-movflags", "+faststart", str(video)], out / (name+".mux.log"))
        run_ffmpeg([ffmpeg, "-v", "error", "-i", str(video), "-f", "null", "-"], out / (name+".decode.log"))
        decoded = out / (name+".audio_check.wav")
        run_ffmpeg([ffmpeg, "-y", "-v", "error", "-i", str(video), "-map", "0:a:0", "-ac", "1", "-ar", "24000", str(decoded)], out / (name+".audio_check.log"))
        wave, sr = sf.read(decoded)
        rms, peak = float(np.sqrt(np.mean(wave*wave))), float(np.max(np.abs(wave)))
        if rms < .005 or peak > .9999 or abs(len(wave)/sr-cursor) > .1:
            raise ValueError("Narration failed decoded audio checks")
        write_json(out / (name + ".provenance.json"), dict(source_evidence_sha256=sha(out / "attack_path_evidence.json"), phases=phases, frames=records, output_sha256=sha(video), complete_decode_passed=True, audio=dict(rms=rms, peak=peak, seconds=len(wave)/sr), captions="Approximate sentence timing within locally generated English speech paragraphs"))
        deliverables.append(dict(file=video.name, sha256=sha(video), seconds=cursor))
        transcript.append("## "+case["title"]+"\n\n"+"\n\n".join(s[2] for s in story(evidence, case)))
        print(json.dumps({"completed": video.name, "seconds": cursor}), flush=True)
    concat = out / "concat.txt"
    concat.write_text("\n".join("file '"+(out/d["file"]).as_posix()+"'" for d in deliverables)+"\n")
    master = out / "CPS_Attack_Surfaces_and_Propagation_EN.mp4"
    run_ffmpeg([ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(concat), "-c", "copy", "-movflags", "+faststart", str(master)], out / "concat.log")
    run_ffmpeg([ffmpeg, "-v", "error", "-i", str(master), "-f", "null", "-"], out / "master.decode.log")
    guide = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>Native attack surfaces and propagation</title><style>body{max-width:1180px;margin:40px auto;background:#0b1320;color:#f1f5fa;font:18px/1.6 system-ui;padding:0 24px}img,video{width:100%;border-radius:12px}a{color:#83c8ff}code{color:#ffdb90}section{margin:50px 0}li{margin:12px 0}</style><h1>Native attack surfaces and propagation</h1><p>Actual recorded virtual-testbed execution: OpenModelica + Isaac Sim + OpenPLC + ROS2. Synthetic English narration; no generated physical poses.</p><p>Red arrows connect admitted I/O interventions to timestamped witnesses. A node lights only after its source observation. This is an evaluator explanation, not information exposed to the attacker.</p>']
    for evidence, case in cases:
        name=evidence.run.name
        guide += [f'<section><h2>{html.escape(case["title"])}</h2><img src="{name}.png" alt="Timestamped attack ingress and propagation"><p><a href="{name}_EN.mp4">Play English narrated segment</a></p><ol>']
        guide += [f'<li><b>{html.escape(n["title"])}</b> at {n["time_s"]:.3f} s: {html.escape(n["detail"])}. <code>{html.escape(n["file"])}'+(f' row {n["row"]}' if n["row"] else '')+'</code></li>' for n in case["milestones"]]
        guide += [f'</ol><p>Extra release-blocked time before clean completion ({case["upstream_comparison_censor_s"]:.1f} s): A {case["release_blocked_delta_until_clean_completion_s"]["A"]:.1f} s; B {case["release_blocked_delta_until_clean_completion_s"]["B"]:.1f} s. This excludes deliberate post-task release caps.</p><p>{html.escape(case["evidence_limits"])}</p></section>']
    guide += ['<h2>Interpretation boundaries</h2><p>The declared gateway demonstrates application I/O modification/interception, not exploitation of a network protocol. DROP holds the previous delivered Boolean; it does not inject an arbitrary false physical state. Actor mass and custody remain independently audited. Capacity limits outstanding unclaimed infeed items, including fallen actors awaiting explicit recovery; it is not a geometric belt-full measurement. Shared utilities, CIP and detector/search strategy effects require their own intervention evidence; these short finite-task runs do not establish them.</p><p><a href="attack_path_evidence.json">Evidence, permissions, original/delivered payload hashes and source-file hashes</a></p></html>']
    (out / "Attack_Surface_and_Propagation_EN.html").write_text("\n".join(guide), encoding="utf-8")
    (out / "English_Transcript.txt").write_text("Native attack surfaces and propagation\n\nSynthetic English voice: local Kokoro af_sarah.\n\n"+"\n\n".join(transcript), encoding="utf-8")
    write_json(out / "delivery.json", dict(segments=deliverables, master=dict(file=master.name, sha256=sha(master), complete_decode_passed=True), evidence_sha256=sha(out / "attack_path_evidence.json"), prior_version_preserved="outputs/project_showcase_native_en_v6_20261024", visual_review="Preview panels generated; inspect before delivery"))


if __name__ == "__main__":
    main()
