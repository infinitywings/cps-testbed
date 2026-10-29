"""Inspect retained generated sparsity graphs; never infer numerical rank from them."""
import argparse
import hashlib
import itertools
import json
from pathlib import Path
import re
import struct


def digest(data):return hashlib.sha256(data).hexdigest()


def matching_rank(adjacency):
    row_match={}
    def augment(column,seen):
        for row in adjacency[column]:
            if row in seen:continue
            seen.add(row)
            if row not in row_match or augment(row_match[row],seen):
                row_match[row]=column;return True
        return False
    return sum(augment(c,set()) for c in range(len(adjacency)))


def graph(pointers,rows,n):
    if len(pointers)!=n+1 or pointers[0]!=0 or pointers[-1]!=len(rows) or any(a>b for a,b in zip(pointers,pointers[1:])) or any(r>=n or r<0 for r in rows):
        raise ValueError('Invalid generated CSC structure')
    return [set(rows[pointers[c]:pointers[c+1]]) for c in range(n)]


def main():
    p=argparse.ArgumentParser();p.add_argument('--ode',type=Path,required=True);p.add_argument('--dae',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    (a.output/'executed_reader.py').write_bytes(Path(__file__).read_bytes())
    oc=next(a.ode.glob('*_12jac.c'));db=next(a.dae.glob('*_16dae.c'));binary=next(a.ode.glob('*_JacA.bin'))
    raw={str(f):f.read_bytes() for f in [oc,db,binary]};osource=raw[str(oc)].decode();dsource=raw[str(db)].decode()
    section=osource[re.search(r'int \w+_initialAnalyticJacobianA\(',osource).start():]
    n,nz,colors=map(int,re.search(r'allocSparsePattern\((\d+),\s*(\d+),\s*(\d+)\)',section).groups())
    pointer=list(struct.unpack_from('<'+str(n+1)+'I',raw[str(binary)]));rows=list(struct.unpack_from('<'+str(nz)+'I',raw[str(binary)],4*(n+1)))
    oa=graph(pointer,rows,n);oi=[r|{i} for i,r in enumerate(oa)]
    dn,dnz,dcolors=map(int,re.search(r'daeModeData->sparsePattern = allocSparsePattern\((\d+),\s*(\d+),\s*(\d+)\)',dsource).groups())
    def array(name):
        body=re.search(r'const int '+name+r'\[[^]]+\]\s*=\s*\{([^}]+)\}',dsource).group(1)
        return list(map(int,re.findall(r'\d+',body)))
    dp=list(itertools.accumulate(array('colPtrIndex')));dr=array('rowIndex')
    if len(dr)!=dnz:raise ValueError('DAE generated array length mismatch')
    da=graph(dp,dr,dn);orank=matching_rank(oa);irank=matching_rank(oi);drank=matching_rank(da)
    crosscheck=None
    try:
        from scipy.sparse import csc_matrix
        from scipy.sparse.csgraph import structural_rank
        crosscheck=int(structural_rank(csc_matrix(([1]*len(dr),dr,dp),shape=(dn,dn))))
        if crosscheck!=drank:raise ValueError('Independent structural-rank methods disagree')
    except ImportError:pass
    report={'scope':'generated sparsity and structural matching only; not numerical rank, conditioning or physical admission',
        'ode':{'dimension':n,'nonzeros':nz,'colors':colors,'availability':re.search(r'availability = (\w+)',section)[1],
            'rhs_pattern_matching_rank':orank,'pattern_plus_identity_matching_rank':irank},
        'dae':{'dimension':dn,'nonzeros':dnz,'colors':dcolors,'pattern_matching_rank':drank,
            'scipy_structural_rank_crosscheck':crosscheck},
        'interpretation':'ODE RHS rank deficiency can be normal for integrals. DAE sparsity is present; a full structural matching would not prove a nonsingular numeric Jacobian at the initial operating point. No missing-equation or compiler-bug conclusion follows.',
        'source_sha256':{f:digest(data) for f,data in raw.items()},
        'source_bytes_unchanged':all(Path(f).read_bytes()==data for f,data in raw.items()),
        'whole_testbed_qualified':False}
    (a.output/'readback.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))


if __name__=='__main__':main()
