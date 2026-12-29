`timescale 1ps / 1ps
module tb_timebase (input logic reset_n);
  logic [8:0]  ro_taps;
  logic [11:0] coarse_a, coarse_b, coarse;
  logic [4:0]  phase;
  logic        fine_valid, valid;

  ro_model ro (.ro_taps(ro_taps));
  coarse_counter counter_a (.clk(ro_taps[0]),  .reset_n(reset_n), .count(coarse_a));
  coarse_counter counter_b (.clk(~ro_taps[0]), .reset_n(reset_n), .count(coarse_b));
  fine_decoder dec (.taps(ro_taps), .phase(phase), .valid(fine_valid));
  coarse_reconstruction rec (.coarse_a(coarse_a), .coarse_b(coarse_b),
    .fine_phase(phase), .fine_valid(fine_valid), .coarse(coarse), .valid(valid));
endmodule
