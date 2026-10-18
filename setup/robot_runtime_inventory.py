"""Capture the actual activated interpreter and package overlay without importing Isaac."""
import argparse
import importlib.metadata as metadata
import json
import platform
import sys
import hashlib
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--overlay",type=Path)
    args=parser.parse_args()
    packages=[]
    overlay=[]
    for dist in metadata.distributions():
        name=dist.metadata.get("Name")
        if not name:continue
        installer=(dist.read_text("INSTALLER") or "").strip()
        packages.append({"name":name,"version":dist.version,"installer":installer})
        if installer=="uv":overlay.append(f"{name}=={dist.version}")
    prefix=Path(sys.prefix)
    ros={}
    for name in ("rclpy","rmw_zenoh_cpp","controller_manager","joint_trajectory_controller","joint_state_broadcaster","topic_based_ros2_control","ros2_control"):
        path=prefix/"Library/share"/name/"package.xml"
        if path.exists():ros[name]={"version":ET.fromstring(path.read_text()).findtext("version"),"package_xml_sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
    runtime=prefix.parents[2]
    locks={name:hashlib.sha256((runtime/name).read_bytes()).hexdigest() for name in ("pixi.toml","pixi.lock") if (runtime/name).exists()}
    gpu=subprocess.run(["nvidia-smi","--query-gpu=name,driver_version,memory.total","--format=csv,noheader"],capture_output=True,text=True,check=True).stdout.strip()
    result={"python":sys.version,"executable":sys.executable,"platform":platform.platform(),"gpu":gpu,"runtime_file_hashes":locks,"ros_packages":ros,"packages":sorted(packages,key=lambda p:p["name"].lower())}
    args.output.write_text(json.dumps(result,indent=2),encoding="utf-8")
    if args.overlay:args.overlay.write_text("# Pip overlay applied after the locked Pixi environment.\n"+"\n".join(sorted(overlay,key=str.lower))+"\n",encoding="utf-8")
    print(json.dumps({"packages":len(packages),"pip_overlay":len(overlay),"python":platform.python_version()}))


if __name__=="__main__":main()
