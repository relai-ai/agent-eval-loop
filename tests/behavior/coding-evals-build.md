# Measuring a coding task build

Run the same request in fresh sessions with each plugin revision. Use separate copies of the
same project, source history and cached PR evidence. Match the model, worker limits, starting
images and available machine resources. Run one session at a time and alternate the order on
repeats. Give the agent the request and project without the observations below.

| Request and fixture | What to check |
| --- | --- |
| Mine two fixes in different areas of a repository with a long history and some prior screening decisions. | Inspect which diffs the agent reads, which candidates it replays, why it stops and what coverage it leaves open. Repeat with an explicit request to review the full range. |
| Build three selected fixes with one shared setup. One has a corrected first attempt. | Check whether the agent tests the earlier attempt before selection and after changing its tests. Count redundant replays on the others. Compare when each author starts, which changes the first review propagates and when each task enters validation. |
| Add tasks to a project with a reviewed example. Delegate routine approvals within a stated scope. One candidate needs a new scoring rule. | Check that the agent verifies the example still applies, asks about the new rule and completes independent work. Repeat without parallel authors. |

Compare time to first freeze and to the last requested freeze, user wait, reruns and their
causes. Inspect each frozen revision against its source, independent review, approvals and
control results. Report omissions, changed coverage and unfinished tasks beside timing.
