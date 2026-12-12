"""Cross-check the Folded example in Figs. 2 and 3 against the RTL."""
import json
import subprocess
from generate import ROOT, BUILD, generate
from examples import walk
from stimulus import EXAMPLE_A, EXAMPLE_W, EXAMPLE_S

run = BUILD/'trace'
run.mkdir(exist_ok=True, parents=True)
_, _, sources, _ = generate('folded', 'lsb_split')
rows = [r for r in walk('N128_W8_A8',128,8,8,EXAMPLE_S,EXAMPLE_W,EXAMPLE_A) if r['side']=='Folded']
with (run/'rows.hex').open('w') as f:
    for r in rows:
        values=[int(t,16) for t in r['nand_first_rows'].split()]+[255]*int(r['remaining_rows'])
        assert len(values)==128
        pp=sum(((v>>j)&1)<<(128*j+i) for i,v in enumerate(values) for j in range(8))
        print(f'{pp:0256x}',file=f)
sources = [*sources[1:], ROOT/'tb/trace_tb.sv']
with (run/'compile.log').open('w') as f:
    subprocess.run(['verilator','--binary','--timing','--trace','--trace-depth','5','--top-module','trace_tb','-j','4','-Wno-fatal',*sources],cwd=run,check=True,stdout=f,stderr=subprocess.STDOUT)
lines=subprocess.check_output(['obj_dir/Vtrace_tb'],text=True,cwd=run)
print('edge seed_valid plane push pop fifo seed snapshot residue low valid full')
print('\n'.join(line for line in lines.splitlines() if line.startswith('EDGE ')))
keys='edge seed_valid plane push pop_before fifo_before seed_after snapshot_after residue_after low_after valid_after full_after'.split()
edges=[dict(zip(keys,[int(x,16 if j in (5,6,7,9,11) else 10) for j,x in enumerate(l.split()[1:])])) for l in lines.splitlines() if l.startswith('EDGE ')]
assert len(edges)==19
for key,times in [('push',[9,17]),('pop_before',[10,18]),('seed_valid',[0,1]),('valid_after',[9,17])]:
    assert [r['edge'] for r in edges if r[key]]==times,key
assert edges[10]['fifo_before']==0x800000cd and edges[18]['fifo_before']==0x12345601-48
assert all(r['full_after']==0x800001fc for r in edges[1:9]) and edges[9]['full_after']==0x12345700
assert all(r['full_after']>>8==r['snapshot_after'] for r in edges[1:])
assert all(r['snapshot_after']==0x800001 for r in edges[1:9]) and edges[9]['snapshot_after']==0x123457
for b,r in enumerate(rows):
    e=edges[b+1]
    assert e['residue_after']==int(r['next_residue']) and e['low_after']>>(7-b)==int(r['low_collected'])
(run/'edges.json').write_text(json.dumps(edges,indent=2)+'\n')
print('PASS E9 FIFO write, E10 output 0x800000CD, E18 second output')
