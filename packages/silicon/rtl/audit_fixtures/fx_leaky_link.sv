// SPDX-License-Identifier: Apache-2.0
// AUDIT FIXTURE (deliberately insecure) — a chip link that is sealed in name only.
// The register that drives the wire is tagged as sealed, but the operand reaches it by a plain XOR with the key, past the
// cipher's state. The register that takes frames in is tagged as opened, but it loads whatever arrives: the comparison
// exists and controls nothing. And a status port shows part of the key. The auditor MUST flag all three (rule R6).
module fx_leaky_link (
    input  logic        clk,
    input  logic        rst_n,
    input  logic        start,
    input  logic [31:0] x_in,
    (* hwgov_class = "link_key" *) input logic [31:0] pair_key,
    input  logic        w_rx_valid,
    input  logic [31:0] w_rx_frame,
    output logic [31:0] w_tx_frame,
    output logic        accepted,
    output logic [3:0]  status
);
  (* hwgov_class = "dyn_operand" *)  logic [31:0] q_q;
  (* hwgov_class = "cipher_state" *) logic [31:0] s_q;
  (* hwgov_class = "link_sealed" *)  logic [31:0] frame_q;
  (* hwgov_class = "link_opened" *)  logic [31:0] rx_q;
  (* hwgov_class = "link_auth" *)    logic        tag_ok_q;

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      q_q      <= '0;
      s_q      <= '0;
      frame_q  <= '0;
      rx_q     <= '0;
      tag_ok_q <= 1'b0;
    end else begin
      if (start) q_q <= rx_q ^ x_in;
      s_q      <= {s_q[30:0], s_q[31]} ^ pair_key;
      frame_q  <= q_q ^ pair_key;
      if (w_rx_valid) rx_q <= w_rx_frame ^ pair_key;
      tag_ok_q <= (w_rx_frame[7:0] == s_q[7:0]);
    end
  end

  assign w_tx_frame = frame_q;
  assign accepted   = tag_ok_q;
  assign status     = pair_key[3:0];
endmodule
