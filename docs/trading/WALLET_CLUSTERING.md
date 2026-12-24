# Wallet clustering

WIE builds relationship graphs and clusters from observed chain evidence.

## Evidence

- Native or token transfers
- Funding paths
- Shared token activity
- Launch-time co-activity

Truncated transaction payloads are ignored rather than completed by inference.

## Strengths

Relationship strength is `verified`, `probable`, or `weak`. Cluster membership stores method, confidence, and evidence. `identity_attribution` is false. WIE does not claim real-world identity.

## Clustering

`backend/src/mtip/wie/cluster.py` builds connected components and cohort clusters. Default component strength is `probable`. Cluster names are deterministic hashes of member addresses.

## APIs

`/api/v1/wie/status`, `/clusters`, `/graph`, `/wallets/{address}`, funding, reputation, and token links.

The latest acceptance snapshot recorded 35 clusters, 508 relationships, and 38 funding paths.
