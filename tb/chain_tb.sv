`timescale 1ns/1ps
module chain_tb;
    localparam TX = 66;
    reg clk=0, rst_n=0, in_valid=0, first_dot=0, last_dot=0, seed_valid=0;
    reg out_ready=0;
    reg [2:0] phase=0;
    reg [63:0] seed_data=0;
    reg [1023:0] pp_u='1, pp_v='1;
    wire in_ready, out_valid;
    wire [63:0] pair_o;
    `CHAIN_DUT dut(clk,rst_n,in_valid,in_ready,pp_u,pp_v,phase,first_dot,last_dot,
                   seed_valid,seed_data,out_valid,out_ready,pair_o);

    reg [2047:0] beats[0:8*TX-1];
    reg [134:0] metadata[0:TX-1];
    reg [63:0] result_by_chain[0:31];
    bit seen[0:31];
    int issued=0, cycle=0, mode=0;
    int pending[$], starts[$];
    int accepted=0, checked=0, blocked=0, held=0, bubbles=0, mid_updates=0, resets=0, reset_drops=0;
    int consecutive=0, last_start=-1, feedback=0, wraps=0;
    bit stalled=0;
    reg [63:0] retained;
    string fixture;
    always #5 clk=~clk;
    always @(negedge clk) begin
        out_ready <= mode == 0 || (mode == 1 && (cycle % 47 >= 22));
    end

    always @(posedge clk) begin : monitor
        int next_id, launch_time, chain;
        cycle++;
        if (!rst_n) begin
            if (pending.size() != 0) reset_drops += pending.size();
            pending.delete();
            starts.delete();
            foreach (seen[i]) seen[i]=0;
            stalled=0;
            last_start=-1;
        end else begin
            if (stalled && (!out_valid || pair_o !== retained))
                $fatal(1,"FIFO result changed under backpressure");
            stalled=out_valid && !out_ready;
            if (stalled) begin retained=pair_o; held++; end
            if (out_valid && out_ready) begin
                if (pending.size()==0) $fatal(1,"Unexpected output at cycle %0d", cycle);
                next_id=pending.pop_front();
                launch_time=starts.pop_front();
                if (pair_o !== metadata[next_id][63:0])
                    $fatal(1,"tx %0d got %h expected %h",next_id,pair_o,metadata[next_id][63:0]);
                if (mode==0 && cycle-launch_time!=10)
                    $fatal(1,"tx %0d latency=%0d",next_id,cycle-launch_time);
                chain=int'(metadata[next_id][134:130]);
                result_by_chain[chain]=pair_o;
                seen[chain]=1;
                checked++;
            end
            if (in_valid && first_dot) begin
                if (in_ready) begin
                    pending.push_back(issued);
                    starts.push_back(cycle);
                    accepted++;
                    if (last_start!=-1 && mode==0) begin
                        if (cycle-last_start!=8) $fatal(1,"II=%0d",cycle-last_start);
                        consecutive++;
                    end
                    last_start=cycle;
                end else blocked++;
            end
        end
    end

    task automatic send(input int tx, input int count, input bit use_reset_seed);
        int chain, kind;
        reg [63:0] seed;
        chain=int'(metadata[tx][134:130]);
        kind=int'(metadata[tx][129:128]);
        seed=metadata[tx][127:64];
        if (kind==1) begin
            if (!seen[chain] || result_by_chain[chain] !== seed)
                $fatal(1, "Missing or incorrect real previous partial sum for tx %0d",tx);
            seed=result_by_chain[chain];
            feedback++;
        end
        if (kind==2) wraps++;
        for (int b=0; b<count; b++) begin
            @(negedge clk);
            if (mode==1 && b!=0 && (tx+b)%11==4) begin
                in_valid=0;
                seed_valid=0;
                bubbles++;
                @(negedge clk);
            end
            issued=tx;
            in_valid=1;
            phase=3'(b);
            first_dot=b==0;
            last_dot=b==7;
            {pp_v,pp_u}=beats[8*tx+b];
            seed_valid=(b==0 && !use_reset_seed) || (mode==1 && b==3 && tx%5==2);
            seed_data=b==0 ? seed : 64'h7fff_fffe_8000_0001;
            if (seed_valid && b!=0) mid_updates++;
            do @(posedge clk); while (!in_ready);
        end
    endtask

    task automatic reset_core;
        @(negedge clk);
        rst_n=0;
        in_valid=0;
        seed_valid=0;
        resets++;
        repeat(3) @(negedge clk);
        #1 rst_n=1;
    endtask

    task automatic drain;
        @(negedge clk);
        in_valid=0;
        seed_valid=0;
        while (pending.size()!=0) @(negedge clk);
        repeat (3) @(negedge clk);
    endtask

    initial begin
        if (!$value$plusargs("FIXTURE=%s",fixture)) $fatal(1,"missing fixture");
        $readmemh({fixture,"/beats.hex"},beats);
        $readmemh({fixture,"/meta.hex"},metadata);
        reset_core();
        for (int tx=0; tx<TX; tx++) send(tx,8,tx==0);
        drain();
        if (checked!=TX || consecutive!=TX-1) $fatal(1,"steady sequence counts");

        mode=1;
        reset_core();
        for (int tx=0; tx<TX; tx++) send(tx,8,tx==0);
        drain();
        if (checked!=2*TX || blocked<1 || held<1 || bubbles<1 || mid_updates<1)
            $fatal(1,"backpressure/seed-update coverage");

        mode=2;
        reset_core();
        send(0,8,1);
        send(1,3,0);
        reset_core();
        mode=0;
        repeat(12) begin
            @(negedge clk);
            if(out_valid) $fatal(1,"Result survived reset");
        end
        for (int tx=0; tx<8; tx++) send(tx,8,tx==0);
        drain();
        if (checked!=2*TX+8 || accepted!=checked+2 || reset_drops!=2 || feedback!=96 || wraps!=4)
            $fatal(1,"coverage and accounting");
        $display("PASS CHAIN checked=%0d accepted=%0d feedback=%0d wraps=%0d consecutive=%0d blocked=%0d held=%0d bubbles=%0d mid_seed_updates=%0d resets=%0d reset_drops=%0d",
                 checked,accepted,feedback,wraps,consecutive,blocked,held,bubbles,mid_updates,resets,reset_drops);
        $finish;
    end
    initial begin #1000000; $fatal(1,"timeout"); end
endmodule
