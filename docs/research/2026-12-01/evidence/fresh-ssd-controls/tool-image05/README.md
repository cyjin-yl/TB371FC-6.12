# Public tool image05: source preparation only

This is a new attempt with tag tb371fc-hwen-public-tools:91bf-02 and a new
host output namespace. No build or provisioning entrypoint was executed
while preparing these files.

The Dockerfile preserves the exact public Debian base digest, all original
27 requested packages in the original full install RUN, PATH, package-version
manifest command, and labels. One preceding ordinary apt RUN installs only
ca-certificates, python3, python3-pyelftools, and build-essential. The new
bootstrap layer can be reused only after that RUN successfully completes.
The unfinished image04 RUN is not preserved or imported. This preparation
does not claim a measured speedup or a guaranteed completion time.

The build client budget is explicitly 7,200 seconds; the host budget is 7,500
seconds. These are new-attempt limits. They do not extend image04 or rewrite
its failed receipt. The runner requires the exact original image04 failure
receipt plus its completed read-only observation, and checks that the exact
BuildKit record ended canceled. It does not turn that record into a claim
that every OS descendant was independently reaped.

Seven lifecycle definitions remain AST-identical to build_tool_image04.py:
require, now, proc_identity, run_client, stamp, write_new, and Publication.
The embedded tag probe changes only its exact tag. All preserved old
instance identities and the no-automatic-retry behavior remain unchanged.

The existing b8fe provision source is frozen and cannot admit image05. A
future separately reviewed derivative must bind the actual successful
image05 receipt, this recipe/Dockerfile, all six successful and reaped host
clients, the actual new immutable image ID, and unchanged preserved
instances. No CID, image ID, runtime qualification, or constructor input is
invented here. PLAN.json records the exact remaining inputs.
