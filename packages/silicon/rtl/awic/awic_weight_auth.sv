// SPDX-License-Identifier: Apache-2.0
// awic_weight_auth — weight load, SHA-256 authentication and lock FSM of the AWIC.
//
//   EMPTY --load--> LOAD --(exactly IMAGE_BYTES bytes, last on the final one)--> HASH --> COMPARE
//   COMPARE --(digest == REF_DIGEST)--> READY            COMPARE --(mismatch)--> WIPE --> LOCKED
//   LOAD --(short/long image)--> WIPE        HASH --(hasher fault)--> WIPE        any --test_mode--> WIPE
//   READY --load (core idle)--> LOAD         LOCKED is absorbing until power-on reset.
//
// Every byte written to the weight store is, in the same cycle, the byte consumed by the hasher
// (formally asserted), so the authenticated digest covers exactly the on-chip image that inference
// later reads: there is no time-of-check / time-of-use gap. WIPE overwrites the whole store with
// zeros before LOCKED, so a locked core holds no weights. The 256-bit comparison is a full XOR/OR
// reduction with no early exit.
module awic_weight_auth #(
    parameter int unsigned  IMAGE_BYTES = 832,
    parameter int unsigned  AW          = 10,
    parameter logic [255:0] REF_DIGEST  = 256'd0
) (
    input  logic          clk,
    input  logic          rst_n,
    input  logic          load_cmd,
    input  logic          core_busy,
    input  logic          test_mode,
    input  logic          wl_valid,
    input  logic [7:0]    wl_data,
    input  logic          wl_last,
    output logic          wl_ready,
    output logic          wmem_we,
    output logic [AW-1:0] wmem_waddr,
    output logic [7:0]    wmem_wdata,
    output logic          weights_ok,
    output logic          locked,
    output logic [2:0]    state_o
);

  typedef enum logic [2:0] {
    WA_EMPTY   = 3'd0,
    WA_LOAD    = 3'd1,
    WA_HASH    = 3'd2,
    WA_COMPARE = 3'd3,
    WA_READY   = 3'd4,
    WA_WIPE    = 3'd5,
    WA_LOCKED  = 3'd6
  } wa_state_t;

  localparam int unsigned   LAST_INDEX = IMAGE_BYTES - 1;
  localparam logic [AW-1:0] LAST_ADDR  = LAST_INDEX[AW-1:0];

  (* hwgov_class = "auth_state" *) wa_state_t state_q;
  logic [AW-1:0] load_cnt_q;
  logic [AW-1:0] wipe_cnt_q;
  logic          digest_match_q;

  // ---------------------------------------------------------------------------------------------
  // Hasher (SHA-256 over the incoming image, in lock-step with the store writes)
  // ---------------------------------------------------------------------------------------------
  logic         sha_start, sha_valid, sha_ready, sha_busy, sha_done;
  logic [255:0] sha_digest;

  sha256_stream u_sha (
      .clk     (clk),
      .rst_n   (rst_n),
      .start   (sha_start),
      .in_valid(sha_valid),
      .in_byte (wl_data),
      .in_last (wl_last),
      .in_ready(sha_ready),
      .busy    (sha_busy),
      .done    (sha_done),
      .digest  (sha_digest)
  );

  logic enter_load, byte_accept, digest_equal;
  assign enter_load   = load_cmd && !core_busy && !test_mode &&
                        ((state_q == WA_EMPTY) || (state_q == WA_READY));
  assign sha_start    = enter_load;
  assign sha_valid    = (state_q == WA_LOAD) && wl_valid;
  assign byte_accept  = sha_valid && sha_ready;
  assign wl_ready     = (state_q == WA_LOAD) && sha_ready;
  assign digest_equal = ~|(sha_digest ^ REF_DIGEST);

  // Store write port: image bytes during LOAD, zeros during WIPE, nothing otherwise.
  always_comb begin
    wmem_we    = 1'b0;
    wmem_waddr = '0;
    wmem_wdata = 8'h00;
    if (byte_accept) begin
      wmem_we    = 1'b1;
      wmem_waddr = load_cnt_q;
      wmem_wdata = wl_data;
    end else if (state_q == WA_WIPE) begin
      wmem_we    = 1'b1;
      wmem_waddr = wipe_cnt_q;
      wmem_wdata = 8'h00;
    end
  end

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state_q        <= WA_EMPTY;
      load_cnt_q     <= '0;
      wipe_cnt_q     <= '0;
      digest_match_q <= 1'b0;
    end else if (test_mode && (state_q != WA_WIPE) && (state_q != WA_LOCKED)) begin
      state_q        <= WA_WIPE;
      wipe_cnt_q     <= '0;
      digest_match_q <= 1'b0;
    end else begin
      case (state_q)
        WA_EMPTY, WA_READY: begin
          if (enter_load) begin
            state_q        <= WA_LOAD;
            load_cnt_q     <= '0;
            digest_match_q <= 1'b0;
          end
        end
        WA_LOAD: begin
          if (byte_accept) begin
            load_cnt_q <= load_cnt_q + 1'b1;
            if (wl_last) begin
              if (load_cnt_q == LAST_ADDR) begin
                state_q <= WA_HASH;
              end else begin
                state_q    <= WA_WIPE;  // short image
                wipe_cnt_q <= '0;
              end
            end else if (load_cnt_q == LAST_ADDR) begin
              state_q    <= WA_WIPE;  // image longer than IMAGE_BYTES
              wipe_cnt_q <= '0;
            end
          end
        end
        WA_HASH: begin
          if (sha_done) begin
            digest_match_q <= digest_equal;
            state_q        <= WA_COMPARE;
          end else if (!sha_busy) begin
            state_q    <= WA_WIPE;  // hasher idle without a digest: fault, fail closed
            wipe_cnt_q <= '0;
          end
        end
        WA_COMPARE: begin
          if (digest_match_q) begin
            state_q <= WA_READY;
          end else begin
            state_q    <= WA_WIPE;
            wipe_cnt_q <= '0;
          end
        end
        WA_WIPE: begin
          if (wipe_cnt_q == LAST_ADDR) begin
            state_q <= WA_LOCKED;
          end else begin
            wipe_cnt_q <= wipe_cnt_q + 1'b1;
          end
        end
        WA_LOCKED: ;
        default: begin
          state_q    <= WA_WIPE;  // illegal encoding (e.g. fault injection): fail closed
          wipe_cnt_q <= '0;
        end
      endcase
    end
  end

  assign weights_ok = (state_q == WA_READY);
  assign locked     = (state_q == WA_LOCKED) || (state_q == WA_WIPE);
  assign state_o    = state_q;

`ifdef FORMAL
  // ----------------------------------------------------------------------------------------------
  // Formal properties (SymbiYosys; the hasher may be replaced by an unconstrained abstraction)
  // ----------------------------------------------------------------------------------------------
  logic f_past_valid = 1'b0;
  always_ff @(posedge clk) f_past_valid <= 1'b1;
  // Start in reset, or as after a flipped bit: the state register at its unused encoding and every other register free.
  // f_upset says that there has been no reset since the start.
  initial assume (!rst_n || (state_q == 3'd7));
  logic f_upset = 1'b1;
  always_ff @(posedge clk) if (!rst_n) f_upset <= 1'b0;

  // The comparison once more, straight from the digest and the reference, in the cycle in which the hasher is done.
  logic f_match;
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) f_match <= 1'b0;
    else if ((state_q == WA_HASH) && sha_done) f_match <= (sha_digest == REF_DIGEST);
  end

  always_comb begin
    if (rst_n) begin
      // Store writes happen only while loading or wiping, and a wipe writes zeros.
      if (wmem_we) assert ((state_q == WA_LOAD) || (state_q == WA_WIPE));
      if (wmem_we && (state_q == WA_WIPE)) assert (wmem_wdata == 8'h00);
      // Every byte written during LOAD comes from the load port in this cycle (the hasher's side: HASHER_PORTS below).
      if (wmem_we && (state_q == WA_LOAD)) assert (sha_valid && sha_ready && (wmem_wdata == wl_data));
      if (wmem_we && (state_q == WA_LOAD)) assert (wmem_waddr == load_cnt_q);
      assert (weights_ok == (state_q == WA_READY));
      assert (locked == ((state_q == WA_WIPE) || (state_q == WA_LOCKED)));
      if (state_q == WA_READY) assert (digest_match_q && f_match);
      if (state_q == WA_COMPARE) assert (digest_match_q == f_match);
      if (state_q == WA_LOAD) assert (load_cnt_q <= LAST_ADDR);
      // Non-vacuity: both outcomes of authentication are reachable.
      cover ((state_q == WA_READY) && !f_upset);
      cover ((state_q == WA_LOCKED) && !f_upset);
    end else begin
      // In reset the store is unauthenticated: nothing is released, accepted or written.
      assert (!weights_ok && !locked && !wl_ready && !wmem_we);
    end
    assert (state_o == state_q);
  end

  always_ff @(posedge clk) begin
    if (f_past_valid && rst_n && $past(rst_n)) begin
      // No step leads to the unused encoding, and out of it there is only the wipe.
      assert (state_q != 3'd7);
      if ($past(state_q) == 3'd7) assert (state_q == WA_WIPE);
      // LOCKED is absorbing.
      if ($past(state_q) == WA_LOCKED) assert (state_q == WA_LOCKED);
      // READY is entered only from COMPARE with a matching digest.
      if ((state_q == WA_READY) && ($past(state_q) != WA_READY))
        assert (($past(state_q) == WA_COMPARE) && $past(digest_match_q));
      // HASH is entered only after exactly IMAGE_BYTES bytes, the last one flagged.
      if ((state_q == WA_HASH) && ($past(state_q) == WA_LOAD))
        assert (($past(load_cnt_q) == LAST_ADDR) && $past(wl_last) && $past(byte_accept));
      // A load always starts at address 0 with a fresh hash, and never while the core computes.
      if ((state_q == WA_LOAD) && ($past(state_q) != WA_LOAD))
        assert ((load_cnt_q == '0) && $past(sha_start) && !$past(core_busy));
      // In order: the address goes up by one with each stored byte and stands still otherwise, so byte i lies at address i.
      if ((state_q == WA_LOAD) && ($past(state_q) == WA_LOAD))
        assert (load_cnt_q == ($past(wmem_we) ? $past(load_cnt_q) + 1'b1 : $past(load_cnt_q)));
      // test_mode always drives the store to wipe-then-lock.
      if ($past(test_mode)) assert ((state_q == WA_WIPE) || (state_q == WA_LOCKED));
      // A mismatch always starts a wipe, and a wipe ends only in LOCKED, after the last address.
      if (($past(state_q) == WA_COMPARE) && !$past(digest_match_q)) assert (state_q == WA_WIPE);
      if ($past(state_q) == WA_WIPE) assert ((state_q == WA_WIPE) || (state_q == WA_LOCKED));
      if ((state_q == WA_LOCKED) && ($past(state_q) != WA_LOCKED))
        assert (($past(state_q) == WA_WIPE) && ($past(wipe_cnt_q) == LAST_ADDR));
    end
  end

  // The wipe clears every byte: follow one address that the solver picks. f_zero says that the last write to it was zero.
  (* anyconst *) logic [AW-1:0] f_addr;
  logic f_zero;
  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) f_zero <= 1'b0;
    else if (wmem_we && (wmem_waddr == f_addr)) f_zero <= (wmem_wdata == 8'h00);
  end
  always_comb begin
    assume (f_addr <= LAST_ADDR);
    if (rst_n) begin
      if (state_q == WA_WIPE) assert (wipe_cnt_q <= LAST_ADDR);
      if ((state_q == WA_WIPE) && (f_addr < wipe_cnt_q)) assert (f_zero);
      if (state_q == WA_LOCKED) assert (f_zero);
    end
  end
`endif

`ifdef HASHER_PORTS
  // What the hasher is really given, and what it really answers. These wires take the names of u_sha's ports, and
  // `flatten` in formal/awic_weight_auth.sby joins the two.
  (* hierconn *) logic         \u_sha.start ;
  (* hierconn *) logic         \u_sha.in_valid ;
  (* hierconn *) logic [7:0]   \u_sha.in_byte ;
  (* hierconn *) logic         \u_sha.in_last ;
  (* hierconn *) logic         \u_sha.in_ready ;
  (* hierconn *) logic         \u_sha.done ;
  (* hierconn *) logic [255:0] \u_sha.digest ;
  always_comb begin
    if (rst_n) begin
      // Lock-step, both ways: the hasher takes a byte exactly when LOAD stores one, and it is the same byte.
      assert ((\u_sha.in_valid && \u_sha.in_ready ) == (wmem_we && (state_q == WA_LOAD)));
      if (wmem_we && (state_q == WA_LOAD)) assert ((\u_sha.in_byte == wmem_wdata) && (\u_sha.in_last == wl_last));
      assert (\u_sha.start == enter_load);
      assert ((\u_sha.done == sha_done) && (\u_sha.digest == sha_digest));
    end
  end
`endif

endmodule
