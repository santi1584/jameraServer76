# syntax=docker/dockerfile:1.9.0@sha256:fe40cf4e92cd0c467be2cfc30657a680ae2398318afd50b0c80585784c604f28

# ============================================================================
# Stage 1 — builder
# ----------------------------------------------------------------------------
# Compile the otserv binary from the bundled C++ source.
# Ubuntu 18.04 is old enough that 2017-era OTServ C++ compiles cleanly and
# new enough that boost 1.65, lua 5.1, libxml2, libmysqlclient, libpq, and
# unixodbc are all one apt-get away.
#
# Build context is the *repo root* (set by docker-compose.yml `context: ..`)
# so this Dockerfile can COPY directly from `source 7.6/`, `data/`, etc.
# ============================================================================
ARG UBUNTU_IMAGE=ubuntu:18.04@sha256:152dc042452c496007f07ca9127571cb9c29697f42acbfad72324b2bb2e43c98
ARG RUST_ROUTE=0
ARG RUST_IMAGE=rust:1.85.1-slim-bookworm@sha256:9f841bbe9e7d8e37ceb96ed907265a3a0df7f44e3737d0b100e7907a679acb36

# BuildKit visits these stages only for RUST_ROUTE=1. A local checkout may
# replace the named route-source context when testing an upstream change.
FROM scratch AS route-source
ARG ROUTE_REV=9cc63b45bce43c7d9e9665058fa2db327f2b37b8
ADD https://github.com/davideluque/otserver-rust.git#${ROUTE_REV} /

FROM ${RUST_IMAGE} AS route-library
WORKDIR /route
COPY --from=route-source / ./
RUN cargo build --locked --release -p otserver-ffi \
 && mkdir -p /sdk \
 && cp include/otserver.h target/release/libotserver_ffi.a /sdk/

FROM ${UBUNTU_IMAGE} AS toolchain

ENV DEBIAN_FRONTEND=noninteractive

# Build toolchain + every library configure.ac demands (libpq, unixodbc, and
# sqlite3 are all hard-required by the configure script even if we only end up
# using MySQL at runtime — the configure errors out otherwise).
RUN apt-get -o Acquire::Retries=3 update && apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    build-essential \
    autoconf \
    automake \
    libtool \
    pkg-config \
    libboost-all-dev \
    libgmp-dev \
    libsodium-dev \
    liblua5.1-0-dev \
    libxml2-dev \
    libmysqlclient-dev \
    libpq-dev \
    libsqlite3-dev \
    unixodbc-dev \
  && rm -rf /var/lib/apt/lists/*

FROM toolchain AS route-0

FROM toolchain AS route-1
COPY --from=route-library /sdk/ /opt/route/
ENV ROUTE_CPPFLAGS="-DOTSERV_RUST_ROUTE -I/opt/route" \
    ROUTE_LIBS="/opt/route/libotserver_ffi.a -lpthread -ldl -lm"

FROM route-${RUST_ROUTE} AS builder
WORKDIR /src

# Copy the whole repo in. We rename the "source 7.6" directory (which has an
# annoying space) to /src/source for safer scripting.
COPY . /src/jamera/
RUN mv "/src/jamera/source 7.6" /src/source

# Overlay custom overrides onto the pristine upstream trees before building.
# Anything under overrides/source/ replaces the same relative path in the C++
# source tree; overrides/data/ does the same for the game data tree (which the
# runtime stage then copies pre-merged). The `find -printf` lines keep the
# build log honest about exactly which overrides went into this image.
# See overrides/README.md for the workflow.
RUN if [ -d /src/jamera/overrides/source ]; then \
      find /src/jamera/overrides/source -type f ! -name .gitkeep -printf 'override(source): %P\n' && \
      cp -r /src/jamera/overrides/source/. /src/source/ && \
      find /src/source -name .gitkeep -delete; \
    fi \
 && if [ -d /src/jamera/overrides/data ]; then \
      find /src/jamera/overrides/data -type f ! -name .gitkeep -printf 'override(data): %P\n' && \
      cp -r /src/jamera/overrides/data/. /src/jamera/data/ && \
      find /src/jamera/data -name .gitkeep -delete; \
    fi

WORKDIR /src/source

# Regenerate the autotools build files (the bundled Makefile/configure are
# from 2017 and reference paths that don't exist in the container).
RUN ./autogen.sh

# Configure + build.
#   -std=c++14 — the source predates C++17 removals (auto_ptr, random_shuffle).
#                C++14 keeps them around and is otherwise modern enough that
#                std::unordered_set works without the tr1 qualifier.
#   -fpermissive — tolerate the modest pile of implicit-conversion warnings.
#   -Wno-deprecated-declarations — boost 1.65 sprinkles these across asio.
#   -pthread — modern ld is strict about transitively-needed shared libs;
#              boost doesn't drag in libpthread on its own.
#   --enable-mysql — configure.ac defaults to SQLite, which mismatches the
#                    `MySQLResult*` allocations the source actually makes.
ARG SANITIZE=0
RUN case "$SANITIZE" in \
      0) optimization="-O2"; instrumentation=""; compile_extra=""; link_extra="" ;; \
      1) optimization="-O1 -g1 -fno-omit-frame-pointer"; instrumentation="-fsanitize=address,undefined -fno-sanitize-recover=all"; compile_extra="-fno-pie"; link_extra="-no-pie" ;; \
      *) echo "SANITIZE must be 0 or 1" >&2; exit 2 ;; \
    esac \
 && cxxflags="$optimization -std=c++14 -fpermissive -Wno-deprecated-declarations" \
 && ./configure \
    CPPFLAGS="${ROUTE_CPPFLAGS:-}" LIBS="${ROUTE_LIBS:-}" CXXFLAGS="$cxxflags" \
    LDFLAGS="-pthread" \
    --prefix=/opt/otserv \
    --enable-mysql \
  && make -j"$(nproc)" CXXFLAGS="$cxxflags $instrumentation $compile_extra" LDFLAGS="-pthread $instrumentation $link_extra" \
  && if [ "$SANITIZE" = 1 ]; then readelf -h otserv | grep -Eq 'Type:[[:space:]]+EXEC'; fi

# Exercise actual deferred commit rejection before packaging the runtime.
RUN c++ -std=c++14 -UNDEBUG -I. /src/jamera/tests/test-daily-save-clock.cpp -o /tmp/test-daily-save-clock && /tmp/test-daily-save-clock
RUN c++ -std=c++14 -UNDEBUG -DMULTI_SQL_DRIVERS -I. /src/jamera/tests/test-db-transaction.cpp \
      -lsqlite3 -lboost_system -o /tmp/test-db-transaction && /tmp/test-db-transaction

# CI relinks the real entry point against a deliberately incompatible header.
# This stage is outside the runtime image dependency graph.
FROM builder AS route-abi-mismatch
RUN test -f /opt/route/libotserver_ffi.a \
 && mkdir -p /tmp/mismatch \
 && sed 's/^#define OTSERVER_ABI_VERSION 1$/#define OTSERVER_ABI_VERSION 2/' /opt/route/otserver.h > /tmp/mismatch/otserver.h \
 && touch otserv.cpp \
 && make -j"$(nproc)" CPPFLAGS="-I/tmp/mismatch $ROUTE_CPPFLAGS" otserv \
 && if ./otserv --help > /tmp/mismatch/log 2>&1; then cat /tmp/mismatch/log; exit 1; fi \
 && grep -Fx '[Route shadow] ABI mismatch: expected 2, library returned 1' /tmp/mismatch/log

# ============================================================================
# Stage 2 — runtime
# ----------------------------------------------------------------------------
# Tiny image with only the shared libraries the binary actually needs to load
# at startup. No compilers, no headers, no source. Runs as a non-root user
# with a read-only root filesystem and all Linux capabilities dropped (see
# docker-compose.yml).
# ============================================================================
FROM ${UBUNTU_IMAGE} AS runtime

ENV DEBIAN_FRONTEND=noninteractive

ARG SANITIZE=0
RUN set --; if [ "$SANITIZE" = 1 ]; then set -- libasan4 libubsan0; fi \
  && apt-get -o Acquire::Retries=3 update && apt-get -o Acquire::Retries=3 install -y --no-install-recommends "$@" \
    libboost-system1.65.1 \
    libboost-thread1.65.1 \
    libboost-regex1.65.1 \
    libboost-date-time1.65.1 \
    libboost-filesystem1.65.1 \
    libgmp10 \
    libsodium23 \
    liblua5.1-0 \
    libxml2 \
    libmysqlclient20 \
    libpq5 \
    libsqlite3-0 \
    libodbc1 \
    netcat-openbsd \
  && rm -rf /var/lib/apt/lists/*

# Non-root user. UID/GID 1000 matches the typical host user on Linux/Mac so
# bind-mounted volumes (if any) don't end up owned by root.
RUN useradd --create-home --uid 1000 --shell /bin/bash otserv

WORKDIR /app

# Bring the compiled binary in, plus the game data tree and config.lua (which
# ships local-dev SQL defaults; entrypoint.sh re-applies the SQL_* values from
# the compose env vars before the server starts).
COPY --from=builder /src/source/otserv /app/otserv
COPY --from=builder /src/jamera/data /app/data
COPY --from=builder /src/jamera/config.lua /app/config.lua

# Entrypoint script lives outside the COPY of upstream files so we can iterate
# on it without invalidating the source build cache.
COPY docker/entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh /app/otserv \
  && chown -R otserv:otserv /app

USER otserv

# Game port. Login server in classic otserv runs on the same port (the
# protocol switches based on the first byte). docker-compose maps this to
# 127.0.0.1:7171 — bound to localhost only, never exposed to the LAN.
EXPOSE 7171

ENTRYPOINT ["/app/entrypoint.sh"]
