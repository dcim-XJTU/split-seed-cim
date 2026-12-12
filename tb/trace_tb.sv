// Two independent dots. Both lanes receive the same archived Folded example.
module trace_tb;
  bit clk, rst_n, in_valid, first_dot, last_dot, seed_valid;
  logic [2:0] bit_index;
  logic [63:0] seed_data;
  logic [1023:0] pp;
  logic [1023:0] input_rows[0:7];
  wire ready, valid;
  wire [63:0] pair_o;
  study_top #(.MODE(1)) dut(clk,rst_n,in_valid,ready,pp,pp,bit_index,first_dot,last_dot,
    seed_valid,seed_data,valid,1'b1,pair_o,1'b0);
  wire full_ready, full_valid;
  wire [63:0] full_pair;
  study_top #(.MODE(0)) full(clk,rst_n,in_valid,full_ready,pp,pp,bit_index,first_dot,last_dot,
    seed_valid,seed_data,full_valid,1'b1,full_pair,1'b0);
  initial begin
    $dumpfile("planes.vcd");
    $dumpvars(0, trace_tb);
    $readmemh("rows.hex",input_rows);
    pp='1; bit_index=0; seed_data=0;
    repeat(2) begin #5; clk=1; #5; clk=0; end
    rst_n=1; in_valid=1;
    for (int e=0;e<=18;e++) begin
      in_valid=e<16;
      bit_index=3'(e%8); pp=input_rows[bit_index];
      first_dot=(bit_index==0); last_dot=(bit_index==7);
      seed_valid=(e<2);
      seed_data=e==0 ? {2{32'h800000fd}} : {2{32'h12345601}};
      #4;
      if (!ready || !full_ready) $fatal(1,"unexpected backpressure");
      if (full_valid != valid || (valid && full_pair != pair_o)) $fatal(1,"mismatched schedules");
      $write("EDGE %0d %0d %0d %0d %0d %08x ",e,seed_valid,bit_index,dut.uv,valid,pair_o[31:0]);
      #1; clk=1; #1;
      $display("%08x %06x %0d %02x %0d %08x",dut.ucore.acc.seed,dut.ucore.acc.serial.dot_seed,
           $signed(dut.ucore.acc.serial.carry),dut.ucore.acc.serial.low,valid,full.ucore.acc.serial.dot_seed);
      #4; clk=0;
    end
    $finish;
  end
endmodule
