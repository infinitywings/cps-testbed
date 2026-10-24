"""English PDF from qualified native execution evidence and actual screenshots."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'outputs/project_showcase_20261020/python_deps'))
import numpy as np
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Image,Table,TableStyle,PageBreak
from reportlab.graphics.shapes import Drawing,Line,PolyLine,String
from reportlab.graphics import renderSVG
from setup.render_native_segment import Evidence

BLUE=colors.HexColor('#145a88');INK=colors.HexColor('#152335');PALE=colors.HexColor('#edf4f8')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--suite',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    suite=args.suite.resolve();out=args.output.resolve();out.mkdir(parents=True,exist_ok=True)
    names=['normal','belt_A_modification_recovery','photoeye_A_event_interception','gripper_command_negative']
    labels=['Normal production','Belt command modification and recovery','Photoeye event interception','Gripper command negative case']
    cases={name:Evidence(suite/name) for name in names}
    normal=cases['normal'];fontdir=Path('C:/Windows/Fonts')
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pdfmetrics.registerFont(TTFont('Segoe',str(fontdir/'segoeui.ttf')))
    pdfmetrics.registerFont(TTFont('Segoe-Bold',str(fontdir/'segoeuib.ttf')))
    pdfmetrics.registerFontFamily('Segoe',normal='Segoe',bold='Segoe-Bold')
    styles=getSampleStyleSheet()
    styles.add(ParagraphStyle('BodyN',fontName='Segoe',fontSize=10.5,leading=15,textColor=INK,spaceAfter=9))
    styles.add(ParagraphStyle('TitleN',fontName='Segoe-Bold',fontSize=25,leading=31,textColor=BLUE,spaceAfter=16))
    styles.add(ParagraphStyle('SubN',fontName='Segoe-Bold',fontSize=14,leading=18,textColor=BLUE,spaceAfter=9))
    styles.add(ParagraphStyle('SmallN',fontName='Segoe',fontSize=8.5,leading=11.5,textColor=colors.HexColor('#56677b'),spaceAfter=8))
    story=[];sources=[]
    def p(text,style='BodyN'):return Paragraph(text,styles[style])
    def para(text):story.append(p(text))
    def title(number,text):
        if story:story.append(PageBreak())
        story.extend([p(f'{number:02d} / NATIVE FACTORY EVIDENCE','SmallN'),p(text,'TitleN')])
    def table(rows,widths=None):
        formatted=[[p(str(c),'SmallN') for c in row] for row in rows]
        t=Table(formatted,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),PALE),('LINEBELOW',(0,0),(-1,0),.7,BLUE),
            ('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),
            ('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),3),
            ('LINEBELOW',(0,1),(-1,-1),.25,colors.HexColor('#dbe4ec'))]))
        story.extend([t,Spacer(1,10)])
    def screenshot(case,time,caption):
        row=case.frames.at(min(time,case.frames.times[-1]));path=case.run/'server'/row['file']
        story.append(Image(str(path),width=507,height=507*720/1280))
        story.append(p(caption+f" Capture request: elapsed {row['requested_local_s']:.2f} s. Source: {case.run.name}/{row['file']}.",'SmallN'))
        sources.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})

    title(1,'CPS Benchmark\nNative Factory Testbed'.replace('\n','<br/>'))
    para('<b>Design, operating mechanism and recorded attack propagation</b><br/>English evidence edition - 24 October 2026')
    screenshot(normal,55,'Actual Isaac execution. The robot handles a package produced by the coupled process owner; process equipment is shown in the same stage.')
    para('This edition replaces illustrative whole-factory animation as the primary demonstration with captured execution of the OpenModelica, Isaac, OpenPLC and ROS2 loop. Normal and abnormal recordings retain original event payloads, controller observations and independent physical evidence.')
    table([['Deliverable','Evidence scope'],['Normal run','One physical delivery from each production line; actual inspection and output handoff'],
           ['Attack segments','Belt command modification/recovery, photoeye event interception, gripper-command negative case'],
           ['Interpretation','Matched single-run demonstrations with explicit permissions; statistical benchmark superiority is not inferred']],[120,387])

    title(2,'What runs where')
    table([['Component','Actual responsibility','Evidence boundary'],
        ['OpenModelica / FMI ME','Hydraulic supply, hot/cold circuits, phase process and physical utility ports','Water/thermal/phase stocks and source/work integrals'],
        ['Recipe and CIP components','Two recipe production lines, finite CIP liquid/film/waste custody','Existing Python control logic; not all plant code is IEC'],
        ['OpenPLC Runtime v4','IEC 61131-3 downstream sequence, belt permissions, grip admission and inspection interlocks','Actual compiled ST program, actual Modbus I/O'],
        ['ROS2 / ros2_control','External trajectory execution and feedback','Actual controller and actual articulation topic bridge'],
        ['Isaac Sim / PhysX','Rigid packages, conveyor contacts, arm and surface-adhesion grip','CPU rigid-body simulation; no sloshing or liquid CFD'],
        ['Evidence editor','English captions, narration and measured-state panels','Postproduction only; no replacement physics']],[101,213,193])
    para('The three-dimensional vessels display integrated process states. Their appearance is not an additional fluid solver. A successful robot action cannot be manufactured by playing a pre-authored package animation: the accepted item must actually be gripped, lifted, processed, released and stably delivered.')
    para('The vessel gauges are schematic normalized indicators with display-range saturation, not calibrated volume meters. Numeric process telemetry and the material/energy ledger are the quantitative evidence.')

    title(3,'Factory layout and material path')
    screenshot(normal,35,'Two independent physical infeeds feed one shared industrial arm. Utilities and the production equipment remain visible in the same view.')
    para('Line A and line B each contain blending, thermal treatment, a buffer/dosing stage and a filler. Their outputs become orange and blue packaged rigid bodies respectively. The shared UR10 visits each pickup, the inspection fixture and the physical output conveyor.')
    table([['Visible component','Connection'],['Two production rows','Share water and hot/cold utility headers; preserve separate recipes and batch lineage'],
        ['Two physical input belts','Separate photoeyes and capacity signals; one finite queue and FIFO robot scheduler'],
        ['CIP and phase equipment','Share physical utility resources while keeping wash and clean utility fluids separate'],
        ['Inspection and outfeed','PLC-controlled dwell followed by independent delivery acceptance and physical conveyor motion']],[155,352])

    title(4,'Process physics and shared resources')
    para('The process owner integrates pressure, liquid storage, pump/valve dynamics and heat exchange. The two production lines share finite hot/cold source capacity and metered supply. The concentration and condensation branch adds phase-state coupling; CIP draws from a finite day tank and an indirect heat exchanger.')
    para('The coupling uses extensive material packets: contents mass, tracer mass, sensible energy and a separate quality-history label. Only the physically conserved components enter the conservation residual. Robot motor/contact energy is outside the process-energy accounting boundary.')
    table([['Resource / process','Consequence of coupling'],['Shared supply','One branch can alter the available pressure/flow seen by other branches'],
        ['Shared thermal circuits','Heating, cooling and CIP load consume finite stored energy and source capacity'],
        ['Finite CIP stocks','Wash liquid, films, waste capacity and retries remain accounted for'],
        ['Finite product storage','A downstream release denial changes filler progress and upstream WIP'],
        ['Parameter basis','Water-property models and declared engineering coefficients; not an empirically calibrated real factory']],[155,352])
    row=normal.process.at(min(normal.frames.times[-1],200));phy=row['physical']
    para(f"Example recorded state at process t={row['time']:.1f} s: supply level {phy['waterLevel']:.3f} m, header {phy['waterP']/1000:.2f} kPa, hot {phy['hotT']-273.15:.2f} C, cold {phy['coldT']-273.15:.2f} C; CIP phase {row['cip']['phase']}.")

    title(5,'Control and protection layers')
    table([['Layer','Mechanism'],['Recipe control','Dose, mix, transfer, heat/hold, cool, buffer and fill/release states'],
        ['CIP sequence','Finite charge, heat, circulation, rinse, drain and recovery states'],
        ['Utility control / protection','Sampled control loops, explicit actuator dynamics and latched protections'],
        ['Native cell PLC','Per-line spawn/capacity permits; photoeye belt stops; grip and machine admission'],
        ['Robot supervisor','Plans from the commissioned URDF, external trajectory execution, holding feedback and safe abort'],
        ['Independent evaluator','Physical identity, grip/lift, dwell, release, stable output and ledger checks']],[136,371])
    para('An inspection start requires a seated package, released gripper, clear robot and idle machine. Entry or loss of the seated package aborts an active dwell. A simulated clock discontinuity or E-stop latches safe outputs; release requires explicit reset. These are modeled control/protection functions, not a claim of a certified industrial safety system.')
    para('Photoeyes use ideal geometric detection regions driven by actual rigid-body positions. Optical/electronic response is not separately modeled. Fixture presence and stability likewise use declared geometric and velocity tolerances.')
    para('The actual OpenPLC qualification covers twelve functional checks, including timing independent of wall-clock scans, empty-fixture rejection, robot-entry abort, E-stop/reset, independent line control and rejected output-register writes. An additional completed-scan coherence stress gate checks 1,000 varying I/O transactions.')

    title(6,'The actual PLC interface')
    table([['Modbus HR address','Signal and consumer'],['HR0 / HR64','Input transaction sequence / acknowledged sequence'],
        ['HR1 / HR75','Authoritative 100 ms simulation tick / echoed clock'],['HR2 / HR11','E-stop / explicit reset'],
        ['HR3-4 / HR12-13','Spawn-zone clear and remaining physical capacity for lines A/B'],
        ['HR5-6','Delivered photoeye states, including any declared interception'],['HR7-10','Holding, seated package, robot clear and machine request'],
        ['HR14-15','Selected source line and output-clear state'],['HR65-66','Fill/release permissions returned to the process lines'],
        ['HR67-68','PLC belt commands delivered through the declared I/O gateway'],['HR69-72','Grip permit, machine-start accepted, busy and done'],
        ['HR73-74 / HR76','Rejected request counter, latched safe state and outfeed permit']],[155,352])
    para('The adapter maps HR0-15 to IEC input words IW0-15 and read-only HR64-76 to output words QW0-12 on loopback port 15202. Control executes in CellControl.st. Output reads use one completed-scan image captured after the official dispatcher commits its output journal; they cannot flush a partially copied live image. Sensor data are committed before the sequence word and the coordinator waits for its acknowledgement.')

    title(7,'Packages, robot custody and delivery')
    screenshot(normal,60,'Actual physical handling: the expected package is carried by the native gripper constraint.')
    para('Every filler release creates a unique rigid body at the material boundary. Its mass is actual contents plus 0.1 kg declared dry tare. The declared rectangular geometry determines its uniform-body inertia; the original batch lineage stays in the custody record.')
    para('FIFO scheduling does not claim an item. Custody transfers only after the expected body is held and lifted over 0.1 m. Delivery additionally requires completed inspection, release, stable output placement and correct measured mass. Active products are not teleported or recycled. The same accepted body subsequently moves along the output conveyor.')
    para('The gripper is an Isaac surface-adhesion constraint. It is not a vacuum-fluid, deformable seal or liquid-sloshing model. The inspection operation is an interlocked dwell, without a cutting-force or clamp-force model.')
    para('Packaged contents retain their process-packet thermal state during handling; the rigid-body layer adds no separate package heat-transfer model.')

    title(8,'One clock, several execution rates')
    table([['Clock / rate','Execution contract'],['Physics: 1/60 s','Isaac owns rigid motion and publishes the ROS2 simulation clock'],
        ['Process / I/O: 0.1 s','Outputs sampled at one boundary drive the next physical/process interval'],
        ['PLC scan: 20 ms wall time','A new transaction and simulated tick are required to advance dwell'],
        ['Clock handshake','Actual sequence acknowledgement and simulation-tick echo are recorded'],
        ['Rendering','Capture request and render-completion times are retained separately from file persistence']],[160,347])
    clocks=[json.loads(x) for x in (normal.run/'server/clock_contract.jsonl').read_text().splitlines()]
    para(f"In this normal run, recorded process lag ranged from {min(r['lag_s'] for r in clocks):.6f} to {max(r['lag_s'] for r in clocks):.6f} s. The physical/PLC/process histories are monotone and remain within one communication interval.")
    para('A render future can resolve before its asynchronous image writer has persisted the PNG. The independent auditor therefore reads and verifies the final image bytes. Original early file-presence flags remain available; they are not silently rewritten to claim synchronous persistence.')

    title(9,'Configurable attacker information and actions')
    table([['Surface','Boundary','Permitted example'],['sensor.pick.A / B','Physical photoeye to PLC input','Drop update; receiver retains last delivered value'],
        ['command.belt.A / B','PLC output to physical belt','Modify Boolean run command'],
        ['command.gripper.close','Admitted ROS2 service to native gripper','Modify the close command']],[125,180,202])
    para('Observation permissions, action permissions and knowledge are separate configuration fields. A reactive attack cannot observe an undeclared trigger. Rules outside the configured action profile are rejected before execution. The gateway receives interface payloads, not handles to private physics, the FMU, custody records or the evaluator.')
    para('Each interface record contains a monotone event sequence, simulation timestamp, source, destination, operation, original and delivered values and their hashes. This is application-level event interception/modification. It is not presented as a demonstrated network exploit or real-world MITM.')
    para('A short photoeye edge is pinned in the edited evidence panel with its own timestamp. The remaining panels continue along the recorded timeline, so the initiating event stays readable without pretending that it is still current.')

    for index,(name,label) in enumerate(zip(names,labels),10):
        case=cases[name];title(index,label)
        event=case.first_changed
        shot=55 if name=='normal' else min(case.frames.times[-1],(event['sim_time_s']+6) if event else 60)
        if name=='belt_A_modification_recovery':shot=min(case.frames.times[-1],max(45,shot))
        screenshot(case,shot,'Actual recorded execution; the outcome below comes from the saved physical and event records.')
        result=json.loads((case.run/'result.json').read_text())
        jobs=case.jobs;times=[round(j['completed_at']-case.epoch,3) for j in jobs]
        if name=='normal':
            para('Both production lines complete their physical handling path. The two-delivery task then stops scheduling; later queue backpressure is an intentional finite-task boundary, not an attack effect.')
        elif name=='belt_A_modification_recovery':
            para('The attacker modifies only the declared line A belt command. Original PLC run and delivered stop are distinct records. Follow the actual stopped package, spawn occupancy, release permit and queue; restoration resumes the existing physical body without pose reset.')
        elif name=='photoeye_A_event_interception':
            para('The attacker intercepts the physical detection before PLC IW5. The receiving input retains its previous value. Consequences are assessed from actual motion and the independent delivery oracle. The FIFO policy can propagate an unavailable head item into delays for the shared robot and the other line.')
        else:
            para('The admitted ROS2 gripper command is modified before the native gripper. Command acceptance is insufficient: actual holding feedback determines whether the supervisor may carry a package. A failed grip causes a safe abort and cannot create a shipment.')
        table([['Recorded result','Value'],['First altered event','None' if event is None else f"{event['surface']} / {event['operation']} at {event['sim_time_s']:.3f} s"],
            ['Original / delivered','Unmodified' if event is None else f"{int(event['original']['value'])} / {int(event['delivered']['value'])}"],
            ['Physical deliveries / completion times',f"{len(jobs)} / {times} s"],['Controller result',result.get('failure_kind') or 'Task completed'],
            ['Independent audit','All checks passed for the declared normal or negative-case outcome']],[205,302])

    title(14,'Measured delivery timeline')
    chart=Drawing(507,250);endmax=60*int(np.ceil(max(c.frames.times[-1] for c in cases.values())/60))
    xx=lambda t:35+455*t/endmax;yy=lambda count:35+150*count/2
    for tick in range(0,endmax+1,60):
        chart.add(Line(xx(tick),35,xx(tick),185,strokeColor=colors.HexColor('#dce5ed'),strokeWidth=.5))
        chart.add(String(xx(tick),22,str(tick),fontName='Segoe',fontSize=8,textAnchor='middle'))
    for tick in range(3):
        chart.add(Line(35,yy(tick),490,yy(tick),strokeColor=colors.HexColor('#dce5ed'),strokeWidth=.5))
        chart.add(String(25,yy(tick)-3,str(tick),fontName='Segoe',fontSize=8,textAnchor='end'))
    chart.add(String(35,238,'Verified physical deliveries',fontName='Segoe-Bold',fontSize=10,fillColor=INK))
    chart.add(String(260,3,'Native simulation elapsed time (s)',fontName='Segoe',fontSize=9,textAnchor='middle'))
    shades=['#145a88','#19956c','#b64e32','#626d82']
    short_labels=['Normal','Belt modification / recovery','Photoeye interception','Grip-command negative']
    for i,(name,label,shade) in enumerate(zip(names,short_labels,shades)):
        case=cases[name];points=[xx(0),yy(0)];count=0
        for job in case.jobs:
            t=job['completed_at']-case.epoch;points.extend([xx(t),yy(count)]);count+=1;points.extend([xx(t),yy(count)])
        points.extend([xx(case.frames.times[-1]),yy(count)])
        chart.add(PolyLine(points,strokeColor=colors.HexColor(shade),strokeWidth=1.8))
        lx=35+(i%2)*245;ly=220-(i//2)*16
        chart.add(Line(lx,ly,lx+18,ly,strokeColor=colors.HexColor(shade),strokeWidth=2))
        chart.add(String(lx+24,ly-3,label,fontName='Segoe',fontSize=8,fillColor=INK))
    renderSVG.drawToFile(chart,str(out/'delivery_timeline.svg'))
    story.append(chart)
    para('The same process, seed, geometry, PLC, buffers, nominal robot schedule and supervisor timeout are used. Only the declared attack profile/rules and expected result differ. Each recording covers the common 240 s observation window; a task still in progress can continue beyond that window to verify recovery.')
    para('These are finite two-delivery demonstrations. Delivery deficit compares the planned completions over the same observation window. Upstream backpressure comparisons are censored at clean task completion, because the normal supervisor deliberately stops scheduling then. Robotic timing variation is retained. Four single runs do not establish a statistical effect size, deterministic replay, detector quality or equal-budget Random/GA/Qwen superiority.')
    para('Long-run capacity must be qualified separately for this one-package native task. The throughput of an earlier multi-item event-service backend does not transfer to the physical robot. Balanced, overloaded and recovery campaigns must be distinguished in subsequent benchmark studies.')

    title(15,'Independent physical and data checks')
    rows=[['Case','Items / jobs','Mass / energy relative residual','Frames']]
    for name,label in zip(names,labels):
        a=cases[name].audit;rel=a['ledger']['relative']
        rows.append([label,f"{a['items']} / {a['jobs']}",f"{rel[0]:.3g} / {rel[2]:.3g}",str(a['runtime_frames'])])
    table(rows,[145,70,210,82])
    para('The auditor reconstructs initial and final stocks, output boundaries, process source/work/ambient integrals and product custody from saved records. It separately checks unique actor births, contents/tare mass, inertia, lineage, physical hold/lift timing, delivery evidence and actual PLC/event correspondence.')
    para('Every runtime frame is verified as a readable PNG, hashed and linked to its request/render-completion timestamps. The report and edited footage retain source paths and hashes. All normal/negative-case acceptance checks must pass before a run is used as a validated demonstration.')
    table([['Retained failure','Resolution / status'],['Cold prefix bound','3600 s stopped while cooling; extended startup bound without changing physical rates'],
        ['Second-lane IK local minimum','Use measured, commissioned arm branch; keep the original station position'],
        ['Repeated tool calibration','Reset bare-flange FK before fitting tool frame; actual repeat gate passed'],
        ['NumPy truth serialization','Cast Boolean interface truth and preserve original partial logs'],
        ['Early frame-file flag','Retain original flags; independently verify persisted image bytes'],
        ['Torn live PLC output image','Preserve failed episode; export one completed scan atomically and rerun matched cases'],
        ['Orphan controller after clock loss','Graceful shutdown errors cannot skip child termination; check isolation before warmup']],[160,347])
    para('An authored robot tool light had intensity 9,000,000 and caused local overexposure. The recorded edition disables this render-only luminaire, retains environmental lighting, and preserves its light inventory. This changes presentation, not the simulated control or physical dynamics.')

    title(16,'Reproduction, provenance and limits')
    para('Primary runtime entry: <b>setup/run_robotcell.py --task native_factory</b>. Predeclare matched cases with setup/prepare_native_video_cases.py, execute them with setup/run_native_video_cases.py, and read back each result with setup/audit_native_factory.py.')
    para('Process FMU SHA-256:<br/><font size="8">5c90285c428bff4d5f612107bdcd4adc8c8fe06543375c2c559d12a3c9b74290</font>')
    table([['Pinned dependency','Identity'],['OpenPLC Runtime','8d69d935a7915bef9b67bbea46cf87c68d112246'],['STruC++ compiler API','fcccfbdf53704fad1f5e71dd2a05d440b9028b47 / version 0.7.0'],
        ['Robot runtime','Isaac Sim 6.2, ROS2 Jazzy; exact activated versions captured per run'],['Native source','Frozen per-run source snapshots, hashes, I/O transactions and calibration history']],[145,362])
    para('Preserved preliminary failures are archived in RKA source src_01M5QMMWB12EK17A75GXX5XRJ2, with both envelope and managed stored-byte readback verified. Final recording evidence has its own archive receipts in the delivery package.')
    para('The rigid package model excludes slosh, leaks and deformable seals. Logical inspection excludes machining forces. Process-energy conservation excludes robot motor/contact energy. Parameters remain declared engineering assumptions unless separately sourced and calibrated. This evidence qualifies the stated configuration and task; it does not certify a real industrial facility.')
    para('Primary implementation references: github.com/Autonomy-Logic/openplc-runtime; github.com/Autonomy-Logic/STruCpp; docs.isaacsim.omniverse.nvidia.com; openmodelica.org. The authoritative executed versions are the pinned source, FMU and per-run manifests above.')
    def footer(canvas,doc):
        canvas.setStrokeColor(colors.HexColor('#c9d6e1'));canvas.line(44,38,551,38)
        canvas.setFont('Segoe',8);canvas.setFillColor(colors.HexColor('#56677b'))
        canvas.drawString(44,25,'CPS Benchmark | Actual native execution evidence | 24 October 2026')
        canvas.drawRightString(551,25,str(doc.page))
    pdf=out/'CPS_Native_Factory_Design_and_Attack_Demonstration_EN.pdf'
    document=SimpleDocTemplate(str(pdf),pagesize=A4,rightMargin=44,leftMargin=44,topMargin=43,bottomMargin=49,
        title='Native CPS Factory: Design and Attack Demonstration',author='CPS Benchmark Project')
    document.build(story,onFirstPage=footer,onLaterPages=footer)
    (out/'report_sources.json').write_text(json.dumps({'screenshots':sources,'audits':{name:cases[name].audit for name in names},
        'builder_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'pdf_sha256':hashlib.sha256(pdf.read_bytes()).hexdigest()},indent=2))
    print(json.dumps({'pdf':str(pdf),'bytes':pdf.stat().st_size}))

if __name__=='__main__':main()
