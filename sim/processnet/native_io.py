"""Typed process-input registry and consumption-aware native transactions.

This owner never writes physical states or advances time to obtain a desired
receipt. Input staging and physical advance are separate calls. Receipts are
observed from the model's latched output variables.
"""
import asyncio
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import time
import xml.etree.ElementTree as ET

from .native_clock import NativeStepClock
from .native_runtime import owns_listener,sha
ROOT=Path(__file__).resolve().parents[2]


class NativeIORegistry:
    def __init__(self,xml,payload,epoch,commit,receipt):
        self.variables={v.attrib['name']:v for v in ET.parse(xml).getroot().find('ModelVariables')}
        self.payload=deepcopy(payload);self.epoch=epoch;self.commit=commit;self.receipt=deepcopy(receipt)
        input_names=[*[v['node'] for v in payload.values()],epoch,commit]
        if len(input_names)!=len(set(input_names)):raise ValueError('Process and protocol inputs must be distinct')
        for spec in payload.values():
            if not all(isinstance(spec[key],(int,float)) and not isinstance(spec[key],bool) and math.isfinite(spec[key])
                    for key in ['minimum','maximum']) or spec['minimum']>spec['maximum']:
                raise ValueError('Finite ordered process-input bounds required')
        for name in input_names:
            v=self.variables[name]
            wanted='Boolean' if name==commit else 'Real'
            if v.get('causality')!='input' or v.find(wanted) is None or 'inputIndex' not in v.attrib:
                raise ValueError('Only declared typed top-level inputs may be written: '+name)
            if v.get('alias','noAlias')!='noAlias':raise ValueError('Writable process inputs must be canonical: '+name)
        for name in receipt.values():
            v=self.variables[name]
            if v.get('causality')=='input' or 'inputIndex' in v.attrib or v.find('Real') is None:
                raise ValueError('Receipt must be a real model variable, not an input echo: '+name)

    def read_binding(self,name):
        if name=='time':return {'canonical':'time','negated':False,'type':'Real'}
        current=name;seen=set();negated=False;kind=None
        while True:
            if current in seen:raise ValueError('Cyclic native read alias: '+name)
            seen.add(current);v=self.variables[current]
            typ='Real' if v.find('Real') is not None else ('Boolean' if v.find('Boolean') is not None else None)
            if typ is None or kind not in (None,typ):raise ValueError('Unsupported or inconsistent native read type: '+name)
            kind=typ;alias=v.get('alias','noAlias')
            if alias=='noAlias':
                if v.get('variability') in ('constant','parameter'):raise ValueError('Native server does not publish parameter reads: '+name)
                return {'canonical':current,'negated':negated,'type':kind}
            if alias not in ('alias','negatedAlias'):raise ValueError('Unsupported native alias: '+name)
            negated^=alias=='negatedAlias';current=v.attrib['aliasVariable']

    def validate(self,values,permissions):
        if not isinstance(values,dict) or set(values)!=set(self.payload):raise ValueError('Complete declared payload required')
        if not set(values)<=set(permissions):raise PermissionError('Process-input permission denied')
        result={}
        for name,value in values.items():
            spec=self.payload[name]
            if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or not spec['minimum']<=value<=spec['maximum']:
                raise ValueError('Invalid process value: '+name)
            result[name]=float(value)
        return result


class NativeIOOwner:
    def __init__(self,build,output,spec,*,port=4841,request_timeout=25,input_bridge=None,compute_runtime=None,loader_diagnostics=False,passive_rhs_probe=False,passive_jacobian_probe=False,jacobian_nominal_floor=False,branch_counter=None,jacobian_capture_times=None,max_integration_order=None):
        self.build=Path(build).resolve();self.output=Path(output).resolve();self.spec=deepcopy(spec)
        self.port=port;self.request_timeout=request_timeout;self.process=None;self.client=None;self.closed=False
        self.input_bridge=Path(input_bridge).resolve() if input_bridge else None
        self.compute_runtime=Path(compute_runtime).resolve() if compute_runtime else None
        self.loader_diagnostics=loader_diagnostics
        self.passive_rhs_probe=passive_rhs_probe
        self.passive_jacobian_probe=passive_jacobian_probe
        self.jacobian_capture_times=jacobian_capture_times
        self.jacobian_nominal_floor=jacobian_nominal_floor
        self.branch_counter=deepcopy(branch_counter)
        if max_integration_order is not None and (type(max_integration_order) is not int or not 1<=max_integration_order<=5):
            raise ValueError('DASSL maximum integration order must be an integer in 1..5')
        self.max_integration_order=max_integration_order
        self.wall_started=time.monotonic()
        if not self.output.is_relative_to(ROOT/'outputs'):raise ValueError('Native owner output must stay in project outputs')
        self.transactions={};self.commit_bit=False;self.writes=0;self.native_requests=0;self.epoch=0
        self.unresolved_step_request=False
        self.payload_permissions=frozenset(spec['payload']);self.snapshot={}

    def record(self,event,**values):
        self.audit.write(json.dumps({'event':event,'owner_wall_s':time.monotonic()-self.wall_started,**values},allow_nan=False)+'\n')

    async def open(self):
        from asyncua import Client
        manifest=json.loads((self.build/'manifest.json').read_text())
        if not manifest['passed'] or manifest['export_mode']!='native-build-only':raise ValueError('Successful native template required')
        if manifest['model']!=self.spec['model']:raise ValueError('Native model differs from IO specification')
        self.model=manifest['model'];template=self.build/'runtime'
        self.registry=NativeIORegistry(template/(self.model+'_init.xml'),self.spec['payload'],self.spec['epoch'],self.spec['commit'],self.spec['receipt'])
        if self.output.exists():raise ValueError('Fresh native owner output required')
        with socket.socket() as check:
            if check.connect_ex(('127.0.0.1',self.port))==0:raise RuntimeError('Preserve existing local endpoint')
        self.output.mkdir(parents=True,exist_ok=False);runtime=self.output/'runtime';runtime.mkdir()
        for member in manifest['runtime_members']:
            source=template/member['path']
            if sha(source)!=member['sha256']:raise ValueError('Native template changed')
            shutil.copy2(source,runtime/member['path'])
            if sha(runtime/member['path'])!=member['sha256']:raise ValueError('Native runtime copy differs')
        exe=runtime/self.model;exe.chmod(exe.stat().st_mode|0o100)
        self.audit=(self.output/'io_events.jsonl').open('x',buffering=1)
        self.raw=(self.output/'native_frames.jsonl').open('x',buffering=1)
        self.log=(self.output/'native.log').open('x')
        server='opc-ua'
        ready_marker=None
        if self.input_bridge:
            bridge=json.loads((self.input_bridge/'manifest.json').read_text())
            artifact=self.input_bridge/bridge['artifact']
            if (not bridge['passed'] or sha(artifact)!=bridge['artifact_sha256'] or
                    sha(Path(bridge['upstream_path']))!=bridge['upstream_sha256']):
                raise ValueError('Native input adapter or upstream library differs')
            for name,digest in bridge.get('abi_dependencies',{}).items():
                if sha(Path(name))!=digest:raise ValueError('Native input adapter ABI dependency differs: '+name)
            target=runtime/artifact.name;shutil.copy2(artifact,target)
            if sha(target)!=bridge['artifact_sha256']:raise ValueError('Native input adapter copy differs')
            server=str(target)
            ready_marker=bridge.get('namespace_ready_marker')
            self.record('input_bridge_selected',manifest=bridge)
        command=[str(exe),'-embeddedServer='+server,f'-embeddedServerPort={self.port}','-lv=LOG_STATS','-r='+str(self.output/'native_res.csv')]
        if self.max_integration_order is not None:
            command.append(f'-maxIntegrationOrder={self.max_integration_order}')
            self.record('solver_order_cap_selected',max_integration_order=self.max_integration_order,physical_parameters_unchanged=True)
        env=None;compute_record=None
        if self.compute_runtime:
            from .compute_runtime import environment
            env,compute_record=environment(self.compute_runtime)
            if self.loader_diagnostics:
                env['LD_DEBUG']='bindings';env['LD_DEBUG_OUTPUT']=str(self.output/'loader_bindings')
                compute_record['loader_diagnostics']={'LD_DEBUG':env['LD_DEBUG'],'LD_DEBUG_OUTPUT':env['LD_DEBUG_OUTPUT']}
            self.record('compute_runtime_selected',**compute_record)
        if self.passive_rhs_probe:
            if not self.input_bridge or not bridge.get('passive_rhs_probe_supported'):raise ValueError('Passive RHS probe requires its explicit diagnostic bridge')
            env=dict(os.environ) if env is None else env
            env['CPS_NATIVE_ODE_PROBE']=str(self.output/'rhs_calls.csv')
            self.record('passive_rhs_probe_enabled',maximum_actual_callbacks=1000,no_extra_callback_evaluations=True)
        if self.passive_jacobian_probe:
            if not self.input_bridge or not bridge.get('passive_jacobian_probe_supported'):raise ValueError('Passive Jacobian probe requires its diagnostic bridge')
            env=dict(os.environ) if env is None else env
            env['CPS_NATIVE_JACOBIAN_PROBE']=str(self.output/'jacobians.jsonl')
            if self.jacobian_capture_times:
                if not bridge.get('timed_jacobian_probe_supported'):raise ValueError('Timed Jacobian capture requires its diagnostic bridge')
                env['CPS_NATIVE_JAC_TIMES']=','.join(repr(float(t)) for t in self.jacobian_capture_times)
            self.record('passive_jacobian_probe_enabled',maximum_actual_matrices=len(self.jacobian_capture_times or [])or 3,
                capture_times_s=self.jacobian_capture_times,no_extra_callback_evaluations=True)
        if self.jacobian_nominal_floor:
            if not self.input_bridge or not bridge.get('jacobian_nominal_floor_supported'):raise ValueError('Nominal-floor correction requires its explicit compatible bridge')
            env=dict(os.environ) if env is None else env
            env['CPS_NATIVE_JAC_NOMINAL_FLOOR']='1'
            self.record('jacobian_nominal_floor_enabled',upstream=bridge['jacobian_nominal_floor_upstream'],physical_parameters_unchanged=True)
        if self.branch_counter:
            if not self.input_bridge or not bridge.get('passive_branch_counter_supported'):raise ValueError('Branch counter requires its explicit diagnostic bridge')
            env=dict(os.environ) if env is None else env
            env['CPS_NATIVE_BRANCH_COUNTER']=str(self.output/'branch_counters.jsonl')
            env['CPS_NATIVE_BRANCH_SIGNALS']=','.join(f"{s['upstream_index']}:{s['downstream_index']}" for s in self.branch_counter['signals'])
            env['CPS_NATIVE_BRANCH_WINDOWS']=str(int(self.branch_counter['windows']))
            self.record('passive_branch_counter_enabled',**self.branch_counter,no_extra_callback_evaluations=True,no_state_vectors=True)
        self.process=subprocess.Popen(command,cwd=runtime,stdout=self.log,stderr=subprocess.STDOUT,start_new_session=True,env=env)
        self.group=os.getpgid(self.process.pid)
        if self.group!=self.process.pid or os.getsid(self.process.pid)!=self.process.pid:
            self.process.terminate();self.process.wait(timeout=5);raise RuntimeError('Native process group not isolated')
        self.record('process_started',pid=self.process.pid,group=self.group,command=command,template_sha256=manifest['artifact_sha256'])
        self.client=Client(f'opc.tcp://127.0.0.1:{self.port}',timeout=4)
        started=time.monotonic();connected=False
        while time.monotonic()-started<25:
            if self.process.poll() is not None:raise RuntimeError('Native process exited before connect')
            if not owns_listener(self.process.pid,self.port):await asyncio.sleep(.1);continue
            try:await self.client.connect();connected=True;break
            except (OSError,ConnectionError,asyncio.TimeoutError):await asyncio.sleep(.1)
        if not connected or not owns_listener(self.process.pid,self.port):raise RuntimeError('Owned native endpoint not ready')
        if compute_record:
            from .compute_runtime import loaded_libraries
            self.record('native_loaded_compute_libraries',paths=loaded_libraries(self.process.pid,compute_record))
        if ready_marker:
            deadline=time.monotonic()+25
            while ready_marker not in (self.output/'native.log').read_text(errors='replace'):
                if self.process.poll() is not None:raise RuntimeError('Native exited before namespace initialization')
                if time.monotonic()>deadline:raise TimeoutError('Native namespace readiness marker missing')
                await asyncio.sleep(.02)
            self.record('native_namespace_ready',marker=ready_marker)
        objects=self.client.nodes.objects
        self.controls={name:await objects.get_child(['1:OpenModelica.'+name]) for name in ['step','run','terminate','realTimeScalingFactor','enableStopTime']}
        names=list(dict.fromkeys(['time',*self.spec['read_channels'],*[v['node'] for v in self.spec['payload'].values()],self.spec['epoch'],self.spec['commit'],*self.spec['receipt'].values()]))
        self.nodes={}
        self.read_bindings={name:self.registry.read_binding(name) for name in names}
        for name in names:
            canonical=self.read_bindings[name]['canonical']
            try:self.nodes[name]=await objects.get_child(['1:'+canonical])
            except Exception as exc:
                self.record('node_resolution_failed',name=name,error=repr(exc))
                try:
                    descriptions=await objects.get_children_descriptions()
                    self.record('published_namespace_at_failure',nodes=[{'name':d.BrowseName.Name,
                        'namespace':d.BrowseName.NamespaceIndex,'node_id':d.NodeId.to_string()} for d in descriptions])
                except Exception as browse_error:self.record('namespace_diagnostic_failed',error=repr(browse_error))
                raise RuntimeError('Native published node unavailable: '+name) from exc
        await self.controls['run'].write_value(False);await self.controls['realTimeScalingFactor'].write_value(0.)
        await self.controls['enableStopTime'].write_value(True)
        self.snapshot=await self._read();self.clock=NativeStepClock(self.snapshot,scheduled_events=())
        self.commit_bit=bool(self.snapshot[self.spec['commit']]);self.epoch=int(self.snapshot[self.spec['receipt']['epoch']])
        self.record('initialized',snapshot=self.snapshot,node_ids={name:node.nodeid.to_string() for name,node in self.nodes.items()})
        self.record('canonical_read_bindings',bindings=self.read_bindings)
        return self

    async def _read(self):
        values=await self.client.read_values(list(self.nodes.values()))
        row=dict(zip(self.nodes,values))
        for name,binding in self.read_bindings.items():
            if binding['negated']:row[name]=(not row[name]) if binding['type']=='Boolean' else -row[name]
        if not all(isinstance(v,(int,float,bool)) and math.isfinite(v) for v in row.values()):raise ValueError('Nonfinite or untyped native snapshot')
        return row

    async def read(self,channels=None):
        self.snapshot=await self._read();self._observe()
        names=self.spec['read_channels'] if channels is None else channels
        if not set(names)<=set(self.spec['read_channels']):raise PermissionError('Observation channel not admitted')
        return {name:self.snapshot[name] for name in names}

    def _observe(self):
        receipt=self.spec['receipt'];epoch=self.snapshot[receipt['epoch']]
        if isinstance(epoch,bool) or epoch<0 or epoch>2**53-1 or epoch!=math.floor(epoch):raise ValueError('Invalid consumed epoch from model')
        for transaction in self.transactions.values():
            if epoch==transaction['epoch']:
                observed={'epoch':epoch,'consumed_at_s':self.snapshot[receipt['time']],
                    'observed_at_s':self.snapshot['time'],'payload':{name:self.snapshot[receipt[name]] for name in self.spec['payload']}}
                if transaction['status']=='consumed':
                    previous=transaction['receipt']
                    if previous['consumed_at_s']!=observed['consumed_at_s'] or previous['payload']!=observed['payload']:
                        raise RuntimeError('Consumed transaction receipt changed at the same model epoch')
                else:
                    transaction.update(status='consumed',receipt=observed,payload_matches=observed['payload']==transaction['payload'])
                    transaction['first_receipt_observation_s']=self.snapshot['time']
                    self.record('model_receipt_observed',transaction_id=transaction['id'],receipt=observed)
                if not transaction['payload_matches']:raise RuntimeError('Consumed model payload differs from staged transaction')
        self.epoch=max(self.epoch,int(epoch))

    async def prepare(self,transaction_id,values,permissions=None):
        if not isinstance(transaction_id,str) or not transaction_id or len(transaction_id)>128:raise ValueError('Bounded nonempty transaction ID required')
        payload=self.registry.validate(values,self.payload_permissions if permissions is None else permissions)
        if transaction_id in self.transactions:
            transaction=self.transactions[transaction_id]
            if transaction['payload']!=payload:raise ValueError('Transaction ID payload conflict')
            self.record('retry_cached',transaction_id=transaction_id,status=transaction['status'])
            return deepcopy(transaction)
        await self.read()
        if any(t['status']!='consumed' for t in self.transactions.values()):raise RuntimeError('An earlier native transaction remains pending')
        epoch=self.epoch+1
        if epoch>2**53-1:raise ValueError('Exact Real64 transaction epoch exhausted')
        transaction={'id':transaction_id,'epoch':epoch,'payload':payload,'status':'prepared',
            'prepared_at_s':self.snapshot['time'],'commit_bit':not self.commit_bit}
        self.transactions[transaction_id]=transaction
        tags=[self.spec['payload'][name]['node'] for name in payload]+[self.spec['epoch']]
        data=list(payload.values())+[float(epoch)]
        self.record('prepare_write',transaction_id=transaction_id,epoch=epoch,tags=tags,values=data)
        try:await self.client.write_values([self.nodes[n] for n in tags],data);self.writes+=len(tags)
        except BaseException:transaction['status']='uncertain';raise
        self.snapshot=await self._read();self._observe()
        self.record('prepared',transaction_id=transaction_id,snapshot=self.snapshot)
        return deepcopy(transaction)

    async def commit(self,transaction_id):
        transaction=self.transactions[transaction_id]
        if transaction['status'] in ('committed','consumed','uncertain'):return deepcopy(transaction)
        bit=transaction['commit_bit'];self.commit_bit=bit
        self.record('commit_write',transaction_id=transaction_id,bit=bit,time_s=self.snapshot['time'])
        try:await self.nodes[self.spec['commit']].write_value(bit);self.writes+=1
        except BaseException:transaction['status']='uncertain';raise
        transaction['status']='committed';return deepcopy(transaction)

    async def stage(self,transaction_id,values,permissions=None):
        await self.prepare(transaction_id,values,permissions)
        return await self.commit(transaction_id)

    async def _step(self,target,phase):
        started=time.monotonic();self.record('native_step_requested',target_s=target,phase=phase,from_time_s=self.snapshot['time'])
        self.unresolved_step_request=True
        await self.controls['step'].write_value(True);deadline=time.monotonic()+self.request_timeout
        while await self.controls['step'].read_value():
            if self.process.poll() is not None:raise RuntimeError('Native process exited while stepping')
            if time.monotonic()>deadline:raise TimeoutError('Native step receipt timeout')
            await asyncio.sleep(.002)
        row=await self._read();self.native_requests+=1
        self.raw.write(json.dumps({'sequence':self.native_requests,'target_s':target,'phase':phase,**row},allow_nan=False)+'\n')
        self.record('native_step_published',sequence=self.native_requests,target_s=target,time_s=row['time'],wall_duration_s=time.monotonic()-started)
        self.unresolved_step_request=False
        self.snapshot=row;self._observe();return row

    async def advance_to(self,target):
        self.snapshot=await self.clock.advance_to(target,self._step)
        self._observe();self.record('epoch_delivered',target_s=target,snapshot=self.snapshot)
        return deepcopy(self.snapshot)

    def receipt(self,transaction_id):return deepcopy(self.transactions[transaction_id])

    async def close(self,graceful=True):
        if self.closed:return
        self.closed=True
        if self.process is not None and self.process.poll() is None:
            if graceful and not self.unresolved_step_request and self.client is not None and hasattr(self,'controls') and all(t['status']=='consumed' for t in self.transactions.values()):
                try:
                    await self.controls['terminate'].write_value(True);await self.controls['step'].write_value(True)
                    await asyncio.to_thread(self.process.wait,timeout=8)
                except BaseException:pass
            if self.process.poll() is None:
                os.killpg(self.group,signal.SIGTERM)
                try:await asyncio.to_thread(self.process.wait,timeout=5)
                except subprocess.TimeoutExpired:os.killpg(self.group,signal.SIGKILL);await asyncio.to_thread(self.process.wait,timeout=5)
        if self.client is not None:
            try:await asyncio.wait_for(self.client.disconnect(),4)
            except BaseException:pass
        if self.process is not None and hasattr(self,'audit'):
            self.record('process_closed',exit_code=self.process.returncode,final_observed_time_s=self.snapshot.get('time'),
                unresolved_step_request=self.unresolved_step_request,graceful_requested=graceful)
        for name in ['audit','raw','log']:
            stream=getattr(self,name,None)
            if stream:stream.close()
