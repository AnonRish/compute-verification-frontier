import ZkResearch
import Main

/-! Axiom audit: `lake env lean scripts/AxiomAudit.lean` from packages/zk-research (after
`lake build`, which also builds the executable's `Main` module imported here).
Every theorem listed must depend on no axioms beyond propext, Classical.choice, Quot.sound. -/

-- headline: the executable's decision, and the bound it rests on
#print axioms ZkResearch.decision_sound
#print axioms ZkResearch.hswish_lookup_sound
#print axioms ZkResearch.challenge_space_card
#print axioms ZkResearch.three_challenges_bound
-- generic lookup soundness (Schwartz-Zippel by root counting, and repetition)
#print axioms ZkResearch.verifyAt_count_le
#print axioms ZkResearch.verifyRep_count_le
#print axioms ZkResearch.roots_count_le
#print axioms ZkResearch.count_tuples_all
#print axioms ZkResearch.lookup_sound_GF
-- F_p is a field (Lucas certificate checked by the kernel)
#print axioms ZkResearch.powMod_eq
#print axioms ZkResearch.lucas_surj
#print axioms ZkResearch.gen_pow_full
#print axioms ZkResearch.gen_pow_part
#print axioms ZkResearch.GF_noZeroDiv
#print axioms ZkResearch.instFiniteDomainGF
-- cp_verify's challenge field E = F_p[x]/(x^3 - 2) is a field
#print axioms ZkResearch.two_not_cube
#print axioms ZkResearch.Ext.instCommRing
#print axioms ZkResearch.E3.nrm_ne_zero
#print axioms ZkResearch.E3.noZeroDiv
#print axioms ZkResearch.E3.length_all
#print axioms ZkResearch.instFiniteDomainE3
-- model of cp_verify's lookup tie
#print axioms ZkResearch.cpChain_eq
#print axioms ZkResearch.cpChainFast_eq
#print axioms ZkResearch.cpChain_planes
#print axioms ZkResearch.cpTie_iff_lookup
#print axioms ZkResearch.cpTie_count_le
#print axioms ZkResearch.cpTieAcceptFast_eq
#print axioms ZkResearch.linprod_agree_count_le
#print axioms ZkResearch.cpTie_sound_E3
#print axioms ZkResearch.E3_card
-- the hard-SiLU table
#print axioms ZkResearch.not_in_table
#print axioms ZkResearch.keySide_honest
#print axioms ZkResearch.pwFast_eq
-- Phase 2C / R01: the definitions the executable runs (decision now checks multsPos itself)
#print axioms ZkResearch.decision
#print axioms ZkResearch.multsPos
-- Phase 2C / R01 (b): canonical multiplicities of an accepted proof
#print axioms ZkResearch.decision_mults_pos
#print axioms ZkResearch.decision_rejects_zero_mult
-- Phase 2C / R01 (c): uniqueness of the canonical proof (deterministic)
#print axioms ZkResearch.rowMult_cons
#print axioms ZkResearch.rowMult_eq_zero
#print axioms ZkResearch.eq_of_rowMult_eq
#print axioms ZkResearch.count_expand
#print axioms ZkResearch.canonical_unique
#print axioms ZkResearch.canonical_unique_perm
#print axioms ZkResearch.hsTable_inj
#print axioms ZkResearch.decision_indicesOK
#print axioms ZkResearch.decision_canonical_unique
#print axioms CvfMain.increasing_pairwise
#print axioms CvfMain.accepted_unique
-- Phase 2C / R01 (c, extension): soundness for the multiset, one accepted proof per claim w.h.p.
#print axioms ZkResearch.length_of_mem_tuples
#print axioms ZkResearch.prodR_perm
#print axioms ZkResearch.zero_mem_of_prodR_eq_zero
#print axioms ZkResearch.perm_of_prodR_eq
#print axioms ZkResearch.verifyAt_count_le_of_not_perm
#print axioms ZkResearch.verifyRep_count_le_of_not_perm
#print axioms ZkResearch.hswish_lookup_sound_perm
#print axioms ZkResearch.decision_sound_perm
#print axioms ZkResearch.decision_accepts_some
#print axioms ZkResearch.decision_unique_whp
#print axioms CvfMain.accepted_unique_whp
