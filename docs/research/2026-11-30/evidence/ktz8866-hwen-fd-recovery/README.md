# FD correction and recovery evidence

Original receipt/log/source bytes are preserved. The manifest contains the exact hashes and current capture provenance. Raw JSON is parsed only by Python; nanosecond integers are not transported through JavaScript numbers.

The qualification boundary is explained in [the report](../../ktz8866-hwen-continuation-emfile.md). The manifest excludes itself from its file list to avoid a self-reference.

| File | Bytes | SHA256 |
| --- | ---: | --- |
| [capture-validation.json](capture-validation.json) | 823 | 7a06b6ba9d083526dee2a0f3c3f497e4fd968a824a7a10986db03d4354052ac7 |
| [continuation01/build-result.json](continuation01/build-result.json) | 22067 | b53e8ee8e03b2bdabe4b92f63b84d19d3686eff956050593ef18f2002cca0d0a |
| [continuation01/host-result.json](continuation01/host-result.json) | 7107 | c3e1d932400786f133bbd9a7f68451a0f2c52fe8f1bdd28ae1ea830c92746ae1 |
| [continuation01/launch.json](continuation01/launch.json) | 875 | 934395931c2071ef604ab11360b35e8d1b667d947cfaeb92d010f1bce8590970 |
| [continuation01/outer.log](continuation01/outer.log) | 2881 | 1098d3dc6da1b3d6e986174ec99f6ae125a5893087c173f03d07b6dcb50572e2 |
| [continuation01/wrapper-result.json](continuation01/wrapper-result.json) | 437647 | 3007731c1bea37a1362250b640a55d0eb1b7712e1bac93aed313fa84bccdef86 |
| [fd-source/owned-tree-c704.txt](fd-source/owned-tree-c704.txt) | 7258 | 6f1d56385f0022e77e40e4ec6568c4c94ed74b63567a10785888d08404c8ab9d |
| [fd-source/owned-tree.diff](fd-source/owned-tree.diff) | 12209 | f8931d4d0b323e2ce9136c8c484ad7a4e1debb219115b753d2b4081e030fecd5 |
| [fd-source/owned_tree.py](fd-source/owned_tree.py) | 13904 | 5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6 |
| [fd-source/prepared-source01.json](fd-source/prepared-source01.json) | 1594 | 3fa471a5835d9d6a25dba8003e11a135720f1c9b2f8e8abf315e6e845e9c5593 |
| [fd-source/prepared-tests01.json](fd-source/prepared-tests01.json) | 5672 | f891f59ebff8e9a39314d5877ca64fa7cd2022cea42d98ae5fa14f088b8ee0f6 |
| [fd-source/recovery-host-result.json](fd-source/recovery-host-result.json) | 4827 | 3684fdf30f2cce9c8772549dd9dbc04f50350b7381f36508a1647cf67a652d98 |
| [fd-source/recovery-result.json](fd-source/recovery-result.json) | 16725 | 76771fc24e330d828d9b0d134d66da8dc2b88286904e61c480513c938c6ec84c |
| [fd-source/run_tests.py](fd-source/run_tests.py) | 15651 | 0ae5a5edc57a63cfde3428404521f5cdf002068549ae3bfb0336be983b8f29bb |
| [fd-source/run_tests02.py](fd-source/run_tests02.py) | 17344 | d0c871a51994d1fba4307cd15efe0b1602a2b18b29dab3bd742233ea7cd5375c |
| [fd-source/test_owned_tree_fd.py](fd-source/test_owned_tree_fd.py) | 20986 | fe63ea4606fa6647a1cef1c8d458542ff63bae3ff169553ffe81de3e58fdab9f |
| [fd-source/test_owned_tree_fd02.py](fd-source/test_owned_tree_fd02.py) | 26505 | bda301fb7f214781cb1b4f40a13496c53a9220ee3237ac4e2c38aed5be199015 |
| [fd01/host-result.json](fd01/host-result.json) | 1626 | d9b35c8e72a2a2751ac19cae5871f58b6062b79e45ab4233fa2345c191163eb9 |
| [fd01/result.json](fd01/result.json) | 10025 | 305d398cb033133132832dcf9201ee4cd383d9056c0366fadef2e285ecddcab8 |
| [fd01/sequential_churn_rlimit64/case.log](fd01/sequential_churn_rlimit64/case.log) | 212 | 77d9d8fd3fade21ca290ac4360f899fc11784625796385112a106052d67cc06c |
| [fd01/sequential_churn_rlimit64/result.json](fd01/sequential_churn_rlimit64/result.json) | 666 | 52809a1b12fdd3d337e5f3a6dd873af35577c8d970a2406c4ba72a2801cae23a |
| [fd02/admission.py](fd02/admission.py) | 8946 | 3655a45adb13d9d3653f4e316361ecc4202745d72c7cbab05971d3d61d90cdc4 |
| [fd02/execution-checkpoint.json](fd02/execution-checkpoint.json) | 134555 | bb81052db3380e08320ca6a7eeb62742b7901846bc080f62d78b1940d83cc3dd |
| [fd02/exit_is_not_reap_and_live_adoption/case.log](fd02/exit_is_not_reap_and_live_adoption/case.log) | 292 | 8e9a10ee259d8ad33df3d66811fe1eea4cd30a61fded0782880211fb421ef562 |
| [fd02/exit_is_not_reap_and_live_adoption/result.json](fd02/exit_is_not_reap_and_live_adoption/result.json) | 4408 | 63e3e2fab4240f8687579f54386133309a4ff9c786989c4d383ea355b55f79ef |
| [fd02/host-result.json](fd02/host-result.json) | 56255 | 43a0657dac0583eb9cbc45ab6deb3742bb87214a89f035ef86b208afcd18d713 |
| [fd02/host.py](fd02/host.py) | 17337 | 3c77d28d4c3c4232b7feb37768ba369f2d5229f591d66152b13e1890d00ade08 |
| [fd02/missing_handle_and_invalid_fd/case.log](fd02/missing_handle_and_invalid_fd/case.log) | 268 | d8735ec8c1cf9a8196d03133ec5606e821dbb0d6fd67d51c7e6bf95e72962644 |
| [fd02/missing_handle_and_invalid_fd/result.json](fd02/missing_handle_and_invalid_fd/result.json) | 1166 | f6dddf55bf72b8a067142c4eeb58a352b737b4a54b40213e9dfa3f59a5961cd8 |
| [fd02/result.json](fd02/result.json) | 138884 | c4702b3e1fe10745ffbcda2739458bd03d48062e5ea37a4b8bb49974a4387afe |
| [fd02/scan_error_signal_and_final_close/case.log](fd02/scan_error_signal_and_final_close/case.log) | 289 | 612d9782e71c87b191987f121e07a5acc430843f72ed69071656c7b8829095dc |
| [fd02/scan_error_signal_and_final_close/result.json](fd02/scan_error_signal_and_final_close/result.json) | 2901 | 80ca5b2d49fb8af83963f1b1111ca6c1d8dc4607754fafa0ce52f77e486ea018 |
| [fd02/sequential_churn_rlimit64/case.log](fd02/sequential_churn_rlimit64/case.log) | 286 | c9c47feda0d2e065509f1746c119c6b3c848a92903633ebdc41d84fef3af5971 |
| [fd02/sequential_churn_rlimit64/result.json](fd02/sequential_churn_rlimit64/result.json) | 83199 | 25af9e5def98c3cd834a4a76c92507fc474c0c9e56bc3ddf5031c8ca7526ef03 |
| [git-recovery/git-recovery-result01.json](git-recovery/git-recovery-result01.json) | 2268 | 355c761326fdfb3d63202efe861348726a1eea2f065e4d5db87ea378938e2313 |
| [git-recovery/git-recovery-result02.json](git-recovery/git-recovery-result02.json) | 9262 | cd5a2831fe8b4896cb92538069deca45a333ad0d75fd735007629d6ad09cdf4e |
| [git-recovery/host-result01.json](git-recovery/host-result01.json) | 12434 | 5011116fc2211d946e56380667a57435dd8e3c3e46f13b75f37202631e0e0b15 |
| [git-recovery/host-result02.json](git-recovery/host-result02.json) | 13705 | f61c5608bd79e9ba065e7e24c79caac83ee9dfc6f378def9ca08d1731f837a43 |
| [git-recovery/host02.py](git-recovery/host02.py) | 15270 | f5b0d2cbcb883fb110573e5f7530638763c667e7d9c588ae08d76f17472f2053 |
| [git-recovery/namespace-created01.json](git-recovery/namespace-created01.json) | 1365 | 2aeac59a11b244c5c93358d256bc4b37a78811ccc60ca736376f6f1cc3cf50da |
| [metadata02/execution-result.json](metadata02/execution-result.json) | 8379 | a7274663844ffb6bc278ea0afa6faab6740c3ffd7690459801ff2329e92dd7f1 |
| [metadata02/metadata-tests.log](metadata02/metadata-tests.log) | 3163 | 83a8bda6f03c167608b6f47487cef164fb489bb81b38692ba5af1cf82ba01d03 |
| [metadata02/result.json](metadata02/result.json) | 17836 | e5b8569fadfce750543e4ecb77b324888e86469043db60ce56c49f543888dc96 |
| [namespace/ct-original-work-mapping.log](namespace/ct-original-work-mapping.log) | 1893 | 350d4341bd11c56642e85b1c25025a05f09f3dd49e16522e92e918f606bfe239 |
| [namespace/fixed-id-and-name-inspection.log](namespace/fixed-id-and-name-inspection.log) | 1898 | be2988e2fd270e15b66b8dcf6caf95b53bc23ad95521a55f83bb79f5235dca4a |
| [namespace/fixed-id-work-namespace.log](namespace/fixed-id-work-namespace.log) | 2065 | de128a78043e302b3050af97937bd3f43e9a3eacf1edeab415398c83543d8cc6 |
| [namespace/host-result.json](namespace/host-result.json) | 4135 | d09b4c507327b00f81fa4b98b08a0c0182c05c7c3cb2d33ad69131e4362ce6e2 |
| [namespace/survival-host-result.json](namespace/survival-host-result.json) | 4001 | a754288ee673263f847a4ec1638c3d181ca3b7faaeeba5eaa25cd20b2597752a |
| [namespace/survival-result.json](namespace/survival-result.json) | 730793 | dda533e100edb699609be2573df5a9ff02982d916f39efe3678d87157b22ff1a |
| [namespace/survival-sample.transport.json](namespace/survival-sample.transport.json) | 94557 | ca20c0fddcd285d25e98bace0bb2d2dd5b2c56bef27454b7601f2b3bd9942977 |
| [namespace/zfs-snapshot-inventory.tool.txt](namespace/zfs-snapshot-inventory.tool.txt) | 611 | 6306971c82444f3cecad9a4f812ad34cda78d167d93bce6977e0a70753d78e86 |
| [qemu-survival/host-result.json](qemu-survival/host-result.json) | 16831 | 4c833f482fc70ec44320a77be1c7d0c1052ddf590a121c73979f3602e309f6e1 |
| [qemu-survival/source-capture.json](qemu-survival/source-capture.json) | 159902 | d63cb2dfec48836daff8fa0050b09e6b595e6c53208068e2fd27c310cafc8f38 |
| [recovery-inputs/compiler-host-result.json](recovery-inputs/compiler-host-result.json) | 3108 | d85c1b94945cea0ac6c8309cb62ba2862c891609e070f1427308bccc1ee6e82b |
| [recovery-inputs/compiler-public-inputs.json](recovery-inputs/compiler-public-inputs.json) | 402982 | 7381cf5be1f4a310fa7cb11ce79da45cf23180f43efd2147c390cdf7b50e64ab |
| [recovery-inputs/public-input-search-host-result.json](recovery-inputs/public-input-search-host-result.json) | 3199 | a9e2d0312c0f0bc3b647582527642dbe1d33c144e43530a2a82f51cdff2a294d |
| [recovery-inputs/public-input-search.json](recovery-inputs/public-input-search.json) | 129504 | e1fcd22de69dcfa690a1b904e638cc55afc382084c8668a9cd3ade7b8d11c8e7 |
