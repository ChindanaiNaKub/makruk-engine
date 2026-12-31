# Stronger at the same size

Mode: explanation. This document gives a recommendation.
It does not change code.

## Goal

Make the engine stronger.
Keep the shipped size near the current size.
Current size is 143 KB of wasm.
The current net adds 204 KB of weights.
The total with the net is about 348 KB.
This document uses 500 KB total as the size cap.
That cap is a proposal. The user must confirm it.
The old spec budget allows 1 MB of weights.

## What the record already proves

Three generic strength gains did not move the fairy ladder.

1. Two extra plies from null-move pruning and LMR won 6–0 in self-play.
   The same change won one extra draw against fairy skill 10.
2. Classic at four times the movetime reached fairy depth parity.
   The skill 8 score moved from 23.4% to 24.2%.
   The skill 10 score moved from 9.4% to 5.5%.
   Both moves are inside noise.
3. Integer inference gave the net two more plies at 100 ms.
   Gate A stayed at 44%.
   The f32 net also scored 44%.

A tuner gain also failed.
The counting multipliers fit held-out loss best.
Gate A rejected that fit at 48.8%.
Held-out loss is not Elo on this engine.
That result is measured in block b0054.

The shared premise of all four failures is false.
The false premise says generic proxies transfer to the ladder.
Depth, nodes per second, loss, and probe score are proxies.
None of the four moved the ladder.

## What I measured for this document

I sampled `tools/data/bootstrap-d6.jsonl`.
The sample has 270,346 rows.
The stride is 37 rows.
The label is the stored game outcome.
The outcome is relative to the side to move.

At a material edge of 400 to 700 by the counting table:

| State | n | Side-to-move score |
|---|---|---|
| Unpromoted bia present | 13,738 | 93.4% |
| No unpromoted bia, counting active | 11,449 | 64.2% |

The gap is 29.2 points.
Material edge and bia state define the groups.
The corpus is fairy self-play.
Selection bias can inflate the size.
Selection bias cannot create the sign.
The rule creates the sign.
Board-honor counting cannot start while an unpromoted bia exists.
`src/counting.rs:98` returns no state in that case.
`src/eval.rs:129` returns zero while no state exists.
The eval is blind at the boundary.

A second sample has 188,733 rows.
The stride is 53 rows.
I controlled for material with a linear term.
Partial correlations with the outcome are:

| Feature | Partial r |
|---|---|
| Rook mobility difference | +0.101 |
| Centre occupancy difference | +0.033 |
| Last-bia flag with a 300+ edge | +0.038 |
| No-bia flag with a 300+ edge | −0.129 |

These are correlations.
They are not causal effects.
They match the earlier redraw measurements.

The teacher label has the same blindness in weaker form.
Positions with teacher eval at least 300 scored 91.0%
when no count was active.
The same eval scored 83.5% when a count was active.
The teacher overrates counted positions.

## Why depth does not fix this eval

Makruk pieces move one square.
The ma jumps.
Only the rua slides.
Tactics resolve in a few plies.
Conversion plans run for 40 to 60 moves.
Two extra plies add one move of plan.
A plan error survives two extra plies.

The binding error is leaf ranking.
The search ranks candidate moves by leaf scores.
Extra depth re-ranks the same wrong leaves more slowly.
Speed reaches the same wrong leaves sooner.
That is why speed and depth failed together.

## Web sources, treated as suspects

Each claim below is marked measured, inferred, or guess.
A source claim is not a conclusion for this engine.

Fairy lists the official makruk net at +248 Elo.
The claim is against the Fairy classical eval.
The net file is 46 MB in this repo.
The source is the Fairy NNUE list.
Status: measured by the net author, not audited here.

The 64 KB chess competition winner reached the same lesson.
A tiny NNUE beat handcrafted eval by a large margin.
The win used filtered strong-teacher data.
The win used two-stage training.
The win used many training runs.
Selection used games, not loss.
Status: measured in chess, inferred for makruk.

Net scaling experiments show Elo tracks loss at fixed nodes.
The same experiments show loss is not the selection metric.
Status: measured in chess, inferred for makruk.

One makruk Elo result exists in the literature.
SEE-gated check extension gained +18 Elo in self-play.
Our search still uses the naive in-check extension.
See `src/search.rs:271`.
Status: measured in makruk, self-play only.

A 2026 tablebase study covers two 4-piece endgames.
King, khon, and promoted bia beat a bare king
in 83.49% of legal positions under the count limit.
King, ma, and promoted bia win only 3.96%.
Status: measured, makruk-specific.
A full tablebase does not fit the size cap.

## Ranking of levers

### Step 0. Classify the leaked points first

Build one repeatable script.
Dump 64 games against fairy skill 5 at 100 ms.
Label each position with the oracle in `src/game.rs`.
Count four classes:

1. Games where we held a 300+ edge and drew or lost.
2. Games where the stronger side promoted the last bia
   shortly before counting started.
3. Games where we traded a rua for khon plus ma.
4. Losses with no edge at any point.

If classes 1 to 3 dominate, the eval program below is justified.
If class 4 dominates, SEE and search shape come first.
This step costs one arena block.
It prevents a second three-lever detour.

### Step 1. Fix the classical eval structure

Size cost: zero bytes.
Each item is one lever.
Each item needs a Gate A SPRT.
Each item also needs a skill 5 ladder block.
Gate A alone no longer accepts a lever.
Three Gate A passes already failed to move the ladder.

1a. Subtract the check bonus.
   `src/eval.rs:116` pays 50 for giving check.
   It also pays 50 for receiving check.
   The code runs two full attack scans for the bonus.
   Delete the bonus first.
   Measure nodes per second before and after.
   A speed claim needs the limiter named.
   The attack scans are the suspected limiter.

1b. Scale the winning score under counting.
   The current term adds at most `remaining * 3`.
   An additive term is the wrong shape.
   A won position should decay toward zero
   as the count closes.
   Multiply the positive score by a factor
   that falls with `remaining / limit`.
   Add a gate bonus while a bia blocks the count.
   Make the bonus grow with the material edge.
   Cap the bonus near 150 cp.
   Tune one or two constants by games.
   Do not tune by held-out loss.

1c. Move piece values toward the published band.
   The shipped table copies the counting adjudication table.
   That table was not written for playing strength.
   Four published makruk tables put the rua at 625 to 676.
   The shipped rua value is 500.
   The published met band is 150 to 192.
   The shipped met value is 200.
   Move the rua to 625.
   Move the met and promoted bia to 180.
   Keep the bia at 100 as the anchor.
   Keep met and promoted bia as one parameter.
   They are the same piece.

1d. Add rook mobility only.
   The rook is the only slider.
   Other pieces move one square.
   Mobility for one-step pieces is a square table in disguise.
   The measured partial correlation is +0.101 for the rook.
   Gate the term to the middlegame if the fit needs it.
   Measure the nodes-per-second cost.
   Reject the term if the cost eats the gain.

1e. Make king safety colour-relative, or delete it.
   The table is identical for both colours.
   A king on the enemy back rank scores as if home.
   The earlier fit drove the whole table negative.
   Deletion is the first test.
   Deletion is also the smallest diff.

Expected gain, stated as a guess:
counting shape plus material plus subtraction
may give 30 to 80 Elo on the ladder.
The guess rests on the 29.2-point measured swing.
No block has measured any of these levers yet.

### Step 1 results (measured 2027-01-01)

Each lever was gated alone against the classical incumbent at 100 ms
(Gate A SPRT, 0 vs +30 Elo, binary-vs-binary via `OPP_BIN`).

| Lever | Gate A | Outcome |
|---|---|---|
| 1a delete check bonus | b0074: 49.1% (-6 Elo), LLR -3.00 | rejected; nps +8.5% |
| 1b counting decay + last-bia gate | b0075: 48.9%, LLR -6.77 | rejected |
| 1c rua 625 / met 180 | b0076: 48.9%, LLR -3.02 | rejected |
| 1d rook mobility | b0077: 46.3% (-26 Elo), LLR -3.40 | rejected; nps -12.7% |
| 1e delete king-safety table | b0078: 55.8% (+41 Elo), LLR 3.33, cleared by b0079 | accepted |

Ladder after 1e: skill 5 39.8% (b0055) → 48.4% (b0080);
skill 8 23.4% (b0056) → 28.9% (b0081).

### Step 2. Retrain the net at the same size

Do this only if Step 0 shows leaf errors
that the classical terms cannot express,
or if Step 1 saturates.

Keep L1 at 256.
Keep the file near 204 KB.
Add side channels to the tail.
Side channels cost 32 weights each.
Add these channels:

- Bia present, and last-bia flag.
- Counting remaining fraction for inactive states too.
- King distance bucket.
- Rook mobility difference.
- Enemy king mobility.
- Promoted bia difference.

Add piece-count output buckets.
Four buckets cost about 3 KB in the tail.
Buckets let the endgame use its own head.

Train in two stages.
Stage one reuses `bootstrap-d6.jsonl`.
Stage two uses on-policy games from Step 0.
Label stage two with fairy plus its net at depth 12 or more.
Keep the oracle outcome for every game.
Keep aborted games as draws.
Do not discard the unconverted games.
Those games hold the conversion signal.
Up-weight positions where the student disagrees
with the teacher by a middle amount.
Drop positions where the teacher eval sign
disagrees with the final outcome at large edges.

Use a loss exponent near 2.5.
Chess engines measured +16 and +24 Elo for that change.
Use a lambda plan from 1.0 down to 0.75.
The outcome term grows during training.
Run three or four seeds.
Select by SPRT and skill 5 ladder block.
Never select by probe score.

Expected gain, stated as a guess:
a coin flip for one round.
The prior local research gave the same estimate.
The minifish result shows the ceiling is high.
The ceiling needs strong-teacher data and game selection.
Our teacher is fairy plus the official net.
That teacher is strong enough on paper.

Size facts, measured:
the current bin is 208,792 bytes.
Gzip gives 191,584 bytes.
A transposed feature table gives 191,591 bytes.
Layout tricks do not compress this net.
Restricted quantization levels might compress it.
That trade needs a training run to measure.
Do not claim the saving before the run.

### Step 3. SEE-gated extensions, judged by ladder

Add static exchange evaluation for captures.
Makruk SEE is cheap.
Only the rua slides.
The only x-ray is rua behind rua.
Gate the check extension on SEE at least zero.
Replace the naive rule at `src/search.rs:271`.

Judge this lever by a skill 5 ladder block.
Do not judge it by self-play alone.
Self-play already passed two search changes
that the ladder ignored.

## Levers to skip

- More corpus volume alone.
  The scaling-slope curve is still unmeasured.
  A slope below 25 Elo per corpus quadrupling ends the net program.
  Volume before the slope repeats the old error.
- The 46 MB Fairy net port.
  The size cap forbids it.
- A CNN trunk.
  Leaf evaluation in alpha-beta needs low latency.
  Batched inference does not fit this search.
- Transposition table aging.
  The table holds 262,144 entries.
  One move at 100 ms visits about 88,500 nodes.
  Replacement policy cannot register at that ratio.
- Faster quiescence move generation.
  Speed was refuted three times at the ladder.
  Skip speed work until the eval ranks leaves correctly.
- Deeper labels alone.
  Depth 6 labels gave the best probe ever.
  The artifact played no better than classic.
  Deeper labels return only inside Step 2 stage two.

## Principles used

Attack the Premise changed the order of work.
The shared premise of four failures is false.
Step 0 tests the new premise before any fix.

Fix Root Causes moved the target.
The first wrong decision is at the leaves.
The programme fixes leaf ranking before search.

Subtract Before You Add put deletion first.
The check bonus test deletes code and scans.
No new term enters before that test.

Build the Lever made Step 0 a script.
A rerunnable classifier beats a one-off reading.
The script output decides Steps 1 to 3.

Explain the Number governs every claim.
Each gain above is labelled measured, inferred, or guess.
Each speed claim must name its limiter.

Prove It Works sets the acceptance rule.
A lever ships only after a ladder block moves.
Gate A alone no longer ships a lever.

Laziness Protocol sets the size rule.
The classical fixes cost zero bytes.
The net retrain holds the file at 204 KB.

## Sources

- `results/blocks.jsonl`, blocks b0021, b0054 to b0058, b0061 to b0063, b0066, b0067.
- `docs/strength-spec-v1.md` section 0 and the execution log.
- `docs/adr/0001-close-the-net-speed-gap-before-training-again.md`.
- `.scratch/makruk-redraw/research/03-technique-values.md`.
- `.scratch/makruk-strength/research/04-how-to-make-our-net-stronger.md`.
- Fairy NNUE list: https://github.com/fairy-stockfish/fairy-stockfish.github.io/blob/main/nnue.markdown
- Kaggle minifish writeup: https://www.kaggle.com/competitions/fide-google-efficiency-chess-ai-challenge/writeups/linrock-my-solution-cfish-nnue-data-1st
- NNUE scaling notes: https://asteri.sm/files/2024-07-15-nnue-research-02
- Makruk tablebase study: https://li01.tci-thaijo.org/index.php/science_kmitl/article/view/270913
- Corpus measurement scripts were run from `/tmp/opencode/analyze_corpus.py`
  and `/tmp/opencode/analyze_features.py` for this document.
