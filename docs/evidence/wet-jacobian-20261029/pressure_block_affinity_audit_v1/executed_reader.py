"""Algebraic audit of the printed filter/check derivative block with fixed primals.

The manually declared coefficient reduction is not a numeric operating-point rank
test or a proof that the full physical system is regular.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sympy as s


def main():
    p=argparse.ArgumentParser();p.add_argument('log',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    raw=a.log.read_bytes();lines=raw.decode().splitlines();marker=next(i for i,line in enumerate(lines) if '[symjacdump] Following (torn)' in line)
    end=next(i for i in range(marker+1,len(lines)) if lines[i].startswith('record SimulationResult'))
    block='\n'.join(lines[marker:end])+'\n'
    required=['source.filter.port_a.p.$pDERA.dummyVarA','source.pump.dischargeCheck.port_a.p.$pDERA.dummyVarA',
        'Residual Equations:','InnerEquations:','source.filter.m_flow.$pDERA.dummyVarA']
    if not all(x in block for x in required):raise ValueError('Expected exact compiler block not found')
    pf,pc=s.symbols('p_filter_seed p_check_seed')
    af,bf,cf,ac,bc,cc=s.symbols('filter_dp_coefficient filter_density_coefficient filter_h_coefficient check_dp_coefficient check_density_coefficient check_h_coefficient')
    header,pump,h,curve,drho,q=s.symbols('header_p_seed pump_p_seed h_seed curve_seed inlet_rho_seed primal_flow')
    rho,resistance=s.symbols('primal_density internal_resistance',positive=True)
    qfilter=af*(pf-header)+bf*pf+cf*h
    qcheck=ac*(pc-pf)+bc*pc+cc*h
    vhead=(curve-pc+pump)/resistance
    vmass=(qcheck*rho-q*drho)/rho**2
    residual=s.Matrix([qfilter-qcheck,vhead-vmass]);jac=residual.jacobian([pf,pc])
    affine=all(s.simplify(s.diff(expr,v))==0 for expr in jac for v in [pf,pc])
    a.output.mkdir(parents=True,exist_ok=False);(a.output/'printed_block.txt').write_text(block)
    (a.output/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    result={'scope':'manually mapped printed derivative block, fixed primal coefficients; not a full-system or numeric-rank proof',
        'log_sha256':hashlib.sha256(raw).hexdigest(),'block_start_line':marker+1,'block_end_line':end,
        'mapping':'qfilter and qcheck combine regRoot/regularized check and density derivative coefficients from the printed inner equations. Primals, outside-component seeds and coefficient function values are held fixed.',
        'residuals':[str(x) for x in residual],'coefficient_matrix':str(jac),
        'affine_in_two_pressure_derivatives':bool(affine),'symbolic_determinant':str(s.factor(jac.det())),
        'operating_point_determinant_evaluated':False,'physical_singularity_established':False,
        'source_bytes_unchanged':a.log.read_bytes()==raw,'whole_testbed_qualified':False}
    (a.output/'readback.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
