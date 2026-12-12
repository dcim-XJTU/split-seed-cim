"""Produce integer-checked arithmetic traces for two mappings."""

import csv
from stimulus import EXAMPLE_A, EXAMPLE_W, EXAMPLE_S, MASK, integer_dot
from generate import BUILD as OUT


def signed(x,width):
    return (x & ((1<<width)-1)) - (x & (1<<(width-1)))*2


def walk(label, n, w, b, seed, weights, activations):
    column_width=w+(n-1).bit_length()
    word_mask=(1<<column_width)-1
    weight_mask=(1<<w)-1
    independent=integer_dot(activations,(weights,))[0]
    rows=[]
    for side in ('Folded','First-Use'):
        k=n+(1<<(b-1))-1 if side=='Folded' else 1<<(b-1)
        s=(seed+k)&MASK
        h,low=divmod(s,1<<b)
        residue=low
        collected=0
        for i in range(b):
            products=[int(a>>i&1)*x for a,x in zip(activations,weights)]
            nand=[(~p)&weight_mask for p in products]
            actual_nand=sum(signed(x,w) for x in nand)
            reference=sum(products)
            assert actual_nand==-reference-n
            reduced=actual_nand if side=='Folded' else reference
            use_complement=(i<b-1) if side=='Folded' else (i==b-1)
            term=signed((~reduced if use_complement else reduced)&word_mask,column_width)
            t=residue+term
            out=t&1
            collected|=out<<i
            next_residue=t//2
            rows.append(dict(example=label,side=side,plane=i,activation_plane=''.join(str(a>>i&1) for a in activations[:4]),
                         nand_first_rows=' '.join(f'{x:0{(w+3)//4}x}' for x in nand[:4]),
                         remaining_rows=n-max(0,min(4,n)),q=reference,U=actual_nand,seed_corrected_hex=f'{s:08x}',
                         seed_high_hex=f'{h:x}',seed_low=low,word=term,prior_residue=residue,total=t,
                         low_bit=out,next_residue=next_residue,low_collected=collected))
            residue=next_residue
        high=(h+residue)&((1<<(32-b))-1)
        actual=(high<<b)|collected
        expected=(seed+independent)&MASK
        assert actual==expected,(actual,expected)
        for row in rows[-b:]:
            row.update(final_high_hex=f'{high:x}',final_uint32_hex=f'{actual:08x}',integer_dot=independent)
    return rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows=walk('N2_W3_A3',2,3,3,0xfffffff9,[-4,3],[-3,2])
    rows+=walk('N128_W8_A8',128,8,8,EXAMPLE_S,EXAMPLE_W,EXAMPLE_A)
    with (OUT/'arithmetic_examples.csv').open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print('PASS arithmetic examples',len(rows),'step records')


if __name__=='__main__':
    main()
