"""Emit a matched digital top, Wallace tree and source list."""
import argparse
from pathlib import Path
from heap import tree

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build'
MODES = dict(lsb_full=0, lsb_split=1, horner=2, classic=3, carryin_shared=6)
SIDES = ('folded', 'first')
SHAPES = ((32, 8), (64, 8), (128, 8), (128, 4), (128, 12))


def generate(side, family, n=128, b=8):
    if side not in SIDES or family not in MODES or (n, b) not in SHAPES:
        raise ValueError('Unsupported mapping, accumulator or shape')
    w = 8
    first = int(side == 'first')
    name = top = f'{side}_{family}_{n}x{w}a{b}_wallace'
    root = BUILD / 'generated' / name
    root.mkdir(parents=True, exist_ok=True)
    source, info = tree('study_tree', n, w, first, 'wallace')
    (root / 'tree.sv').write_text(source)
    wrapper = f"""module {top}(
 input clk,rst_n,in_valid,output in_ready,input [{n*w-1}:0] pp_u,pp_v,
 input [{(b-1).bit_length()-1}:0] bit_index,input first_dot,last_dot,seed_valid,
 input [63:0] seed_data,output out_valid,input out_ready,output [63:0] pair_o);
 study_top #(.N({n}),.W({w}),.B({b}),.FIRST_USE({first}),.MODE({MODES[family]}),
             .ZERO_PLANE(0))
   reducer(clk,rst_n,in_valid,in_ready,pp_u,pp_v,bit_index,first_dot,last_dot,
           seed_valid,seed_data,out_valid,out_ready,pair_o,1'b0);
endmodule
"""
    (root / 'top.sv').write_text(wrapper)
    sources = [root/'top.sv', ROOT/'rtl/reducer.sv', ROOT/'rtl/plane_accumulator.sv',
               root/'tree.sv', ROOT/'rtl/fifo.v']
    (root / 'files.f').write_text(''.join(f'{p.relative_to(ROOT)}\n' for p in sources))
    return name, top, sources, info


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--side', choices=SIDES, default='folded')
    parser.add_argument('--family', choices=MODES, default='lsb_split')
    parser.add_argument('--rows', type=int, default=128)
    parser.add_argument('--bits', type=int, default=8)
    args = parser.parse_args()
    name, top, sources, _ = generate(args.side, args.family, args.rows, args.bits)
    print(f'Top {top}\nSource list {sources[0].parent.relative_to(ROOT)}/files.f')
