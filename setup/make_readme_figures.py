"""Draw the README figures (docs/figures/*.svg): components and interactions, the material chain, and the experiment
workflow. Plain SVG with fixed coordinates, so the figures are reviewable as source and render the same on GitHub.

    python setup/make_readme_figures.py
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT=Path(__file__).resolve().parents[1]/'docs/figures'
FONT="Segoe UI, Helvetica Neue, Arial, sans-serif"
INK='#1f2933';MUTED='#52606d';DASH='#8a96a3'
WET='#2f6db5';DRY='#2e8a57';CTRL='#b26b16';EVID='#6b4fa8'
PANEL={'wet':('#eef4fb','#a9c3e3'),'dry':('#eff7f2','#a6cfb4'),'evid':('#f5f2fb','#c4b6e0'),'neutral':('#f6f7f9','#d3d9e0')}


class Figure:
    def __init__(self,w,h,title,subtitle=None):
        self.w,self.h=w,h;self.parts=[]
        self.parts.append(f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="#ffffff" stroke="#d3d9e0"/>')
        self.text(28,38,title,18,INK,weight=700,anchor='start')
        if subtitle:self.text(28,60,subtitle,13,MUTED,anchor='start')

    def text(self,x,y,s,size=12,color=INK,weight=400,anchor='middle',italic=False):
        style=' font-style="italic"' if italic else ''
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}"{style}>{escape(s)}</text>')

    def panel(self,x,y,w,h,label,kind,note=None):
        fill,stroke=PANEL[kind]
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}"/>')
        self.text(x+16,y+24,label,13,MUTED,weight=700,anchor='start')
        if note:self.text(x+16,y+h-14,note,11,MUTED,anchor='start',italic=True)

    def box(self,x,y,w,h,title,lines=(),color=WET,dashed=False):
        dash=' stroke-dasharray="6 4"' if dashed else ''
        stroke=DASH if dashed else color
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="#ffffff" stroke="{stroke}" stroke-width="1.4"{dash}/>')
        if not dashed:self.parts.append(f'<rect x="{x}" y="{y+8}" width="4" height="{h-16}" rx="2" fill="{color}"/>')
        n=1+len(lines);top=y+h/2-(n-1)*8+5
        self.text(x+w/2,top,title,13.5,INK if not dashed else MUTED,weight=600,italic=dashed)
        for i,line in enumerate(lines):self.text(x+w/2,top+17*(i+1),line,11.5,MUTED,italic=dashed)

    def pill(self,x,y,w,h,label,color):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h/2}" fill="#ffffff" stroke="{color}" stroke-width="1.4"/>')
        self.text(x+w/2,y+h/2+4.5,label,12,INK,weight=600)

    def arrow(self,points,color=INK,dashed=False,both=False,label=None,at=None,label_anchor='middle'):
        color=DASH if dashed else color
        d='M '+' L '.join(f'{x} {y}' for x,y in points)
        dash=' stroke-dasharray="6 4"' if dashed else ''
        start=f' marker-start="url(#s{self._mark(color)})"' if both else ''
        self.parts.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6"{dash}{start} marker-end="url(#e{self._mark(color)})"/>')
        if label:
            if at is None:(x1,y1),(x2,y2)=points[0],points[1];at=((x1+x2)/2,(y1+y2)/2-7)
            for i,line in enumerate(label.split('\n')):
                w=6.3*len(line)+8;x=at[0]-{'middle':w/2,'start':4,'end':w-4}[label_anchor]
                self.parts.append(f'<rect x="{x:.1f}" y="{at[1]-11+15*i}" width="{w:.1f}" height="15" rx="3" fill="#ffffff" fill-opacity="0.92"/>')
                self.text(at[0],at[1]+15*i,line,11.5,MUTED if dashed else INK,anchor=label_anchor,italic=dashed)

    markers={}

    def _mark(self,color):
        if color not in self.markers:self.markers[color]=len(self.markers)
        return self.markers[color]

    def legend(self,x,y):
        self.arrow([(x,y),(x+40,y)]);self.text(x+48,y+4,'qualified',11.5,MUTED,anchor='start')
        self.arrow([(x+130,y),(x+170,y)],dashed=True);self.text(x+178,y+4,'in progress (sub-phases R, C)',11.5,MUTED,anchor='start',italic=True)

    def svg(self):
        defs=''.join(f'<marker id="e{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            f'<path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker><marker id="s{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
            f'markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="{c}"/></marker>' for c,i in self.markers.items())
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}" '
            f'font-family="{FONT}"><defs>{defs}</defs>'+''.join(self.parts)+'</svg>\n')


def architecture():
    Figure.markers={};f=Figure(1240,760,'Components and interactions','Two simulators, replaceable controllers, and independent readers over the raw evidence')
    f.legend(860,40)
    f.panel(30,80,545,430,'WSL  ·  CPS-OpenModelica-1.27.1','wet','One native owner at a time · one OpenPLC runtime per distro')
    f.box(55,130,200,80,'Native wet plant',['compiled Modelica · SLM-2b','supplies · lines · utilities · CIP'],WET)
    f.box(355,130,200,80,'Native I/O owner',['sim/processnet/native_io.py','typed inputs · epoch receipts'],WET)
    f.box(355,260,200,80,'Runner',['run_native_*.py','one exchange per 0.1 s tick'],WET)
    f.box(55,260,200,80,'Python soft-PLC',['recipe · filling · trip driver','in-process scan'],CTRL)
    f.box(55,400,200,80,'OpenPLC v4 runtime',['WetLineControl.st','IEC 61131-3 · STruC++'],CTRL)
    f.arrow([(255,170),(355,170)],WET,both=True,label='OPC UA\n0.1 s ticks',at=(305,148))
    f.arrow([(455,210),(455,260)],WET,both=True)
    f.arrow([(355,300),(255,300)],CTRL,label='scan',at=(305,293))
    f.arrow([(455,340),(455,440),(255,440)],CTRL,both=True,label='Modbus/TCP :15203\none image per tick',at=(372,412))
    f.text(155,372,'either controller',11.5,MUTED,italic=True)
    f.panel(665,80,545,430,'Windows  ·  Isaac Sim 6.2 + ROS2 Jazzy (Pixi)','dry','rmw_zenoh router 127.0.0.1:7472 · ROS domain 72 · one instance at a time')
    f.box(695,130,200,80,'Native dry chain',['PhysX 1/120 s · manual steps','bodies · lids · belts · UR10 · Q502'],DRY)
    f.box(990,130,190,80,'Cell controllers',['Python, in-process','belts · filler · capper · Q502'],CTRL)
    f.box(695,260,200,80,'ros2_control (in-process)',['JointTrajectoryController','updated every physics step'],DRY,dashed=True)
    f.box(990,260,190,80,'Motion client',['robot_motion_client.py','separate ROS2 process'],DRY,dashed=True)
    f.arrow([(895,170),(990,170)],CTRL,both=True,label='scan · joint\ntargets (today)',at=(942,142))
    f.arrow([(1085,210),(1085,260)],dashed=True,label='motion\nrequest',at=(1132,228))
    f.arrow([(990,300),(895,300)],dashed=True,label='FollowJoint-\nTrajectory',at=(942,272))
    f.arrow([(795,260),(795,210)],dashed=True,label='joint commands',at=(795,240))
    f.box(1000,385,170,70,'Cell supervisor on IEC',['OpenPLC · sub-phase R'],CTRL,dashed=True)
    f.arrow([(1085,385),(1085,340)],dashed=True)
    f.arrow([(555,190),(695,190)],dashed=True)
    f.text(620,222,'Phase C:',11.5,MUTED,italic=True);f.text(620,237,'one clock,',11.5,MUTED,italic=True);f.text(620,252,'filler permits',11.5,MUTED,italic=True)
    f.panel(30,545,1180,190,'Evidence','evid','outputs/ stays local; readers, reports and portable evidence copies are in Git')
    f.box(90,610,260,80,'outputs/<run>',['rows · transactions · PLC/ROS2 traces','fresh directory per run'],EVID)
    f.box(490,610,260,80,'Independent readers',['setup/audit_*.py · replay references','never correct the controller'],EVID)
    f.box(890,610,260,80,'Reports · PROGRESS · RKA',['docs/scenarios · docs/evidence','failures kept · revisions declared'],EVID)
    f.arrow([(220,510),(220,610)],EVID,label='rows · transactions\nPLC trace',at=(210,580),label_anchor='end')
    f.arrow([(937,510),(937,528),(300,528),(300,610)],EVID,label='trace · witnesses · recordings',at=(620,522))
    f.arrow([(350,650),(490,650)],EVID);f.arrow([(750,650),(890,650)],EVID)
    return f.svg()


def material_chain():
    Figure.markers={};f=Figure(1240,600,'Material chain','The same physical liquid, containers and lids move through every step — nothing is spawned or teleported')
    f.panel(30,80,1180,250,'Wet process  ·  OpenModelica','wet','Two lines share the finite supplies and the hot/cold utilities; CIP rinses drain to a finite waste tank')
    f.box(55,125,130,55,'Water supply',['finite tank · pump'],WET);f.box(55,215,130,55,'Stock supply',['finite tank · pump'],WET)
    f.box(240,155,150,80,'Mix tanks 1 + 2',['recirculation','equalizer'],WET)
    f.box(450,155,160,80,'Jacketed reactor',['heat · hold · cool','temperature switch'],WET)
    f.box(670,155,130,80,'Buffer',['release by gravity'],WET)
    f.box(860,155,130,80,'Receiver',['product heel'],WET)
    f.box(1050,155,140,80,'Dosing heads A/B',['1 kg packages'],WET)
    f.pill(450,103,160,32,'Hot / cold utilities',CTRL);f.arrow([(530,135),(530,155)],CTRL)
    f.pill(450,265,160,32,'Waste tank (CIP)',WET);f.arrow([(530,235),(530,265)],WET)
    f.arrow([(185,152),(212,152),(212,180),(240,180)],WET);f.arrow([(185,242),(212,242),(212,210),(240,210)],WET)
    for a,b in [(390,450),(610,670),(800,860),(990,1050)]:f.arrow([(a,195),(b,195)],WET)
    f.panel(30,375,1180,200,'Dry chain  ·  Isaac Sim','dry','Same container and lid bodies end to end · ideal instruments (tagged scanners, load cells, encoders) · Q502: lid pull of 2.0 ± 0.15 N held for 1 s')
    xs=[('Containers',55,105),('IN',190,70),('FILL',290,80),('CAP',400,80),('WEIGH',510,85),('ACC 1/2',625,85),('PICK',740,75),('UR10',845,80),('Q502 proof',955,105)]
    for name,x,w in xs:f.box(x,440,w,62,name,(),DRY)
    for (_,x1,w1),(_,x2,_) in zip(xs,xs[1:]):f.arrow([(x1+w1,471),(x2,471)],DRY)
    f.pill(395,404,90,28,'Lid feed',DRY);f.arrow([(440,432),(440,440)],DRY)
    f.pill(1090,410,95,30,'GOOD',DRY);f.pill(1090,505,95,30,'REJECT','#b5443a')
    f.arrow([(1060,460),(1075,460),(1075,425),(1090,425)],DRY);f.arrow([(1060,485),(1075,485),(1075,520),(1090,520)],'#b5443a')
    f.arrow([(1120,235),(1120,345),(330,345),(330,440)],WET,label='liquid dosed into the same containers at FILL (bridged today; one clock in phase C)',at=(725,350))
    return f.svg()


def workflow():
    Figure.markers={};f=Figure(1240,300,'Experiment workflow','Every gate is preregistered; a failure is kept and answered by a declared, fresh revision')
    steps=[('Preregister',['plan · criteria · hashes','report + RKA'],30,180),('Plant build',['build_native_io_bounded'],250,160),
        ('Closed-loop run',['fresh outputs/ dir'],450,170),('Replay reference',['consumed commands'],660,170),('Independent reader',['readback.json'],870,170)]
    for name,lines,x,w in steps:f.box(x,95,w,72,name,lines,EVID if name!='Closed-loop run' else WET)
    for (_,_,x1,w1),(_,_,x2,_) in zip(steps,steps[1:]):f.arrow([(x1+w1,131),(x2,131)],INK)
    f.box(1085,72,130,56,'Publish',['report · RKA · push'],DRY);f.box(1085,150,130,56,'Keep failure',['declare revision'],'#b5443a')
    f.arrow([(1040,120),(1062,120),(1062,100),(1085,100)],DRY,label='pass',at=(1062,90))
    f.arrow([(1040,142),(1062,142),(1062,178),(1085,178)],'#b5443a',label='fail',at=(1062,198))
    f.arrow([(1150,206),(1150,250),(120,250),(120,167)],'#b5443a',label='new version, fresh run — the failed one stays on record',at=(635,243))
    return f.svg()


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    for name,fn in [('architecture',architecture),('material_chain',material_chain),('workflow',workflow)]:
        (OUT/f'{name}.svg').write_text(fn(),encoding='utf-8');print(OUT/f'{name}.svg')


if __name__=='__main__':main()
