// SPDX-License-Identifier: Apache-2.0
// hwic_weights_die — the weights chip of a two-chip hardwired design: hwic_top with its attention unit on another chip.
//
// The command port, the batch gate, the hardwired weights and the token output are those of hwic_top. The sequencer is
// hwic_core_split, generated from awic_core: the same code with the attention unit's ports brought out. Here those
// ports become frames on a sealed_link to hwic_kv_die: one frame carries q, k and v of a position, the reply carries
// the attended vector. Nothing else leaves this chip but the token.
//
// Without a live link the batch gate grants nothing. If the link dies during a batch, the core is erased and the chip
// stays silent until a reset.
module hwic_weights_die #(
    parameter int unsigned VOCAB = 16,
    parameter int unsigned CTX   = 8,
    parameter int unsigned D     = 8,
    parameter int unsigned DH    = 8,
    parameter int unsigned DFF   = 16,
    parameter int unsigned TOKW  = $clog2(VOCAB)
) (
    input  logic                  clk,
    input  logic                  rst_n,
    input  logic                  cmd_valid,
    input  logic [3:0]            cmd_op,
    output logic                  cmd_reject,
    input  logic                  tk_valid,
    input  logic [31:0]           tk_ctr,
    input  logic [255:0]          tk_tag,
    output logic                  tk_ready,
    input  logic                  pr_valid,
    input  logic [TOKW-1:0]       pr_token,
    input  logic                  pr_last,
    output logic                  pr_ready,
    input  logic [255:0]          mac_key,
    output logic                  out_valid,
    output logic [TOKW-1:0]       out_token,
    output logic                  auth_fail,
    output logic [7:0]            status,
    output logic [7:0]            illegal_cmd_count,
    output logic [31:0]           batch_ctr,
    // The link to the memory chip
    input  logic                  pair_key_valid,
    (* hwgov_class = "link_key" *) input logic [127:0] pair_key,
    input  logic                  trng_valid,
    input  logic [95:0]           trng,
    output logic                  link_up,
    output logic                  link_dead,
    output logic                  w_sid_valid,
    output logic [95:0]           w_sid,
    input  logic                  w_peer_sid_valid,
    input  logic [95:0]           w_peer_sid,
    output logic                  w_tx_valid,
    output logic [7:0]            w_tx_hdr,
    output logic [3*DH*8+128-1:0] w_tx_frame,
    input  logic                  w_rx_valid,
    input  logic [7:0]            w_rx_hdr,
    input  logic [DH*8+128-1:0]   w_rx_frame
);

  localparam int unsigned IMAGE_BYTES = VOCAB * D + CTX * D + 3 * DH * D + D * DH + DFF * D + D * DFF + VOCAB * D;
  localparam int unsigned AW          = $clog2(IMAGE_BYTES);
  localparam int unsigned LENW        = $clog2(CTX + 1);
  localparam int unsigned PW          = $clog2(CTX);
  localparam logic [2:0]  WA_READY    = 3'd4;  // status encoding shared with awic_top

  logic       core_busy, core_done, grant, link_ok;
  logic [2:0] gate_state;
  logic       legal_op, run_cmd, erase_cmd, reject_now;

  assign link_ok    = link_up && !link_dead;
  assign legal_op   = (cmd_op == awic_pkg::OP_RUN) || (cmd_op == awic_pkg::OP_ERASE);
  assign run_cmd    = cmd_valid && (cmd_op == awic_pkg::OP_RUN) && !core_busy && (gate_state == 3'd0) && link_ok;
  assign erase_cmd  = cmd_valid && (cmd_op == awic_pkg::OP_ERASE);
  assign reject_now = cmd_valid && (!legal_op || !(run_cmd || erase_cmd));

  logic       cmd_reject_q;
  logic [7:0] illegal_cnt_q;
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      cmd_reject_q  <= 1'b0;
      illegal_cnt_q <= '0;
    end else begin
      cmd_reject_q <= reject_now;
      if (reject_now && (illegal_cnt_q != 8'hff)) illegal_cnt_q <= illegal_cnt_q + 8'd1;
    end
  end

  logic [AW-1:0] rom_raddr;
  logic [7:0]    rom_rdata;
  hwic_weight_rom #(.AW(AW)) u_rom (
      .clk  (clk),
      .raddr(rom_raddr),
      .rdata(rom_rdata)
  );

  logic [CTX-1:0][TOKW-1:0] prompt_tokens;
  logic [LENW-1:0]          prompt_len;
  logic [31:0]              expected_ctr;

  awic_batch_gate #(.VOCAB(VOCAB), .CTX(CTX), .TOKW(TOKW), .LENW(LENW)) u_gate (
      .clk          (clk),
      .rst_n        (rst_n),
      .run_cmd      (run_cmd),
      .erase_cmd    (erase_cmd),
      .weights_ok   (link_ok),
      .mac_key      (mac_key),
      .tk_valid     (tk_valid),
      .tk_ctr       (tk_ctr),
      .tk_tag       (tk_tag),
      .tk_ready     (tk_ready),
      .pr_valid     (pr_valid),
      .pr_token     (pr_token),
      .pr_last      (pr_last),
      .pr_ready     (pr_ready),
      .core_done    (core_done),
      .grant        (grant),
      .prompt_tokens(prompt_tokens),
      .prompt_len   (prompt_len),
      .auth_fail    (auth_fail),
      .expected_ctr (expected_ctr),
      .state_o      (gate_state)
  );

  logic               at_clear, at_k_we, at_v_we, at_start, at_busy, at_done_q;
  logic [PW-1:0]      at_pos;
  logic [DH-1:0][7:0] at_wr_vec, at_q_vec;
  (* hwgov_class = "dyn_result" *) logic [DH-1:0][7:0] at_a_q;

  hwic_core_split #(
      .VOCAB(VOCAB), .CTX(CTX), .D(D), .DH(DH), .DFF(DFF),
      .TOKW(TOKW), .LENW(LENW), .PW(PW), .AW(AW)
  ) u_core (
      .clk          (clk),
      .rst_n        (rst_n),
      .start        (grant),
      .erase        (erase_cmd || link_dead),
      .prompt_tokens(prompt_tokens),
      .prompt_len   (prompt_len),
      .wmem_raddr   (rom_raddr),
      .wmem_rdata   (rom_rdata),
      .out_valid    (out_valid),
      .out_token    (out_token),
      .busy         (core_busy),
      .done         (core_done),
      .at_clear     (at_clear),
      .at_k_we      (at_k_we),
      .at_v_we      (at_v_we),
      .at_start     (at_start),
      .at_pos       (at_pos),
      .at_wr_vec    (at_wr_vec),
      .at_q_vec     (at_q_vec),
      .at_busy      (at_busy),
      .at_done      (at_done_q),
      .at_a         (at_a_q)
  );

  // ---------------------------------------------------------------------------------------------
  // The attention unit, over the link: collect k, v and q of a position, send them, wait for the reply. A clear is a
  // command of its own; it can come at any time, and then the reply of a step still under way is dropped.
  // ---------------------------------------------------------------------------------------------
  (* hwgov_class = "dyn_operand" *) logic [DH-1:0][7:0] k_buf_q, v_buf_q;
  logic            clear_req_q, step_req_q, waiting_q, step_sent_q;
  logic [7:0]      hdr_sent_q;
  logic            tx_valid, tx_ready, rx_valid;
  logic [7:0]      tx_hdr, rx_hdr;
  logic [DH*8-1:0] rx_data;

  assign tx_valid = !waiting_q && (clear_req_q || step_req_q);
  assign tx_hdr   = clear_req_q ? 8'h00 : {4'(at_pos), 4'h1};
  assign at_busy  = clear_req_q || step_req_q || waiting_q;

  sealed_link #(.TXB(3 * DH), .RXB(DH), .DIR(1'b0)) u_link (
      .clk             (clk),
      .rst_n           (rst_n),
      .pair_key_valid  (pair_key_valid),
      .pair_key        (pair_key),
      .trng_valid      (trng_valid),
      .trng            (trng),
      .tx_valid        (tx_valid),
      .tx_ready        (tx_ready),
      .tx_hdr          (tx_hdr),
      .tx_data         (clear_req_q ? '0 : {v_buf_q, k_buf_q, at_q_vec}),
      .rx_valid        (rx_valid),
      .rx_hdr          (rx_hdr),
      .rx_data         (rx_data),
      .up              (link_up),
      .dead            (link_dead),
      .w_sid_valid     (w_sid_valid),
      .w_sid           (w_sid),
      .w_peer_sid_valid(w_peer_sid_valid),
      .w_peer_sid      (w_peer_sid),
      .w_tx_valid      (w_tx_valid),
      .w_tx_hdr        (w_tx_hdr),
      .w_tx_frame      (w_tx_frame),
      .w_rx_valid      (w_rx_valid),
      .w_rx_hdr        (w_rx_hdr),
      .w_rx_frame      (w_rx_frame)
  );

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      k_buf_q     <= '0;
      v_buf_q     <= '0;
      at_a_q      <= '0;
      at_done_q   <= 1'b0;
      clear_req_q <= 1'b0;
      step_req_q  <= 1'b0;
      waiting_q   <= 1'b0;
      step_sent_q <= 1'b0;
      hdr_sent_q  <= '0;
    end else begin
      at_done_q <= 1'b0;
      if (at_k_we) k_buf_q <= at_wr_vec;
      if (at_v_we) v_buf_q <= at_wr_vec;
      if (at_start) step_req_q <= 1'b1;
      if (tx_valid && tx_ready) begin
        waiting_q   <= 1'b1;
        step_sent_q <= !clear_req_q;
        hdr_sent_q  <= tx_hdr;
        clear_req_q <= 1'b0;
        step_req_q  <= 1'b0;
        k_buf_q     <= '0;
        v_buf_q     <= '0;
      end
      if (rx_valid) begin
        waiting_q <= 1'b0;
        if (step_sent_q && (rx_hdr == hdr_sent_q) && !clear_req_q && !at_clear) begin
          {at_a_q}  <= rx_data;
          at_done_q <= 1'b1;
        end
      end
      if (at_clear || link_dead) begin
        clear_req_q <= !link_dead;
        step_req_q  <= 1'b0;
        k_buf_q     <= '0;
        v_buf_q     <= '0;
        at_a_q      <= '0;
        at_done_q   <= 1'b0;
      end
    end
  end

  assign cmd_reject        = cmd_reject_q;
  assign illegal_cmd_count = illegal_cnt_q;
  assign status            = {WA_READY, gate_state, core_busy, link_dead};
  assign batch_ctr         = expected_ctr;

endmodule
