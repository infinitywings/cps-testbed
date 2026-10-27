"""Extend fixture contact admission to every actual outbound support surface."""
import json
from pathlib import Path
from isaacsim.core.experimental.prims import RigidPrim
from .native_q502 import ProofScene
from .contact_filters import shared_filter_paths


class CycleProofScene(ProofScene):
    def __init__(self,*args,outbound_scene,**kwargs):
        super().__init__(*args,**kwargs)
        self.obstacle_paths=shared_filter_paths(self.robot_paths,self.obstacle_paths+outbound_scene.all_geometry_paths)
        self.robot_links=RigidPrim(self.robot_paths,contact_filter_paths=self.obstacle_paths,max_contact_count=32768)
        output=Path(args[7] if len(args)>7 else kwargs['output'])
        data=json.loads((output/'q502_hardware.json').read_text())
        data['robot_fixture_contact_filters']=self.obstacle_paths
        data['outbound_all_geometry_contact_filters']=outbound_scene.all_geometry_paths
        (output/'q502_hardware.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
