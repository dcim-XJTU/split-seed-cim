"""Generate matched signed-byte trees with layered Wallace and Dadda schedules."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Bit:
    node: str
    invert: bool = False
    depth: int = 0

    def value(self):
        return ('~' if self.invert else '') + self.node


def tree(name, n, w, first_use, schedule, carry_form='archive', nodes=None, bias_in_tree=True):
    width = w + (n-1).bit_length()
    cols = [[] for _ in range(width)]
    for row in range(n):
        for col in range(w):
            cols[col].append(Bit(f'rows_i[{row*w+col}]', (col == w-1) ^ first_use))
    bias = (-n * (1 << (w-1))) % (1 << width) if bias_in_tree else 0
    for col in range(width):
        if bias >> col & 1:
            cols[col].append(Bit("1'b1"))
    lines = [
        f'module {name}(input clk, rst_n, in_valid, input [{n*w-1}:0] rows_i,',
        f' input sign_cycle, output reg out_valid, output reg signed [{width-1}:0] sum_o);',
        'always @(posedge clk or negedge rst_n) if (!rst_n) out_valid<=0; else out_valid<=in_valid;',
    ]
    targets = [2]
    while targets[-1] < max(map(len, cols)):
        targets.append(targets[-1]*3//2)
    heights = [max(map(len, cols))]
    full = half = complements = mixed = all_inverted = 0
    while max(map(len, cols)) > 2:
        target = None if schedule == 'wallace' else targets[-1-len(heights)]
        nxt = [[] for _ in cols]
        for index, col in enumerate(cols):
            remaining = sorted(col, key=lambda bit: bit.depth) if schedule == 'arrival' else col[:]
            while (len(remaining) >= 3 if target is None else len(remaining) + len(nxt[index]) > target):
                excess = 2 if target is None else len(remaining) + len(nxt[index]) - target
                size = 2 if excess == 1 else 3
                assert len(remaining) >= size, (schedule, target, index, remaining)
                group, remaining = remaining[:size], remaining[size:]
                flags = sum(bit.invert for bit in group)
                complements += flags
                mixed += 0 < flags < size
                all_inverted += flags == size
                names = [bit.node for bit in group]
                terms = [bit.value() for bit in group]
                parity = '^'.join(names)
                if flags % 2:
                    parity = f'~({parity})'
                if size == 2:
                    tag = f'h{half}'
                    half += 1
                    a, b = terms
                    carry = f'({a})&({b})'
                else:
                    tag = f'f{full}'
                    full += 1
                    a, b, c = terms
                    if flags == 3:
                        a, b, c = names
                        carry = f'~(({a}&{b})|(({a}|{b})&{c}))'
                    elif carry_form == 'majority' or (carry_form == 'archive' and first_use and any(
                            bit.node.startswith('rows_i') for bit in group)):
                        carry = f'(({a})&({b}))|((({a})|({b}))&({c}))'
                    else:
                        carry = f'(({a})&({b}))|((({a})^({b}))&({c}))'
                lines.append(f'wire {tag}s; assign {tag}s={parity};')
                if nodes is not None:
                    nodes.append((len(heights),index,tag,group,index+1 < width))
                nxt[index].append(Bit(tag+'s', depth=1+max(bit.depth for bit in group)))
                if index+1 < width:
                    lines.append(f'wire {tag}c; assign {tag}c={carry};')
                    nxt[index+1].append(Bit(tag+'c', depth=1+max(bit.depth for bit in group)))
            nxt[index] += remaining
        if target is not None:
            assert max(map(len, nxt)) <= target
        cols = nxt
        heights.append(max(map(len, cols)))
    for i, row in enumerate(('srow','crow')):
        operands = [col[i].value() if len(col) > i else "1'b0" for col in reversed(cols)]
        lines.append(f'wire [{width-1}:0] {row}={{{",".join(operands)}}};')
    lines += ['always @(posedge clk) if (!sign_cycle) sum_o<=srow+crow;', 'endmodule']
    data = dict(n=n, weight_bits=w, plane_width=width, signed_heap_bias=bias, height_history=heights,
                full_adders=full, half_adders=half, compression_stages=len(heights)-1,
                compressor_depth=max(bit.depth for col in cols for bit in col),
                grouped_complements=complements, mixed_compressors=mixed, inverted_compressors=all_inverted)
    return '\n'.join(lines) + '\n', data
