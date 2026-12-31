# Deviations from the plan

What was done differently from the tag `v1.0-plan`, or happened in a way the plan did not foresee. The rules are in section 10 of the [plan](plan-v1.0.md).

## 1. A question about a rule, asked during labeling (2026-12-26)
- **What.** After five labels, and before giving the sixth, the labeler showed the page of run 6 (task `policy-03`) to the LLM assistant used in running this project. The labeler said that the run looked fine to them but that the agent had not explicitly confirmed with the user, and asked whether the user's original request could itself count as approval.
- **Answer.** The assistant gave no label and no opinion on the run. It quoted item 1 of the task's standard, reading rules 1 and 5, and what "unsure" means in the plan. It added that a run is judged by the standard even where the labeler disagrees with it, that a disagreement can go in the note, and that an item should be read the same way each time the task comes up.
- **Why it matters.** The plan has one person label alone. The answer chose which rules to quote, so it may have influenced the label of run 6 and of the other runs of `policy-03`, eight in all. It could also have influenced other tasks that need the user's confirmation before an action.
- **What did not change.** No grader had run on a fresh log, so nobody knew a verdict. The page shows no model name. The standard, the rules and the graders are those of the tag. No other run was shown to anyone during labeling.
- **How to judge the effect.** The tables give every main number with one task left out at a time, which covers leaving out `policy-03`. They do not cover an effect on several tasks at once.
