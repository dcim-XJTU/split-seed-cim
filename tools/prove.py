"""Instrument RTL in build/ and prove the arithmetic, lane and FIFO properties."""
from concurrent.futures import ThreadPoolExecutor
import subprocess
import shlex
import json
from generate import BUILD, ROOT

HERE = ROOT/'formal'
WORK = OUT = BUILD/'formal'
STUDY = ROOT


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def log(command, name, cwd=ROOT, marker=None):
    path = OUT / (name + '.log')
    with path.open('w') as stream:
        print(shlex.join(map(str, command)), file=stream, flush=True)
        subprocess.run(command, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT, check=True)
    result = path.read_text()
    if marker and marker not in result:
        raise RuntimeError(f'{path}: missing {marker!r}')
    return result


def yosys(name, script, marker=None):
    return log(['yosys', '-Q', '-T', '-p', script], name, marker=marker)


def read_verilog(paths, formal=False):
    return 'read_verilog -sv ' + ('-formal ' if formal else '') + ' '.join(f'"{p}"' for p in paths)


def add_ports(text, old, new, before_end):
    if text.count(old) != 1 or not text.rstrip().endswith('endmodule'):
        raise ValueError('Cannot bind observations to the exact archived ports')
    text = text.replace(old, new, 1).rstrip()
    return text.removesuffix('endmodule') + before_end + '\nendmodule\n'


def accumulator_observations():
    source = (STUDY/'rtl/plane_accumulator.sv').read_text()
    declarations = '''
    output [31:0] seed_obs, dot_seed_obs,
    output [14:0] residue_obs, output [7:0] low_obs,
    output [31:0] classic_obs'''
    old = '    output [31:0] result\n);'
    source = add_ports(source, old, old.replace('result\n','result,\n'+declarations+'\n'),
                       '    assign seed_obs = seed;')
    tags = {
        '        reg [31:0] acc, dot;': '''
        assign classic_obs = acc;
        assign {dot_seed_obs,residue_obs,low_obs} = 0;''',
        '        reg [SEED_W-1:0] dot_seed;': '''
        assign classic_obs = 0;
        assign residue_obs = carry;
        assign low_obs = low;
        assign dot_seed_obs = MODE == 1 ? {dot_seed,8'b0} : dot_seed;''',
    }
    for tag, lines in tags.items():
        assert source.count(tag) == 1
        source = source.replace(tag, tag+'\n'+lines)
    path = WORK/'accumulator_observed.sv'
    path.write_text(source)
    return path


def check_arithmetic():
    source = accumulator_observations()
    def check(job):
        side, phase = job
        prepare = (f'; chparam -set FIRST_USE {side} arith_step;'
                   ' prep -top arith_step -flatten; async2sync; chformal -lower; opt;')
        yosys(f'arith_{side}_{phase}', read_verilog([source,HERE/'arith_step.sv'], True)+prepare+
              f' sat -verify -seq 2 -set phase {phase} -prove-skip 1 -prove-asserts -show-inputs -timeout 45',
              'SAT proof finished - no model found: SUCCESS!')
    jobs = [(side,phase) for side in range(2) for phase in range(8)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(check,jobs))
    return dict(polarities=2, phases=8, symbolic_transitions=len(jobs))


def check_protocol():
    top_text = (STUDY/'rtl/reducer.sv').read_text()
    lane_text,top_text = top_text.split('\nmodule study_top',1)
    top_text = 'module study_top'+top_text
    old = '    output [31:0] result\n);'
    lane_text = add_ports(lane_text,old,'''    output [31:0] result,
    output tree_valid_obs, output [2:0] phase_obs, output first_obs,last_obs,
    output [14:0] tree_data_obs
);''','''
    assign tree_valid_obs = tree_valid;
    assign phase_obs = saved_phase;
    assign first_obs = saved_first;
    assign last_obs = saved_last;
    assign tree_data_obs = sum;
''')
    lane_path=WORK/'lane_observed.sv'
    lane_path.write_text(lane_text)
    lane_inputs=[lane_path,STUDY/'rtl/plane_accumulator.sv',HERE/'lane_contract.sv']
    yosys('lane_induction',read_verilog(lane_inputs,True)+
          '; prep -top lane_contract -flatten; async2sync; chformal -lower; opt; '
          'sat -tempinduct -seq 2 -maxsteps 8 -set-assumes -prove-asserts -verify -timeout 25',
          'Induction step proven: SUCCESS!')
    old = '    input zero_plane\n);'
    new = '''    input zero_plane,
    output [1:0] reserved_obs, fifo_n,
    output push, uvalid, vvalid,
    output [63:0] data0, data1,
    output rp, wp
);'''
    top_text = add_ports(top_text, old, new, '''
    assign reserved_obs = reserved;
    assign push = uv;
    assign uvalid = uv;
    assign vvalid = vv;
''')
    old = 'out_valid,out_ready,pair_o);'
    assert top_text.count(old) == 1
    top_text = top_text.replace(old,'out_valid,out_ready,pair_o,fifo_n,data0,data1,rp,wp);')
    fifo = (ROOT/'rtl/fifo.v').read_text()
    fifo = add_ports(fifo, 'output [W-1:0] dout);', '''output [W-1:0] dout,
        output [1:0] fifo_n, output [W-1:0] data0, data1, output read_ptr, write_ptr);''', '''
    assign fifo_n=n;
    assign data0=data[0];
    assign data1=data[1];
    assign read_ptr=rp;
    assign write_ptr=wp;
''')
    path = WORK/'protocol_observed.sv'
    path.write_text(top_text+fifo)
    prepare = (read_verilog([path,HERE/'protocol.sv'],True)+
               '; prep -top protocol -flatten; async2sync; memory_map; chformal -lower; opt;')
    yosys('protocol_induction', prepare+
          ' sat -tempinduct -seq 2 -maxsteps 12 -set-assumes -prove-asserts -verify -timeout 25 -show-inputs',
          'Induction step proven: SUCCESS!')
    return dict(status='PASS', proofs=['lane valid and metadata alignment with abstract tree data',
                                      'actual reservation and FIFO with aligned lane payload abstraction'])


if __name__ == '__main__':
    WORK.mkdir(parents=True, exist_ok=True)
    a = check_arithmetic()
    p = check_protocol()
    write_json(OUT/'arithmetic.json', a)
    write_json(OUT/'protocol.json', p)
    print('PASS', a, p)
