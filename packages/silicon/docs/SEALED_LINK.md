# A sealed link between the chips of a hardwired model

**In one sentence.** When a chip with its model in metal has to be split over several packages, this keeps the wires
between them from turning it into a matrix-multiplication unit for whoever holds the board.

## The gap

*The Feasibility of a Hardwired Pause* (HP) allows inference on chips whose weights cannot be changed, on one condition:
no software, link, off-chip memory or test port may write the operands of a dynamic matrix product or read its result
(§4.1-4.2). Its example of weights in metal, HNLPU, breaks that condition. The model takes 16 chips, each attention
head is spread over four, and partial results cross between them over CXL (§4.3). The paper names two fixes: seal each
group of four in one package, or encrypt and authenticate the traffic with the keys on each chip. It designs neither.
Any hardwired model too large for one chip meets the same question.

This is a design of the second fix, at the scale of a toy model `[VERIFIED_IN_TOOL]`. No chip of it exists, and nobody
outside this project has reviewed it.

## The design

- **The split that exposes most.** `hwic_two_chip` cuts the hardwired chip of this repository at its attention unit: one
  chip has the weights and the sequencer, the other the key and value caches and every dynamic matrix product. With
  plain wires the second would be exactly the unit the paper forbids. It has no host port, and a frame that the link
  accepted is the only way in.
- **The link** (`rtl/interconnect/sealed_link.sv`). Each frame is sealed with Ascon-AEAD128 (NIST SP 800-232) under a pair
  key that only the two chips hold. The nonce is the sender's session number, a direction bit and a 31-bit frame counter.
  The receiver's session number and the frame's header are authenticated with it.
- **Session numbers** are 96 random bits that each chip draws from its own generator at every reset. The sender's keeps a
  nonce from repeating. The receiver's makes every frame of an earlier session fail.
- **Fail-stop.** The first frame that is not exactly the next one ends the session, and so does losing the key. A dead end
  sends, accepts and shows nothing until a reset, and the memory chip wipes its caches.
- **Nobody outside takes part.** No host, driver or operator supplies a key, a nonce or a command. CXL's own link
  encryption does not fit here for that reason: its keys are installed from outside the chips.

## What was checked

| Check | Result |
|---|---|
| Proofs, whatever the cipher returns (`formal/sealed_link.sby`, `formal/hwic_kv_die.sby`) | no nonce twice in a session; frames accepted once and in order; fail-stop; the wire carries cipher output only; a payload is released only after its tag matched; the memory chip computes only for an accepted command, answers each once, and wipes when the link dies |
| The cipher | the Python reference passed all 1,089 official test vectors when it was written (six are in the tests), and the hardware equals it in constant time |
| Two chips against one | the same tokens as the one-chip model, and the wires carry exactly the documented frames |
| Attacks on the wires (`tests/m1_awic/test_sealed_link.py`) | changed, repeated, reordered, reflected and old frames are refused, and none yields a wrong token |
| The auditor (`hwgov.audit`, new rule R6) | each chip passes with its wires as ports; a link that is sealed in name only fails |
| Planted faults | 17 faults in the design, 10 against the proofs and 7 against the tests: all found |

Cost on the toy model: 22 to 25% more clock cycles a batch, and about 24,000 generic cells for each end of the link. The
model is tiny, so its attention steps are short next to a frame. On a real one the share would differ, and nothing here
measures it.

## What it rests on

1. Only the two chips hold the pair key. How it gets there at manufacture, and proving that it did, is not designed here.
2. Each chip's random generator never repeats a number. With one that does, an old frame is accepted: a test shows it.
3. Ascon-AEAD128 is secure, and nobody reads or disturbs the inside of a chip: no probing, no fault injection, no reset
   of a part of it.
4. The auditor trusts the tags in the RTL, and it does not know whether a cipher is a good one. The tests cover that.

## What it does not do

- Stop anyone from stopping the pair: cutting a wire ends the batch.
- Hide the length of a prompt or the position in it. Headers and timing show those, and nothing else.
- Say anything about layout, speed, power or physical attacks, or choose between this and one sealed package. The paper
  asks for both to be studied.

## A rule for the outside port: tokens only

The paper bounds what a user can compute through tokens alone: 12 GFLOP/s at a context of 10^9 and 10^6 tokens a second.
`hwgov.awic.residual_capacity` now also covers an interface that returns *w* 16-bit words with each token, which allows
√*w* times as much. Log-probabilities of the top 20 tokens with their numbers (*w* = 41) allow 6.4 times as much. A full
logit vector counts as at most the width of the last hidden state, so at a width of 16,384 it allows 128 times as much.
So a chip like this should return tokens and nothing else.
