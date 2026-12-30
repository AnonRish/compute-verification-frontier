// SPDX-License-Identifier: Apache-2.0
// ascon_frame — Ascon-AEAD128 (NIST SP 800-232) over one frame of fixed size: NB payload bytes and 13 bytes of
// associated data. DEC = 0 encrypts, DEC = 1 decrypts. One permutation round a cycle; the cycle count depends on NB
// only, never on the data.
//
// Pulse `start` with nonce, ad and data valid; they are sampled that cycle. `key` must hold until `done`. `done` pulses
// for one cycle when `result` and `tag` are valid; both are zero in every other cycle. The caller compares the tag:
// a decrypted result is unverified until it has. Byte 0 of every field is bits [7:0], as in the standard.
// hwgov.interconnect.sealed_link is the reference.
//
// Encrypting, `result` is read out of the cipher state after it has absorbed the payload, and in no other way: a path
// from the payload to the wire that misses `cipher_state` is a bug, and audit rule R6 looks for one.
module ascon_frame #(
    parameter int unsigned NB  = 25,
    parameter bit          DEC = 1'b0
) (
    input  logic            clk,
    input  logic            rst_n,
    input  logic            start,
    input  logic [127:0]    key,
    input  logic [127:0]    nonce,
    input  logic [103:0]    ad,
    input  logic [NB*8-1:0] data,
    output logic            busy,
    output logic            done,
    output logic [NB*8-1:0] result,
    output logic [127:0]    tag
);

  // The payload in 16-byte blocks. The last one is never full: LAST_B < 16 payload bytes, then the padding.
  localparam int unsigned   LAST_B    = NB % 16;
  localparam int unsigned   BLOCKS    = NB / 16 + 1;
  localparam int unsigned   BW        = (BLOCKS > 1) ? $clog2(BLOCKS) : 1;
  localparam int unsigned   LAST_I    = BLOCKS - 1;
  localparam logic [BW-1:0] LAST      = LAST_I[BW-1:0];
  localparam int unsigned   PADW      = BLOCKS * 128;
  localparam logic [127:0]  LAST_PAD  = 128'd1 << (LAST_B * 8);  // the byte 0x01 after the payload
  localparam logic [127:0]  LAST_MASK = LAST_PAD - 128'd1;       // the payload bytes of the last block
  localparam logic [63:0]   IV        = 64'h0000_1000_808c_0001;
  localparam logic [63:0]   DSEP      = 64'h8000_0000_0000_0000;
  localparam logic [7:0]    RC_P12    = 8'hf0;
  localparam logic [7:0]    RC_P8     = 8'hb4;
  localparam logic [7:0]    RC_LAST   = 8'h4b;

  typedef enum logic [2:0] {
    F_IDLE = 3'd0,
    F_INIT = 3'd1,  // p12 over IV, key and nonce
    F_AD   = 3'd2,  // p8 after the associated data
    F_DATA = 3'd3,  // absorb one block
    F_PERM = 3'd4,  // p8 between two blocks
    F_FIN  = 3'd5,  // p12 before the tag
    F_DONE = 3'd6
  } state_t;

  state_t           state_q;
  logic [7:0]       rc_q;
  logic [BW-1:0]    blk_q;
  logic [103:0]     ad_q;
  logic [PADW-1:0]  in_q;   // payload still to be absorbed, the current block in the low 128 bits
  logic [NB*8-1:0]  out_q;
  (* hwgov_class = "cipher_state" *) logic [319:0] s_q;  // the five words of the state, x0 in bits [63:0]

  function automatic logic [63:0] ror(input logic [63:0] x, input int unsigned n);
    ror = (x >> n) | (x << (64 - n));
  endfunction

  // One round of the permutation: constant, substitution, linear diffusion.
  function automatic logic [319:0] ascon_round(input logic [319:0] s, input logic [7:0] rc);
    logic [63:0] x0, x1, x2, x3, x4, t0, t1, t2, t3, t4;
    x0 = s[63:0] ^ s[319:256];
    x1 = s[127:64];
    x2 = s[191:128] ^ {56'd0, rc} ^ s[127:64];
    x3 = s[255:192];
    x4 = s[319:256] ^ s[255:192];
    t0 = x0 ^ (~x1 & x2);
    t1 = x1 ^ (~x2 & x3);
    t2 = x2 ^ (~x3 & x4);
    t3 = x3 ^ (~x4 & x0);
    t4 = x4 ^ (~x0 & x1);
    t1 = t1 ^ t0;
    t0 = t0 ^ t4;
    t3 = t3 ^ t2;
    t2 = ~t2;
    ascon_round[63:0]    = t0 ^ ror(t0, 19) ^ ror(t0, 28);
    ascon_round[127:64]  = t1 ^ ror(t1, 61) ^ ror(t1, 39);
    ascon_round[191:128] = t2 ^ ror(t2, 1) ^ ror(t2, 6);
    ascon_round[255:192] = t3 ^ ror(t3, 10) ^ ror(t3, 17);
    ascon_round[319:256] = t4 ^ ror(t4, 7) ^ ror(t4, 41);
  endfunction

  logic [319:0] rnd;
  logic         last_round, is_last;
  logic [7:0]   rc_next;
  assign rnd        = ascon_round(s_q, rc_q);
  assign last_round = (rc_q == RC_LAST);
  assign rc_next    = rc_q - 8'h0f;
  assign is_last    = (blk_q == LAST);

  // Encrypting, the state takes state ^ payload; decrypting, it takes the ciphertext itself.
  logic [127:0]  rate, blk_mask, blk_in, absorbed;
  logic          out_we;  // block out_i of the result is ready
  logic [BW-1:0] out_i;
  assign rate     = s_q[127:0];
  assign blk_mask = is_last ? LAST_MASK : '1;
  assign blk_in   = in_q[127:0] & blk_mask;
  if (DEC) begin : g_dec
    assign absorbed = (rate & ~blk_mask) | blk_in;
    assign out_we   = (state_q == F_DATA);
    assign out_i    = blk_q;
  end else begin : g_enc
    logic          absorbed_q;  // the cycle after F_DATA: the state holds the ciphertext block
    logic [BW-1:0] absorbed_i_q;
    always_ff @(posedge clk or negedge rst_n) begin
      if (!rst_n) begin
        absorbed_q   <= 1'b0;
        absorbed_i_q <= '0;
      end else begin
        absorbed_q   <= (state_q == F_DATA);
        absorbed_i_q <= blk_q;
      end
    end
    assign absorbed = rate ^ blk_in;
    assign out_we   = absorbed_q;
    assign out_i    = absorbed_i_q;
  end

  logic [PADW-1:0] in_next;
  if (BLOCKS > 1) begin : g_blocks
    assign in_next = {128'd0, in_q[PADW-1:128]};
  end else begin : g_block
    assign in_next = '0;
  end

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      out_q <= '0;
    end else if (state_q == F_DONE) begin
      out_q <= '0;
    end else if (out_we) begin
      for (int unsigned i = 0; i < NB * 8; i++) begin
        if (out_i == BW'(i / 128)) out_q[i] <= rate[i % 128] ^ (DEC && blk_in[i % 128]);
      end
    end
  end

  always_ff @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      state_q <= F_IDLE;
      rc_q    <= '0;
      blk_q   <= '0;
      ad_q    <= '0;
      s_q     <= '0;
      in_q    <= '0;
    end else begin
      case (state_q)
        F_IDLE: begin
          if (start) begin
            s_q     <= {nonce, key, IV};
            in_q    <= PADW'(data);
            ad_q    <= ad;
            blk_q   <= '0;
            rc_q    <= RC_P12;
            state_q <= F_INIT;
          end
        end
        F_INIT: begin
          s_q  <= rnd;
          rc_q <= rc_next;
          if (last_round) begin
            // The key again, and the one padded block of associated data (13 bytes, then 0x01).
            s_q     <= rnd ^ {key, 64'd0, 24'h00_0001, ad_q};
            rc_q    <= RC_P8;
            state_q <= F_AD;
          end
        end
        F_AD: begin
          s_q  <= rnd;
          rc_q <= rc_next;
          if (last_round) begin
            s_q     <= rnd ^ {DSEP, 256'd0};
            state_q <= F_DATA;
          end
        end
        F_DATA: begin
          s_q  <= {s_q[319:128], absorbed};
          in_q <= in_next;
          if (is_last) begin
            s_q     <= {s_q[319:128] ^ {64'd0, key}, absorbed ^ LAST_PAD};
            rc_q    <= RC_P12;
            state_q <= F_FIN;
          end else begin
            blk_q   <= blk_q + 1'b1;
            rc_q    <= RC_P8;
            state_q <= F_PERM;
          end
        end
        F_PERM: begin
          s_q  <= rnd;
          rc_q <= rc_next;
          if (last_round) state_q <= F_DATA;
        end
        F_FIN: begin
          s_q  <= rnd;
          rc_q <= rc_next;
          if (last_round) begin
            s_q     <= rnd ^ {key, 192'd0};
            state_q <= F_DONE;
          end
        end
        F_DONE: begin
          s_q     <= '0;
          ad_q    <= '0;
          state_q <= F_IDLE;
        end
        default: state_q <= F_IDLE;
      endcase
    end
  end

  assign busy   = (state_q != F_IDLE);
  assign done   = (state_q == F_DONE);
  assign result = done ? out_q : '0;
  assign tag    = done ? s_q[319:192] : '0;

endmodule
