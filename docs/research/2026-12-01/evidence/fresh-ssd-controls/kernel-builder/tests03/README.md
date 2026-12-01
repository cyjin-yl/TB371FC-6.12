# Fresh SSD builder: seven limited synthetic groups

These tests use the exact reviewed source04 bytes and the real pinned 84-path public cohort. Source/tool/provision/host qualification receipts, module payloads, and filesystem metadata are synthetic. The body does not spawn children, read a signing key, invoke make, scan a source tree, query a compiler, or qualify the new SSD instance.

The interface group now imports the complete unchanged fresh_profile, kernel_outer_runtime and run_fresh_kernel modules through a normal in-memory importlib loader. Their imports and bootstrap code execute. A virtual readonly os/pathlib filesystem serves only fixed control bytes and tiny synthetic input files; dependency qualification/loader and the unused OwnedTree dependency are explicitly fake. No hashlib or other missing dependency is injected into module globals. The real inherited LaunchBase.read is retained, complete Launch.preflight executes, and the exact final tracked-read loop executes. Full-descriptor caller rejection and stale full-stat rejection are covered in the same group.

The real parent process launches and actually waits/reaps one test body. Body/child/parent limits remain 60/75/90 seconds with a 1 MiB log limit. The test body runs with Python optimization disabled. Original source03 and test-preparation01 are retained; neither test source preparation ran the tests. All three production gates remain None. The sole actual selfcheck directory is still fresh until separately launched under the existing root authorization.

## Fixture revision03

Actual selfcheck01 failed after two groups: the normal-import fixture omitted the virtual disk-usage provider, and lazy traceback source loading was blocked by its own read audit. That failed result and source02 remain unchanged. This revision only virtualizes shutil.disk_usage for the exact B root and records exception type/message/frame metadata without reading source files. A new selfcheck02 path preserves attempt01. The seven groups, 60/75/90-second budgets, production source04, and three unbound gates remain unchanged. This preparation does not execute the tests.
