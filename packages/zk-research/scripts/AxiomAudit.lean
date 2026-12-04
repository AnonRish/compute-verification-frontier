import ZkResearch

/-! Axiom audit: `lake env lean scripts/AxiomAudit.lean` from packages/zk-research.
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
