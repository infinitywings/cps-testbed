"""Independent forward/inverse property-grid audit; no dynamic pump qualification."""
import argparse
import csv
import hashlib
import json
from pathlib import Path


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    source=Path(__file__).read_bytes();(a.output/'executed_reader.py').write_bytes(source)
    m=json.loads((a.build/'manifest.json').read_text());data=a.build/m['artifact'];digest=sha(data)
    checks={'native_build':m['passed'] and m['model']=='CPSWetPump.EOSReference',
            'artifact_matches':digest==m['artifact_sha256'],
            'sources_match':all(sha(a.build/n)==h for n,h in m['extra_source_sha256'].items())}
    maxima=[0.,0.,0.];temperatures=[293.15,303.15,313.15,328.15,333.15,338.15];pressures=[97000,100000,108000,150000]
    rows=0
    with data.open(newline='') as f:
        for rows,row in enumerate(csv.DictReader(f),1):
            for i,T in enumerate(temperatures,1):
                for j,P in enumerate(pressures,1):
                    values=[abs(float(row[f'reconstructedT[{i},{j}]'])-T),
                            abs(float(row[f'reconstructedP[{i},{j}]'])-P),
                            abs(float(row[f'reconstructedU[{i},{j}]'])-float(row[f'originalU[{i},{j}]']))]
                    maxima=[max(x,y) for x,y in zip(maxima,values)]
    checks['preregistered_inverse_errors']=all(x<=lim for x,lim in zip(maxima,[1e-8,.01,1e-4]))
    checks['grid_present']=rows>0
    checks['source_unchanged']=digest==sha(data) and source==Path(__file__).read_bytes()
    result={'passed':all(checks.values()),'checks':checks,'maximum_inverse_errors_K_Pa_J_kg':maxima,
            'unique_property_points':24,'logging_rows_not_replicates':rows,
            'scope':'Forward/inverse identity for declared linear-water medium, not empirical water validation or dynamic/whole-factory qualification',
            'dynamic_pump_qualified':False,'whole_testbed_qualified':False,'native_artifact_sha256':digest,
            'reader_sha256':hashlib.sha256(source).hexdigest()}
    (a.output/'readback.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
    raise SystemExit(0 if result['passed'] else 1)


if __name__=='__main__':main()
