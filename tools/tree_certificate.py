"""Check generated W8A8 Wallace source as a weighted, lossless bit multiset."""

from itertools import product
import re
import hashlib
from generate import generate, SIDES


SIGNAL=re.compile(r'rows_i\[\d+\]|f\d+[sc]')


def boolean(expression, inputs):
    terms=SIGNAL.sub(lambda m:str(inputs[m[0]]),expression).replace("1'b1",'1').replace("1'b0",'0')
    assert re.fullmatch(r'[01()~&|^\s]+',terms),terms
    return eval(terms,{'__builtins__':{}},{})&1


def verify(side):
    name,_,paths,info=generate(side, 'lsb_split')
    source=next(x for x in paths if x.name=='tree.sv')
    text=source.read_text()
    assert ("always @(posedge clk or negedge rst_n) if (!rst_n) out_valid<=0; else out_valid<=in_valid;"
            in text)
    assert 'always @(posedge clk) if (!sign_cycle) sum_o<=srow+crow;' in text
    bits={f'rows_i[{i}]':(i%8,bool(i%8==7) ^ (side=='first')) for i in range(1024)}
    full=list(re.finditer(r'^wire (f\d+)s; assign \1s=(.*?);\n(?:wire \1c; assign \1c=(.*?);\n)?',text,re.M))
    assert len(full)==info['full_adders']==1002
    discarded=0
    for item in full:
        name_,sum_eq,carry_eq=item.groups()
        names=SIGNAL.findall(sum_eq)
        assert len(names)==len(set(names))==3
        source_bits=[bits.pop(s) for s in names]
        col=source_bits[0][0]
        assert all(k==col for k,_ in source_bits)
        for x in product((0,1),repeat=3):
            src=dict(zip(names,x))
            count=sum(v^inv for v,(_,inv) in zip(x,source_bits))
            assert boolean(sum_eq,src)==count%2
            if carry_eq is not None:
                assert boolean(carry_eq,src)==count//2
        bits[name_+'s']=(col,False)
        if col==14:
            assert carry_eq is None
            discarded+=1
        else:
            assert carry_eq is not None
            bits[name_+'c']=(col+1,False)
    const=[]
    for line in ('srow','crow'):
        signal=re.search(r'wire \[14:0\] '+line+r'=\{(.*?)\};',text)[1].split(',')
        assert len(signal)==15
        for col,e in enumerate(reversed(signal)):
            if e=="1'b1":
                const.append(col)
            elif e!="1'b0":
                assert bits.pop(e.removeprefix('~'))==(col,e.startswith('~'))
    assert not bits and const==[14]
    return dict(variant=name,tree_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),compressors=len(full),
                truth_cases_per_compressor=8,top_column_carries_discarded=discarded,
                fixed_bias_columns=const,terminal_cpa_bits=15)


if __name__ == '__main__':
    for side in SIDES:
        print('PASS', verify(side))
