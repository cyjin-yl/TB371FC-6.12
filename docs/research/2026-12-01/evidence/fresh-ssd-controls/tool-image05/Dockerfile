FROM debian@sha256:a99cfc517144bc59b1978475ec53b46ecabec7e43635402ee5b77cc54cd1b20a
ARG DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates python3 python3-pyelftools build-essential
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates python3 python3-pyelftools git patch tar xz-utils \
    build-essential bc bison flex libssl-dev libelf-dev libdw-dev pkg-config \
    clang-19 lld-19 llvm-19 llvm-19-tools pahole cpio kmod rsync \
    openssl binutils zstd qemu-user
ENV PATH=/usr/lib/llvm-19/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV PYTHONDONTWRITEBYTECODE=1
RUN dpkg-query -W > /usr/share/tb371fc-toolchain-package-versions.txt
LABEL tb371fc.public_base_config="sha256:ec92d6b34c6a7e6372d87dc9ef2fd6e8ca8125353fe7d033c676f51cf923a13b"
LABEL tb371fc.purpose="fresh-public-ssd-toolchain"
