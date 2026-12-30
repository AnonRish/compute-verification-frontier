// SPDX-License-Identifier: Apache-2.0
// Formal abstraction of ascon_frame: unconstrained outputs every cycle, as stub_hmac_sha256.sv does for the MAC. What is
// proved of sealed_link against it holds whatever the cipher returns, so it rests on the link's own logic only. That
// the real block is Ascon-AEAD128 is checked by simulation (tests/m1_awic/test_sealed_link.py).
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
  (* anyseq *) logic            f_busy;
  (* anyseq *) logic            f_done;
  (* anyseq *) logic [NB*8-1:0] f_result;
  (* anyseq *) logic [127:0]    f_tag;
  assign busy   = f_busy;
  assign done   = f_done;
  assign result = f_result;
  assign tag    = f_tag;
endmodule
