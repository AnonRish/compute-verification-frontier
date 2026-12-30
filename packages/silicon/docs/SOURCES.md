# Source documents: citations instead of copies

Until this commit, `packages/silicon/docs/` held copies of five third-party PDFs (17.5 MB). They were the authors'
copyrighted work, redistributed without a licence to do so, and no code in the repository reads them. They are
removed from the tree (`git rm`). They are still in the git history, which is not rewritten (`OPSEC_NOTES.md`).
Cite and download them from their publishers instead. The SHA-256 of each removed file is kept below, so anyone
can check that the copy they download is the one this repository's specifications were written from.

Every number taken from these sources is recorded in [`fetched/`](fetched/README.md) as a paraphrase with a section
or page anchor. That folder is unchanged.

| Key | Citation | Official location | Removed file (pages, bytes) | SHA-256 of the removed file |
|---|---|---|---|---|
| `HP` | Working Group on AI Pause Feasibility (organisers W. Fithian and W. H. Holliday), *The Feasibility of a Hardwired Pause of Frontier AI Training*, working paper v1.0.1, 10 October 2026 | https://hardwired-pause.ai/paper (the HTML text searched in `packages/pilot/docs/HARDWIRED_PAUSE.md`) | `hardwired-pause.pdf` (210 pp., 1,813,979 B) | `97ae4a4c2f5d6098054cf029af52d6208346d35b62438081503d1be6b1f86aec` |
| `A27` | D. Kokotajlo, S. Alexander, T. Larsen, E. Lifland and R. Dean, *AI 2027*, AI Futures Project, first published 3 April 2025 | https://ai-2027.com/ | `ai-2027.pdf` (71 pp., 8,863,479 B; PDF dated 3 May 2025) | `7c7c672f66bc683369c0912c652edff2ac92eda358db246064d6ade7d6d62525` |
| `MIRI` | A. Scher and L. Thiergart, *Mechanisms to Verify International Agreements About AI Development*, MIRI Technical Governance Team, November 2024 | https://arxiv.org/abs/2506.15867 (arXiv posting of June 2025; the removed file is the November 2024 release, PDF title "Table Edit") | `Mechanisms-to-Verify-International-Agreements-About-AI-Development-27-Nov-24.pdf` (148 pp., 5,171,224 B) | `1000754fdf82d8d311f6953e6bd5384fa9cf91cda932f787aef76c247963e1d4` |
| `FLI` | Future of Life Institute with the Centre for International Governance Innovation, *Draft Articles on the Safe Development and Diffusion of Artificial Intelligence*, web version 2, 18 June 2026 | Publisher's page not verified here: a web search on 2026-12-16 did not find it. Use the publishers' sites, https://futureoflife.org/ and https://www.cigionline.org/ | `FLI_Draft-Articles-on-the-Safe-Development-and-Diffusion-of-Artificial-Intelligence_Web_v2_18Jun2026.pdf` (82 pp., 1,353,841 B) | `d2181191728151b49a0d1857c6b80f9fc82a760eade279cc27392bb5b2cb68a0` |
| `BILL` | ControlAI, US "ASI bill" discussion draft (PDF title "ControlAI US ASI Bill"; "[DISCUSSION DRAFT] ... To prohibit the development of runaway machine intelligence ..."), 24 pp. Not one of the seven design sources and not used ([`ARCHITECTURE.md`](../ARCHITECTURE.md) line 31) | Not verified: a web search on 2026-12-16 found coverage of ControlAI's US discussion draft but not the primary text | `bill.pdf` (24 pp., 320,666 B) | `ad9949a9025bb141610fcc902aabed12928428c32143ec38fbaff7a2c1829721` |

**Dates.** All five files entered this repository in the federation commit `f68395d` (2026-12-03), copied from the
author's earlier repository `ai-hardware-governance`. When they were first downloaded is not recorded. The official
locations above were looked up on 2026-12-16. The files' bytes were hashed from the tree at `9283e0d` before removal.

## Sources cited, never committed

| Key | Citation | Official location | Accessed | SHA-256 |
|---|---|---|---|---|
| `SAIN` | D. Krueger (Evitable), *The SAIN Plan: Stop AI Now*, 7 December 2026 (web page date; the PDF's creation date is 14 December 2026). Steps 1-4 of "One possible sequence of governance for chips" are on PDF pp. 6-7; note 7 ("exhaustive attestation") is on p. 6; the covert/overt defection distinction on pp. 4 and 6; the lithography census on p. 5; conditional, incremental "tit-for-tat" withholding of hardware on p. 8. On the web page the exhaustive-attestation passage carries no visible note number | https://sain-plan.ai/ and https://sain-plan.ai/the-sain-plan.pdf | 2026-12-16; the PDF downloaded again on 2026-12-30 is unchanged (same SHA-256) | PDF (27 pp.): `a7bec2db5ee0216a52da4b5c0bc8e3115c62cc0113036ad1e2cff619065694ac`. The copy is kept only in the git-ignored `data_cache/sources/` |
| `PAI`, `AIF`, `MIRI26` | *Pacing AI* / VCAD, the AI Futures blog post, and Scher et al., arXiv:2511.10783 v3 | see [`fetched/README.md`](fetched/README.md) | 2026-11-19 | in `fetched/README.md` |
| `SB27` | California Senate Bill 27 (2027-28 session), the "Keeping Human Control of AI Act", introduced 7 December 2026 (the secondary sources give 7-8 December). Not enacted; the draft has blanks | https://leginfo.legislature.ca.gov/faces/billNavClient.xhtml?bill_id=202720280SB27 (official; it returned HTTP 403 and was not read). Secondary: https://blog.aifutures.org/p/analyzing-sb-27-keeping-human-control | 2026-12-18 | none: no copy kept |
| `INPUTS` | S. Marks, "Why I like input controls for pacing AI development", LessWrong, 17 December 2026 | https://www.lesswrong.com/posts/hCgg7Zzwx2PHPNEax/why-i-like-input-controls-for-pacing-ai-development | 2026-12-18, by web search; the page was not fetched, so its title and date are as the search result gives them | none: no copy kept |
