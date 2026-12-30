"""The two-chip hardwired design and the sealed link between its chips (docs/SEALED_LINK.md).

The two chips run as separate simulations and the test holds the wires between them, as whoever has the board
does: it reads every frame and may change, drop, replay or invent them.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

import pytest

from hwgov.audit import AuditPolicy, audit_top
from hwgov.awic.model import AwicGoldenModel, WeightImage
from hwgov.awic.weights import load_reference
from hwgov.eda.manifest import rtl_top
from hwgov.interconnect import sealed_link as ref
from hwgov.msic.generator import split_core
from hwgov.sim import CxxrtlSimulator, build_cxxrtl_model, repo_root
from tests.m1_awic.awic_driver import OP_ERASE, OP_RUN, AwicDriver, BatchResult

MAC_KEY = bytes(range(100, 132))
PAIR_KEY = bytes(range(16))
WEIGHTS, KV = 0, 1  # the two chips, and the direction bit of the frames each one sends

# Official test vectors of Ascon-AEAD128: LWC_AEAD_KAT_128_128.txt in github.com/ascon/ascon-c at 446347f
# (key 00..0f, nonce 10..1f, plaintext 20.., associated data 30..). Each row: plaintext bytes, associated-data
# bytes, then ciphertext and tag.
KATS = (
    (0, 0, "4f9c278211bec9316bf68f46ee8b2ec6"),
    (0, 13, "d2813664ba3d183ef2f9cd7135680f19"),
    (8, 13, "8c839ba1b04f19ffedddcfd6b9a6fe497d3c5021ebf23990"),
    (16, 0, "e8c3deee246cc5eae3e872313897a2bb9eaa915c9dd3245d77048f24d46d27a7"),
    (24, 13, "8c839ba1b04f19ffe26c69a28f56350ff2d70c8649ebcffadc18c3bb934b097a677c7354d6d0b42b"),
    (
        32,
        32,
        "cb34d04660a66dbfbe9c856601f5b8aa51a499b55ac8f7fbefbc331a613ee9cdfd191750a47f211c0a15ed28173d7caa",
    ),
)


def le(data: bytes) -> int:
    return int.from_bytes(data, "little")


@pytest.mark.parametrize(("plain", "ad", "want"), KATS)
def test_reference_matches_the_official_vectors(plain: int, ad: int, want: str) -> None:
    key, nonce = bytes(range(16)), bytes(range(0x10, 0x20))
    data, extra = bytes(range(0x20, 0x20 + plain)), bytes(range(0x30, 0x30 + ad))
    ciphertext, tag = ref.seal(key, nonce, extra, data)
    assert (ciphertext + tag).hex() == want
    assert ref.unseal(key, nonce, extra, ciphertext, tag) == data
    assert ref.unseal(key, nonce, extra, ciphertext, bytes([tag[0] ^ 1]) + tag[1:]) is None


@pytest.mark.rtl
@pytest.mark.parametrize("size", [8, 16, 24])
@pytest.mark.parametrize("decrypt", [0, 1])
def test_cipher_block_matches_the_reference_in_constant_time(size: int, decrypt: int) -> None:
    params: dict[str, int | str] = {"NB": size, "DEC": f"1'b{decrypt}"}
    rng = random.Random(size)
    cycles = set()
    with CxxrtlSimulator(build_cxxrtl_model("ascon_frame", rtl_top("ascon_frame").paths(), params)) as sim:
        sim.poke("rst_n", 0)
        sim.tick(2)
        sim.poke("rst_n", 1)
        for _ in range(10):
            key, nonce, ad, plain = (rng.randbytes(n) for n in (16, 16, 13, size))
            ciphertext, tag = ref.seal(key, nonce, ad, plain)
            source, want = (ciphertext, plain) if decrypt else (plain, ciphertext)
            for name, value in (("key", key), ("nonce", nonce), ("ad", ad), ("data", source)):
                sim.poke(name, le(value))
            sim.poke("start", 1)
            sim.tick()
            sim.poke("start", 0)
            cycles.add(sim.wait_for("done", 1, 200))
            assert (sim.peek("result"), sim.peek("tag")) == (le(want), le(tag))
            sim.tick()
            assert sim.peek("result") == sim.peek("tag") == 0
    assert len(cycles) == 1  # the same for every input


# ------------------------------------------------------------------------------------------------ the board
@dataclass(frozen=True)
class Wires:
    """What one chip drives towards the other in one cycle."""

    sid_valid: int
    sid: int
    valid: int
    hdr: int
    frame: int  # tag above ciphertext


Tap = Callable[[int, int, Wires], Wires]  # (sending chip, cycle, wires) -> what the other chip sees


class Board(CxxrtlSimulator):
    """The weights chip's simulation, whose clock also runs the memory chip's; ``tap`` sits on the wires."""

    def __init__(self, kv: CxxrtlSimulator, rng: random.Random) -> None:
        super().__init__(build_cxxrtl_model("hwic_weights_die", rtl_top("hwic_weights_die").paths()))
        self.kv, self.rng = kv, rng
        self.tap: Tap = lambda _src, _cycle, wires: wires
        self.sent: list[tuple[int, int, Wires]] = []  # (cycle, chip, wires) of every frame put on the wires
        self.tokens = 0
        for chip in (self, kv):
            for name, value in (("pair_key", le(PAIR_KEY)), ("pair_key_valid", 1), ("trng_valid", 1)):
                CxxrtlSimulator.poke(chip, name, value)

    def new_session(self) -> None:
        """Fresh random numbers in both chips, as each reset brings."""
        self.poke("trng", self.rng.getrandbits(96))
        self.kv.poke("trng", self.rng.getrandbits(96))

    def poke(self, name: str, value: int) -> None:
        super().poke(name, value)
        if name == "rst_n":
            self.kv.poke(name, value)

    @staticmethod
    def drives(chip: CxxrtlSimulator) -> Wires:
        names = ("w_sid_valid", "w_sid", "w_tx_valid", "w_tx_hdr", "w_tx_frame")
        return Wires(*(CxxrtlSimulator.peek(chip, n) for n in names))

    @staticmethod
    def sees(chip: CxxrtlSimulator, wires: Wires) -> None:
        names = ("w_peer_sid_valid", "w_peer_sid", "w_rx_valid", "w_rx_hdr", "w_rx_frame")
        values = (wires.sid_valid, wires.sid, wires.valid, wires.hdr, wires.frame)
        for name, value in zip(names, values, strict=True):
            CxxrtlSimulator.poke(chip, name, value)

    def tick(self, cycles: int = 1) -> None:
        for _ in range(cycles):
            out = (self.drives(self), self.drives(self.kv))
            for chip, wires in enumerate(out):
                if wires.valid:
                    self.sent.append((self.cycles, chip, wires))
            self.sees(self.kv, self.tap(WEIGHTS, self.cycles, out[WEIGHTS]))
            self.sees(self, self.tap(KV, self.cycles, out[KV]))
            super().tick()
            self.kv.tick()
            self.tokens += self.peek("out_valid")

    def dead(self) -> tuple[int, int]:
        return self.peek("link_dead"), self.kv.peek("link_dead")


@pytest.fixture(scope="module")
def reference() -> WeightImage:
    return load_reference()


@pytest.fixture
def board() -> Iterator[AwicDriver]:
    kv = CxxrtlSimulator(build_cxxrtl_model("hwic_kv_die", rtl_top("hwic_kv_die").paths()))
    sim = Board(kv, random.Random(2027))
    with kv, sim:
        sim.new_session()
        driver = AwicDriver(sim, MAC_KEY, has_load_port=False)
        driver.reset()
        sim.tick(20)
        yield driver


def sim_of(driver: AwicDriver) -> Board:
    assert isinstance(driver.sim, Board)
    return driver.sim


@pytest.mark.rtl
def test_two_chips_give_the_tokens_of_one(reference: WeightImage) -> None:
    golden, rng = AwicGoldenModel(reference), random.Random(77)
    with CxxrtlSimulator(build_cxxrtl_model("hwic_two_chip", rtl_top("hwic_two_chip").paths())) as sim:
        for name, value in (("pair_key", le(PAIR_KEY)), ("trng_weights", 1), ("trng_kv", 2)):
            sim.poke(name, value)
        chips = AwicDriver(sim, MAC_KEY, has_load_port=False)
        chips.reset()
        for ready in ("pair_key_valid", "trng_valid"):  # down until the key and the random numbers are there
            sim.tick(20)
            assert sim.peek("link_up") == 0 and chips.command(OP_RUN)
            sim.poke(ready, 1)
        sim.wait_for("link_up", 3, 20)
        for _ in range(10):
            prompt = [rng.randrange(16) for _ in range(rng.randint(1, 8))]
            result = chips.run_batch(prompt)
            assert result.granted and result.tokens == golden.run(prompt), prompt
        assert sim.peek("link_dead") == 0


@pytest.mark.rtl
def test_the_wire_carries_exactly_the_documented_frames(board: AwicDriver, reference: WeightImage) -> None:
    """Every frame opens, under the pair key, to the operands and results of the reference model, in order."""
    sim, prompt = sim_of(board), [3, 1, 4]
    sids = [sim.peek("w_sid").to_bytes(12, "little"), sim.kv.peek("w_sid").to_bytes(12, "little")]
    ends = (
        ref.LinkEnd(PAIR_KEY, sids[KV], sids[WEIGHTS], KV),
        ref.LinkEnd(PAIR_KEY, sids[WEIGHTS], sids[KV], WEIGHTS),
    )
    assert board.run_batch(prompt).tokens == AwicGoldenModel(reference).run(prompt)
    sim.tick(400)
    opened = []
    for _, chip, wires in sim.sent:
        raw = wires.frame.to_bytes(24 + 16 if chip == WEIGHTS else 8 + 16, "little")
        payload = ends[chip].receive(wires.hdr, raw[:-16], raw[-16:])
        assert payload is not None
        opened.append((chip, wires.hdr, payload))
    want = [(WEIGHTS, 0, bytes(24)), (KV, 0, bytes(8))]
    for t in AwicGoldenModel(reference).trace(prompt):
        operands = bytes(v & 0xFF for v in (*t.q, *t.k, *t.v))
        want += [
            (WEIGHTS, t.position << 4 | 1, operands),
            (KV, t.position << 4 | 1, bytes(v & 0xFF for v in t.attended)),
        ]
    assert opened[: len(want)] == want
    assert opened[len(want) :] == want[:2]  # the caches are wiped again after the batch
    assert len({w.frame for _, _, w in sim.sent}) == len(sim.sent)  # equal payloads, different frames


@pytest.mark.rtl
def test_the_wires_show_nothing_but_the_length(board: AwicDriver) -> None:
    """Prompts of one length give the same headers in the same cycles, whatever they say."""
    sim, seen = sim_of(board), set()
    for prompt in ([0, 0, 0, 0], [15, 3, 9, 1], [7, 7, 2, 12]):
        start = len(sim.sent)
        board.run_batch(prompt)
        sim.tick(400)
        first = sim.sent[start][0]
        seen.add(tuple((cycle - first, chip, w.hdr) for cycle, chip, w in sim.sent[start:]))
    assert len(seen) == 1


# ------------------------------------------------------------------------------------------------ attacks
def on_frame(src: int, number: int, change: Callable[[Wires, list[Wires]], Wires]) -> Tap:
    """Apply ``change`` to frame ``number`` (from 0) of ``src``; it also gets that chip's earlier frames."""
    seen: list[Wires] = []

    def tap(chip: int, _cycle: int, wires: Wires) -> Wires:
        if chip != src or not wires.valid:
            return wires
        seen.append(wires)
        return change(wires, seen[:-1]) if len(seen) == number + 1 else wires

    return tap


def flip(bit: int) -> Callable[[Wires, list[Wires]], Wires]:
    return lambda w, _earlier: replace(w, frame=w.frame ^ 1 << bit)


def blank(wires: Wires) -> Wires:
    return replace(wires, valid=0, hdr=0, frame=0)


ATTACKS: dict[str, tuple[int, int, int, Callable[[Wires, list[Wires]], Wires]]] = {
    # name -> (the chip that must refuse, the chip that sent the frame, its number, what happens to it)
    "ciphertext bit, to the memory chip": (KV, WEIGHTS, 2, flip(5)),
    "ciphertext bit, to the weights chip": (WEIGHTS, KV, 2, flip(63)),
    "tag bit, to the memory chip": (KV, WEIGHTS, 3, flip(24 * 8 + 127)),
    "tag bit, to the weights chip": (WEIGHTS, KV, 3, flip(8 * 8)),
    "header: another position": (KV, WEIGHTS, 3, lambda w, _e: replace(w, hdr=w.hdr ^ 0x10)),
    "header: a wipe instead of a step": (KV, WEIGHTS, 3, lambda w, _e: replace(w, hdr=0)),
    "the frame before, again": (KV, WEIGHTS, 3, lambda _w, earlier: earlier[-1]),
    "the reply before, again": (WEIGHTS, KV, 3, lambda _w, earlier: earlier[-1]),
    "all zeros": (KV, WEIGHTS, 1, lambda w, _e: replace(w, frame=0)),
}


def run_until_quiet(driver: AwicDriver, prompt: list[int]) -> BatchResult | None:
    try:
        return driver.run_batch(prompt, max_cycles=12_000)
    except TimeoutError:
        return None


@pytest.mark.rtl
@pytest.mark.parametrize("name", ATTACKS)
def test_a_changed_frame_is_refused_and_ends_the_session(
    board: AwicDriver, reference: WeightImage, name: str
) -> None:
    sim = sim_of(board)
    target, source, number, change = ATTACKS[name]
    sim.tap = on_frame(source, number, change)
    prompt = [5, 9]
    want = AwicGoldenModel(reference).run(prompt)
    result = run_until_quiet(board, prompt)
    assert sim.dead()[target] == 1
    assert sim.tokens < len(want)  # the batch did not finish
    assert result is None or result.tokens == want[: len(result.tokens)]  # and nothing wrong came out
    # The chip that refused is silent from now on. The other waits for a reply that never comes.
    frames, tokens = len(sim.sent), sim.tokens
    sim.tap = lambda _src, _cycle, wires: wires
    board.command(OP_RUN)
    sim.tick(2000)
    assert (len(sim.sent), sim.tokens) == (frames, tokens)
    # Only a reset of both, with fresh session numbers, brings the pair back.
    sim.new_session()
    board.reset()
    sim.tick(20)
    assert board.run_batch(prompt).tokens == want


@pytest.mark.rtl
@pytest.mark.parametrize("generator", ["works", "repeats itself"])
def test_frames_of_an_earlier_session_are_refused(board: AwicDriver, generator: str) -> None:
    """Record a batch, reset both chips, and play the first command again under the old session number.

    What stops it is the memory chip's own fresh number: with a generator that repeats itself, the old frame
    is accepted. So a working generator in each chip is an assumption of the design, not a detail.
    """
    sim = sim_of(board)
    old_sid = sim.peek("w_sid")
    board.run_batch([1, 2, 3])
    command = next(w for _, chip, w in sim.sent if chip == WEIGHTS)
    if generator == "works":
        sim.new_session()
    playing: list[Wires] = []

    def replay(chip: int, _cycle: int, wires: Wires) -> Wires:
        if chip == KV:
            return blank(wires)
        return replace(playing.pop() if playing else blank(wires), sid_valid=1, sid=old_sid)

    sim.tap = replay
    board.reset()
    sim.tick(20)
    before = len(sim.sent)
    playing.append(command)
    sim.tick(200)
    answers = [chip for _, chip, _ in sim.sent[before:]]
    assert (sim.kv.peek("link_dead"), answers) == ((1, []) if generator == "works" else (0, [KV]))


@pytest.mark.rtl
def test_an_end_does_not_accept_its_own_frame() -> None:
    """One end with equal frame sizes both ways and its wires looped back: only the direction bit differs."""
    params: dict[str, int | str] = {"TXB": 8, "RXB": 8}
    with CxxrtlSimulator(build_cxxrtl_model("sealed_link", rtl_top("sealed_link").paths(), params)) as end:
        for name, value in (
            ("pair_key", le(PAIR_KEY)),
            ("pair_key_valid", 1),
            ("trng_valid", 1),
            ("trng", 99),
        ):
            end.poke(name, value)
        end.poke("rst_n", 0)
        end.tick(2)
        end.poke("rst_n", 1)
        end.poke("w_peer_sid_valid", 1)
        end.poke("w_peer_sid", 99)
        end.wait_for("up", 1, 20)
        end.poke("tx_valid", 1)
        end.poke("tx_data", 0x1122334455667788)
        end.tick()
        end.poke("tx_valid", 0)
        end.wait_for("w_tx_valid", 1, 100)
        frame = end.peek("w_tx_frame").to_bytes(24, "little")
        end.poke("w_rx_valid", 1)
        end.poke("w_rx_frame", le(frame))
        end.tick()
        end.poke("w_rx_valid", 0)
        end.tick(100)
        assert end.peek("dead") == 1
    sid = (99).to_bytes(12, "little")
    opened = [
        ref.unseal(PAIR_KEY, ref.frame_nonce(sid, d, 0), sid + bytes(1), frame[:8], frame[8:]) for d in (0, 1)
    ]
    assert opened == [(0x1122334455667788).to_bytes(8, "little"), None]


@pytest.mark.rtl
def test_the_memory_chip_computes_for_the_key_holder_only(reference: WeightImage) -> None:
    """What the split must not create: a matrix-multiplication unit for whoever has the board."""
    rng = random.Random(9)
    step = AwicGoldenModel(reference).trace([6])[0]
    operands = bytes(v & 0xFF for v in (*step.q, *step.k, *step.v))
    with CxxrtlSimulator(build_cxxrtl_model("hwic_kv_die", rtl_top("hwic_kv_die").paths())) as kv:
        for key in (PAIR_KEY, bytes(16), rng.randbytes(16)):
            ready = (
                ("pair_key", le(PAIR_KEY)),
                ("pair_key_valid", 1),
                ("trng_valid", 1),
                ("trng", rng.getrandbits(96)),
            )
            for name, value in ready:
                kv.poke(name, value)
            kv.poke("rst_n", 0)
            kv.tick(3)
            kv.poke("rst_n", 1)
            kv.poke("w_peer_sid_valid", 1)
            kv.poke("w_peer_sid", 7)
            kv.tick(20)
            assert kv.peek("link_up") == 1
            peer = ref.LinkEnd(
                key, (7).to_bytes(12, "little"), kv.peek("w_sid").to_bytes(12, "little"), WEIGHTS
            )
            ciphertext, tag = peer.send(0x01, operands)
            kv.poke("w_rx_valid", 1)
            kv.poke("w_rx_hdr", 0x01)
            kv.poke("w_rx_frame", le(ciphertext + tag))
            kv.tick()
            kv.poke("w_rx_valid", 0)
            answers = []
            for _ in range(600):
                kv.tick()
                if kv.peek("w_tx_valid"):
                    raw = kv.peek("w_tx_frame").to_bytes(24, "little")
                    answers.append(peer.receive(kv.peek("w_tx_hdr"), raw[:8], raw[8:]))
            if key == PAIR_KEY:
                assert answers == [bytes(v & 0xFF for v in step.attended)] and kv.peek("link_dead") == 0
            else:
                assert answers == [] and kv.peek("link_dead") == 1


@pytest.mark.rtl
def test_a_dropped_frame_only_stops_the_batch_and_a_reset_wipes_the_caches(board: AwicDriver) -> None:
    sim = sim_of(board)

    def cached() -> int:
        return sum(
            sim.kv.peek("u_attention k_mem", i) | sim.kv.peek("u_attention v_mem", i) for i in range(8)
        )

    sim.tap = on_frame(KV, 6, lambda w, _earlier: blank(w))
    assert run_until_quiet(board, [2, 4, 6]) is None and sim.dead() == (0, 0)
    assert cached() != 0
    sim.new_session()
    board.reset()
    sim.tick(20)
    assert cached() == 0


@pytest.mark.rtl
def test_withdrawing_the_key_ends_the_session_and_wipes_the_caches(board: AwicDriver) -> None:
    """Tamper response: the key store drops the pair key in the middle of a batch."""
    sim = sim_of(board)
    with pytest.raises(TimeoutError):
        board.run_batch([2, 4, 6], max_cycles=5000)
    for chip in (sim, sim.kv):
        chip.poke("pair_key_valid", 0)
    sim.tick(30)
    frames, tokens = len(sim.sent), sim.tokens
    sim.tick(3000)
    assert sim.dead() == (1, 1) and (len(sim.sent), sim.tokens) == (frames, tokens)
    assert not any(
        sim.kv.peek("u_attention k_mem", i) | sim.kv.peek("u_attention v_mem", i) for i in range(8)
    )


@pytest.mark.rtl
def test_a_reply_to_another_command_is_not_used(board: AwicDriver) -> None:
    """A valid frame, sealed under the pair key, whose header is not the command's: the batch stops there."""
    sim = sim_of(board)
    mine, theirs = (chip.peek("w_sid").to_bytes(12, "little") for chip in (sim, sim.kv))

    def relabel(wires: Wires, earlier: list[Wires]) -> Wires:
        raw, nonce = wires.frame.to_bytes(24, "little"), ref.frame_nonce(theirs, 1, len(earlier))
        payload = ref.unseal(PAIR_KEY, nonce, mine + bytes([wires.hdr]), raw[:8], raw[8:])
        assert payload is not None
        header = wires.hdr ^ 0x10
        return replace(
            wires, hdr=header, frame=le(b"".join(ref.seal(PAIR_KEY, nonce, mine + bytes([header]), payload)))
        )

    sim.tap = on_frame(KV, 1, relabel)
    assert run_until_quiet(board, [5, 9]) is None
    assert (sim.dead(), sim.tokens, sim.peek("at_a_q")) == ((0, 0), 0, 0)


@pytest.mark.rtl
def test_an_erase_leaves_no_operand_or_result_behind(board: AwicDriver) -> None:
    """Erased while the reply to a step is on its way: what arrives later must not stay in a register."""
    sim = sim_of(board)
    with pytest.raises(TimeoutError):
        board.run_batch([2, 4, 6], max_cycles=300)
    sim.wait_for("step_sent_q", 1, 12_000)
    assert not board.command(OP_ERASE)
    sim.tick(1000)
    held = [sim.peek(name) for name in ("k_buf_q", "v_buf_q", "at_a_q")]
    held += [sim.kv.peek(name) for name in ("k_q", "v_q", "q_q")]
    held += [sim.kv.peek(f"u_attention {bank}", i) for bank in ("k_mem", "v_mem") for i in range(8)]
    assert not any(held) and sim.dead() == (0, 0)


@pytest.mark.rtl
def test_erase_at_any_moment_leaves_the_pair_in_step(board: AwicDriver, reference: WeightImage) -> None:
    sim, golden, rng = sim_of(board), AwicGoldenModel(reference), random.Random(31)
    for _ in range(12):
        with pytest.raises(TimeoutError):
            board.run_batch([rng.randrange(16) for _ in range(8)], max_cycles=rng.randrange(1500, 6000))
        assert not board.command(OP_ERASE)
        sim.tick(rng.randrange(1, 40))
        prompt = [rng.randrange(16) for _ in range(rng.randint(1, 8))]
        assert board.run_batch(prompt).tokens == golden.run(prompt), prompt
    assert sim.dead() == (0, 0)


# ------------------------------------------------------------------------------------------------ structure
@pytest.mark.parametrize("chip", ["hwic_weights_die", "hwic_kv_die"])
def test_each_chip_passes_the_audit_with_its_wires_as_ports(chip: str) -> None:
    report = audit_top(chip, AuditPolicy(max_data_egress_bits=4))
    status = {rule["id"]: rule["status"] for rule in report["rules"]}
    assert report["verdict"] == "PASS" and status["R1"] == status["R2"] == status["R6"] == "PASS"
    assert report["egress"]["data_outputs"] == ({"out_token": 4} if chip == "hwic_weights_die" else {})
    for cls in ("dyn_operand", "cipher_state", "link_sealed", "link_opened", "link_auth", "link_key"):
        assert report["netlist"]["tagged"].get(cls, 0) > 0, (
            f"no {cls} nets tagged: the audit would be vacuous"
        )


def test_the_auditor_flags_a_link_that_is_sealed_in_name_only() -> None:
    report = audit_top("fx_leaky_link", AuditPolicy(max_data_egress_bits=4))
    r6 = next(rule for rule in report["rules"] if rule["id"] == "R6")
    messages = " / ".join(f["message"] for f in r6["findings"])
    assert r6["status"] == report["verdict"] == "FAIL"
    for part in ("frame_q", "rx_q", "port status"):
        assert part in messages


def test_split_core_is_generated_from_the_one_sequencer() -> None:
    root = repo_root() / "rtl"
    source = (root / "awic" / "awic_core.sv").read_text(encoding="utf-8")
    generated = split_core(source)
    assert generated.text.encode("ascii") == (root / "hwic" / generated.name).read_bytes()
    with pytest.raises(ValueError, match="has changed"):
        split_core(source.replace("logic [DH-1:0][7:0] at_a;", "logic [DH*8-1:0] at_a;"))
