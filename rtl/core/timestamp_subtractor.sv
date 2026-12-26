`timescale 1ns / 1ps

module timestamp_subtractor (
    input logic [11:0] coarse_start,
    input logic [11:0] coarse_stop,

    input logic [4:0] fine_start,
    input logic [4:0] fine_stop,

    output logic [21:0] interval_ps
);

  localparam logic signed [22:0] WRAP_PS = 23'sd3686400;

  logic [11:0] coarse_delta;
  logic signed [5:0] fine_delta;

  logic signed [22:0] coarse_time;
  logic signed [22:0] fine_time;
  logic signed [22:0] difference;

  // Modular coarse subtraction
  assign coarse_delta = coarse_stop - coarse_start;

  // Signed fine subtraction
  assign fine_delta = $signed({1'b0, fine_stop}) - $signed({1'b0, fine_start});

  // Ideal time conversion
  assign coarse_time = $signed({1'b0, coarse_delta}) * 23'sd900;

  assign fine_time = fine_delta * 23'sd50;

  // Combine coarse and fine contributions
  assign difference = coarse_time + fine_time;

  // Correct negative result across counter wrap
  assign interval_ps = (difference < 0) ? 22'(difference + WRAP_PS) : 22'(difference);

endmodule
