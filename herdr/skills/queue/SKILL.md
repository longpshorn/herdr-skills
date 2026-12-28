---
name: queue
description: Show or change the order in which a repo's open MRs are reviewed and landed — which agent's MR is in review, which is next, which conflict or wait on another. Use for "/herdr:queue", "what's the merge order", "which MR is next", "move proj105 to the front", "take proj102 out of the queue", "why is this MR still a draft".
---

# Queue — which MR is reviewed next

Helper: `sh "${CLAUDE_PLUGIN_ROOT}/scripts/herdr-tools"`, written `herdr_tools.py` below; it runs the helper with the first Python 3.9+ it finds (`python3`, `python` or `py -3`). It refuses to run outside a Herdr pane; if so, say so and stop.

Agents on one repo share a queue. Each joins it when its work is done; only `review_slots` MRs (1 by default) are in review at a time, and the others are neither pushed nor sent to a reviewer until their turn. Each agent runs its own watcher, so nothing needs starting after a merge.

1. **Show it:** `herdr_tools.py queue list` (every repo; `--path "<repo>"` for one). Say which MR is in review and for how long, which is next, and explain anything unusual:
   - `held`: the agent gave up its turn to ask a question, shown on its line. Offer `/herdr:ask <agent>`; it takes its place again when it next runs `queue wait`.
   - `unwatched`: its watcher stopped: a restarted session, a machine low on memory, or two hours of failed checks (an `error` event). Others pass a waiting one. Offer to send, with `/herdr:ask <agent>`, "Run `queue wait` again in the background, as your brief says."
   - `conflicts`: it would conflict with the target branch today. Its agent resolves that when it is next in line; nothing to do.
   - `turn` for hours: the agent is still rebasing or waiting for its pipeline; `/herdr:peek` it.
2. **Change it**, only as the user asks:
   - `herdr_tools.py queue move <agent> --first` or `--before <other>`. This changes who is next; it doesn't take a turn or a review away.
   - To let another MR go before one that has the turn or is in review: `herdr_tools.py queue hold --name <agent> --reason "<why>"`, and tell that agent with `/herdr:ask`.
   - `herdr_tools.py queue leave --name <agent>` for work that is abandoned. `/herdr:retire` does this itself.
3. Show the new order.

Merging is not part of this skill: `/herdr:retire` lands an MR once it is approved, and the next agent then gets its turn by itself.
