// SPDX-License-Identifier: Apache-2.0
// sealed_link — one chip's end of an encrypted, authenticated link to one other chip.
//
// *The Feasibility of a Hardwired Pause* §4.2-4.3: when attention operands or results cross between chips, whoever holds
// the board can inject and export them, which turns inference hardware into a matrix-multiplication unit. The paper
// names two fixes: one sealed package, or encrypted and authenticated traffic with the keys on each chip. This is the
// second. No host, driver or operator takes part: the key and the session numbers come from inside the chips.
//
// Every frame is Ascon-AEAD128 (ascon_frame.sv) under a pair key that only the two chips hold:
//   nonce            = this session's number of the SENDER (96 bits) || DIR of the sender, frame counter (31 bits)
//   associated data  = this session's number of the RECEIVER (96 bits) || header byte, which travels in the clear
// The session number is drawn from the chip's own random-number generator at every reset and sent in the clear. The
// sender's own number keeps a nonce from ever repeating, whatever is replayed to it; the receiver's own number makes
// every frame of an earlier session fail. The direction bit stops a frame from being reflected.
//
// Fail-stop: the first frame that isn't exactly the next one (wrong tag, too early, or during another frame) sets `dead`,
// and so does the key store when it withdraws the key (tamper). Only a reset clears `dead`. A dead end sends nothing,
// accepts nothing and shows nothing. Timing depends on the frame sizes and on when the chip asks to send, never on a
// payload.
module sealed_link #(
    parameter int unsigned TXB = 24,    // payload bytes this end sends
    parameter int unsigned RXB = 8,     // payload bytes this end receives
    parameter bit          DIR = 1'b0   // direction bit of the frames this end sends; the other end has the opposite
) (
    input  logic                 clk,
    input  logic                 rst_n,
    // From inside the chip. The link stays down until the key store holds a pair key (blank fuses give none) and the
    // random-number generator says its bits are good; those bits are then taken once, for this session.
    input  logic                 pair_key_valid,
    (* hwgov_class = "link_key" *) input logic [127:0] pair_key,
    input  logic                 trng_valid,
    input  logic [95:0]          trng,
    // Payload side
    input  logic                 tx_valid,
    output logic                 tx_ready,
    input  logic [7:0]           tx_hdr,
    input  logic [TXB*8-1:0]     tx_data,
    output logic                 rx_valid,
    output logic [7:0]           rx_hdr,
    output logic [RXB*8-1:0]     rx_data,
    output logic                 up,
    output logic                 dead,
    // Wires to the other chip: the adversary reads and drives these
    output logic                 w_sid_valid,
    output logic [95:0]          w_sid,
    input  logic                 w_peer_sid_valid,
    input  logic [95:0]          w_peer_sid,
    output logic                 w_tx_valid,
    output logic [7:0]           w_tx_hdr,
    output logic [TXB*8+128-1:0] w_tx_frame,  // tag, ciphertext
    input  logic                 w_rx_valid,
    input  logic [7:0]           w_rx_hdr,
    input  logic [RXB*8+128-1:0] w_rx_frame
);

  localparam logic [30:0] CTR_MAX = '1;

  // ---------------------------------------------------------------------------------------------
  // Session numbers: each is taken once per reset and then holds.
  // ---------------------------------------------------------------------------------------------
  logic        sid_valid_q, up_q, dead_q, refused;
  logic [95:0] sid_q, peer_sid_q;
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      sid_valid_q <= 1'b0;
      sid_q       <= '0;
      up_q        <= 1'b0;
      peer_sid_q  <= '0;
    end else begin
      if (!sid_valid_q) begin
        if (pair_key_valid && trng_valid) begin
          sid_valid_q <= 1'b1;
          sid_q       <= trng;
        end
      end else if (!up_q && w_peer_sid_valid) begin
        up_q       <= 1'b1;
        peer_sid_q <= w_peer_sid;
      end
    end
  end

  // ---------------------------------------------------------------------------------------------
  // Sending: one frame at a time. The counter moves when the nonce is used, not when the frame is out.
  // ---------------------------------------------------------------------------------------------
  logic             tx_start, tx_busy_q, tx_done, tx_engine_busy, w_tx_valid_q;
  logic [30:0]      tx_ctr_q;
  logic [7:0]       tx_hdr_q, w_tx_hdr_q;
  logic [TXB*8-1:0] tx_ct;
  logic [127:0]     tx_tag;
  (* hwgov_class = "link_sealed" *) logic [TXB*8+128-1:0] frame_q;

  assign tx_ready = up_q && !dead_q && !tx_busy_q && !tx_engine_busy && (tx_ctr_q != CTR_MAX);
  assign tx_start = tx_valid && tx_ready;

  ascon_frame #(.NB(TXB), .DEC(1'b0)) u_seal (
      .clk   (clk),
      .rst_n (rst_n),
      .start (tx_start),
      .key   (pair_key),
      .nonce ({DIR, tx_ctr_q, sid_q}),
      .ad    ({tx_hdr, peer_sid_q}),
      .data  (tx_data),
      .busy  (tx_engine_busy),
      .done  (tx_done),
      .result(tx_ct),
      .tag   (tx_tag)
  );

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      tx_busy_q    <= 1'b0;
      tx_ctr_q     <= '0;
      tx_hdr_q     <= '0;
      w_tx_valid_q <= 1'b0;
      w_tx_hdr_q   <= '0;
      frame_q      <= '0;
    end else begin
      w_tx_valid_q <= 1'b0;
      w_tx_hdr_q   <= '0;
      frame_q      <= '0;
      if (tx_start) begin
        tx_busy_q <= 1'b1;
        tx_ctr_q  <= tx_ctr_q + 31'd1;
        tx_hdr_q  <= tx_hdr;
      end else if (tx_busy_q && tx_done) begin
        tx_busy_q <= 1'b0;
        if (!dead_q && !refused) begin
          w_tx_valid_q <= 1'b1;
          w_tx_hdr_q   <= tx_hdr_q;
          frame_q      <= {tx_tag, tx_ct};
        end
      end
    end
  end

  // ---------------------------------------------------------------------------------------------
  // Receiving: a payload leaves this module only in the cycle after its tag matched.
  // ---------------------------------------------------------------------------------------------
  logic             rx_start, rx_busy_q, rx_done, rx_engine_busy, rx_valid_q;
  logic [30:0]      rx_ctr_q;
  logic [7:0]       rx_hdr_in_q, rx_hdr_q;
  logic [127:0]     rx_tag_q, rx_tag;
  logic [RXB*8-1:0] rx_pt;
  logic             tag_ok;
  (* hwgov_class = "link_auth" *)   logic accept;
  (* hwgov_class = "link_opened" *) logic [RXB*8-1:0] rx_data_q;

  assign rx_start = w_rx_valid && up_q && !dead_q && !rx_busy_q && !rx_engine_busy && (rx_ctr_q != CTR_MAX);
  assign tag_ok   = ~|(rx_tag ^ rx_tag_q);
  assign accept   = rx_busy_q && rx_done && !dead_q && !w_rx_valid && pair_key_valid && tag_ok;
  // Anything but the next frame, in its turn, ends the session; so does losing the key.
  assign refused  = (w_rx_valid && !rx_start) || (rx_busy_q && rx_done && !accept) || (sid_valid_q && !pair_key_valid);

  ascon_frame #(.NB(RXB), .DEC(1'b1)) u_open (
      .clk   (clk),
      .rst_n (rst_n),
      .start (rx_start),
      .key   (pair_key),
      .nonce ({!DIR, rx_ctr_q, peer_sid_q}),
      .ad    ({w_rx_hdr, sid_q}),
      .data  (w_rx_frame[RXB*8-1:0]),
      .busy  (rx_engine_busy),
      .done  (rx_done),
      .result(rx_pt),
      .tag   (rx_tag)
  );

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      rx_busy_q   <= 1'b0;
      rx_ctr_q    <= '0;
      rx_hdr_in_q <= '0;
      rx_tag_q    <= '0;
      rx_valid_q  <= 1'b0;
      rx_hdr_q    <= '0;
      rx_data_q   <= '0;
      dead_q      <= 1'b0;
    end else begin
      rx_valid_q <= accept;
      rx_hdr_q   <= accept ? rx_hdr_in_q : '0;
      rx_data_q  <= accept ? rx_pt : '0;
      if (rx_start) begin
        rx_busy_q   <= 1'b1;
        rx_hdr_in_q <= w_rx_hdr;
        rx_tag_q    <= w_rx_frame[RXB*8+128-1:RXB*8];
      end else if (rx_busy_q && rx_done) begin
        rx_busy_q <= 1'b0;
        rx_tag_q  <= '0;
      end
      if (accept) rx_ctr_q <= rx_ctr_q + 31'd1;
      if (refused) dead_q <= 1'b1;
    end
  end

  assign rx_valid    = rx_valid_q;
  assign rx_hdr      = rx_hdr_q;
  assign rx_data     = rx_data_q;
  assign up          = up_q;
  assign dead        = dead_q;
  assign w_sid_valid = sid_valid_q;
  assign w_sid       = sid_q;
  assign w_tx_valid  = w_tx_valid_q;
  assign w_tx_hdr    = w_tx_hdr_q;
  assign w_tx_frame  = frame_q;

`ifdef FORMAL
  // Proved with ascon_frame as an unconstrained box (formal/stubs/stub_ascon_frame.sv): whatever the cipher returns.
  logic        f_past_valid = 1'b0;
  logic        f_nonce_used;   // a nonce has been used in this session
  logic [30:0] f_nonce_last;   // the last one
  logic [31:0] f_accepted;     // frames accepted in this session
  logic        f_refused;      // a frame has been refused in this session, or the key withdrawn
  always_ff @(posedge clk) f_past_valid <= 1'b1;
  initial assume (!rst_n);
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      f_nonce_used <= 1'b0;
      f_nonce_last <= '0;
      f_accepted   <= '0;
      f_refused    <= 1'b0;
    end else begin
      if (tx_start) begin
        f_nonce_used <= 1'b1;
        f_nonce_last <= tx_ctr_q;
      end
      if (accept) f_accepted <= f_accepted + 32'd1;
      if (refused) f_refused <= 1'b1;
    end
  end

  always_comb begin
    if (rst_n) begin
      // L1 No nonce is used twice in a session: each frame's counter is above every earlier one, and it never wraps.
      if (f_nonce_used) assert (tx_ctr_q > f_nonce_last);
      else assert (tx_ctr_q == '0);
      if (tx_start) assert (up_q && sid_valid_q && !dead_q && (tx_ctr_q != CTR_MAX));
      // L2 Each accepted frame moves the expected counter by one, so no frame is accepted twice or out of order.
      assert ({1'b0, rx_ctr_q} == f_accepted);
      if (rx_busy_q) assert (rx_ctr_q != CTR_MAX);  // so that the counter never wraps
      // L3 Fail-stop: a refused frame or a withdrawn key means dead, and dead means silent.
      assert (dead_q == f_refused);
      if (dead_q) assert (!tx_ready && !rx_start && !accept && !w_tx_valid && !rx_valid);
      // L4 Nothing is shown outside a valid cycle, on the wire or inside the chip.
      if (!w_tx_valid) assert ((w_tx_frame == '0) && (w_tx_hdr == '0));
      if (!rx_valid) assert ((rx_data == '0) && (rx_hdr == '0));
      if (up_q) assert (sid_valid_q);
      cover (w_tx_valid && (tx_ctr_q == 31'd2));
      cover (rx_valid && (rx_ctr_q == 31'd2));
      cover (dead);
    end
  end

  always_ff @(posedge clk) begin
    if (f_past_valid && rst_n && $past(rst_n)) begin
      // The session numbers and the dead state hold until the next reset.
      if ($past(sid_valid_q)) assert (sid_valid_q && (sid_q == $past(sid_q)));
      if ($past(up_q)) assert (up_q && (peer_sid_q == $past(peer_sid_q)));
      if ($past(dead_q)) assert (dead_q && !w_tx_valid);
      // L5 The wire carries the cipher's output of the cycle before, and nothing else.
      if (w_tx_valid) assert ($past(tx_done) && (w_tx_frame == $past({tx_tag, tx_ct})));
      // L6 A payload is released only for a frame whose tag matched, and it is that frame's.
      if (rx_valid) assert ($past(rx_done) && ($past(rx_tag) == $past(rx_tag_q)) && (rx_data == $past(rx_pt)));
      if (rx_valid) assert ((rx_hdr == $past(rx_hdr_in_q)) && !$past(dead_q));
    end
  end
`endif

endmodule
