`timescale 1ns/1ps

module top (
    input wire [7:0] a,
    input wire [7:0] b,
    output wire [15:0] c
);

    assign c = a * b;

endmodule
