"""Check both polarities and five modes with independent integer dot products."""
from concurrent.futures import ThreadPoolExecutor
import re
import subprocess
from generate import ROOT, BUILD, MODES, SIDES, generate
from stimulus import prepare
from feedback import make_fixture


def run_case(job):
    side, mode = job
    _, top, src, _ = generate(side, mode)

    def run(bench, define, arg):
        work = BUILD/bench/top
        work.mkdir(parents=True, exist_ok=True)
        cmd = ['verilator', '--binary', '--timing', '--Wno-fatal', '-j', '3',
               '--top-module', bench, f'+define+{define}={top}', *src, ROOT/f'tb/{bench}.sv']
        log = work/'compile.log'
        with log.open('w') as f:
            rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=work).returncode
        if rc:
            raise RuntimeError(f'Verilator failed. See {log}')
        return subprocess.check_output([work/'obj_dir'/f'V{bench}', arg], cwd=work, text=True)

    order = 'msb' if mode == 'horner' else 'lsb'
    text = run('rtl_edges', 'DUT_TOP', f'+STIMULUS={BUILD}/{order}.txt')
    summary = re.search(r'^PASS RTL_EDGES (.+)$', text, re.M)[1]
    counts = dict(re.findall(r'(\w+)=(\d+)', summary))
    assert 'outputs' in counts and all(expected[order][k]==int(v) for k,v in counts.items())
    print('PASS', side, mode, summary, flush=True)
    if mode == 'lsb_split':
        text = run('chain_tb', 'CHAIN_DUT', f'+FIXTURE={BUILD}/chain')
        assert 'checked=140 accepted=142 feedback=96' in text and 'reset_drops=2' in text
        print(side, 'synthetic', re.search('^PASS CHAIN .+$', text, re.M)[0], flush=True)


if __name__ == '__main__':
    (BUILD/'chain').mkdir(parents=True, exist_ok=True)
    make_fixture(BUILD/'chain')
    expected = {order: prepare(BUILD/f'{order}.txt', reverse=(order=='msb'))
                for order in ('lsb', 'msb')}
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run_case, [(s, m) for s in SIDES for m in MODES]))
