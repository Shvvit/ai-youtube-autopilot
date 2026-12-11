// ASTRA FPGA OS — first hardware proof.
// Portable SystemVerilog: no board-specific pin assignments are assumed.
module astra_led_engine #(
    parameter integer CLK_HZ = 27_000_000,
    parameter integer STEPS_PER_SECOND = 2
) (
    input  logic       clk,
    input  logic       reset_n,
    output logic [5:0] leds
);
    localparam integer RAW_DIVISOR =
        (STEPS_PER_SECOND > 0) ? (CLK_HZ / STEPS_PER_SECOND) : 1;
    localparam integer DIVISOR = (RAW_DIVISOR > 0) ? RAW_DIVISOR : 1;
    localparam integer COUNTER_WIDTH =
        (DIVISOR <= 1) ? 1 : $clog2(DIVISOR);

    logic [COUNTER_WIDTH-1:0] divider;

    always_ff @(posedge clk or negedge reset_n) begin
        if (!reset_n) begin
            divider <= '0;
            leds    <= 6'b000001;
        end else if (divider == DIVISOR - 1) begin
            divider <= '0;
            leds    <= {leds[4:0], leds[5]};
        end else begin
            divider <= divider + 1'b1;
        end
    end
endmodule
