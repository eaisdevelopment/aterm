# KT01 baseline and source inventory

- Published ATerm receiving baseline: v1.2.0, commit `0c25ee9b20a51b90a9846e04091edb89e7cfd514`, config schema 4. The public source and desktop installer were verified in the release closeout, which records 172 passing rows. Initial integration base: `7afdd9745e10dc152cf2d77f07c33cbe4b8f68be` on ATerm main.
- AgentMonitor transfer pin: `140d1dadd60a01d378397e3a93ea662ba5a31c18`. The owner confirmed written Essential AI Solutions Ltd authorization for the planned reuse and public redistribution on 5 December 2026. The written instrument remains with the owner. Carry copyright, third-party notices and dependency provenance with each import. Both products share a stated rights holder in their pinned license texts.
- This is the initial source inventory for the contracts, foundation, UI asset notices, and first provider slice. Record each imported path, source hash and local changes at import time. Record chosen versions and notices from the lock and built artifacts before packaging.

| Candidate source path | SHA-256 at the AgentMonitor pin |
| --- | --- |
| `LICENSE` | `926f825c59ec0ce4938880ceebf4619bb78f6928e140787ac5438fc29d85e9c7` |
| `backend/pyproject.toml` | `ab1028ebccc1ee8e5e933c407de280add7f0fb1514241b8184fbe1df7b89d301` |
| `backend/uv.lock` | `d5b166530535174938d837a6cacc86f7b42f752f63890c1bbfb4f1cd3dd708c8` |
| `contracts/openapi/agentmonitor-v1.json` | `02304a7429973517c6ed09bbf43317a0e1207acc1da35555e743d026087b1a90` |
| `contracts/provider-system/capability-manifest-v1.schema.json` | `a6e32ced602043b0ef4376a28ce068d17abfe0ba0adf2d10475f9ce5cc3ad30b` |
| `contracts/provider-system/anthropic-analytics-v1.1.json` | `7cd61c517dff6870a35c737a68b43fd10b3dac235b0c69d2ed134823201b2515` |
| `contracts/provider-system/openai-analytics-v1.1.json` | `cafbafe1707fe52f20e5bd82c7fc9f1bfca7d6696136feec879914123496adc1` |
| `backend/src/agentmonitor/api/app.py` | `a5f0839a6b3a8ba0c4e55c30bda9e67dbde35a8ce65e61cd83a6f21a71733620` |
| `backend/src/agentmonitor/composition/bootstrap.py` | `b8b9f0007c855131a11d3112d8843e8d580d6709fa41bc005cdcf328e9dd15c2` |
| `backend/src/agentmonitor/composition/claude_dashboard_connection.py` | `84f80ead7400ca1db179e632feb049a6687daa69976b6b2dd2b8c719011f5cde` |
| `backend/src/agentmonitor/composition/claude_dashboard_collection.py` | `5964c84884736db143f3d1f90dcebb4776b738a4df930b3baf6ef5d0489d99da` |
| `backend/src/agentmonitor/composition/codex_dashboard_connection.py` | `b6ae8c06b5b4ba92ec09c4ae52e2a1e1572d2f8efd3edeeb8f489301e3810191` |
| `backend/src/agentmonitor/composition/linux_process_locations.py` | `7a91dadedefe04f2a745630c2821b4f44dd51baf502600b276037eef74e690a6` |
| `backend/src/agentmonitor/composition/operations_health.py` | `76365df792a8f1a0493f09d8a7cf40daf897f27834df0b57f3282a89a6668317` |
| `backend/src/agentmonitor/api/assets/docs/redoc/LICENSE` | `d3026d549cf68ab7355bcfa85877bf8f845b3334a7efbfdc63936432fb34ff0e` |
| `backend/src/agentmonitor/api/assets/docs/swagger/LICENSE` | `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30` |
| `backend/src/agentmonitor/api/assets/docs/swagger/NOTICE` | `0d20d1adef18aee3f40dd258172155521ce702ac445cb5f7b7d60ed32dad2fb2` |

[ATerm closeout](https://github.com/eaisdevelopment/aterm/pull/179) · [AgentMonitor source pin](https://github.com/eaisdevelopment/AgentMonitor/tree/140d1dadd60a01d378397e3a93ea662ba5a31c18)
