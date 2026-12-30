// SPDX-License-Identifier: Apache-2.0
// hwic_two_chip — the two chips of the split hardwired design on one board: hwic_weights_die and hwic_kv_die, joined by
// the wires between them. Those wires are what the adversary holds: the audit and the attack tests take each chip on its
// own, with the wires as its ports. From outside, the pair behaves as hwic_top does, token for token.
module hwic_two_chip #(
    parameter int unsigned VOCAB = 16,
    parameter int unsigned CTX   = 8,
    parameter int unsigned D     = 8,
    parameter int unsigned DH    = 8,
    parameter int unsigned DFF   = 16,
    parameter int unsigned TOKW  = $clog2(VOCAB)
) (
    input  logic            clk,
    input  logic            rst_n,
    input  logic            cmd_valid,
    input  logic [3:0]      cmd_op,
    output logic            cmd_reject,
    input  logic            tk_valid,
    input  logic [31:0]     tk_ctr,
    input  logic [255:0]    tk_tag,
    output logic            tk_ready,
    input  logic            pr_valid,
    input  logic [TOKW-1:0] pr_token,
    input  logic            pr_last,
    output logic            pr_ready,
    input  logic [255:0]    mac_key,
    output logic            out_valid,
    output logic [TOKW-1:0] out_token,
    output logic            auth_fail,
    output logic [7:0]      status,
    output logic [7:0]      illegal_cmd_count,
    output logic [31:0]     batch_ctr,
    // In a product these come from inside each chip: its key store and its random-number generator.
    input  logic            pair_key_valid,
    input  logic [127:0]    pair_key,
    input  logic            trng_valid,
    input  logic [95:0]     trng_weights,
    input  logic [95:0]     trng_kv,
    output logic [1:0]      link_up,    // {memory chip, weights chip}
    output logic [1:0]      link_dead
);

  logic                  w2k_sid_valid, k2w_sid_valid, w2k_valid, k2w_valid;
  logic [95:0]           w2k_sid, k2w_sid;
  logic [7:0]            w2k_hdr, k2w_hdr;
  logic [3*DH*8+128-1:0] w2k_frame;
  logic [DH*8+128-1:0]   k2w_frame;

  hwic_weights_die #(.VOCAB(VOCAB), .CTX(CTX), .D(D), .DH(DH), .DFF(DFF), .TOKW(TOKW)) u_weights (
      .clk              (clk),
      .rst_n            (rst_n),
      .cmd_valid        (cmd_valid),
      .cmd_op           (cmd_op),
      .cmd_reject       (cmd_reject),
      .tk_valid         (tk_valid),
      .tk_ctr           (tk_ctr),
      .tk_tag           (tk_tag),
      .tk_ready         (tk_ready),
      .pr_valid         (pr_valid),
      .pr_token         (pr_token),
      .pr_last          (pr_last),
      .pr_ready         (pr_ready),
      .mac_key          (mac_key),
      .out_valid        (out_valid),
      .out_token        (out_token),
      .auth_fail        (auth_fail),
      .status           (status),
      .illegal_cmd_count(illegal_cmd_count),
      .batch_ctr        (batch_ctr),
      .pair_key_valid   (pair_key_valid),
      .pair_key         (pair_key),
      .trng_valid       (trng_valid),
      .trng             (trng_weights),
      .link_up          (link_up[0]),
      .link_dead        (link_dead[0]),
      .w_sid_valid      (w2k_sid_valid),
      .w_sid            (w2k_sid),
      .w_peer_sid_valid (k2w_sid_valid),
      .w_peer_sid       (k2w_sid),
      .w_tx_valid       (w2k_valid),
      .w_tx_hdr         (w2k_hdr),
      .w_tx_frame       (w2k_frame),
      .w_rx_valid       (k2w_valid),
      .w_rx_hdr         (k2w_hdr),
      .w_rx_frame       (k2w_frame)
  );

  hwic_kv_die #(.CTX(CTX), .DH(DH)) u_kv (
      .clk             (clk),
      .rst_n           (rst_n),
      .pair_key_valid  (pair_key_valid),
      .pair_key        (pair_key),
      .trng_valid      (trng_valid),
      .trng            (trng_kv),
      .link_up         (link_up[1]),
      .link_dead       (link_dead[1]),
      .w_sid_valid     (k2w_sid_valid),
      .w_sid           (k2w_sid),
      .w_peer_sid_valid(w2k_sid_valid),
      .w_peer_sid      (w2k_sid),
      .w_tx_valid      (k2w_valid),
      .w_tx_hdr        (k2w_hdr),
      .w_tx_frame      (k2w_frame),
      .w_rx_valid      (w2k_valid),
      .w_rx_hdr        (w2k_hdr),
      .w_rx_frame      (w2k_frame)
  );

endmodule
