"""URDF-based commissioning IK; independent of simulator private poses."""
import xml.etree.ElementTree as ET
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation


def transform(position=(0, 0, 0), quaternion_wxyz=(1, 0, 0, 0)):
    w, x, y, z = quaternion_wxyz
    value = np.eye(4)
    value[:3, :3] = Rotation.from_quat([x, y, z, w]).as_matrix()
    value[:3, 3] = position
    return value


class URDFKinematics:
    def __init__(self, xml, joints, tip_link, tip_transform=None):
        root = ET.fromstring(xml)
        self.names = list(joints)
        records = {}
        for joint in root.findall("joint"):
            origin = joint.find("origin")
            xyz = [float(x) for x in origin.get("xyz", "0 0 0").split()] if origin is not None else [0] * 3
            rpy = [float(x) for x in origin.get("rpy", "0 0 0").split()] if origin is not None else [0] * 3
            pose = np.eye(4)
            pose[:3, :3], pose[:3, 3] = Rotation.from_euler("xyz", rpy).as_matrix(), xyz
            axis = joint.find("axis")
            axis = np.array([float(x) for x in axis.get("xyz", "1 0 0").split()]) if axis is not None else np.array([1., 0, 0])
            records[joint.find("child").get("link")] = (joint.get("name"), joint.get("type"), joint.find("parent").get("link"), pose, axis)
        chain = []
        node = tip_link
        while node in records:
            item = records[node]
            chain.append(item)
            node = item[2]
        self.chain = list(reversed(chain))
        self.root_link = node
        moving = {name for name, kind, *_ in chain if kind != "fixed"}
        if moving != set(self.names):
            raise ValueError(f"Unexpected kinematic chain to {tip_link}: {moving}")
        self.tip = np.eye(4) if tip_transform is None else np.asarray(tip_transform)

    def forward(self, q):
        values = dict(zip(self.names, q))
        pose = np.eye(4)
        for name, kind, parent, origin, axis in self.chain:
            pose = pose @ origin
            motion = np.eye(4)
            if kind in ("revolute", "continuous"):
                motion[:3, :3] = Rotation.from_rotvec(axis * values[name]).as_matrix()
            elif kind == "prismatic":
                motion[:3, 3] = axis * values[name]
            pose = pose @ motion
        return pose @ self.tip

    def solve(self, target, initial):
        def residual(q):
            actual = self.forward(q)
            return np.r_[5 * (actual[:3, 3] - target[:3, 3]), Rotation.from_matrix(target[:3, :3] @ actual[:3, :3].T).as_rotvec()]
        result = least_squares(residual, initial, bounds=(-2*np.pi, 2*np.pi), max_nfev=600, xtol=1e-12, ftol=1e-12, gtol=1e-12)
        actual = self.forward(result.x)
        position_error = float(np.linalg.norm(actual[:3, 3] - target[:3, 3]))
        rotation_error = float(np.linalg.norm(Rotation.from_matrix(target[:3, :3] @ actual[:3, :3].T).as_rotvec()))
        if position_error > 2e-4 or rotation_error > 2e-3:
            raise ValueError(f"Commissioning IK failed: position={position_error}, rotation={rotation_error}")
        return result.x, {"position_error_m": position_error, "rotation_error_rad": rotation_error}
