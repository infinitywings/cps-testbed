"""S0-1N v3: a stopped surface-velocity deck switches its PhysX surface-velocity API off.

Finding (docs/scenarios/S0_1_BOUNDARY_SINK_20261201_EN.md, acceptance v2 and the creep probe): under
the TGS solver, a body that never sleeps and rests on a kinematic deck carrying
PhysxSurfaceVelocityAPI creeps sideways even at an exactly zero surface velocity. The creep
vanishes with no API on the deck, with a static deck, with sleeping bodies, or with PGS, and also
when physxSurfaceVelocity:surfaceVelocityEnabled is switched off at run time. A re-enabled deck
still carries.

This module only decides and writes the enable flag; every commanded velocity is unchanged. A deck
is enabled exactly when its commanded linear or angular surface velocity is non-zero.
"""


def surface_enabled(linear, angular=(0., 0., 0.)):
    """True when any commanded surface-velocity component is non-zero (exact zero means stopped)."""
    return any(float(v) != 0. for v in tuple(linear) + tuple(angular))


class RestOffSurfaces:
    """Every PhysxSurfaceVelocityAPI prim on the stage; apply() sets each enable flag from its command.

    Import after SimulationApp (uses pxr). Call apply() after all velocity writes of a frame and
    before the physics step, so the flag always matches the velocity that the step will use.
    """

    def __init__(self, stage):
        from pxr import PhysxSchema
        self.paths, self.velocity, self.angular, self.enabled = [], [], [], []
        for prim in stage.Traverse():
            if not prim.HasAPI(PhysxSchema.PhysxSurfaceVelocityAPI):
                continue
            api = PhysxSchema.PhysxSurfaceVelocityAPI(prim)
            self.paths.append(str(prim.GetPath()))
            self.velocity.append(api.GetSurfaceVelocityAttr())
            self.angular.append(api.GetSurfaceAngularVelocityAttr())
            self.enabled.append(api.CreateSurfaceVelocityEnabledAttr(True))
        if not self.paths:
            raise ValueError('No surface-velocity decks on the stage')
        self.state = [None] * len(self.paths)
        self.switches = 0

    def apply(self):
        for n, (vel, ang, flag) in enumerate(zip(self.velocity, self.angular, self.enabled)):
            linear = vel.Get() if vel and vel.HasAuthoredValue() else (0., 0., 0.)
            angular = ang.Get() if ang and ang.HasAuthoredValue() else (0., 0., 0.)
            on = surface_enabled(linear, angular)
            if on != self.state[n]:
                flag.Set(on)
                self.switches += self.state[n] is not None
                self.state[n] = on
        return self.state
