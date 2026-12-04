"""Run each stage once, in order, with an immutable forecast commit between freeze and grade."""
import sys
from common import *
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    assert os.environ.get(name)=='1',name
stage=sys.argv[1]
if list(OUT.glob('*-meter.json')):
    assert all(read(p)['state']=='COMPLETE' for p in OUT.glob('*-meter.json'))
if stage=='fixture':
    from selection import fixture
    measure(stage,fixture)
elif stage=='freeze':
    assert read(OUT/'fixture-meter.json')['state']=='COMPLETE'
    from estimate import forecast
    measure(stage,forecast)
elif stage=='grade':
    import subprocess
    assert read(OUT/'freeze-meter.json')['state']=='COMPLETE'
    head=os.environ['FORECAST_COMMIT']
    root=Path(subprocess.check_output(['git','rev-parse','--show-toplevel'],text=True).strip())
    for name in ('FORECAST_FREEZE.json','fixture.json.gz','probabilities.json.gz','ordered-lists.json.gz','fit.json.gz'):
        path=OUT/name
        assert subprocess.check_output(['git','show',head+':'+str(path.relative_to(root))])==path.read_bytes()
    from grade import grade
    measure(stage,grade)
else:
    raise ValueError(stage)

