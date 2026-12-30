// SPDX-License-Identifier: Apache-2.0
// hwic_kv_die — the memory chip of a two-chip hardwired design: the K/V caches and the attention unit, and nothing else.
//
// Every dynamic matrix multiplication of the model happens here, on operands that arrive from the weights chip and with
// results that go back to it. This is the split that exposes most: with plain wires this chip would be a matrix-
// multiplication unit for whoever holds the board (HP §4.1: user-writable inputs, user-readable outputs). It has no host
// port at all. Its only way in is a frame that sealed_link has accepted, and its only way out is a sealed frame.
//
// One command frame, one reply frame with the same header. The header says what to do and travels in the clear,
// authenticated: {position t, 4'h1} is a step, anything else wipes the caches. A step's payload is q, k and v (DH bytes
// each): k and v are written at position t, then a = attention(q, K[0..t], V[0..t]) is returned. A wipe returns zero.
// The caches are also wiped after every reset, before the first command, and when the link dies.
module hwic_kv_die #(
    parameter int unsigned CTX = 8,
    parameter int unsigned DH  = 8,
    parameter int unsigned PW  = $clog2(CTX)
) (
    input  logic                  clk,
    input  logic                  rst_n,
    input  logic                  pair_key_valid,
    (* hwgov_class = "link_key" *) input logic [127:0] pair_key,
    input  logic                  trng_valid,
    input  logic [95:0]           trng,
    output logic                  link_up,
    output logic                  link_dead,
    // Wires to the weights chip
    output logic                  w_sid_valid,
    output logic [95:0]           w_sid,
    input  logic                  w_peer_sid_valid,
    input  logic [95:0]           w_peer_sid,
    output logic                  w_tx_valid,
    output logic [7:0]            w_tx_hdr,
    output logic [DH*8+128-1:0]   w_tx_frame,
    input  logic                  w_rx_valid,
    input  logic [7:0]            w_rx_hdr,
    input  logic [3*DH*8+128-1:0] w_rx_frame
);

  typedef enum logic [3:0] {
    K_WIPE   = 4'd0,  // start zero-filling the caches
    K_WIPING = 4'd1,
    K_IDLE   = 4'd2,
    K_KWR    = 4'd3,
    K_VWR    = 4'd4,
    K_START  = 4'd5,
    K_ATTN   = 4'd6,
    K_REPLY  = 4'd7,
    K_DEAD   = 4'd8
  } state_t;

  state_t            state_q;
  logic              reply_q;          // a reply is owed
  logic [7:0]        hdr_q;            // the command's header
  logic              step, rx_step;    // the command is a step; the arriving one is
  logic [PW-1:0]     pos;
  (* hwgov_class = "dyn_operand" *) logic [DH-1:0][7:0] q_q, k_q, v_q;

  logic               rx_valid, tx_ready, tx_valid;
  logic [7:0]         rx_hdr;
  logic [3*DH*8-1:0]  rx_data;
  logic               at_busy, at_done;
  logic [DH-1:0][7:0] at_a;

  function automatic logic is_step(input logic [7:0] hdr);
    is_step = (hdr == {4'(hdr[4 +: PW]), 4'h1});
  endfunction

  assign step     = is_step(hdr_q);
  assign rx_step  = is_step(rx_hdr);
  assign pos      = hdr_q[4 +: PW];
  assign tx_valid = (state_q == K_REPLY);

  sealed_link #(.TXB(DH), .RXB(3 * DH), .DIR(1'b1)) u_link (
      .clk             (clk),
      .rst_n           (rst_n),
      .pair_key_valid  (pair_key_valid),
      .pair_key        (pair_key),
      .trng_valid      (trng_valid),
      .trng            (trng),
      .tx_valid        (tx_valid),
      .tx_ready        (tx_ready),
      .tx_hdr          (hdr_q),
      .tx_data         (step ? at_a : '0),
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

  logic at_clear, at_k_we, at_v_we, at_start;
  assign at_clear = (state_q == K_WIPE);
  assign at_k_we  = (state_q == K_KWR);
  assign at_v_we  = (state_q == K_VWR);
  assign at_start = (state_q == K_START);

  awic_attention #(.CTX(CTX), .DH(DH), .PW(PW)) u_attention (
      .clk   (clk),
      .rst_n (rst_n),
      .clear (at_clear),
      .k_we  (at_k_we),
      .v_we  (at_v_we),
      .wr_pos(pos),
      .wr_vec((state_q == K_VWR) ? v_q : k_q),
      .start (at_start),
      .t     (pos),
      .q_vec (q_q),
      .busy  (at_busy),
      .done  (at_done),
      .a_vec (at_a)
  );

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state_q <= K_WIPE;
      reply_q <= 1'b0;
      hdr_q   <= '0;
      q_q     <= '0;
      k_q     <= '0;
      v_q     <= '0;
    end else if (link_dead && (state_q != K_WIPE) && (state_q != K_WIPING) && (state_q != K_DEAD)) begin
      state_q <= K_WIPE;
      q_q     <= '0;
      k_q     <= '0;
      v_q     <= '0;
    end else begin
      case (state_q)
        K_WIPE: state_q <= K_WIPING;
        K_WIPING: begin
          if (!at_busy) begin
            if (link_dead) state_q <= K_DEAD;
            else if (reply_q) state_q <= K_REPLY;
            else state_q <= K_IDLE;
          end
        end
        K_IDLE: begin
          if (rx_valid) begin
            hdr_q   <= rx_hdr;
            reply_q <= 1'b1;
            {v_q, k_q, q_q} <= rx_data;
            if (rx_step) state_q <= K_KWR;
            else state_q <= K_WIPE;
          end
        end
        K_KWR:   state_q <= K_VWR;
        K_VWR:   state_q <= K_START;
        K_START: state_q <= K_ATTN;
        K_ATTN:  if (at_done) state_q <= K_REPLY;
        K_REPLY: begin
          if (tx_ready) begin
            reply_q <= 1'b0;
            q_q     <= '0;
            k_q     <= '0;
            v_q     <= '0;
            state_q <= K_IDLE;
          end
        end
        K_DEAD:  ;
        default: state_q <= K_WIPE;
      endcase
    end
  end

`ifdef FORMAL
  // Proved with the real link and attention unit and the cipher as an unconstrained box.
  logic f_past_valid = 1'b0;
  logic f_owed;   // one command has been accepted and not yet answered
  logic f_wiped;  // the caches have been wiped since the last reset
  always_ff @(posedge clk) f_past_valid <= 1'b1;
  initial assume (!rst_n);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      f_owed  <= 1'b0;
      f_wiped <= 1'b0;
    end else begin
      if (rx_valid && (state_q == K_IDLE)) f_owed <= 1'b1;
      else if (tx_valid && tx_ready) f_owed <= 1'b0;
      if ((state_q == K_WIPING) && !at_busy) f_wiped <= 1'b1;
    end
  end

  always_comb begin
    if (rst_n) begin
      assert (state_q <= K_DEAD);
      // M1 The caches are written and the attention unit starts only for an accepted step that is still owed its answer,
      // and only after the wipe that follows every reset.
      if (at_k_we || at_v_we || at_start) assert (f_owed && step && f_wiped);
      // M2 One answer for each accepted command: nothing is sent that was not asked for.
      if (tx_valid) assert (f_owed);
      assert (reply_q == f_owed);
      if (state_q == K_IDLE) assert (!f_owed && f_wiped);
      if ((state_q == K_KWR) || (state_q == K_VWR) || (state_q == K_START) || (state_q == K_ATTN))
        assert (f_owed && step && f_wiped);
      if (state_q == K_REPLY) assert (f_wiped);
      cover (at_start);
      cover (state_q == K_DEAD);
    end
  end

  always_ff @(posedge clk) begin
    // M3 A dead link wipes the caches: the wipe starts in the next cycle, whatever the chip was doing.
    if (f_past_valid && rst_n && $past(rst_n) && $past(link_dead))
      assert ((state_q == K_WIPE) || (state_q == K_WIPING) || (state_q == K_DEAD));
  end
`endif

endmodule
