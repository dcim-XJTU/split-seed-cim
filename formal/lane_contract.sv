// Abstract the Wallace output data but keep its exact valid and register interface.
module study_tree(input clk,rst_n,in_valid,input [1023:0] rows_i,input sign_cycle,
    output reg out_valid, output reg signed [14:0] sum_o);
    always @(posedge clk or negedge rst_n)
        if (!rst_n) out_valid<=0;
        else out_valid<=in_valid;
    always @(posedge clk)
        if (!sign_cycle) sum_o<=rows_i[14:0];
endmodule

module lane_contract(input clk,rst_n,valid,first,last,seed_valid,
    input [2:0] phase,input [31:0] seed_data,input [1023:0] payload);
    wire out_valid,tree_valid,stored_first,stored_last;
    wire [2:0] stored_phase;
    wire [14:0] tree_data;
    study_lane dut(clk,rst_n,valid,payload,phase,first,last,seed_valid,1'b0,
                    seed_data,out_valid,,tree_valid,stored_phase,stored_first,stored_last,tree_data);

    reg seen_clock=0;
    reg has_tree, pending_last, has_result;
    reg expect_first, expect_last;
    reg [2:0] expect_phase;
    reg [14:0] expected_data;
    always @(posedge clk) begin
        if (!seen_clock) assume(!rst_n);
        seen_clock<=1;
        // Independently enumerate rows 0 and 1 of the column-major input.
        expected_data<={payload[769],payload[641],payload[513],payload[385],payload[257],
                         payload[129],payload[1],payload[896],payload[768],payload[640],
                         payload[512],payload[384],payload[256],payload[128],payload[0]};
    end
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            has_tree<=0;
            pending_last<=0;
            has_result<=0;
            expect_first<=0;
            expect_last<=0;
            expect_phase<=0;
        end else begin
            has_tree<=valid;
            pending_last<=valid && last;
            has_result<=pending_last;
            expect_first<=first;
            expect_last<=last;
            expect_phase<=phase;
        end
    end

    always @* if (seen_clock) begin
        assert(tree_valid==has_tree);
        assert(out_valid==has_result);
        assert(stored_first==expect_first && stored_last==expect_last && stored_phase==expect_phase);
        assert(pending_last==(has_tree&&expect_last));
        if (tree_valid) assert(tree_data==expected_data);
    end
endmodule
