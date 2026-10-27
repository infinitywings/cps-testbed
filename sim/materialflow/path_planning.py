"""Pure Cartesian continuation in joint space; no simulator/payload access."""
import numpy as np
from scipy.spatial.transform import Rotation


def cartesian_joint_path(fk,world_root,start,target,q,points):
    if type(points) is not int or points<2:raise ValueError('At least two path samples required')
    relative=Rotation.from_matrix(start[:3,:3].T@target[:3,:3]).as_rotvec()
    path=[np.array(q,float).copy()];inverse=np.linalg.inv(world_root)
    for u in np.linspace(0.,1.,points)[1:]:
        T=np.eye(4);T[:3,3]=(1-u)*start[:3,3]+u*target[:3,3]
        T[:3,:3]=start[:3,:3]@Rotation.from_rotvec(relative*u).as_matrix()
        q,_=fk.solve(inverse@T,q);path.append(np.array(q,float).copy())
    return np.array(path)
