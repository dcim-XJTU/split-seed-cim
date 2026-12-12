"""Deterministic, signed W8A8 vectors, resets, stalls and independent FIFO predictions."""
from collections import Counter, deque
import random

MASK = 2**32-1

# W8A8 example in Figs. 2 and 3.
EXAMPLE_W = [-128,127,-7,3] + [0]*124
EXAMPLE_A = [-128,-127,42,-3] + [0]*124
EXAMPLE_S = 0x800000fd


def pair(low, high):
    return (low & MASK) | ((high & MASK) << 32)


def integer_dot(activations, weights):
    return tuple(sum(a*w for a,w in zip(activations,lane)) for lane in weights)


def encoded(activations, lanes):
    result=[]
    for b in range(8):
        outputs=[]
        for lane in lanes:
            # Column-major array wiring. For inactive rows all NAND bits are 1.
            value=(1<<1024)-1
            for r,a in enumerate(activations):
                if a & (1<<b):
                    for c in range(8):
                        if lane[r] & (1<<c):
                            value ^= 1<<(128*c+r)
            outputs.append(value)
        result.append(outputs)
    return result


def vectors():
    rng=random.Random(701128)
    positives=[127]*128
    negatives=[-128]*128
    examples=[(EXAMPLE_A,(EXAMPLE_W,[-w if w!=-128 else 127 for w in EXAMPLE_W]),(EXAMPLE_S,0)),
              ([0]*128,([0]*128,[-1]*128),(0xffffffff,0x12345678)),
              ([-1]*128,([-1]*128,[0]*128),(0xffffffff,0xff)),
              (negatives,(negatives,positives),(0x7fffffff,0x80000000)),
              (positives,(positives,negatives),(0x7fffffff,0x80000000))]
    for byte in range(256):
        a=(byte-256 if byte>127 else byte)
        examples.append(([a]+[0]*127, ([-128]+[0]*127,[127]+[0]*127),
                         (rng.getrandbits(32), rng.getrandbits(32))))
    for _ in range(240):
        v=lambda:[rng.randrange(-128,128) for _ in range(128)]
        examples.append((v(),(v(),v()),(rng.getrandbits(32),rng.getrandbits(32))))
    return examples


def prepare(path, reverse=False):
    rng=random.Random(2088)
    examples=vectors()
    packets=[(encoded(a,w),integer_dot(a,w),seed) for a,w,seed in examples]
    queue=deque()
    pending={}
    counter=Counter({key:0 for key in ('planes','outputs','stalls','held','bubbles')})
    phase=idx=cycle=reserved=0
    current=(0,0)
    snapped=(0,0)
    previous_write=previous_first=False
    stalled_valid=False
    timeline=[]
    reset_entries={0,41,170,672}
    while idx<len(packets) or reserved or pending:
        if cycle in pending:
            queue.append(pending.pop(cycle))
        reset=cycle in reset_entries
        if reset:
            counter['reset_flushed_outputs']+=len(queue)
            counter['reset_flushed_pending']+=len(pending)
            counter['reset_partial_transaction']+=bool(phase)
            queue.clear()
            pending.clear()
            phase=reserved=0
            current=snapped=(0,0)
            previous_write=previous_first=stalled_valid=False
        data,dot,seed=packets[idx] if idx<len(packets) else ([[0,0]]*8,(0,0),(0,0))
        start,end=phase==0,phase==7
        in_valid=not reset and idx<len(packets) and (stalled_valid or idx<=4 or rng.random()>.17)
        sink_ready=cycle<33 or cycle%93>35
        in_ready=not start or reserved<2
        out_valid=bool(queue)
        out=queue[0][0] if out_valid else 0
        accept=in_valid and in_ready
        write=None
        if idx<=4:
            # Includes consecutive writes on first-plane handshake and on the
            # following edge, when the actual accumulator snapshots.
            if accept and start:
                write=seed
            elif previous_first:
                write=(0xa252091f,0xc013cf43)
        elif idx < len(packets):
            if accept and start:
                write=seed
            elif previous_first or rng.random()<.24:
                write=(rng.getrandbits(32),rng.getrandbits(32))
        if reset:
            write=(0xdeadbeef,0xcafef00d)  # Reset wins over an attempted Seed write.
        bit_index = 7-phase if reverse else phase
        input_pair=data[bit_index]
        timeline.append(' '.join(map(str,[int(not reset),int(in_valid),bit_index,int(start),int(end),int(write is not None),
                                        int(sink_ready)]))+
                        f' {pair(*(write or (0,0))):016x} {input_pair[0]:0256x} {input_pair[1]:0256x} '+
                        f'{int(in_ready)} {int(out_valid)} {out:016x}\n')
        if not reset:
            pop=out_valid and sink_ready
            if pop:
                result, meta=queue.popleft()
                assert cycle>=meta['available']
                if meta['index']==0:
                    assert result & MASK == (EXAMPLE_S+dot_of_example()) & MASK
                    counter['example_integer_rtl']+=1
            counter['planes']+=accept
            counter['outputs']+=pop
            counter['stalls']+=in_valid and not in_ready
            counter['held']+=out_valid and not sink_ready
            counter['bubbles']+=not in_valid
            counter['full_fifo_cycles']+=len(queue)==2
            counter['write_on_blocked_first']+=write is not None and in_valid and start and not in_ready
            counter['write_on_read_edge']+=write is not None and previous_first
            counter['write_on_first_accept']+=write is not None and accept and start
            counter['write_previous_edge']+=previous_write and accept and start
            counter['last_of_previous_in_fifo_push_same_edge_as_next_acc']+=previous_first and cycle+1 in pending
            if write is not None:
                current=write
            if accept:
                if start:
                    snapped=current
                    first_cycle=cycle
                if end:
                    outputs=[s+d for s,d in zip(snapped,dot)]
                    signed=[(s&0x7fffffff)-(s&0x80000000)+d for s,d in zip(snapped,dot)]
                    counter['positive_wrap']+=sum(x>2**31-1 for x in signed)
                    counter['negative_wrap']+=sum(x<-(2**31) for x in signed)
                    available=cycle+3
                    assert available not in pending
                    pending[available]=(pair(*outputs),dict(index=idx,available=available,first=first_cycle))
                    if available-first_cycle==10:
                        counter['ten_cycle_results']+=1
                    idx+=1
                phase=(phase+1)%8
            reserved+=int(accept and start)-int(pop)
            assert reserved==len(queue)+len(pending)+(phase!=0) and 0<=reserved<=2
            previous_first=accept and start
            previous_write=write is not None
            stalled_valid=in_valid and not in_ready
        cycle+=1
    assert counter['example_integer_rtl']==1 and counter['positive_wrap'] and counter['negative_wrap']
    for key in ('write_on_blocked_first','write_on_read_edge','write_on_first_accept','full_fifo_cycles',
                'reset_partial_transaction','stalls','held','bubbles'):
        assert counter[key]>0,key
    path.write_text(''.join(timeline))
    return dict(counter,cycles=cycle,scheduled_transactions=len(packets),byte_patterns=256)


def dot_of_example():
    return sum(a*w for a,w in zip(EXAMPLE_A,EXAMPLE_W))
