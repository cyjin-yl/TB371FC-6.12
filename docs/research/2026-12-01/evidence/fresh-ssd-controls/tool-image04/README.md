# Public tool image04: failed build and bounded history observations

This packet preserves the actual failed image04 attempt and four authorized,
read-only observations. The image is not qualified. No runtime02 container,
source deployment, public kernel download, source reconstruction, or new
kernel build was started by these observations.

## Actual build result

The Dockerfile uses the fixed public Debian RepoDigest and installs the listed
public Debian packages. It does not import an old container layer or send an old
source/output/key directory as build context. The 1,800-second build-client
limit and 2,100-second host budget were unchanged.

The host attempt ended at 04:46:12 UTC after 1,804.100 seconds. Its first three
read-only clients completed successfully. The build client reached its
1,800-second deadline, received TERM, and returned -15. The host recorded actual
wait/reap and ECHILD. The two post-build identity checks were not reached and
the receipt has no new_image field. The original failure receipt is retained
byte-for-byte; the later observations do not rewrite it as successful.

The build log shows the 274 MB package download completed by build-step time
150.4 seconds. At 1,770.2 seconds dpkg was unpacking libllvm19. These facts
locate the observed delay after downloading, within package installation.
They do not establish a unique storage, memory, or CPU cause.

## Read-only observations

| Attempt | Actual commands and exits | Supported conclusion |
|---|---|---|
| 01 | Exact tag inspect: 1; buildx version: 0; history-list help: 0 | The requested tag was absent at that observation; buildx was v0.37.1. Tag absence alone did not prove the remote build stopped. |
| 02 | One history list over the fixed 04:15-04:18 start window: 0 | One record was returned, with full ref default/default/3r3fzil49tmk685vh4fzxbrop and a completion timestamp. |
| 03 | Inspect and logs using that full composite ref: 1, 1 | Both reported no record for that selector. Their empty stdout artifacts remain present. |
| 04 | Inspect and logs using the same bare ID: 0, 0 | The exact build record is canceled, with Error.Code=1 and Message=context canceled. |

All eight observation clients have actual wait/reap and ECHILD evidence, with
no forced cleanup. Observation receipts' passed field describes successful
bounded collection, including preserved ordinary nonzero query exits; it is
not an image-build success flag.

The final inspect record reports Context="-", start
2026-12-01T04:16:15.855010603Z, completion
2026-12-01T04:46:22.85844424Z, five completed steps out of six, and one cached
step. This establishes the terminal state of this BuildKit record. It is not
a claim that every operating-system descendant was independently waited for.

## Exact log association

The final history-logs command emits its plain log on stderr. Its stdout is
empty, so the original observation04/history-logs.log remains an empty file.
The packet separately extracts the complete 47,494-byte stderr from the raw
receipt, verifying its recorded byte count and digest before writing it.

The original 47,525-byte live build stream and the regenerated history stream
are not whole-stream prefixes. History omits the client builder banner and
two intermediate transfer-progress rows. Starting at each stream's unique
"#5 [2/3] RUN" header, all 46,961 original bytes are an exact prefix of history.
Their SHA256 is
b332722411a2a2036f0f989cfab8ee2876faf802a2dfd44d6f02acf383a8ff20.
History adds exactly 79 bytes: the selection of libclang-cpp19 at 1,795.1
seconds and the "#5 CANCELED" line. comparison.json records this explicit
comparison without modifying either stream.

## Packet and remaining gates

raw/ contains 21 exact original files: the Dockerfile, image04 runner, shared
host runtime, five launch receipts, five terminal receipts, four observation
sources, and four stdout artifacts. extracted/ contains three streams decoded
losslessly from those pinned JSON receipts. The original JSON byte streams
and Python integer metadata remain unchanged. manifest.json records source
and copy identities; no nanosecond metadata was routed through JavaScript.

This preparation writes only this new host publication directory. It does
not stage, commit, push, execute a copied script, invoke Docker, change a
budget, prune a cache, or repeat a build. Any next image attempt requires its
own explicit reviewed source and bounded execution decision. Provisioning and
the frozen source factory still require a genuinely successful image and
fresh instance/tool qualification.
