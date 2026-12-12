# Split-Seed CIM

RTL and verification code for **Split-Seed Accumulation With Bias Folding for Signed Bit-Serial SRAM Compute-in-Memory**.

Split-Seed corrects the incoming partial sum (the *seed*) before splitting it. It preloads the low bits on the first activation plane, making each emitted bit final. Only the high bits enter the writeback adder. For 128 rows and signed 8-bit operands, the seed snapshot and writeback adder shrink from 32 to 24 bits per lane while the loop adder stays at 16 bits.

## Quick start

Run from the repository root with Make and Python 3.9+ (standard library only). Simulation also requires Verilator with timing support and a C++ compiler. Formal and register checks require Yosys. All inputs are generated locally.

```sh
make model   # Integer model and Wallace trees
make quick   # Model checks plus the RTL example in Figs. 2 and 3
make check   # Full suite, including the quick check
```

In the Folded example, the corrected seed is `0x800001FC`. After eight planes, the residue is −1 and the low byte is `0xCD`. The [trace checker](tools/trace.py) compares each plane against the [integer model](tools/examples.py). A successful `make quick` run ends with the following line.

```text
PASS E9 FIFO write, E10 output 0x800000CD, E18 second output
```

Open `build/trace/planes.vcd` for the waveform or `build/trace/edges.json` for the cycle log. Tested with Python 3.13.13, Verilator 5.054, and Yosys 0.71+post on macOS arm64.

## Generate RTL

`make rtl` generates the default Folded Split-Seed design. The [generator](tools/generate.py) writes a wrapper, Wallace tree, and source list to `build/generated/<top>/`. Compile one design at a time from the repository root.

```sh
make rtl
verilator --lint-only --top-module folded_lsb_split_128x8a8_wallace \
  -f build/generated/folded_lsb_split_128x8a8_wallace/files.f

# First-Use with Shared carry-in
python3 -B tools/generate.py --side first --family carryin_shared --rows 128 --bits 8
```

| `--family` | MODE | Accumulation |
|---|---:|---|
| `lsb_split` (default) | 1 | Preload corrected low bits on the first plane |
| `lsb_full` | 0 | Add the full corrected seed at writeback |
| `carryin_shared` | 6 | Inject one seed bit per plane through the carry input |
| `classic` | 3 | Start from the corrected seed and shift each term by its plane index |
| `horner` | 2 | Process the sign plane first and shift the running sum left |

Choose `--side folded` (default) or `--side first`. Weights are signed 8-bit integers. Supported `(--rows, --bits)` pairs are (32, 8), (64, 8), (128, 8), (128, 4), and (128, 12).

## Digital interface

- **Readout** — On `pp_u` and `pp_v`, bit `col*N+row` carries the NAND of the weight bit and the current activation bit for that row.
- **Planes** — Hold each plane until `in_valid && in_ready`. Mark the first and last with `first_dot` and `last_dot`. The activation `bit_index` counts down from the sign plane for Horner and up from zero otherwise.
- **Seeds** — After active-low reset, `seed_valid` writes both raw seeds independently of the plane handshake. Lane u takes `seed_data[31:0]`. Write by the first plane's acceptance edge. On the next edge, the accumulator reads the corrected seed while the register can accept another.
- **Outputs** — The two-entry FIFO delivers `pair_o` as `{v,u}` on `out_valid && out_ready`. Each result wraps to 32 bits. With continuous input and a ready sink, independent W8A8 dots start eight cycles apart and reach the sink after ten cycles.

## Verification

| Target | Coverage |
|---|---|
| `make model` | [Signed arithmetic](model/arithmetic.py) and [compressor truth tables and weights](tools/tree_certificate.py) for both mappings |
| `make trace` | [Overlapping seed writes, snapshots, and FIFO capture](tb/trace_tb.sv) |
| `make formal` | [One-step SAT checks](formal/arith_step.sv) for modes 0, 1, and 3 on both mappings and eight planes. Separate induction proofs cover [lane control](formal/lane_contract.sv) and [FIFO order and capacity](formal/protocol.sv) |
| `make carryin` | [Split-Seed vs. Shared carry-in](tb/carryin_tb.sv) with and without backpressure |
| `make sim` | [All ten W8A8 mapping and mode combinations](tools/simulate.py) against integer dot products, plus [Split-Seed feedback](tb/chain_tb.sv) |
| `make registers` | [Yosys register counts](tools/registers.py) across all five shapes and both mappings. Two Split-Seed lanes save $2B$ flip-flop bits over LSB-Full for activation width $B$ and match Shared carry-in |

The [accumulator](rtl/plane_accumulator.sv), [dual-lane reducer](rtl/reducer.sv), [FIFO](rtl/fifo.v), and [Wallace tree generator](tools/heap.py) implement the digital pipeline. The [synthesis wrapper](rtl/acc_pareto_wrap.sv) isolates the accumulator pair. Physical design files and workload datasets are excluded.
