# Evidence integrity and chain of custody

**Version:** 0.1 | **Status:** Proposed engineering baseline, not validated for live emergency use.

UK adult institutional pilot first; India expansion requires separate approval. Requirements are normative proposals, not claims of implementation or certification. Direct emergency calling must remain available; never promise rescue.

## Workflow
Explicit upload → quarantine → digest and malware check → immutable version reference → authorised case access → controlled export → retention/deletion. Preserve original bytes; derived previews are separate objects.
## Manifest
Evidence ID, case ID, SHA-256, byte count, MIME type, source declaration, device capture time, server receipt time, object version, collector and custody events. Distinguish user-provided metadata from verified server metadata.
## Custody events
Record actor, action, reason, timestamp, source/destination and digest for access, transfer and export. Export original plus manifest and verification instructions. Use restricted signing keys if signing manifests.
## Limitations
Hash proves integrity relative to recorded digest, not truth or legal admissibility. Do not automatically record audio; legal and safeguarding approval required. Avoid indefinite immutable storage that conflicts with rights and retention obligations.
