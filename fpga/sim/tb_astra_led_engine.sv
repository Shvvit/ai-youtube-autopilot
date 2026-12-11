`timescale 1ns/1ps

module tb_astra_led_engine;
    logic clk = 1'b0;
    logic reset_n = 1'b1;
    logic [5:0] leds;

    astra_led_engine #(
        .CLK_HZ(8),
        .STEPS_PER_SECOND(1)
    ) dut (
        .clk(clk),
        .reset_n(reset_n),
        .leds(leds)
    );

    always #5 clk = ~clk;

    task automatic wait_clocks(input integer count);
        repeat (count) @(posedge clk);
        #1;
    endtask

    initial begin
        // Generate a real active-low reset edge for deterministic simulation.
        #1 reset_n = 1'b0;
        #1;
        if (leds !== 6'b000001)
            $fatal(1, "reset state wrong: %b", leds);

        reset_n = 1'b1;
        wait_clocks(8);
        if (leds !== 6'b000010)
            $fatal(1, "step 1 wrong: %b", leds);

        wait_clocks(8);
        if (leds !== 6'b000100)
            $fatal(1, "step 2 wrong: %b", leds);

        wait_clocks(32);
        if (leds !== 6'b100000)
            $fatal(1, "step 6 wrong: %b", leds);

        wait_clocks(8);
        if (leds !== 6'b000001)
            $fatal(1, "wraparound wrong: %b", leds);

        $display("PASS: ASTRA LED engine rotates all six outputs and wraps.");
        $finish;
    end
endmodule
