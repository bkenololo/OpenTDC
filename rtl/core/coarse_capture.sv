`timescale 1ns / 1ps

// NOTE:
// Functional RTL verification does not establish physical
// acquisition integrity or coarse-fine coherence.

module coarse_capture #(
    parameter int WIDTH = 24
) (
    input logic reset_n,

    input logic [WIDTH-1:0] coarse_data,

    input logic start_event,
    input logic stop_event,

    output logic [WIDTH-1:0] start_coarse,
    output logic [WIDTH-1:0] stop_coarse
);

  // START capture bank
  always_ff @(posedge start_event or negedge reset_n) begin
    if (!reset_n) start_coarse <= '0;
    else start_coarse <= coarse_data;
  end

  // STOP capture bank
  always_ff @(posedge stop_event or negedge reset_n) begin
    if (!reset_n) stop_coarse <= '0;
    else stop_coarse <= coarse_data;
  end

endmodule
