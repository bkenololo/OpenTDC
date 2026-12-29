`timescale 1ps / 1ps
module tb_core (
    input logic reset_n, input logic start_event, input logic stop_event,
    input logic [8:0] flip);
  logic [8:0]  ro_taps;
  logic [21:0] interval_ps;
  logic        start_valid, stop_valid;

  ro_model ro (.ro_taps(ro_taps));
  opentdc_core core (.reset_n(reset_n), .ro_taps(ro_taps ^ flip),
    .start_event(start_event), .stop_event(stop_event),
    .interval_ps(interval_ps), .start_valid(start_valid), .stop_valid(stop_valid));
endmodule
