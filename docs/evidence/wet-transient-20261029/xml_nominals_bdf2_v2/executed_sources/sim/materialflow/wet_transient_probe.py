"""Short diagnostic window, never a substitute for the full20s source admission."""
import csv
import json

from sim.processnet.cvode_diagnostics import after_successful_return
from sim.materialflow.wet_source_owner import FIELDS


def run(owner,out):
    model=owner.model;original=model.solver.step;successes=0
    with (out/'successful_solver_returns.jsonl').open('x',buffering=1) as log:
        def observed_step(start,stop):
            nonlocal successes
            result=original(start,stop)  # Exception means NO local-error query.
            record=after_successful_return(model,result[2]);successes+=1
            log.write(json.dumps(record,allow_nan=False)+'\n')
            return result
        model.solver.step=observed_step
        try:
            with (out/'transient_prefix.csv').open('x',newline='',buffering=1) as stream:
                writer=csv.DictWriter(stream,fieldnames=['time',*FIELDS])
                writer.writeheader();writer.writerow(owner.read())
                steps=[(.1,(tick+1)*.1) for tick in range(20)]
                for dt,target in steps:
                    owner.step()  # Exact original constant-dt startup call path.
                    if abs(model.time-target)>1e-9:raise RuntimeError('Diagnostic output clock differs')
                    writer.writerow(owner.read())
                    (out/'progress.json').write_text(json.dumps({'diagnostic_time_s':model.time,
                        'successful_solver_returns':successes})+'\n')
                for i in range(1,51):
                    target=2+i/1000
                    model.step(target-model.time)
                    if abs(model.time-target)>1e-9:raise RuntimeError('Diagnostic output clock differs')
                    writer.writerow(owner.read())
                    (out/'progress.json').write_text(json.dumps({'diagnostic_time_s':model.time,
                        'successful_solver_returns':successes})+'\n')
            return {'diagnostic_completed':True,'diagnostic_end_s':model.time,
                    'successful_solver_returns':successes,'physical_endpoints':None}
        finally:model.solver.step=original
