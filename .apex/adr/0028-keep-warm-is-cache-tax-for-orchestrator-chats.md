# Keep-warm is cache-tax's keepwarm, on by default only in orchestrator chats

The keep-warm is cache-tax's keepwarm (`plugins/cache-tax`: a ping as a side request 50 minutes after the last one, no turn in the chat), not a Monitor (Claude Code caps a Monitor at 30 minutes) and not a background sleep. Only orchestrator chats are warm by default: cache-tax arms keepwarm itself in a chat that runs an fwx orchestrator command, for 24 h after its last turn, renewed every turn, and any other chat is warm only when he types `/keepwarm` in it. Owner: "i would like to do it the cache-tax way so its the least intrusive, efficient and cheap way" and "i dont think it would make sense to keep all my chats warm thats a lot of cost, i want to be more deliberate on that" (phase v2/19).

Rejected: a 55-minute background `sleep` wake turn; rule 7's Monitor; `always` for every chat.
