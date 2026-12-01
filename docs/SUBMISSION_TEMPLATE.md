### Week 8 Hands-On Assignment Submission

* **Student Name:** John Nelson
* **GitHub Repository URL:** https://github.com/JohnNelson858/AD331-stategraph-react-agent
* **Live Deployment URL (if applicable):** [Insert verified Render URL; otherwise state: Local Docker container demonstration, http://127.0.0.1:8008]
* **YouTube Video Link:** [Insert actual Unlisted/Public YouTube link] (Duration: [MM:SS])
* **Graph Engine Used:** LangGraph
* **Checkpointer Implemented:** SQLite (`AsyncSqliteSaver`)
* **Sensitive Tools Protected by HITL:**
  1. `scale_kubernetes_cluster` — simulated infrastructure action
  2. `execute_wire_transfer` — simulated financial action
* **Circuit Breaker Policies:** Maximum 6 reasoning turns per workflow; SHA-256 hashes of validated, normalized arguments; sliding window of 12 attempted calls, including failures.
* **QA:** [Insert your verified pytest passing count]

The provided assignment template uses a different week label. Match the heading to the actual Canvas assignment if the instructor requires its supplied label. Replace all bracketed fields before submitting. A localhost address is not remotely accessible to the instructor; use the Docker video note if no public service is submitted.
