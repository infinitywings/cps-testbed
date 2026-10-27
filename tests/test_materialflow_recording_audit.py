"""Native recording corruption/clock counterexamples, without a simulator."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
import zlib
from setup.audit_native_recording import audit


def tiny_png():
    def chunk(kind,payload):return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\0\x80\x80\x80'))+chunk(b'IEND',b'')


class NativeRecordingAuditTests(unittest.TestCase):
    def setUp(self):
        scratch=Path(__file__).resolve().parents[1]/'outputs';scratch.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(prefix='test_native_recording_',dir=scratch);self.folder=Path(self.tmp.name).resolve()
        if not self.folder.is_relative_to(scratch.resolve()):raise ValueError('Test cleanup must stay in workspace outputs')
        self.addCleanup(self.tmp.cleanup)
        (self.folder/'native_frames').mkdir();self.frames=[]
        for i,time in enumerate((.1,.6,1.1)):
            data=tiny_png();name=f'native_frames/{i:06d}.png';(self.folder/name).write_bytes(data)
            self.frames.append({'file':name,'sha256':hashlib.sha256(data).hexdigest(),'sim_s':time,'tick':round(time*600),'physics_step':100+round(time*120),'render_extra_physics_steps':0})
        self.record={'period_s':.5,'after_s':0.,'before_s':1.5,'frames':self.frames,'physics_clock_modified':False,'recording_alone_qualifies_testbed':False}
        self.write('manifest.json',{'plan':{'physics_dt_s':1/120,'control_period_s':.1},'native_recording':{'actual_viewport':True,'period_s':.5,'after_s':0.,'before_s':1.5}})
        self.write('result.json',{'final_sim_s':2.});self.write('native_recording.json',self.record)

    def write(self,name,data):(self.folder/name).write_text(json.dumps(data),encoding='utf-8')

    def test_consistent_timestamps_and_exact_native_bytes(self):self.assertTrue(audit(self.folder)['passed'])

    def test_changed_frame_rejected_even_if_file_still_complete(self):
        (self.folder/self.frames[1]['file']).write_bytes(tiny_png()+b'changed')
        result=audit(self.folder);self.assertFalse(result['checks']['all_native_frame_bytes_match']);self.assertFalse(result['checks']['all_PNG_files_complete'])

    def test_extra_physics_step_cannot_be_hidden_by_render_only_flag(self):
        self.frames[1]['physics_step']+=1;self.write('native_recording.json',self.record)
        self.assertFalse(audit(self.folder)['checks']['physics_step_deltas_match_simulation'])

    def test_missing_last_frame_fails_requested_window(self):
        path=self.frames.pop()['file'];(self.folder/path).unlink();self.write('native_recording.json',self.record)
        self.assertFalse(audit(self.folder)['checks']['nonempty_complete_requested_window'])


if __name__=='__main__':unittest.main()
