"""Actual native robot cell with a persistent OpenModelica process owner."""
import json
from sim.plantwide.robot_coupling import CoupledTendingCell
from .bridge import ProcessBridge


class FactoryTendingCell(CoupledTendingCell):
    def __init__(self,*args,**kwargs):
        try:super().__init__(*args,**kwargs)
        except BaseException:
            if hasattr(self,'plant'):self.plant.close()
            raise

    def prepare_process(self,config,output):
        bridge=ProcessBridge(config,output)
        return bridge,bridge.prefix

    def save_process(self,plant,output):plant.save(output)

    def bind(self,node):
        super().bind(node)
        from std_srvs.srv import Trigger
        def repair(request,response):
            permitted=self.coupling.get('recover_infeed',False) and self.fault=='infeed_stopped' and not self.ever_held
            response.success=bool(permitted)
            if permitted:
                self.fault='none'
                self.events.append({'event':'operator_infeed_repair','global_time_s':self.global_time(),
                    'job_id':self.current_job['id'],'position_unchanged':True})
                response.message='Infeed drive restored; existing actor and custody retained'
            else:response.message='Repair preconditions not met'
            return response
        self.repair_service=node.create_service(Trigger,'/cps_cell/repair_infeed',repair)

    def save(self):
        super().save()
        path=self.output/'integrated_result.json';result=json.loads(path.read_text())
        result['backend']='OpenModelica FactoryNetwork via persistent WSL FMU owner + native ROS2/Isaac'
        result['model_limit']='FMU hydraulic/thermal/phase circuits and finite CIP film proxy; actual rigid packaged payload handling. Event-service prefix remains separate. No slosh or cleaning certification.'
        path.write_text(json.dumps(result,indent=2))

    def close(self,node):
        try:
            if hasattr(self,'repair_service'):node.destroy_service(self.repair_service)
            super().close(node)
        finally:self.plant.close()
