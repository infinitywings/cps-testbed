"""Capture the live Isaac viewport without replaying or advancing physics.

Each capture records the request and completion simulation times. The image is
the next published rendered frame, not asserted to be a zero-latency snapshot.
"""
import asyncio
import hashlib
import json
from isaacsim.core.simulation_manager import SimulationManager

class LiveRecorder:
    def __init__(self, output, cell, fps):
        from omni.kit.viewport.utility import get_active_viewport
        self.viewport = get_active_viewport()
        if self.viewport is None:
            raise RuntimeError('No actual simulator viewport available for recording')
        self.output, self.cell, self.fps = output, cell, fps
        self.frames = output / 'frames'; self.frames.mkdir()
        self.rows, self.tasks = [], []
        self.last = -1.

    def step(self):
        from omni.kit.viewport.utility import capture_viewport_to_file
        now = self.cell.local_time()
        if now-self.last < 1/self.fps-1e-8:
            return
        index = len(self.rows)
        row = {'index': index, 'requested_local_s': now, 'requested_global_s': self.cell.global_time(),
               'requested_physics_s': SimulationManager.get_simulation_time(), 'file': f'frames/{index:06d}.png',
               'source': 'live Isaac viewport; no pose replay'}
        self.rows.append(row)
        capture = capture_viewport_to_file(self.viewport, str(self.output / row['file']))
        async def finish():
            try:
                await capture.wait_for_result(completion_frames=0)
                row['completed_local_s'] = self.cell.local_time()
                row['written'] = (self.output / row['file']).is_file()
            except Exception as exc:
                row['error'] = repr(exc)
        self.tasks.append(asyncio.ensure_future(finish()))
        self.last = now

    def save(self):
        # The render future can resolve before the asynchronous image writer
        # creates its file. Retain that early observation, and separately
        # verify persisted bytes after the server flushes final captures.
        for row in self.rows:
            path=self.output/row['file'];row['written_at_close']=path.is_file()
            if path.is_file():
                data=path.read_bytes();row['file_sha256']=hashlib.sha256(data).hexdigest();row['file_bytes']=len(data)
        (self.output / 'frame_index.json').write_text(json.dumps({'fps': self.fps, 'frames': self.rows,
            'capture_semantics': 'Next published actual runtime render; request/completion simulated timestamps retained.'}, indent=2))
