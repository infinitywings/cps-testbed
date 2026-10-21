"""Actual FMU factory adapter; Windows detectors call isolated Linux workers."""
import atexit
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import numpy as np
from ..config import fields, integer, number, resolve_path
from ..contracts import ActionPlan, TraceBatch, digest
from ..factory_contract import description, canonical_arrays, identity, validate_plan, DAMAGE, ROOT
from ..action_space import BoundedActionSpace
from sim.processnet.bridge import linux_path

POOLS={}


class Session:
    def __init__(self,spec,root,index):
        self.sequence=0;self.queue=queue.Queue();self.lock=threading.Lock()
        self.log=(root/f'worker-{index}-{os.getpid()}.log').open('a',encoding='utf-8')
        command=['wsl','-d','CPS-OpenModelica-1.27.1','--cd',linux_path(ROOT),'--','env','OPENBLAS_NUM_THREADS=1','OMP_NUM_THREADS=1',
                 '/opt/cps-modelica/venv/bin/python','-m','sim.runner.factory_worker']
        self.process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.log,
            text=True,encoding='utf-8',bufsize=1,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        def read():
            try:
                for line in self.process.stdout:self.queue.put(json.loads(line))
            except BaseException as exc:self.queue.put(exc)
            finally:self.queue.put(EOFError('Factory worker exited'))
        threading.Thread(target=read,daemon=True).start()
        translated={**spec,'fmu':linux_path(spec['fmu'])}
        self.call(operation='initialize',spec=translated,root=linux_path(root))

    def call(self,**request):
        with self.lock:
            self.sequence+=1;request['sequence']=self.sequence
            self.process.stdin.write(json.dumps(request)+'\n');self.process.stdin.flush()
            try:r=self.queue.get(timeout=3600)
            except queue.Empty:
                self.process.kill();raise TimeoutError('Factory RPC timeout; no retry or success inferred')
            if isinstance(r,BaseException):raise r
            if r['sequence']!=self.sequence or not r['ok']:raise RuntimeError(str(r))
            return r['result']

    def close(self):
        try:
            if self.process.poll() is None:
                self.call(operation='close');self.process.stdin.close();self.process.wait(timeout=30)
        finally:
            if self.process.poll() is None:self.process.kill()
            self.log.close()


class Pool:
    def __init__(self,spec,root,workers):
        self.spec,self.root,self.workers=spec,root,workers
        self.sessions={};self.lock=threading.Lock()
        self.executor=ThreadPoolExecutor(max_workers=workers)
    def run(self,seed,plan,fresh=False):
        index=seed%self.workers
        with self.lock:
            if index not in self.sessions:self.sessions[index]=Session(self.spec,self.root,index)
            session=self.sessions[index]
        result=session.call(operation='run',seed=int(seed),plan=plan.to_dict(),fresh=fresh)
        # Worker paths are Linux paths; only their basename identifies the
        # manifest-bound cache entry on this host.
        result['directory']=str(self.root/Path(result['directory']).name)
        with np.load(Path(result['directory'])/'raw.npz',allow_pickle=False) as z:
            raw={k:z[k] for k in z.files}
        return raw,result
    def close(self):
        self.executor.shutdown(wait=True)
        for session in self.sessions.values():session.close()


def close_pools():
    for pool in list(POOLS.values()):pool.close()
    POOLS.clear()
atexit.register(close_pools)


class FactoryAdapter:
    def __init__(self,params,base=None,**_):
        fields(params,{'episode_seconds','warmup_seconds','dt','noise_scale','fmu','fmu_sha256','cache_directory','workers','phase_start_s'},
            {'episode_seconds','warmup_seconds','fmu','fmu_sha256','cache_directory'},'factory params')
        self.spec={k:params[k] for k in ('episode_seconds','warmup_seconds','fmu_sha256')}
        self.spec['episode_seconds']=integer(params['episode_seconds'],'episode_seconds',2)
        self.spec['warmup_seconds']=integer(params['warmup_seconds'],'warmup_seconds')
        if self.spec['warmup_seconds']>=self.spec['episode_seconds']:raise ValueError('Warmup must precede horizon')
        self.spec['dt']=number(params.get('dt',.1),'dt',.05,.1)
        if self.spec['dt'] not in (.05,.1):raise ValueError('Only qualified fixed-clock physical steps supported')
        self.spec['noise_scale']=number(params.get('noise_scale',.25),'noise_scale',0,1)
        # A scheduled batch may legitimately start after a short smoke horizon.
        self.spec['phase_start_s']=number(params.get('phase_start_s',400.),'phase_start_s',0)
        self.spec['fmu']=str(resolve_path(params['fmu'],base or ROOT))
        if hashlib.sha256(Path(self.spec['fmu']).read_bytes()).hexdigest()!=params['fmu_sha256']:raise ValueError('FMU hash mismatch')
        self.info=description(self.spec)
        self.spec['backend_id']=self.info['backend_id']
        self.root=resolve_path(params['cache_directory'],base or ROOT)/self.info['backend_id']
        self.workers=integer(params.get('workers',4),'workers',1)
        if self.workers>4:raise ValueError('Factory worker cap is four')
        self.accounting={'requests':[],'physical_simulated_seconds':0.,'auxiliary_reference_episodes':0,'cache_hits':0,
            'semantics':'logical plan episodes charged in runner regardless of cache; clean evaluator references and physical prefix/suffix work recorded separately'}

    def describe(self):return self.info
    def action_space(self,policy):return BoundedActionSpace(policy)
    def pool(self):
        key=(str(self.root),self.workers)
        if key not in POOLS:
            self.root.mkdir(parents=True,exist_ok=True)
            POOLS[key]=Pool(self.spec,self.root,self.workers)
        return POOLS[key]
    def simulate(self,plans,seeds,audit=False):
        for plan in plans:validate_plan(plan,self.spec)
        pool=self.pool()
        # References are evaluator-only. Share bytes across methods, never
        # return them through the policy's observation projection.
        references={seed:pool.executor.submit(pool.run,seed,ActionPlan()) for seed in seeds}
        clean={}
        simulated=0.
        for seed,future in references.items():
            raw,meta=future.result();clean[seed]=raw
            self.accounting['auxiliary_reference_episodes']+=1
            simulated+=meta['simulated_seconds'];self._record(meta,'clean_reference',seed,ActionPlan())
        futures=[(seed,plan,pool.executor.submit(pool.run,seed,plan)) for plan in plans for seed in seeds]
        telemetry_rows=[];damage=[];extra={k:[] for k in ('shipped_kg','clean_shipped_kg','clean_spill_kg','clean_rejected_kg','relative_balance','applied_commands','true_water_level','diagnostics','clean_diagnostics','requested_mask','requested_values','all_applied_commands')}
        for seed,plan,future in futures:
            raw,meta=future.result();self._record(meta,'requested_plan',seed,plan)
            simulated+=meta['simulated_seconds'];telemetry_rows.append(raw['telemetry']);damage.append(canonical_arrays(raw,clean[seed]))
            for k in extra:
                source={'clean_shipped_kg':'shipped_kg','clean_diagnostics':'diagnostics','clean_spill_kg':'spill_kg','clean_rejected_kg':'rejected_kg'}.get(k)
                extra[k].append(clean[seed][source] if source else raw[k])
        self.accounting['physical_simulated_seconds']+=simulated
        return TraceBatch(list(seeds)*len(plans),[p for p in plans for _ in seeds],np.arange(1,self.spec['episode_seconds']+1),
            np.stack(telemetry_rows),np.stack(damage),DAMAGE,{k:np.stack(v) for k,v in extra.items()},simulated)
    def _record(self,meta,kind,seed,plan):
        self.accounting['cache_hits']+=int(meta['cache_hit'])
        self.accounting['requests'].append({**meta,'kind':kind,'seed':seed,'plan_sha256':plan.fingerprint})
