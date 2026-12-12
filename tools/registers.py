"""Check the 2B flip-flop saving with a technology-independent Yosys flow."""
import json
import subprocess
from generate import BUILD, ROOT, SHAPES, SIDES, generate


def count(side, family, n, b):
    name, top, sources, _ = generate(side, family, n, b)
    files = ' '.join(str(f.relative_to(ROOT)) for f in sources)
    net = BUILD/'registers'/f'{name}.json'
    net.parent.mkdir(parents=True, exist_ok=True)
    script = (f'read_verilog -sv {files}; hierarchy -check -top {top}; '
              'proc; flatten; opt; memory_map; opt; check -assert; '
              f'tee -q -o {net.relative_to(ROOT)} stat -width -json')
    with net.with_suffix('.log').open('w') as log:
        subprocess.run(['yosys', '-Q', '-T', '-p', script], cwd=ROOT, check=True,
                       stdout=log, stderr=subprocess.STDOUT)
    cells = json.loads(net.read_text())['design']['num_cells_by_type']
    bits = sum(int(kind.rsplit('_', 1)[1]) * n_cells
               for kind, n_cells in cells.items() if 'dff' in kind)
    assert bits > 0
    return bits


if __name__ == '__main__':
    for side in SIDES:
        for n,b in SHAPES:
            full, split, shared = (count(side, m, n, b)
                                   for m in ('lsb_full', 'lsb_split', 'carryin_shared'))
            assert full-split == 2*b and split == shared, (side, n, b, full, split, shared)
            print(f'PASS {side} N={n} B={b} LSB-Full={full} Split-Seed={split} '
                  f'Shared carry-in={shared} saved={full-split}', flush=True)
