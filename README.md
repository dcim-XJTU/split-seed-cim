# Split-Seed Accumulation With Bias Folding for Signed Bit-Serial SRAM Compute-in-Memory

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![RTL: SystemVerilog](https://img.shields.io/badge/RTL-SystemVerilog-2ea44f.svg)](rtl/)
[![Simulation: Verilator](https://img.shields.io/badge/Simulation-Verilator-orange.svg)](tb/)
[![Formal: Yosys](https://img.shields.io/badge/Formal-Yosys-purple.svg)](formal/)

Official open-source implementation of **Split-Seed CIM**, with synthesizable dual-lane RTL, four comparison architectures, an integer reference model, Verilator testbenches, and Yosys proofs.

> **Zeyu Wang**<sup>1</sup>, **Zhan Qu**<sup>2</sup>, **Junzhe Liang**<sup>1,3,∗</sup>, and **Feng Liang**<sup>1,∗</sup><br>
> <sup>1</sup> School of Microelectronics, Xi'an Jiaotong University, Xi'an 710049, China<br>
> <sup>2</sup> School of Electronic Engineering (School of Integrated Circuits), Xi'an University of Posts and Telecommunications, Xi'an 710121, China<br>
> <sup>3</sup> Department of Computing, The Hong Kong Polytechnic University, Hong Kong, China<br>
> <sup>∗</sup> **Corresponding authors** — Junzhe Liang and Feng Liang<br>
> **Publication status** — Submitted to *IEEE Transactions on Circuits and Systems II: Express Briefs* (TCAS-II).<br>
> **Code for the submitted manuscript** — [v1.0.0](https://github.com/dcim-XJTU/split-seed-cim/tree/v1.0.0)

[Quick start](#quick-start) · [Results](#headline-results) · [Verification](#verification) · [Citation](#citation)

---

## Overview & Key Contributions

In signed bit-serial SRAM compute-in-memory, each row block passes a partial sum (*seed*) to the next. Adding the seed at writeback can change every bit the accumulator has already emitted. **Split-Seed makes each bit final as it leaves the loop.**

1. **Bias folding.** The [Wallace tree](tools/heap.py) supports Folded and First-Use NAND mappings. The [accumulator](rtl/plane_accumulator.sv) applies the mapping-specific correction to the full 32-bit seed, preserving the carry into the high field.
2. **First-plane preload.** For 128-row W8A8, the low byte initializes the residue. The 16-bit loop emits one final bit per plane. Only the upper 24 bits need a snapshot and a writeback adder. Preload matches Shared carry-in bit for bit and eliminates feedback from the low register.
3. **Overlapping dot products.** The [dual-lane pipeline](rtl/reducer.sv) accepts the next seed while accumulating the current dot product. With continuous input and a ready sink, independent W8A8 dot products start every eight cycles and reach the sink after ten cycles.

```mermaid
flowchart LR
    S["32-bit seed"] --> C["Add correction C"]
    C -->|Low 8 bits on plane 0| A["16-bit loop adder"]
    P["Recoded plane sum"] --> A
    A -->|Arithmetic shift| R["15-bit residue"]
    R -->|Next plane| A
    C -->|High 24 bits| H["Seed snapshot"]
    H --> T["24-bit tail adder"]
    R -->|Final residue| T
    A -->|One bit per plane| L["8-bit low register"]
    T -->|High 24 bits| Y["32-bit result"]
    L -->|Low 8 bits| Y
```

## Headline Results

### 28-nm implementation reported in the manuscript

Each comparison uses two 128-row W8A8 lanes and holds the NAND mapping fixed. The frequency range covers both mappings at TT and SSG. Energy estimates cover both mappings and four traces at 100 MHz and 0.80 V.

| Metric | Split-Seed compared with LSB-Full |
|---|---:|
| Seed snapshot and tail adder per lane | 32 → **24 bits** each |
| Loop adder per lane | **16 bits** in both designs |
| Tile flip-flops | 350 → **334** |
| Digital cell area | **1.4–1.6% lower** |
| Internal register-to-register frequency bound | **28.5–30.2% higher** |
| Estimated energy per output pair, two accumulators | **6.8–11.4% lower** |
| Estimated energy per output pair, full modeled tile | **1.2–3.1% lower** |

The array-to-tree path limits the tile clock. The frequency gain applies to internal register-to-register paths, including FIFO capture.

### Register savings reproduced with Yosys

Run `make registers` to count register bits after generic optimization. Across both mappings, Split-Seed saves **twice the activation width** over LSB-Full and matches Shared carry-in. Absolute counts depend on the synthesis flow.

| Rows | Activation bits | LSB-Full | Shared carry-in | Split-Seed | Bits saved vs. LSB-Full |
|---:|---:|---:|---:|---:|---:|
| 32 | 8 | 337 | 321 | 321 | **16** |
| 64 | 8 | 341 | 325 | 325 | **16** |
| 128 | 8 | 345 | 329 | 329 | **16** |
| 128 | 4 | 336 | 328 | 328 | **8** |
| 128 | 12 | 354 | 330 | 330 | **24** |

The public checks generate synthetic inputs locally. The 28-nm physical design files, process libraries, and workload traces are outside this release.

---

## Repository Structure

```text
split-seed-cim/
├── rtl/
│   ├── plane_accumulator.sv   # Split-Seed and four baselines
│   ├── reducer.sv             # Two lanes and FIFO reservation logic
│   ├── fifo.v                 # Two-entry, 64-bit result FIFO
│   └── acc_pareto_wrap.sv     # Isolated accumulator pair for synthesis
├── model/arithmetic.py        # Independent signed integer checks
├── formal/                    # Arithmetic, lane, and FIFO properties
├── tb/                        # Cycle, feedback, carry-in, and waveform tests
├── tools/                     # RTL generation, stimuli, proofs, and register counts
├── Makefile
└── LICENSE
```

## Quick Start

Use Python 3.9+ and Make. Simulation requires Verilator with timing support and a C++ compiler. Formal and register checks require Yosys. The Python code uses only the standard library. Tested with Python 3.13.13, Verilator 5.054, and Yosys 0.71+post on macOS arm64.

```sh
git clone https://github.com/dcim-XJTU/split-seed-cim.git
cd split-seed-cim
make quick    # Integer model, Wallace trees, and the example in Figs. 2 and 3
make check    # Full suite, including the quick check
```

In the Folded example, adding 255 to `0x800000FD` yields `0x800001FC`. After eight planes, the residue is −1 and the low byte is `0xCD`. The [trace checker](tools/trace.py) compares each plane with the [integer walkthrough](tools/examples.py). A successful quick check ends with

```text
PASS E9 FIFO write, E10 output 0x800000CD, E18 second output
```

Inspect `build/trace/planes.vcd` for the waveform or `build/trace/edges.json` for the cycle log.

### Generate RTL

```sh
# Default Folded Split-Seed design
make rtl
verilator --lint-only --top-module folded_lsb_split_128x8a8_wallace \
  -f build/generated/folded_lsb_split_128x8a8_wallace/files.f

# First-Use with Shared carry-in
python3 -B tools/generate.py --side first --family carryin_shared --rows 128 --bits 8
```

The [generator](tools/generate.py) writes a wrapper, a matched Wallace tree, and a source list to `build/generated/<top>/`. Compile one design at a time from the repository root. Use `--side folded` or `--side first` with any row count and activation width pair in the Yosys table. Weights are signed 8-bit integers.

| `--family` | MODE | Accumulation |
|---|---:|---|
| `lsb_split` (default) | 1 | Preload the corrected low bits on the first plane |
| `lsb_full` | 0 | Add the full corrected seed at writeback |
| `carryin_shared` | 6 | Inject one seed bit per plane through the carry input |
| `classic` | 3 | Start from the corrected seed and shift each term by its plane index |
| `horner` | 2 | Process the sign plane first and shift the running sum left |

<details>
<summary><strong>Digital interface and timing</strong></summary>

- **Readout** — On `pp_u` and `pp_v`, bit `col*N+row` carries the NAND of the weight bit and the current activation bit for that row.
- **Planes** — Hold each plane until `in_valid && in_ready`. Mark the first and last with `first_dot` and `last_dot`. The activation `bit_index` counts down from the sign plane for Horner and up from zero otherwise.
- **Seeds** — After active-low reset, `seed_valid` writes both raw seeds independently of the plane handshake. Lane u takes `seed_data[31:0]`. Write by the first plane's acceptance edge. On the next edge, the accumulator reads the corrected seed while the register can accept another.
- **Outputs** — The FIFO delivers `pair_o` as `{v,u}` on `out_valid && out_ready`. Each lane returns the low 32 bits of the seeded signed dot product.

</details>

## Verification

| Target | What it checks |
|---|---|
| `make model` | [Signed arithmetic](model/arithmetic.py) for every single-row byte pair and [compressor logic](tools/tree_certificate.py) for 1,002 full adders per W8A8 tree |
| `make trace` | [Overlapping seed writes, snapshots, and FIFO capture](tb/trace_tb.sv) |
| `make formal` | [16 one-step SAT checks](formal/arith_step.sv) for modes 0, 1, and 3 across two mappings and eight planes. Induction checks [lane control](formal/lane_contract.sv) with abstract tree data and [FIFO order and capacity](formal/protocol.sv) with latency-matched abstract lanes |
| `make carryin` | [Split-Seed vs. Shared carry-in](tb/carryin_tb.sv) on 260 output pairs per mapping, with and without backpressure |
| `make sim` | [All ten W8A8 configurations](tools/simulate.py) against integer dot products. Each mapping also checks [Split-Seed feedback](tb/chain_tb.sv) on 140 output pairs, including 96 uses of a preceding hardware result |
| `make registers` | [Flip-flop counts](tools/registers.py) across all five shapes and both mappings |

---

## Acknowledgments

This work was supported by the Shaanxi Innovation Capacity Support Program—Science and Technology Innovation Team Project under Grant 2026RS-CXTD-05, and by the Xi'an Jiaotong University Kunpeng & Ascend Center of Cultivation.

## Citation

To cite the current manuscript, use the following BibTeX entry.

```bibtex
@unpublished{wang2026splitseed,
  author = {Wang, Zeyu and Qu, Zhan and Liang, Junzhe and Liang, Feng},
  title  = {{Split-Seed} Accumulation With Bias Folding for Signed Bit-Serial
            {SRAM} Compute-in-Memory},
  year   = {2026},
  note   = {Manuscript submitted for publication},
  url    = {https://github.com/dcim-XJTU/split-seed-cim}
}
```

## License

The code in this repository is released under the [MIT License](LICENSE).
