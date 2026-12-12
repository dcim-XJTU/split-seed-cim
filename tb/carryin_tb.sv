`timescale 1ns/1ps
module carryin_tb;
    bit clk=0;
    always #5 clk=~clk;
    reg rst_n=0, in_valid=0, first_dot=0, last_dot=0, seed_valid=0, out_ready=1;
    reg [2:0] phase=0;
    reg [1023:0] pp_u=0, pp_v=0;
    reg [63:0] seed_data=0;
    wire ready1, ready6, valid1, valid6;
    wire [63:0] pair1, pair6;
    `MODE1_TOP baseline(clk,rst_n,in_valid,ready1,pp_u,pp_v,phase,first_dot,last_dot,
                          seed_valid,seed_data,valid1,out_ready,pair1);
    `MODE6_TOP serial (clk,rst_n,in_valid,ready6,pp_u,pp_v,phase,first_dot,last_dot,
                          seed_valid,seed_data,valid6,out_ready,pair6);

    reg [2120:0] stimulus[2224];
    reg [63:0] expected[274];
    string trace_file, gold_file;
    int beats, count, stall, cycle, index, checked, overlaps, blocked, held, last_start=-1;
    int start_cycles[$];
    int lows, negative;
    int min_total=32767, max_total=-32768;
    bit previous_hold;
    reg [63:0] previous_pair;

    task automatic check_plane(
        input int b,
        input logic [7:0] seed,
        input logic signed [14:0] w, c1, c6,
        input logic l,
        input logic signed [15:0] total1, total6
    );
        int s, expected_delta;
        s = int'(c6) + int'(w) + int'(l);
        expected_delta = int'({1'b0,seed}) >> b;
        if (s < -32768 || s > 32767 || int'(total6) != s)
            $fatal(1,"Carry-in total or bound, phase %0d, %0d vs %0d", b, total6, s);
        if (int'(c1) - int'(c6) != expected_delta || l !== seed[b] || total1[0] !== total6[0])
            $fatal(1,"Recurrence and emitted bit, phase %0d", b);
        if (s < min_total) min_total = s;
        if (s > max_total) max_total = s;
        if (s < 0) negative++;
        lows++;
    endtask

    reg [7:0] lane_seed_u, lane_seed_v;
    bit check_shared_low;
    logic [7:0] expected_low_u, expected_low_v;
    always @(negedge clk) begin
        if (check_shared_low &&
            {serial.reducer.vcore.acc.shared_seed.low,serial.reducer.ucore.acc.shared_seed.low}
            !== {expected_low_v,expected_low_u})
            $fatal(1,"Shared low state differs after accumulator edge");
    end
    always @(posedge clk) begin
        check_shared_low = 0;
        cycle++;
        if (rst_n) begin
            if ({ready1,valid1} !== {ready6,valid6} || (valid1 && pair1 !== pair6))
                $fatal(1,"Handshake or FIFO output mismatch, cycle %0d", cycle);
            if (previous_hold && (!valid1 || pair1 !== previous_pair))
                $fatal(1,"FIFO data changed under backpressure");
            previous_hold = valid1 && !out_ready;
            previous_pair = pair1;
            if (previous_hold) held++;
            if (in_valid && !ready1) blocked++;
            if (in_valid && ready1 && first_dot) begin
                if (stall==0 && last_start >= 0 && cycle-last_start != 8)
                    $fatal(1,"Expected II=8");
                last_start = cycle;
                start_cycles.push_back(cycle);
            end
            if (valid1 && out_ready) begin
                if (checked >= count || pair1 !== expected[checked])
                    $fatal(1,"Golden output %0d, got %h expected %h", checked,pair1,expected[checked]);
                if (stall==0 && cycle - start_cycles[0] != 10)
                    $fatal(1,"Expected latency=10");
                void'(start_cycles.pop_front());
                checked++;
            end
            if (baseline.reducer.ucore.tree_valid) begin
                if (baseline.reducer.ucore.saved_first) begin
                    lane_seed_u = baseline.reducer.ucore.acc.seed[7:0];
                    lane_seed_v = baseline.reducer.vcore.acc.seed[7:0];
                    if (baseline.reducer.uv) overlaps++;
                end
`define CHECK_LANE(LANE,SNAPSHOT) \
                check_plane(int'(baseline.reducer.LANE.saved_phase), SNAPSHOT, \
                    serial.reducer.LANE.acc.word, baseline.reducer.LANE.acc.serial.carry_in, \
                    serial.reducer.LANE.acc.shared_seed.carry_in, serial.reducer.LANE.acc.shared_seed.l_bit, \
                    baseline.reducer.LANE.acc.serial.total, serial.reducer.LANE.acc.shared_seed.total)
                `CHECK_LANE(ucore,lane_seed_u);
                `CHECK_LANE(vcore,lane_seed_v);
                begin
                    int consumed;
                    logic [7:0] remaining;
                    consumed = int'(baseline.reducer.ucore.saved_phase) + 1;
                    remaining = 8'hff >> consumed;
                    expected_low_u = ({baseline.reducer.ucore.acc.serial.total[0],
                                      baseline.reducer.ucore.acc.serial.low[7:1]} & ~remaining)
                                     | (lane_seed_u >> consumed);
                    expected_low_v = ({baseline.reducer.vcore.acc.serial.total[0],
                                      baseline.reducer.vcore.acc.serial.low[7:1]} & ~remaining)
                                     | (lane_seed_v >> consumed);
                    check_shared_low = 1;
                end
            end
        end
    end

    initial begin
        if (!$value$plusargs("TRACE=%s",trace_file) || !$value$plusargs("GOLD=%s",gold_file) ||
            !$value$plusargs("BEATS=%d",beats) || !$value$plusargs("COUNT=%d",count) ||
            !$value$plusargs("STALL=%d",stall)) $fatal(1,"Missing fixture arguments");
        $readmemh(trace_file, stimulus, 0, beats-1);
        $readmemh(gold_file, expected, 0, count-1);
        while (index < beats) begin
            @(negedge clk);
            {rst_n,in_valid,pp_u,pp_v,phase,first_dot,last_dot,seed_valid,seed_data,out_ready}=stimulus[index];
            if (stall!=0) out_ready=(cycle % 47 >= 25);
            @(posedge clk);
            if (!in_valid || ready1) index++;
        end
        @(negedge clk);
        {in_valid,seed_valid,out_ready}=3'b001;
        repeat (40) @(negedge clk);
        if (checked!=count || lows!=16*count || negative==0 || (stall==0 && overlaps!=count-1)
            || (stall!=0 && (blocked==0 || held==0))) $fatal(1,"Coverage counters");
        $display("PASS RTL pairs=%0d emitted_bits=%0d negative=%0d overlap=%0d blocked=%0d held=%0d min_total=%0d max_total=%0d",
                 checked,lows,negative,overlaps,blocked,held,min_total,max_total);
        $finish;
    end
    initial begin #1000000; $fatal(1,"timeout"); end
endmodule
