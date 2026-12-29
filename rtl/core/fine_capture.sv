`timescale 1ns / 1ps

module fine_capture (
    input logic reset_n,

    input logic [8:0] ro_taps,

    input logic start_event,
    input logic stop_event,

    output logic [8:0] start_taps,
    output logic [8:0] stop_taps
);

  // START capture bank
  always_ff @(posedge start_event or negedge reset_n) begin
    if (!reset_n) start_taps <= '0;
    else start_taps <= ro_taps;
  end

  // STOP capture bank
  always_ff @(posedge stop_event or negedge reset_n) begin
    if (!reset_n) stop_taps <= '0;
    else stop_taps <= ro_taps;
  end

endmodule
