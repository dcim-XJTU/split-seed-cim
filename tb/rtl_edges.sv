module rtl_edges;
    reg clk=0;
    always #5 clk=~clk;
    reg rst_n,in_valid,first_dot,last_dot,seed_valid,out_ready;
    reg [2:0] bit_index;
    reg [63:0] seed_data;
    reg [1023:0] pp_u,pp_v;
    wire in_ready,out_valid;
    wire [63:0] pair_o;
    `DUT_TOP dut(clk,rst_n,in_valid,in_ready,pp_u,pp_v,bit_index,first_dot,last_dot,
                seed_valid,seed_data,out_valid,out_ready,pair_o);
    string stimulus;
    integer file, count, accepted, produced, stalls, held, bubbles, parsed;
    reg ready_ref, valid_ref;
    reg [63:0] result_ref;
    initial begin
        if (!$value$plusargs("STIMULUS=%s",stimulus)) $fatal(1,"Missing stimulus path");
        file=$fopen(stimulus,"r");
        if (!file) $fatal(1,"Cannot open stimulus");
        count=0; accepted=0; produced=0; stalls=0; held=0; bubbles=0;
        rst_n=0;
        while (!$feof(file)) begin
            @(negedge clk);
            parsed=$fscanf(file,"%d %d %d %d %d %d %d %h %h %h %d %d %h\n",
                          rst_n,in_valid,bit_index,first_dot,last_dot,seed_valid,out_ready,
                          seed_data,pp_u,pp_v,ready_ref,valid_ref,result_ref);
            if (parsed != 13) $fatal(1,"Bad stimulus at line %0d",count+1);
            @(posedge clk);
            if (rst_n) begin
                if (in_ready !== ready_ref || out_valid !== valid_ref ||
                    (valid_ref && pair_o !== result_ref))
                    $fatal(1,"cycle %0d ready=%d/%d valid=%d/%d pair=%h/%h",
                           count,in_ready,ready_ref,out_valid,valid_ref,pair_o,result_ref);
                if (in_valid && in_ready) accepted++;
                if (out_valid && out_ready) produced++;
                if (in_valid && !in_ready) stalls++;
                if (out_valid && !out_ready) held++;
                if (!in_valid) bubbles++;
            end else if (out_valid !== 1'b0) $fatal(1,"reset with valid at cycle %0d",count);
            count++;
        end
        $display("PASS RTL_EDGES cycles=%0d planes=%0d outputs=%0d stalls=%0d held=%0d bubbles=%0d",
                 count,accepted,produced,stalls,held,bubbles);
        $finish;
    end
endmodule
